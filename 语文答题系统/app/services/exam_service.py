"""
自动组卷服务 —— 根据年级/册次/单元及题型配比随机抽取题目生成试卷
"""
from __future__ import annotations
import asyncio
import random
from decimal import Decimal
from typing import Optional

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload, joinedload

from app.models import (
    CategoryEnum,
    DifficultyEnum,
    DifficultyLevel,
    Exam,
    ExamQuestion,
    ExamStatusEnum,
    Grade,
    GradeEnum,
    KnowledgeCategory,
    KnowledgePoint,
    Question,
    QuestionType,
    Semester,
    SemesterEnum,
    Unit,
)
from app.schemas import (DistributionItem, GenerateAIRequest, GenerateExamRequest,
                         RecommendDistributionRequest, RecommendDistributionResponse)


# ============================================================
# 年级 -> 难度梯度映射
# ============================================================
GRADE_TO_DIFFICULTY: dict[GradeEnum, DifficultyEnum] = {
    GradeEnum.ONE: DifficultyEnum.LOW,
    GradeEnum.TWO: DifficultyEnum.LOW,
    GradeEnum.THREE: DifficultyEnum.MID,
    GradeEnum.FOUR: DifficultyEnum.MID,
    GradeEnum.FIVE: DifficultyEnum.HIGH,
    GradeEnum.SIX: DifficultyEnum.HIGH,
}


# ============================================================
# 题型大类 -> 具体题型映射
# ============================================================
CATEGORY_TO_QTYPES: dict[CategoryEnum, list[str]] = {
    CategoryEnum.PINYIN: ["选择题", "填空题"],
    CategoryEnum.ZICI: ["选择题", "填空题"],
    CategoryEnum.GUSHI: ["默写题", "填空题"],
    CategoryEnum.YUEDU: ["阅读客观题", "阅读主观题"],
    CategoryEnum.XIZUO: ["习作题"],
    CategoryEnum.KOUYU: ["口语交际"],
    CategoryEnum.ZONGHE: ["选择题", "填空题"],
}


# ============================================================
# 生成器题型 → CategoryEnum 映射（用于 TXT 数据源分类）
# ============================================================
GENERATOR_TYPE_TO_CATEGORY = {
    "看拼音写词语": CategoryEnum.PINYIN,
    "选择正确读音": CategoryEnum.PINYIN,
    "多音字组词": CategoryEnum.PINYIN,
    "组词": CategoryEnum.ZICI,
    "词语填空": CategoryEnum.ZICI,
    "近义词": CategoryEnum.ZICI,
    "反义词": CategoryEnum.ZICI,
    "近义词/反义词": CategoryEnum.ZICI,
    "成语填空": CategoryEnum.ZICI,
    "选词填空": CategoryEnum.ZICI,
    "形近字辨析": CategoryEnum.ZICI,
    "标点符号": CategoryEnum.ZICI,
    "关联词填空": CategoryEnum.ZICI,
    "古诗词默写": CategoryEnum.GUSHI,
    "古诗理解": CategoryEnum.GUSHI,
    "句式转换": CategoryEnum.XIZUO,
    "修改病句": CategoryEnum.XIZUO,
    "修辞手法判断": CategoryEnum.YUEDU,
    "排序题": CategoryEnum.YUEDU,
    "课文内容填空": CategoryEnum.YUEDU,
}
# 反查：遍历合并后共用同样的 category
for _key, _cat in list(GENERATOR_TYPE_TO_CATEGORY.items()):
    GENERATOR_TYPE_TO_CATEGORY.setdefault(_key, CategoryEnum.ZONGHE)


# ============================================================
# TXT 题目数据源缓存
# ============================================================
import re as _re
import hashlib as _hashlib

_TXT_CACHE: dict[str, list[dict]] = {}  # key: "年级_册次"


