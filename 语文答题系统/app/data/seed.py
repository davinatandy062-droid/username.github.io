"""
种子数据 —— 初始化年级、册次、单元、知识点类别、题型、难度、示例题库
"""
from __future__ import annotations
import asyncio

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    CategoryEnum,
    DifficultyEnum,
    DifficultyLevel,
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

# 年级排序映射
GRADE_SORT: dict[GradeEnum, int] = {
    GradeEnum.ONE: 1,
    GradeEnum.TWO: 2,
    GradeEnum.THREE: 3,
    GradeEnum.FOUR: 4,
    GradeEnum.FIVE: 5,
    GradeEnum.SIX: 6,
}

# 年级 → 难度
GRADE_DIFF: dict[GradeEnum, DifficultyEnum] = {
    GradeEnum.ONE: DifficultyEnum.LOW,
    GradeEnum.TWO: DifficultyEnum.LOW,
    GradeEnum.THREE: DifficultyEnum.MID,
    GradeEnum.FOUR: DifficultyEnum.MID,
    GradeEnum.FIVE: DifficultyEnum.HIGH,
    GradeEnum.SIX: DifficultyEnum.HIGH,
}

# ========================================
# 人教版1-6年级单元数据（示例，每个年级取前几个单元）
# ========================================
UNIT_DATA: dict[GradeEnum, dict[SemesterEnum, list[str]]] = {
    GradeEnum.ONE: {
        SemesterEnum.FIRST: [
            "识字（一）天地人", "拼音（一）a o e", "拼音（二）b p m f",
            "课文（一）秋天", "识字（二）大小多少", "课文（二）小小的船",
        ],
        SemesterEnum.SECOND: [
            "识字（一）春夏秋冬", "课文（一）吃水不忘挖井人",
            "课文（二）我多想去看看", "课文（三）一个接一个",
        ],
    },
    GradeEnum.TWO: {
        SemesterEnum.FIRST: [
            "课文（一）小蝌蚪找妈妈", "识字（一）场景歌", "课文（二）曹冲称象",
            "课文（三）黄山奇石", "识字（二）田家四季歌",
        ],
        SemesterEnum.SECOND: [
            "课文（一）古诗二首", "课文（二）找春天", "识字（一）神州谣",
            '课文（三）"贝"的故事',
        ],
    },
    GradeEnum.THREE: {
        SemesterEnum.FIRST: [
            "第一单元 学校生活", "第二单元 金秋时节", "第三单元 童话世界",
            "第四单元 策略单元·预测",
        ],
        SemesterEnum.SECOND: [
            "第一单元 可爱的生灵", "第二单元 寓言故事", "第三单元 中华传统文化",
            "第四单元 观察与发现",
        ],
    },
    GradeEnum.FOUR: {
        SemesterEnum.FIRST: [
            "第一单元 自然之美", "第二单元 策略单元·提问", "第三单元 连续观察",
            "第四单元 神话故事",
        ],
        SemesterEnum.SECOND: [
            "第一单元 乡村生活", "第二单元 科普知识", "第三单元 现代诗",
            "第四单元 作家笔下的动物",
        ],
    },
    GradeEnum.FIVE: {
        SemesterEnum.FIRST: [
            "第一单元 万物有灵", "第二单元 策略单元·阅读速度", "第三单元 民间故事",
            "第四单元 爱国情怀",
        ],
        SemesterEnum.SECOND: [
            "第一单元 童年往事", "第二单元 古典名著", "第三单元 综合性学习·汉字",
            "第四单元 家国情怀",
        ],
    },
    GradeEnum.SIX: {
        SemesterEnum.FIRST: [
            "第一单元 触摸自然", "第二单元 革命岁月", "第三单元 策略单元·有目的阅读",
            "第四单元 小说",
        ],
        SemesterEnum.SECOND: [
            "第一单元 民风民俗", "第二单元 外国名著", "第三单元 真情表达",
            "第四单元 理想与信念",
        ],
    },
}


