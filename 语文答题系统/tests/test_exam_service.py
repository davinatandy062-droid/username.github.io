"""
组卷逻辑单元测试
"""
import pytest
import pytest_asyncio
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.models import (
    Base,
    CategoryEnum,
    DifficultyEnum,
    DifficultyLevel,
    GradeEnum,
    KnowledgeCategory,
    KnowledgePoint,
    Question,
    QuestionType,
    SemesterEnum,
    Unit,
)
from app.schemas import DistributionItem, GenerateExamRequest
from app.services.exam_service import (
    CATEGORY_TO_QTYPES,
    GRADE_TO_DIFFICULTY,
    generate_exam,
)
from app.services.grading_service import _auto_grade, _normalize, submit_and_grade
from app.services.knowledge_service import trace_wrong_answers


# 使用 SQLite 内存库进行单元测试
TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"


@pytest_asyncio.fixture(scope="function")
async def engine():
    eng = create_async_engine(TEST_DATABASE_URL, echo=False)
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield eng
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await eng.dispose()


@pytest_asyncio.fixture(scope="function")
async def session(engine):
    async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with async_session() as sess:
        yield sess
        await sess.rollback()


async def seed_test_data(session: AsyncSession):
    """创建测试基础数据"""
    # 难度
    diffs = {}
    for dname in ["低年级", "中年级", "高年级"]:
        d = DifficultyLevel(name=dname)
        session.add(d)
        await session.flush()
        diffs[dname] = d

    # 知识点大类
    cats = {}
    for cname in ["字词", "古诗", "阅读", "习作", "口语交际", "拼音", "综合"]:
        c = KnowledgeCategory(name=cname)
        session.add(c)
        await session.flush()
        cats[cname] = c

    # 题型
    qtypes = {}
    for qt_data in [
        ("选择题", True, "拼音"),
        ("填空题", True, "字词"),
        ("默写题", True, "古诗"),
        ("阅读客观题", True, "阅读"),
        ("阅读主观题", False, "阅读"),
        ("习作题", False, "习作"),
        ("口语交际", False, "口语交际"),
    ]:
        qt = QuestionType(name=qt_data[0], is_objective=qt_data[1], category=qt_data[2])
        session.add(qt)
        await session.flush()
        qtypes[qt_data[0]] = qt

    # 单元
    from app.models import Grade, Semester
    grade = Grade(name="三年级", sort_order=3, level="中年级")
    session.add(grade)
    await session.flush()

    sem = Semester(name="上册", grade_id=grade.id)
    session.add(sem)
    await session.flush()

    unit = Unit(semester_id=sem.id, unit_number=1, title="第一单元 学校生活")
    session.add(unit)
    await session.flush()

    # 知识点
    kp = KnowledgePoint(
        unit_id=unit.id,
        category_id=cats["字词"].id,
        content="会认'坝、汉、艳'等生字",
        chinese_element="识字与写字",
    )
    session.add(kp)
    await session.flush()

    kp_reading = KnowledgePoint(
        unit_id=unit.id,
        category_id=cats["阅读"].id,
        content="关注有新鲜感的词句",
        chinese_element="阅读理解：抓关键语句",
    )
    session.add(kp_reading)
    await session.flush()

    kp_writing = KnowledgePoint(
        unit_id=unit.id,
        category_id=cats["习作"].id,
        content="写熟悉的人或事",
        chinese_element="习作：猜猜他是谁",
    )
    session.add(kp_writing)
    await session.flush()

    # 题库
    questions = [
        # 字词选择题
        Question(
            unit_id=unit.id,
            knowledge_point_id=kp.id,
            question_type_id=qtypes["选择题"].id,
            difficulty_level_id=diffs["中年级"].id,
            stem="选出加点字读音正确的一项：",
            options=[{"label": "A", "text": "绚丽(xuàn)"}, {"label": "B", "text": "绚丽(xùn)"}],
            answer="A",
            analysis="绚读xuàn，第四声",
            score=2.0,
            is_subjective=False,
            tags=["字词"],
        ),
        # 填空题
        Question(
            unit_id=unit.id,
            knowledge_point_id=kp.id,
            question_type_id=qtypes["填空题"].id,
            difficulty_level_id=diffs["中年级"].id,
            stem="看拼音写词：xuàn lì duō cǎi (______)",
            options={"type": "pinyin_fill"},
            answer="绚丽多彩",
            analysis="",
            score=2.0,
            is_subjective=False,
            tags=["字词"],
        ),
        # 默写题
        Question(
            unit_id=unit.id,
            knowledge_point_id=kp.id,
            question_type_id=qtypes["默写题"].id,
            difficulty_level_id=diffs["中年级"].id,
            stem="默写《所见》：意欲捕鸣蝉，__________。",
            options=None,
            answer="忽然闭口立",
            analysis="",
            score=4.0,
            is_subjective=False,
            tags=["古诗"],
        ),
        # 阅读客观题
        Question(
            unit_id=unit.id,
            knowledge_point_id=kp_reading.id,
            question_type_id=qtypes["阅读客观题"].id,
            difficulty_level_id=diffs["中年级"].id,
            stem="判断：阅读时要关注有新鲜感的词句。( )",
            options={"type": "true_false"},
            answer="TRUE",
            analysis="正确，这是本单元阅读要素。",
            score=2.0,
            is_subjective=False,
            tags=["阅读"],
        ),
        # 阅读主观题
        Question(
            unit_id=unit.id,
            knowledge_point_id=kp_reading.id,
            question_type_id=qtypes["阅读主观题"].id,
            difficulty_level_id=diffs["中年级"].id,
            stem="读文中画线句子，谈谈你对'新鲜感'的理解。",
            options=None,
            answer="（开放作答，言之成理即可）",
            analysis="考察学生对语言的感受力。",
            score=5.0,
            is_subjective=True,
            tags=["阅读"],
        ),
        # 习作题
        Question(
            unit_id=unit.id,
            knowledge_point_id=kp_writing.id,
            question_type_id=qtypes["习作题"].id,
            difficulty_level_id=diffs["中年级"].id,
            stem="以《猜猜他是谁》为题，写一段话介绍班里的一个同学。",
            options={"min_words": 150},
            answer="（评分标准：内容完整、语言通顺、有特点描写）",
            score=20.0,
            is_subjective=True,
            tags=["习作"],
        ),
    ]
    session.add_all(questions)
    await session.commit()