def _parse_txt_questions(filepath: str) -> list[dict]:
    """解析练习题.txt 文件，返回题目 dict 列表"""
    import os as _os
    if not _os.path.exists(filepath):
        return []

    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read()

    questions = []
    blocks = content.split("-" * 50)
    for block in blocks:
        block = block.strip()
        if not block:
            continue

        q = {}
        lines = block.split("\n")
        # 第一行：第N题 【题型】单元 - 知识点
        header_match = _re.match(r'第\d+题\s*【(.+?)】(.+?)\s*-\s*(.*)', lines[0])
        if not header_match:
            continue
        q["type"] = header_match.group(1).strip()
        q["unit"] = header_match.group(2).strip()
        q["point"] = header_match.group(3).strip()

        stem_lines = []
        answer = ""
        options = []
        mode = "stem"
        for line in lines[1:]:
            if line.startswith("题目："):
                mode = "stem"
                stem_lines.append(line[3:])
            elif line.startswith("答案："):
                mode = "answer"
                answer = line[3:]
            elif line.startswith("选项："):
                mode = "option"
                opt_str = line[3:].strip()
                if opt_str.startswith("[") and opt_str.endswith("]"):
                    try:
                        import json
                        options = json.loads(opt_str)
                    except Exception:
                        options = [opt_str]
            elif mode == "stem":
                stem_lines.append(line)

        q["stem"] = "\n".join(stem_lines).strip()
        q["answer"] = answer
        q["options"] = options if options else None
        q["question_type"] = "填空题"  # default, will be overridden

        # 判断是否选择题（有选项列表）
        if q.get("options") and isinstance(q["options"], list) and len(q["options"]) > 1:
            labels = ["A", "B", "C", "D", "E", "F"]
            opts = [{"label": labels[i], "text": str(o)} for i, o in enumerate(q["options"][:6])]
            # 答案映射为标签
            ans_norm = _normalize_for_compare(q["answer"])
            matched = False
            for o in opts:
                if _normalize_for_compare(o["text"]) == ans_norm:
                    q["answer"] = o["label"]
                    matched = True
                    break
            q["options"] = opts
            q["question_type"] = "选择题"

        questions.append(q)

    return questions


def _load_txt_cache(grade: str, semester: str) -> list[dict]:
    """加载指定年级册次的 TXT 题目缓存"""
    key = f"{grade}_{semester}"
    if key not in _TXT_CACHE:
        import os as _os
        base = _os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
        filename = f"{grade}{semester}_练习题.txt"
        filepath = _os.path.join(base, filename)
        _TXT_CACHE[key] = _parse_txt_questions(filepath)
    return _TXT_CACHE[key]


def _questions_from_txt(grade: str, semester: str, distribution: list,
                         count: int, diff_level_id: int, unit_id: int) -> list[dict]:
    """从 TXT 缓存中按配比选取题目"""
    all_qs = _load_txt_cache(grade, semester)
    if not all_qs:
        return []

    # 按类别分组
    by_cat: dict = {}
    for q in all_qs:
        gtype = q.get("type", "")
        cat = GENERATOR_TYPE_TO_CATEGORY.get(gtype, CategoryEnum.ZONGHE)
        by_cat.setdefault(cat, []).append(q)

    # 按配比计算各分类需要多少题
    selected = []
    for item in distribution:
        wanted = max(1, int(count * item.ratio))
        pool = by_cat.get(item.category, [])
        if len(pool) < wanted:
            selected.extend(pool)
        else:
            selected.extend(random.sample(pool, wanted))

    # 如果不足，从全量中补齐
    if len(selected) < count:
        remaining = [q for q in all_qs if q not in selected]
        random.shuffle(remaining)
        selected.extend(remaining[:count - len(selected)])

    return selected[:count]


async def _get_or_create_grade(session: AsyncSession, grade_name: GradeEnum) -> Grade:
    """查找年级，如不存在则自动创建"""
    stmt = select(Grade).where(Grade.name == grade_name.value)
    result = await session.execute(stmt)
    grade = result.scalar_one_or_none()
    if grade is None:
        # 自动创建年级记录
        from app.data.seed import GRADE_SORT
        sort_order = GRADE_SORT.get(grade_name, 1)
        grade = Grade(
            name=grade_name.value,
            sort_order=sort_order,
            level=GRADE_TO_DIFFICULTY[grade_name].value,
        )
        session.add(grade)
        await session.flush()
    return grade