# ========================================
# 示例知识点（每个单元的核心知识点）
# ========================================
SAMPLE_KNOWLEDGE_POINTS: dict[str, list[dict]] = {
    # 一年级上册 第一单元
    "1上-1": [
        {"content": "认读单韵母a o e及四声调，正确书写",
         "cat": CategoryEnum.PINYIN, "element": "拼音：单韵母识记与书写"},
        {"content": "会认'天、地、人、你、我、他'6个生字",
         "cat": CategoryEnum.ZICI, "element": "识字：基本汉字认读"},
        {"content": "正确朗读课文《天地人》，感受汉字魅力",
         "cat": CategoryEnum.YUEDU, "element": "朗读：培养语感"},
        {"content": "口语交际：大胆说出自己的名字和班级",
         "cat": CategoryEnum.KOUYU, "element": "口语表达：自我介绍"},
    ],
    # 二年级上册 第一单元
    "2上-1": [
        {"content": "会认'塘、脑、袋'等15个生字，会写'两、哪、宽'等10个字",
         "cat": CategoryEnum.ZICI, "element": "识字与写字：积累词语"},
        {"content": "正确、流利地朗读课文，分角色朗读对话",
         "cat": CategoryEnum.YUEDU, "element": "朗读：体会不同语气"},
        {"content": "积累'脑袋、口袋、袋子'等词语，了解动词用法",
         "cat": CategoryEnum.ZICI, "element": "词语积累与运用"},
        {"content": "借助图片了解小蝌蚪成长过程",
         "cat": CategoryEnum.YUEDU, "element": "阅读理解：图文结合"},
        {"content": "背诵古诗《梅花》",
         "cat": CategoryEnum.GUSHI, "element": "古诗文积累与背诵"},
    ],
    # 三年级上册 第一单元
    "3上-1": [
        {"content": "关注有新鲜感的词句，体会习作的乐趣",
         "cat": CategoryEnum.XIZUO, "element": "习作：写熟悉的人或事"},
        {"content": "会认'坝、汉、艳'等生字，理解'绚丽多彩'等词语",
         "cat": CategoryEnum.ZICI, "element": "识字与词语理解"},
        {"content": "阅读时关注有新鲜感的词句，体会文章表达的思想感情",
         "cat": CategoryEnum.YUEDU, "element": "阅读理解：抓关键语句"},
        {"content": "背诵《所见》",
         "cat": CategoryEnum.GUSHI, "element": "古诗文背诵"},
        {"content": "口语交际：分享暑假生活",
         "cat": CategoryEnum.KOUYU, "element": "口语表达：有条理地讲述"},
    ],
    # 四年级上册 第一单元
    "4上-1": [
        {"content": "边读边想象画面，感受自然之美",
         "cat": CategoryEnum.YUEDU, "element": "阅读理解：边读边想象"},
        {"content": "会认'盐、屹、昂'等生字，积累描写自然景观的词语",
         "cat": CategoryEnum.ZICI, "element": "字词积累：写景词汇"},
        {"content": "推荐一个好地方，写清楚推荐理由",
         "cat": CategoryEnum.XIZUO, "element": "习作：推荐一个好地方"},
        {"content": "背诵《观潮》第4自然段",
         "cat": CategoryEnum.GUSHI, "element": "背诵积累：精彩段落"},
        {"content": "口语交际：我们与环境",
         "cat": CategoryEnum.KOUYU, "element": "口语表达：有条理地讨论"},
    ],
    # 五年级上册 第一单元
    "5上-1": [
        {"content": "初步了解课文借助具体事物抒发感情的方法",
         "cat": CategoryEnum.YUEDU, "element": "阅读理解：体会借物抒情"},
        {"content": "写一种事物，表达自己的感情",
         "cat": CategoryEnum.XIZUO, "element": "习作：我的心爱之物"},
        {"content": "会认'鹭、嫌、黛'等生字，积累描写事物的优美词句",
         "cat": CategoryEnum.ZICI, "element": "字词积累：优美语言"},
        {"content": "背诵《白鹭》相关段落，积累描写性语言",
         "cat": CategoryEnum.GUSHI, "element": "背诵积累：精彩段落"},
        {"content": "对比阅读：比较《白鹭》《落花生》《桂花雨》写法异同",
         "cat": CategoryEnum.YUEDU, "element": "比较阅读：同一主题不同表达"},
    ],
    # 六年级上册 第一单元
    "6上-1": [
        {"content": "阅读时能从所读内容想开去，体会作者丰富的想象",
         "cat": CategoryEnum.YUEDU, "element": "阅读理解：展开想象"},
        {"content": "习作时发挥想象，把重点部分写得详细一些",
         "cat": CategoryEnum.XIZUO, "element": "习作：变形记"},
        {"content": "会认'毯、陈、裳'等生字，积累排比句式",
         "cat": CategoryEnum.ZICI, "element": "字词句积累：修辞手法"},
        {"content": "背诵《草原》第一自然段，体会情景交融",
         "cat": CategoryEnum.GUSHI, "element": "背诵积累：情景交融"},
        {"content": "学习运用排比、拟人等修辞手法表达感受",
         "cat": CategoryEnum.XIZUO, "element": "表达方法：修辞运用"},
    ],
}