# ============================================
# 测试用例
# ============================================

class TestNormalize:
    """测试标准化函数"""

    def test_normalize_basic(self):
        assert _normalize("ABC") == "abc"

    def test_normalize_fullwidth(self):
        assert _normalize("ＡＢＣ") == "abc"

    def test_normalize_chinese_punctuation(self):
        assert _normalize("你好，世界！") == "你好世界"

    def test_normalize_empty(self):
        assert _normalize(None) == ""
        assert _normalize("") == ""

    @pytest.mark.parametrize("input_str,expected", [
        ("脑袋　口袋", "脑袋口袋"),   # 全角空格
        ("  hello  ", "hello"),        # 半角空格
    ])
    def test_normalize_spaces(self, input_str, expected):
        assert _normalize(input_str) == expected


class TestAutoGrade:
    """测试客观题自动判分"""

    def test_choice_correct_single(self):
        assert _auto_grade("A", "A", "选择题") is True

    def test_choice_wrong(self):
        assert _auto_grade("B", "A", "选择题") is False

    def test_choice_multiple_letters(self):
        assert _auto_grade("ABC", "ABC", "选择题") is True
        assert _auto_grade("AB", "ABC", "选择题") is False

    def test_choice_order_independent(self):
        assert _auto_grade("BAC", "ABC", "选择题") is True

    def test_fill_blank_exact_match(self):
        assert _auto_grade("绚丽多彩", "绚丽多彩", "填空题") is True

    def test_fill_blank_mismatch(self):
        assert _auto_grade("炫丽多彩", "绚丽多彩", "填空题") is False

    def test_dictation_match(self):
        assert _auto_grade("忽然闭口立", "忽然闭口立", "默写题") is True

    def test_empty_answer(self):
        assert _auto_grade("", "A", "选择题") is False
        assert _auto_grade(None, "A", "选择题") is False

    def test_reading_objective(self):
        assert _auto_grade("TRUE", "TRUE", "阅读客观题") is True
        assert _auto_grade("FALSE", "TRUE", "阅读客观题") is False