async def _get_or_create_semester(
    session: AsyncSession, grade: Grade, semester_name: SemesterEnum
) -> Semester:
    """查找册次"""
    stmt = select(Semester).where(
        Semester.grade_id == grade.id,
        Semester.name == semester_name.value,
    )
    result = await session.execute(stmt)
    semester = result.scalar_one_or_none()
    if semester is None:
        semester = Semester(name=semester_name.value, grade_id=grade.id)
        session.add(semester)
        await session.flush()
    return semester


async def generate_exam(
    session: AsyncSession,
    request: GenerateExamRequest,
) -> Exam:
    """
    核心组卷逻辑：优先从 TXT 练习题文件读取题目（覆盖全册 550+ 题），
    DB 题库作为补充。
    """
    # ---------- 1. 定位年级/册次/单元 ----------
    grade = await _get_or_create_grade(session, request.grade)
    semester = await _get_or_create_semester(session, grade, request.semester)

    unit_stmt = select(Unit).where(Unit.semester_id == semester.id).order_by(Unit.unit_number)
    unit_result = await session.execute(unit_stmt)
    units = unit_result.scalars().all()
    if not units:
        raise ValueError(f"未找到对应单元：年级={request.grade.value}, 册次={request.semester.value}")
    unit_ids = [u.id for u in units]
    first_unit = units[0]

    difficulty_name = GRADE_TO_DIFFICULTY.get(request.grade, DifficultyEnum.LOW).value
    diff_stmt = select(DifficultyLevel).where(DifficultyLevel.name == difficulty_name)
    diff_result = await session.execute(diff_stmt)
    diff_level = diff_result.scalar_one_or_none()
    if diff_level is None:
        raise ValueError(f"未找到难度级别: {difficulty_name}")

    # ---------- 2. 获取题型映射 ----------
    qt_stmt = select(QuestionType)
    qt_result = await session.execute(qt_stmt)
    qtype_map: dict[str, QuestionType] = {qt.name: qt for qt in qt_result.scalars().all()}
    default_qtype = qtype_map.get("填空题") or list(qtype_map.values())[0]

    # ---------- 3. 从 TXT 缓存选取题目（主数据源） ----------
    count = request.question_count or 10
    txt_questions = _questions_from_txt(
        request.grade.value, request.semester.value,
        request.distribution, count,
        diff_level.id, first_unit.id,
    )

    # ---------- 4. 创建 Question 记录（带 MD5 去重） ----------
    import uuid as _uuid
    created_questions: list[Question] = []
    seen_hashes = set()
    for tq in txt_questions:
        h = _hashlib.md5(tq["stem"].encode()).hexdigest()
        if h in seen_hashes:
            continue
        seen_hashes.add(h)

        gtype = tq.get("type", "")
        db_type_name = GENERATOR_TYPE_TO_DB_TYPE.get(gtype, "填空题")
        qtype = qtype_map.get(db_type_name, default_qtype)

        options = tq.get("options")
        answer = tq.get("answer", "")

        q = Question(
            unit_id=first_unit.id,
            question_type_id=qtype.id,
            difficulty_level_id=diff_level.id,
            stem=tq["stem"],
            options=options if options else None,
            answer=answer,
            analysis=f"{tq.get('point','')}｜{tq.get('unit','')}",
            score=5.0,
            tags=[request.grade.value, request.semester.value, gtype, tq.get("unit", "")],
            is_subjective=gtype in GENERATOR_SUBJECTIVE_TYPES,
        )
        session.add(q)
        created_questions.append(q)

    await session.flush()

    # ---------- 5. 组建试卷 ----------
    total_score = 5.0 * len(created_questions)
    exam = Exam(
        title=request.title or f"{request.grade.value}{request.semester.value} 综合测试",
        grade_id=grade.id,
        semester_id=semester.id,
        unit_ids=[u.id for u in units],
        total_score=total_score,
        status=ExamStatusEnum.PUBLISHED,
        config={
            "distribution": [d.model_dump() for d in request.distribution],
            "generated_scaling": 1.0,
            "requested_count": count,
            "actual_count": len(created_questions),
            "warnings": (["题库已从TXT文件加载题目"]
                         if len(created_questions) < count else []),
        },
    )
    session.add(exam)
    await session.flush()

    exam_questions = []
    for i, q in enumerate(created_questions, start=1):
        eq = ExamQuestion(exam_id=exam.id, question_id=q.id, question_number=i, score=5.0)
        exam_questions.append(eq)
    session.add_all(exam_questions)
    await session.flush()

    await session.refresh(exam)
    load_stmt = (
        select(Exam)
        .where(Exam.id == exam.id)
        .options(
            selectinload(Exam.grade),
            selectinload(Exam.semester),
            selectinload(Exam.exam_questions)
            .joinedload(ExamQuestion.question)
            .options(
                selectinload(Question.question_type),
                selectinload(Question.difficulty_level),
                selectinload(Question.unit),
                selectinload(Question.knowledge_point).options(
                    selectinload(KnowledgePoint.unit),
                    selectinload(KnowledgePoint.category),
                ),
            ),
        )
    )
    load_result = await session.execute(load_stmt)
    return load_result.unique().scalar_one()