async def seed_all(session: AsyncSession):
    """初始化所有基础数据及示例题库"""
    await seed_difficulty_levels(session)
    await seed_knowledge_categories(session)
    await seed_question_types(session)
    await seed_grades_semesters_units(session)
    await seed_knowledge_points(session)
    await seed_sample_questions(session)
    await session.commit()


async def seed_difficulty_levels(session: AsyncSession):
    """初始化难度梯度（幂等：跳过已存在）"""
    from sqlalchemy import select
    r = await session.execute(select(DifficultyLevel).limit(1))
    if r.scalar_one_or_none():
        return
    levels = [
        DifficultyLevel(name="低年级", description="1-2年级", value=1),
        DifficultyLevel(name="中年级", description="3-4年级", value=2),
        DifficultyLevel(name="高年级", description="5-6年级", value=3),
    ]
    for lv in levels:
        session.add(lv)
    await session.flush()


async def seed_knowledge_categories(session: AsyncSession):
    """初始化知识点大类（幂等：跳过已存在）"""
    from sqlalchemy import select
    r = await session.execute(select(KnowledgeCategory).limit(1))
    if r.scalar_one_or_none():
        return
    cats = [
        KnowledgeCategory(name="拼音", sort_order=1),
        KnowledgeCategory(name="字词", sort_order=2),
        KnowledgeCategory(name="古诗", sort_order=3),
        KnowledgeCategory(name="阅读", sort_order=4),
        KnowledgeCategory(name="习作", sort_order=5),
        KnowledgeCategory(name="口语交际", sort_order=6),
        KnowledgeCategory(name="综合", sort_order=7),
    ]
    for c in cats:
        session.add(c)
    await session.flush()


async def seed_question_types(session: AsyncSession):
    """初始化题型（幂等：跳过已存在）"""
    from sqlalchemy import select
    r = await session.execute(select(QuestionType).limit(1))
    if r.scalar_one_or_none():
        return
    types = [
        QuestionType(name="选择题", is_objective=True, category="拼音"),
        QuestionType(name="填空题", is_objective=True, category="字词"),
        QuestionType(name="默写题", is_objective=True, category="古诗"),
        QuestionType(name="阅读客观题", is_objective=True, category="阅读"),
        QuestionType(name="阅读主观题", is_objective=False, category="阅读"),
        QuestionType(name="习作题", is_objective=False, category="习作"),
        QuestionType(name="口语交际", is_objective=False, category="口语交际"),
    ]
    for qt in types:
        session.add(qt)
    await session.flush()


async def seed_grades_semesters_units(session: AsyncSession):
    """初始化年级→册次→单元三级结构（幂等：跳过已存在）"""
    from sqlalchemy import select
    r = await session.execute(select(Grade).limit(1))
    if r.scalar_one_or_none():
        return
    for grade_enum, sort in GRADE_SORT.items():
        g = Grade(name=grade_enum.value, sort_order=sort,
                  level=GRADE_DIFF[grade_enum].value)
        session.add(g)
        await session.flush()

        for sem_enum in [SemesterEnum.FIRST, SemesterEnum.SECOND]:
            s = Semester(name=sem_enum.value, grade_id=g.id)
            session.add(s)
            await session.flush()

            units = UNIT_DATA.get(grade_enum, {}).get(sem_enum, [])
            for idx, title in enumerate(units, start=1):
                u = Unit(semester_id=s.id, unit_number=idx, title=title)
                session.add(u)
            await session.flush()


