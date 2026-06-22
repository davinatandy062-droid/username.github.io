"""
答题判分服务 —— 客观题自动判分，主观题标记待人工批改
"""
from __future__ import annotations
import re
from decimal import Decimal
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload, joinedload

from app.models import (
    Exam,
    ExamQuestion,
    Question,
    QuestionType,
    Submission,
    SubmissionAnswer,
    SubmissionStatusEnum,
)
from app.schemas import GradingReviewRequest, SubmitAnswerItem, SubmitExamRequest


async def submit_and_grade(
    session: AsyncSession,
    request: SubmitExamRequest,
):
    """
    提交考试并自动判分：
    1. 校验 exam_question_id 是否存在
    2. 客观题自动与答案比对
    3. 主观题标记 needs_review=True，得分暂为 0
    4. 统计客观题总分，更新 Submission
    """
    # 收集所有涉及的 exam_question_id
    eq_ids = [a.exam_question_id for a in request.answers]
    eq_map: dict[int, SubmitAnswerItem] = {a.exam_question_id: a for a in request.answers}

    # 查询 ExamQuestion + 关联 Question
    eq_stmt = (
        select(ExamQuestion)
        .where(ExamQuestion.id.in_(eq_ids))
        .options(
            joinedload(ExamQuestion.question).selectinload(Question.question_type),
            joinedload(ExamQuestion.exam),
        )
    )
    eq_result = await session.execute(eq_stmt)
    eq_objs = eq_result.unique().scalars().all()

    if not eq_objs:
        raise ValueError("未找到任何有效题目。")

    # 所有题目应属于同一份试卷
    exam_id = eq_objs[0].exam_id
    if any(eq.exam_id != exam_id for eq in eq_objs):
        raise ValueError("所有题目必须属于同一份试卷。")

    # 创建 Submission
    submission = Submission(
        exam_id=exam_id,
        student_name=request.student_name,
        status=SubmissionStatusEnum.SUBMITTED,
    )
    session.add(submission)
    await session.flush()

    # 逐题判分
    total_obj_score = Decimal("0")
    total_subj_score = Decimal("0")
    has_subjective = False

    answers_to_add = []
    for eq in eq_objs:
        item = eq_map.get(eq.id)
        student_ans = item.student_answer if item else ""
        question: Question = eq.question
        qtype: QuestionType = question.question_type
        is_obj = qtype.is_objective and not question.is_subjective

        correct = None
        score = Decimal("0")
        needs_review = False

        if is_obj:
            # ---- 客观题自动判分 ----
            correct = _auto_grade(student_ans, question.answer, qtype.name)
            score = Decimal(str(eq.score)) if correct else Decimal("0")
            total_obj_score += score
        else:
            # ---- 主观题标记待批改 ----
            needs_review = True
            has_subjective = True
            total_subj_score += Decimal(str(eq.score))

        answers_to_add.append(
            SubmissionAnswer(
                submission_id=submission.id,
                exam_question_id=eq.id,
                student_answer=student_ans,
                is_correct=correct,
                score=float(score),
                needs_review=needs_review,
            )
        )

    session.add_all(answers_to_add)
    await session.flush()

    # 更新 Submission
    final_status = (
        SubmissionStatusEnum.PARTIALLY_GRADED
        if has_subjective
        else SubmissionStatusEnum.FULLY_GRADED
    )
    submission.status = final_status
    submission.objective_score = float(total_obj_score)
    submission.subjective_score = 0.0  # 主观题需人工给分
    submission.total_score = float(total_obj_score)

    from datetime import datetime
    submission.submitted_at = datetime.utcnow()

    # 重新加载
    stmt = (
        select(Submission)
        .where(Submission.id == submission.id)
        .options(selectinload(Submission.answers), selectinload(Submission.exam))
    )
    result = await session.execute(stmt)
    return result.scalar_one()


async def manual_review(
    session: AsyncSession,
    submission_id: int,
    reviews: list[GradingReviewRequest],
):
    """
    人工批改：更新主观题得分与评语
    """
    submission_stmt = (
        select(Submission)
        .where(Submission.id == submission_id)
        .options(selectinload(Submission.answers))
    )
    sub_result = await session.execute(submission_stmt)
    submission = sub_result.scalar_one_or_none()
    if submission is None:
        raise ValueError(f"未找到答题记录: {submission_id}")

    ans_map = {a.exam_question_id: a for a in submission.answers}

    for review in reviews:
        ans = ans_map.get(review.exam_question_id)
        if ans is None or not ans.needs_review:
            continue
        ans.score = review.score
        ans.reviewer_comment = review.reviewer_comment

    # 重算总分
    new_total = sum(a.score for a in submission.answers)
    submission.subjective_score = sum(
        a.score for a in submission.answers if a.needs_review
    )
    submission.total_score = new_total
    submission.status = SubmissionStatusEnum.FULLY_GRADED
    from datetime import datetime
    submission.graded_at = datetime.utcnow()

    await session.flush()
    return submission


# ============================================================
# 客观题自动判分逻辑
# ============================================================

def _normalize(s: Optional[str]) -> str:
    """标准化：去空格、全角半角转换、小写"""
    if s is None:
        return ""
    s = s.strip()
    s = s.replace("　", "").replace(" ", "")
    # 全角字母/数字→半角
    fullwidth = "ＡＢＣＤＥＦＧＨＩＪＫＬＭＮＯＰＱＲＳＴＵＶＷＸＹＺａｂｃｄｅｆｇｈｉｊｋｌｍｎｏｐｑｒｓｔｕｖｗｘｙｚ０１２３４５６７８９"
    halfwidth = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
    trans = str.maketrans(fullwidth, halfwidth)
    s = s.translate(trans)
    # 中文标点→忽略
    s = re.sub(r"[，。；：！？、""''（）《》【】]", "", s)
    return s.lower()


def _auto_grade(student_ans: Optional[str], correct_ans: str, qtype_name: str) -> bool:
    """
    客观题自动判分：
    - 选择题：比对选项字母（支持多选逗号分隔）
    - 填空题/默写题：标准化后严格比对
    - 阅读客观题：同选择/判断
    """
    if student_ans is None:
        return False

    norm_student = _normalize(student_ans)
    norm_correct = _normalize(correct_ans)

    if qtype_name in ("选择题", "阅读客观题"):
        # 支持 A,B,C 或 ABC 格式
        student_set = set(norm_student.replace(",", "").replace("，", ""))
        correct_set = set(norm_correct.replace(",", "").replace("，", ""))
        if not student_set:
            return False
        return student_set == correct_set

    if qtype_name in ("填空题", "默写题"):
        # 精确比对
        if not norm_student:
            return False
        return norm_student == norm_correct

    return False