# ============================================================
# AI 智能出题 - 模块级导入生成器
# ============================================================
import sys as _sys
import os as _os
_BASE_DIR = _os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
if _BASE_DIR not in _sys.path:
    _sys.path.insert(0, _BASE_DIR)
try:
    from generate_chinese import ChineseQuestionGenerator
    _GEN_AVAILABLE = True
except ImportError as _e:
    _GEN_AVAILABLE = False
    _GEN_IMPORT_ERR = str(_e)

# 映射：生成器题型 → 系统题型名
GENERATOR_TYPE_TO_DB_TYPE = {
    "看拼音写词语": "填空题",
    "选择正确读音": "选择题",
    "组词": "填空题",
    "词语填空": "填空题",
    "近义词/反义词": "填空题",
    "成语填空": "填空题",
    "选词填空": "填空题",
    "句式转换": "填空题",
    "修改病句": "填空题",
    "关联词填空": "填空题",
    "修辞手法判断": "选择题",
    "标点符号": "填空题",
    "古诗词默写": "默写题",
    "古诗理解": "填空题",
    "课文内容填空": "填空题",
    "多音字组词": "填空题",
    "形近字辨析": "填空题",
    "排序题": "填空题",
}

GENERATOR_SUBJECTIVE_TYPES = {"句式转换", "修改病句", "课文内容填空"}


def _get_txt_path(grade: str, semester: str) -> str:
    """获取指定年级册次的练习题.txt 绝对路径"""
    import os as _os
    base = _os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
    return _os.path.join(base, f"{grade}{semester}_练习题.txt")


def _append_to_txt(new_problems: list[dict], grade: str, semester: str):
    """
    将新生成的题目去重后追加到练习题.txt 文件。
    - 若文件不存在则新建
    - 只追加与已有题目不重复的新题目
    - 保持原有编码(UTF-8)与换行格式
    """
    filepath = _get_txt_path(grade, semester)

    # 1. 读取已有题目的 stem 集合用于去重
    existing_stems: set[str] = set()
    existing_count = 0
    try:
        import os as _os
        if _os.path.exists(filepath):
            with open(filepath, "r", encoding="utf-8") as f:
                content = f.read()
            blocks = content.split("-" * 50)
            existing_count = len([b for b in blocks if b.strip()])
            for block in blocks:
                block = block.strip()
                if not block:
                    continue
                for line in block.split("\n"):
                    if line.startswith("题目："):
                        existing_stems.add(line[3:].strip())
                        break
    except PermissionError:
        return  # 无写入权限，静默跳过
    except Exception:
        pass  # 读取失败时从空开始

    # 2. 筛选新题目
    to_append = []
    for p in new_problems:
        stem = p.get("question", "")
        if stem.strip() and stem.strip() not in existing_stems:
            to_append.append(p)
            existing_stems.add(stem.strip())

    if not to_append:
        return

    # 3. 追加写入
    try:
        with open(filepath, "a", encoding="utf-8") as f:
            for p in to_append:
                existing_count += 1
                f.write(f"第{existing_count}题 【{p.get('type','综合')}】{p.get('unit','综合')} - {p.get('point','')}\n")
                f.write(f"题目：{p['question']}\n")
                if p.get("options"):
                    import json
                    f.write(f"选项：{json.dumps(p['options'], ensure_ascii=False)}\n")
                f.write(f"答案：{p['answer']}\n")
                f.write("-" * 50 + "\n")

        # 更新内存缓存
        key = f"{grade}_{semester}"
        if key in _TXT_CACHE:
            _TXT_CACHE[key].extend(to_append)
    except PermissionError:
        pass  # 无写入权限，静默跳过