async def seed_knowledge_points(session: AsyncSession):
    """初始化核心知识点（幂等：跳过已存在）"""
    from sqlalchemy import select
    from sqlalchemy.orm import selectinload
    r = await session.execute(select(KnowledgePoint).limit(1))
    if r.scalar_one_or_none():
        return

    # 获取所有已创建的单元
    stmt = select(Unit).options(selectinload(Unit.semester).selectinload(Semester.grade))
    result = await session.execute(stmt)
    all_units = result.scalars().all()

    # 建立 (年级名, 册次, 单元号) → Unit 的映射
    unit_map: dict[tuple[str, str, int], Unit] = {}
    for u in all_units:
        key = (u.semester.grade.name, u.semester.name, u.unit_number)
        unit_map[key] = u

    # 获取知识点大类
    cat_stmt = select(KnowledgeCategory)
    cat_result = await session.execute(cat_stmt)
    cats = {c.name: c for c in cat_result.scalars().all()}

    NUM_TO_CN = {1: "一", 2: "二", 3: "三", 4: "四", 5: "五", 6: "六"}

    for key_str, points in SAMPLE_KNOWLEDGE_POINTS.items():
        parts = key_str.split("-")
        try:
            grade_num = int(parts[0].replace("上", "").replace("下", ""))
        except ValueError:
            continue
        sem_str = "上册" if "上" in parts[0] else "下册"
        unit_num = int(parts[1])
        grade_name = f"{NUM_TO_CN.get(grade_num, str(grade_num))}年级"

        unit = unit_map.get((grade_name, sem_str, unit_num))
        if unit is None:
            continue

        for pt in points:
            cat = cats.get(pt["cat"].value)
            if cat is None:
                continue
            kp = KnowledgePoint(
                unit_id=unit.id,
                category_id=cat.id,
                content=pt["content"],
                requirement_level="理解",
                chinese_element=pt.get("element", ""),
            )
            session.add(kp)
    await session.flush()