class TestGradeToDifficultyMapping:
    """测试年级到难度梯度的映射"""

    def test_low_grade(self):
        assert GRADE_TO_DIFFICULTY[GradeEnum.ONE] == DifficultyEnum.LOW
        assert GRADE_TO_DIFFICULTY[GradeEnum.TWO] == DifficultyEnum.LOW

    def test_mid_grade(self):
        assert GRADE_TO_DIFFICULTY[GradeEnum.THREE] == DifficultyEnum.MID
        assert GRADE_TO_DIFFICULTY[GradeEnum.FOUR] == DifficultyEnum.MID

    def test_high_grade(self):
        assert GRADE_TO_DIFFICULTY[GradeEnum.FIVE] == DifficultyEnum.HIGH
        assert GRADE_TO_DIFFICULTY[GradeEnum.SIX] == DifficultyEnum.HIGH


class TestCategoryToQTypes:
    """测试题型大类到具体题型的映射"""

    def test_pinyin_has_choice(self):
        assert "选择题" in CATEGORY_TO_QTYPES[CategoryEnum.PINYIN]
        assert "填空题" in CATEGORY_TO_QTYPES[CategoryEnum.PINYIN]

    def test_gushi_has_dictation(self):
        assert "默写题" in CATEGORY_TO_QTYPES[CategoryEnum.GUSHI]

    def test_xizuo_only_writing(self):
        assert CATEGORY_TO_QTYPES[CategoryEnum.XIZUO] == ["习作题"]

    def test_oral_only_communication(self):
        assert CATEGORY_TO_QTYPES[CategoryEnum.KOUYU] == ["口语交际"]


class TestDistributionValidation:
    """测试配比数据校验"""

    def test_valid_distribution(self):
        dist = [
            DistributionItem(category=CategoryEnum.ZICI, ratio=0.3),
            DistributionItem(category=CategoryEnum.YUEDU, ratio=0.4),
            DistributionItem(category=CategoryEnum.XIZUO, ratio=0.3),
        ]
        request = GenerateExamRequest(
            grade=GradeEnum.THREE,
            semester=SemesterEnum.FIRST,
            unit_numbers=[1],
            distribution=dist,
        )
        assert request.total_score == 100.0

    def test_invalid_ratio_sum(self):
        dist = [
            DistributionItem(category=CategoryEnum.ZICI, ratio=0.1),
            DistributionItem(category=CategoryEnum.YUEDU, ratio=0.2),
        ]
        with pytest.raises(ValueError):
            GenerateExamRequest(
                grade=GradeEnum.THREE,
                semester=SemesterEnum.FIRST,
                unit_numbers=[1],
                distribution=dist,
            )


@pytest.mark.asyncio
class TestGenerateExamAsync:
    """异步组卷测试（需要数据库）"""

    async def test_generate_exam_basic(self, session):
        await seed_test_data(session)

        dist = [
            DistributionItem(category=CategoryEnum.ZICI, ratio=0.2),
            DistributionItem(category=CategoryEnum.YUEDU, ratio=0.5),
            DistributionItem(category=CategoryEnum.XIZUO, ratio=0.3),
        ]
        request = GenerateExamRequest(
            grade=GradeEnum.THREE,
            semester=SemesterEnum.FIRST,
            unit_numbers=[1],
            distribution=dist,
            total_score=100.0,
            title="三年级上册第一单元测试",
        )
        exam = await generate_exam(session, request)

        assert exam is not None
        assert exam.title == "三年级上册第一单元测试"
        assert exam.grade_id is not None
        assert len(exam.exam_questions) > 0
        assert exam.total_score == 100.0

    async def test_generate_exam_with_count(self, session):
        await seed_test_data(session)

        dist = [
            DistributionItem(category=CategoryEnum.ZICI, ratio=0.3),
            DistributionItem(category=CategoryEnum.YUEDU, ratio=0.4),
            DistributionItem(category=CategoryEnum.XIZUO, ratio=0.3),
        ]
        request = GenerateExamRequest(
            grade=GradeEnum.THREE,
            semester=SemesterEnum.FIRST,
            unit_numbers=[1],
            distribution=dist,
            question_count=5,
        )
        exam = await generate_exam(session, request)
        assert len(exam.exam_questions) >= 1
        assert len(exam.exam_questions) <= 5


