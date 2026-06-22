"""知识点溯源服务"""
from __future__ import annotations
from collections import Counter

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload, joinedload

from app.models import (
    ExamQuestion,
    KnowledgeCategory,
    KnowledgePoint,
    Question,
    Submission,
    SubmissionAnswer,
    Unit,
)
from app.schemas import TraceKnowledgeItem, TraceKnowledgeResponse


async def trace_wrong_answers(
    session: AsyncSession,
    submission_id: int,
) -> TraceKnowledgeResponse:
    """
    错题溯源：
    1. 查询该次提交的所有答题记录
    2. 筛选错题（is_correct=False 或 主观题得分过低）
    3. 关联题目 → 题目关联的知识点 → 所属单元语文要素
    4. 汇总生成溯源报告
    """
    sub_stmt = (
        select(Submission)
        .where(Submission.id == submission_id)
    )
    sub_result = await session.execute(sub_stmt)
    submission = sub_result.scalar_one_or_none()
    if submission is None:
        raise ValueError(f"未找到提交记录: {submission_id}")

    ans_stmt = (
        select(SubmissionAnswer)
        .where(SubmissionAnswer.submission_id == submission_id)
        .options(
            joinedload(SubmissionAnswer.exam_question)
            .joinedload(ExamQuestion.question)
            .selectinload(Question.knowledge_point)
            .selectinload(KnowledgePoint.unit),
            joinedload(SubmissionAnswer.exam_question)
            .joinedload(ExamQuestion.question)
            .selectinload(Question.knowledge_point)
            .selectinload(KnowledgePoint.category),
        )
    )
    ans_result = await session.execute(ans_stmt)
    answers = ans_result.unique().scalars().all()

    wrong_items: list[TraceKnowledgeItem] = []
    weak_points: Counter = Counter()   # 薄弱知识点统计
    weak_units: Counter = Counter()    # 薄弱单元统计
    weak_categories: Counter = Counter()

    for ans in answers:
        eq: ExamQuestion = ans.exam_question
        q: Question = eq.question
        kp: KnowledgePoint = q.knowledge_point if q and q.knowledge_point else None
        unit: Unit = kp.unit if kp else (q.unit if q else None)
        cat: KnowledgeCategory = kp.category if kp else None

        is_wrong = (
            (ans.is_correct is False)
            or (ans.needs_review and ans.score <= 0)
            or (ans.is_correct is None and ans.student_answer and ans.score <= 0)
        )

        if is_wrong:
            item = TraceKnowledgeItem(
                exam_question_id=ans.exam_question_id,
                question_number=eq.question_number,
                stem=q.stem if q else "",
                student_answer=ans.student_answer,
                correct_answer=q.answer if q else None,
                is_correct=ans.is_correct,
                score=ans.score,
                unit_id=unit.id if unit else None,
                unit_title=unit.title if unit else None,
                unit_number=unit.unit_number if unit else None,
                knowledge_point_id=kp.id if kp else None,
                knowledge_content=kp.content if kp else None,
                chinese_element=kp.chinese_element if kp else None,
                category_name=cat.name if cat else None,
                requirement_level=kp.requirement_level if kp else None,
            )
            wrong_items.append(item)

            if kp:
                weak_points[kp.content] += 1
            if unit:
                weak_units[f"第{unit.unit_number}单元 {unit.title}"] += 1
            if cat:
                weak_categories[cat.name] += 1

    # 生成摘要
    summary = {
        "total_questions": len(answers),
        "wrong_count": len(wrong_items),
        "accuracy": (
            round((1 - len(wrong_items) / len(answers)) * 100, 1)
            if answers else 100.0
        ),
        "weakest_knowledge_points": [
            {"point": k, "error_count": v}
            for k, v in weak_points.most_common(5)
        ],
        "weakest_units": [
            {"unit": k, "error_count": v}
            for k, v in weak_units.most_common(3)
        ],
        "weakest_categories": [
            {"category": k, "error_count": v}
            for k, v in weak_categories.most_common(3)
        ],
        "recommendation": _generate_recommendation(weak_categories, weak_points),
    }

    return TraceKnowledgeResponse(
        submission_id=submission_id,
        student_name=submission.student_name,
        wrong_items=wrong_items,
        summary=summary,
    )


def _generate_recommendation(
    weak_categories: Counter,
    weak_points: Counter,
) -> str:
    """根据薄弱点生成学习建议"""
    if not weak_categories:
        return "本次答题表现优秀，所有题目均正确！"

    top_cat = weak_categories.most_common(1)[0][0] if weak_categories else ""
    top_point = weak_points.most_common(1)[0][0] if weak_points else ""

    advices = {
        "拼音": f"建议加强拼音拼读练习，尤其注意易混淆的声母韵母。",
        "字词": f"建议多读多写，掌握'{top_point}'相关字词的音形义，注意同音字、形近字辨析。",
        "古诗": f"建议加强古诗文背诵与默写，理解'{top_point}'的意境和作者情感。",
        "阅读": f"建议提高阅读理解能力，练习概括段意、体会文章思想感情的答题方法。",
        "习作": f"建议针对'{top_point}'加强写作练习，多积累素材，注意结构完整和语言表达。",
        "口语交际": f"建议多进行口语表达练习，围绕'{top_point}'提升逻辑性和条理性。",
        "综合": f"建议针对'{top_point}'进行综合复习，注重各知识模块的融会贯通。",
    }

    advice = advices.get(top_cat, "建议对错题涉及的知识点进行针对性复习。")
    return f"薄弱领域：{top_cat}。{advice}"