def _normalize_for_compare(s: str) -> str:
    """标准化字符串用于比较：去空格、全角半角、中文标点"""
    import re as _re
    s = s.strip().replace("　", "").replace(" ", "")
    s = _re.sub(r"[，。；：！？、""''（）《》【】]", "", s)
    return s


def _convert_generator_options(gtype: str, options_raw, question_text: str) -> tuple[Optional[list[dict]], str]:
    """将生成器的选项转换为前端可用的 [{label, text}] 格式，并清洗题干"""
    if not options_raw:
        return None, question_text
    if not isinstance(options_raw, list) or len(options_raw) == 0:
        return None, question_text

    if gtype == "选择正确读音" and all(isinstance(o, str) and len(o) <= 15 for o in options_raw):
        labels = ["A", "B"]
        conv = [{"label": labels[i] if i < len(labels) else chr(65 + i), "text": str(o)}
                for i, o in enumerate(options_raw)]
        # 去除题干末尾的 "A. xxx  B. xxx"
        import re as _re
        cleaned = _re.sub(r'\n*A\..*?B\..*', '', question_text).strip()
        return conv, cleaned if cleaned else question_text

    if gtype == "修辞手法判断" and all(isinstance(o, str) for o in options_raw):
        labels = ["A", "B", "C", "D", "E", "F"]
        conv = [{"label": labels[i] if i < len(labels) else chr(65 + i), "text": str(o)}
                for i, o in enumerate(options_raw)]
        import re as _re
        # 去除 "A. 比喻  B. 拟人   ..." 部分
        cleaned = _re.sub(r'\s*[A-Z]\.\s*[^\s]+\s*', '', question_text).strip()
        return conv, cleaned if cleaned else question_text

    # Fallback：假定选项已经是 [{label, text}] 格式或 plain strings
    if isinstance(options_raw[0], dict) and "label" in options_raw[0]:
        return options_raw, question_text
    labels = ["A", "B", "C", "D", "E", "F"]
    conv = [{"label": labels[i] if i < len(labels) else chr(65 + i), "text": str(o)}
            for i, o in enumerate(options_raw)]
    return conv, question_text