@pytest.mark.asyncio
class TestSubmitAndGradeAsync:
    """答题判分异步测试"""

    async def test_submit_objective_only(self, session):
        await seed_test_data(session)

        # 先组卷
        dist = [
            DistributionItem(category=CategoryEnum.ZICI, ratio=1.0),
        ]
        request = GenerateExamRequest(
            grade=GradeEnum.THREE,
            semester=SemesterEnum.FIRST,
            unit_numbers=[1],
            distribution=dist,
            question_count=3,
        )
        exam = await generate_exam(session, request)
        await session.commit()

        # 提交答题
        from app.schemas import SubmitAnswerItem, SubmitExamRequest

        answers = []
        for eq in exam.exam_questions:
            correct_ans = eq.question.answer
            answers.append(SubmitAnswerItem(
                exam_question_id=eq.id,
                student_answer=correct_ans,  # 全部答对
            ))

        sub_req = SubmitExamRequest(
            student_name="测试学生",
            answers=answers,
        )
        submission = await submit_and_grade(session, sub_req)

        assert submission is not None
        assert submission.student_name == "测试学生"
        assert len(submission.answers) == len(answers)


@pytest.mark.asyncio
class TestTraceKnowledgeAsync:
    """知识点溯源异步测试"""

    async def test_trace_with_errors(self, session):
        await seed_test_data(session)

        dist = [
            DistributionItem(category=CategoryEnum.ZICI, ratio=1.0),
        ]
        request = GenerateExamRequest(
            grade=GradeEnum.THREE,
            semester=SemesterEnum.FIRST,
            unit_numbers=[1],
            distribution=dist,
            question_count=3,
        )
        exam = await generate_exam(session, request)
        await session.commit()

        from app.schemas import SubmitAnswerItem, SubmitExamRequest

        # 故意全部答错
        answers = []
        for eq in exam.exam_questions:
            answers.append(SubmitAnswerItem(
                exam_question_id=eq.id,
                student_answer="错误答案",
            ))

        sub_req = SubmitExamRequest(
            student_name="溯源测试",
            answers=answers,
        )
        submission = await submit_and_grade(session, sub_req)
        await session.commit()

        # 溯源
        trace_result = await trace_wrong_answers(session, submission.id)
        assert trace_result is not None
        assert len(trace_result.wrong_items) > 0
        assert trace_result.summary["wrong_count"] > 0
        assert len(trace_result.summary["recommendation"]) > 0

    async def test_trace_all_correct(self, session):
        await seed_test_data(session)

        dist = [
            DistributionItem(category=CategoryEnum.ZICI, ratio=1.0),
        ]
        request = GenerateExamRequest(
            grade=GradeEnum.THREE,
            semester=SemesterEnum.FIRST,
            unit_numbers=[1],
            distribution=dist,
            question_count=3,
        )
        exam = await generate_exam(session, request)
        await session.commit()

        from app.schemas import SubmitAnswerItem, SubmitExamRequest

        answers = []
        for eq in exam.exam_questions:
            answers.append(SubmitAnswerItem(
                exam_question_id=eq.id,
                student_answer=eq.question.answer,  # 全对
            ))

        sub_req = SubmitExamRequest(student_name="满分学生", answers=answers)
        submission = await submit_and_grade(session, sub_req)
        await session.commit()

        trace_result = await trace_wrong_answers(session, submission.id)
        assert len(trace_result.wrong_items) == 0
        assert trace_result.summary["accuracy"] == 100.0