async def seed_sample_questions(session: AsyncSession):
    """初始化示例题库 —— 为每个年级的知识点生成对应难度梯度的题目（幂等）"""
    from sqlalchemy import select
    from sqlalchemy.orm import selectinload

    r = await session.execute(select(Question).limit(1))
    if r.scalar_one_or_none():
        return

    # 获取题型
    qt_stmt = select(QuestionType)
    qt_result = await session.execute(qt_stmt)
    qtypes = {qt.name: qt for qt in qt_result.scalars().all()}

    # 获取难度
    diff_stmt = select(DifficultyLevel)
    diff_result = await session.execute(diff_stmt)
    diffs = {d.name: d for d in diff_result.scalars().all()}

    # 获取所有知识点（含关联的单元和年级信息）
    kp_stmt = (
        select(KnowledgePoint)
        .options(
            selectinload(KnowledgePoint.unit)
            .selectinload(Unit.semester)
            .selectinload(Semester.grade),
            selectinload(KnowledgePoint.category),
        )
    )
    kp_result = await session.execute(kp_stmt)
    all_kps = kp_result.unique().scalars().all()

    if not all_kps:
        return

    # 年级名 → 难度梯度映射
    GRADE_DIFF_MAP = {
        "一年级": "低年级", "二年级": "低年级",
        "三年级": "中年级", "四年级": "中年级",
        "五年级": "高年级", "六年级": "高年级",
    }

    # 题型模板（按任务类别生成，含语义化选项）
    def _make_choice_options(kp_text: str) -> list[dict]:
        """根据知识点内容生成4个选项，其中A为正确答案"""
        snippet = kp_text[:20].replace("'", "").replace(""", "").replace(""", "")
        distractors = [
            snippet + "（正确）",
            snippet.replace("认", "读").replace("写", "画").replace("背", "看")[:15] + "（干扰项）",
            snippet[:8] + "的反义词" if len(snippet) > 8 else "与课文无关的内容",
            "以上说法都不对",
        ]
        return [{"label": l, "text": t} for l, t in zip(["A", "B", "C", "D"], distractors)]

    QUESTION_TEMPLATES = {
        "选择题": {
            "stem_tpl": "下列关于「{kp}」的说法，正确的一项是：",
            "options_fn": _make_choice_options,
            "answer": "A", "score": 2.0, "is_subjective": False,
        },
        "填空题": {
            "stem_tpl": "请根据「{kp}」填空：__________。",
            "options": {"type": "fill_blank"},
            "answer": "标准答案", "score": 2.0, "is_subjective": False,
        },
        "默写题": {
            "stem_tpl": "请默写与「{kp}」相关的古诗文内容。",
            "options": {"type": "dictation"},
            "answer": "相关古诗文内容", "score": 4.0, "is_subjective": False,
        },
        "阅读客观题": {
            "stem_tpl": "阅读后判断：关于「{kp}」的描述是否正确？( )",
            "options": {"type": "true_false"},
            "answer": "TRUE", "score": 2.0, "is_subjective": False,
        },
        "阅读主观题": {
            "stem_tpl": "阅读短文，结合「{kp}」谈谈你的理解。",
            "options": None,
            "answer": "（开放作答，言之成理即可）", "score": 5.0, "is_subjective": True,
        },
        "习作题": {
            "stem_tpl": "以「{kp}」为主题，完成一篇习作。",
            "options": {"min_words": 150, "genre": "记叙文"},
            "answer": "（习作评分标准：内容/语言/结构/书写）", "score": 20.0, "is_subjective": True,
        },
        "口语交际": {
            "stem_tpl": "围绕「{kp}」进行口语表达练习。",
            "options": None,
            "answer": "（口语表达评分标准：条理清晰、表达流畅）", "score": 5.0, "is_subjective": True,
        },
    }

    # 知识点类别 → 适用题型
    CAT_TO_QTYPES = {
        "拼音": ["选择题", "填空题"],
        "字词": ["选择题", "填空题"],
        "古诗": ["默写题", "填空题"],
        "阅读": ["阅读客观题", "阅读主观题"],
        "习作": ["习作题"],
        "口语交际": ["口语交际"],
        "综合": ["选择题", "填空题"],
    }

    for kp in all_kps:
        unit = kp.unit
        if unit is None:
            continue
        grade_name = unit.semester.grade.name
        diff_name = GRADE_DIFF_MAP.get(grade_name, "中年级")
        diff = diffs.get(diff_name)
        if diff is None:
            continue

        cat_name = kp.category.name if kp.category else "字词"
        applicable_qtypes = CAT_TO_QTYPES.get(cat_name, ["填空题"])

        for qt_name in applicable_qtypes:
            qt = qtypes.get(qt_name)
            if qt is None:
                continue
            tpl = QUESTION_TEMPLATES.get(qt_name)
            if tpl is None:
                continue

            stem = tpl["stem_tpl"].replace("{kp}", kp.content[:30])
            # 选择题使用 options_fn 生成语义化选项
            opts = tpl.get("options")
            if "options_fn" in tpl:
                opts = tpl["options_fn"](kp.content)
            q = Question(
                unit_id=unit.id,
                knowledge_point_id=kp.id,
                question_type_id=qt.id,
                difficulty_level_id=diff.id,
                stem=stem,
                options=opts,
                answer=tpl["answer"],
                score=tpl["score"],
                is_subjective=tpl["is_subjective"],
                tags=[cat_name, qt_name, grade_name],
            )
            session.add(q)
    await session.flush()


# ---------- 独立执行入口 ----------
async def main():
    from app.database import engine, async_session_factory

    async with engine.begin() as conn:
        from app.models import Base
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)

    async with async_session_factory() as session:
        await seed_all(session)
        print("种子数据初始化完成！")


if __name__ == "__main__":
    asyncio.run(main())