async def generate_ai_exam(
    session: AsyncSession,
    request: GenerateAIRequest,
) -> Exam:
    """
    使用 ChineseQuestionGenerator（generate_chinese.py）按年级/册次智能出题，
    将生成的题目写入 DB 并组装为 Exam 返回。
    """
    # ---------- 1. 确保年级/册次/单元基础数据存在 ----------
    grade = await _get_or_create_grade(session, request.grade)
    semester = await _get_or_create_semester(session, grade, request.semester)

    # 查找该册第一个单元用于 Question 关联
    unit_stmt = (
        select(Unit)
        .where(Unit.semester_id == semester.id)
        .order_by(Unit.unit_number)
        .limit(1)
    )
    unit_result = await session.execute(unit_stmt)
    unit = unit_result.scalar_one_or_none()
    if unit is None:
        raise ValueError(f"未找到 {request.grade.value}{request.semester.value} 的单元数据，请先运行种子初始化。")

    # ---------- 2. 获取题型 / 难度映射 ----------
    qt_stmt = select(QuestionType)
    qt_result = await session.execute(qt_stmt)
    qtype_map: dict[str, QuestionType] = {qt.name: qt for qt in qt_result.scalars().all()}

    diff_stmt = select(DifficultyLevel)
    diff_result = await session.execute(diff_stmt)
    diff_map: dict[str, DifficultyLevel] = {d.name: d for d in diff_result.scalars().all()}

    diff_name = GRADE_TO_DIFFICULTY.get(request.grade, DifficultyEnum.LOW).value
    diff_level = diff_map.get(diff_name)
    if diff_level is None:
        raise ValueError(f"未找到难度级别: {diff_name}")

    # ---------- 3. 同步调用 Python 生成器 ----------
    def _sync_generate():
        if not _GEN_AVAILABLE:
            raise ImportError(f"generate_chinese.py 导入失败：{_GEN_IMPORT_ERR}")
        gen = ChineseQuestionGenerator()
        return gen.generate_by_units(request.grade.value, request.semester.value, count=request.count)

    loop = asyncio.get_event_loop()
    problems = await loop.run_in_executor(None, _sync_generate)

    if not problems:
        raise ValueError("AI出题失败：未能生成任何题目。")

    # ---------- 3b. 将新题目追加保存到练习题.txt 文件 ----------
    _append_to_txt(problems, request.grade.value, request.semester.value)

    # ---------- 4. 写入 Question 记录 ----------
    created_questions: list[Question] = []
    for p in problems:
        gtype = p.get("type", "填空题")
        db_type_name = GENERATOR_TYPE_TO_DB_TYPE.get(gtype, "填空题")
        qtype = qtype_map.get(db_type_name)
        if qtype is None:
            continue

        is_subj = gtype in GENERATOR_SUBJECTIVE_TYPES
        question_text = p["question"]
        options_raw = p.get("options")
        generator_answer = p["answer"]

        # 转换选项格式
        options, cleaned_stem = _convert_generator_options(gtype, options_raw, question_text)
        final_stem = cleaned_stem or question_text

        # 选择题：将答案从文本转为选项标签（A/B/C…）
        final_answer = generator_answer
        if options and isinstance(options, list) and len(options) > 0 and "label" in options[0]:
            for opt in options:
                # 标准化后比较
                if _normalize_for_compare(opt["text"]) == _normalize_for_compare(generator_answer):
                    final_answer = opt["label"]
                    break

        # 生成 analysis 和 tags
        analysis = f"知识点：{p.get('point', '')}｜题型：{gtype}｜单元：{p.get('unit', '')}"
        tags = [
            request.grade.value,
            request.semester.value,
            gtype,
            p.get("unit", ""),
        ]

        q = Question(
            unit_id=unit.id,
            question_type_id=qtype.id,
            difficulty_level_id=diff_level.id,
            stem=final_stem,
            options=options,
            answer=final_answer,
            analysis=analysis,
            score=5.0,
            tags=tags,
            is_subjective=is_subj,
        )
        session.add(q)
        created_questions.append(q)

    await session.flush()

    if not created_questions:
        raise ValueError("AI出题失败：生成的题目无法映射到系统题型。")

    # ---------- 5. 组建试卷 ----------
    total_score = sum(q.score for q in created_questions)
    unit_label = "综合"
    exam = Exam(
        title=request.title or f"{request.grade.value}{request.semester.value} AI智能出题",
        grade_id=grade.id,
        semester_id=semester.id,
        unit_ids=[unit.id],
        total_score=total_score,
        status=ExamStatusEnum.PUBLISHED,
        config={
            "generator": "ai",
            "generated_count": len(created_questions),
            "requested_count": request.count,
        },
    )
    session.add(exam)
    await session.flush()

    exam_questions = []
    for i, q in enumerate(created_questions, start=1):
        eq = ExamQuestion(
            exam_id=exam.id,
            question_id=q.id,
            question_number=i,
            score=q.score,
        )
        exam_questions.append(eq)
    session.add_all(exam_questions)
    await session.flush()

    # ---------- 6. 重新加载 ExamDetail ----------
    await session.refresh(exam)
    load_stmt = (
        select(Exam)
        .where(Exam.id == exam.id)
        .options(
            selectinload(Exam.grade),
            selectinload(Exam.semester),
            selectinload(Exam.exam_questions)
            .joinedload(ExamQuestion.question)
            .options(
                selectinload(Question.question_type),
                selectinload(Question.difficulty_level),
                selectinload(Question.unit),
                selectinload(Question.knowledge_point).options(
                    selectinload(KnowledgePoint.unit),
                    selectinload(KnowledgePoint.category),
                ),
            ),
        )
    )
    load_result = await session.execute(load_stmt)
    exam_obj = load_result.unique().scalar_one()
    return exam_obj


# ============================================================
# AI 智能配比推荐
# ============================================================

# 基于人教版语文要素体系的年级配比策略
SMART_DISTRIBUTION: dict[str, list[tuple[CategoryEnum, float]]] = {
    "一年级": [
        (CategoryEnum.PINYIN, 0.45),
        (CategoryEnum.ZICI, 0.40),
        (CategoryEnum.GUSHI, 0.10),
        (CategoryEnum.ZONGHE, 0.05),
    ],
    "二年级": [
        (CategoryEnum.PINYIN, 0.30),
        (CategoryEnum.ZICI, 0.35),
        (CategoryEnum.GUSHI, 0.15),
        (CategoryEnum.YUEDU, 0.15),
        (CategoryEnum.ZONGHE, 0.05),
    ],
    "三年级": [
        (CategoryEnum.ZICI, 0.25),
        (CategoryEnum.YUEDU, 0.25),
        (CategoryEnum.XIZUO, 0.20),
        (CategoryEnum.GUSHI, 0.15),
        (CategoryEnum.PINYIN, 0.10),
        (CategoryEnum.ZONGHE, 0.05),
    ],
    "四年级": [
        (CategoryEnum.YUEDU, 0.30),
        (CategoryEnum.ZICI, 0.25),
        (CategoryEnum.XIZUO, 0.25),
        (CategoryEnum.GUSHI, 0.10),
        (CategoryEnum.ZONGHE, 0.10),
    ],
    "五年级": [
        (CategoryEnum.YUEDU, 0.30),
        (CategoryEnum.XIZUO, 0.30),
        (CategoryEnum.ZICI, 0.20),
        (CategoryEnum.GUSHI, 0.10),
        (CategoryEnum.ZONGHE, 0.10),
    ],
    "六年级": [
        (CategoryEnum.YUEDU, 0.30),
        (CategoryEnum.XIZUO, 0.35),
        (CategoryEnum.ZICI, 0.15),
        (CategoryEnum.GUSHI, 0.10),
        (CategoryEnum.ZONGHE, 0.10),
    ],
}

SMART_DESCRIPTIONS: dict[str, str] = {
    "一年级": "拼音识字黄金期 — 拼音45% + 字词40%，打好语文基础",
    "二年级": "字词进阶 — 字词35% + 拼音30%，古诗文启蒙",
    "三年级": "读写起步 — 字词25% + 阅读25% + 习作20%，知识均衡发展",
    "四年级": "读写并重 — 阅读30% + 习作25% + 字词25%",
    "五年级": "阅读深化 — 阅读30% + 习作30%，抽象思维培养",
    "六年级": "毕业冲刺 — 习作35% + 阅读30%，综合能力提升",
}


async def recommend_distribution(
    request: RecommendDistributionRequest,
) -> RecommendDistributionResponse:
    """根据年级返回智能推荐的题型配比"""
    grade = request.grade.value
    items = SMART_DISTRIBUTION.get(grade)
    if not items:
        # fallback: uniform distribution of common categories
        items = [(CategoryEnum.ZICI, 0.34), (CategoryEnum.YUEDU, 0.33), (CategoryEnum.XIZUO, 0.33)]

    distribution = [DistributionItem(category=cat, ratio=round(r, 6)) for cat, r in items]
    return RecommendDistributionResponse(
        grade=grade,
        distribution=distribution,
        description=SMART_DESCRIPTIONS.get(grade, "通用均衡配比"),
    )






