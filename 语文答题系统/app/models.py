"""
SQLAlchemy ORM 数据库模型 —— 人教版小学语文答题系统
多级关联: 年级(Grade) -> 册次(Semester) -> 单元(Unit) -> 核心知识点(KnowledgePoint)
题库: Question 关联到 Unit / KnowledgePoint / QuestionType / DifficultyLevel
"""
import enum
import uuid
from datetime import datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import (
    Column, String, Integer, Boolean, Text, Float, DateTime, Uuid,
    ForeignKey, JSON, Enum as SAEnum, UniqueConstraint, Index,
)
from sqlalchemy.orm import DeclarativeBase, relationship


# ---------------------------------------------------------------------------
# 枚举定义
# ---------------------------------------------------------------------------
class GradeEnum(str, enum.Enum):
    ONE = "一年级"
    TWO = "二年级"
    THREE = "三年级"
    FOUR = "四年级"
    FIVE = "五年级"
    SIX = "六年级"


class SemesterEnum(str, enum.Enum):
    FIRST = "上册"
    SECOND = "下册"


class CategoryEnum(str, enum.Enum):
    PINYIN = "拼音"            # 拼音·识字
    ZICI = "字词"              # 字·词·句
    GUSHI = "古诗"             # 古诗文默写与积累
    YUEDU = "阅读"             # 阅读理解
    XIZUO = "习作"             # 习作/小练笔
    KOUYU = "口语交际"         # 口语交际
    ZONGHE = "综合"            # 语文园地·综合性学习


class DifficultyEnum(str, enum.Enum):
    LOW = "低年级"     # 1-2年级
    MID = "中年级"     # 3-4年级
    HIGH = "高年级"    # 5-6年级


class QuestionTypeEnum(str, enum.Enum):
    CHOICE = "选择题"          # 客观
    FILL_BLANK = "填空题"      # 客观/半客观
    DICTATION = "默写题"       # 客观（古诗文默写）
    READING_OBJ = "阅读客观题"  # 客观（阅读选择/判断）
    READING_SUB = "阅读主观题"  # 主观（简答/赏析）
    WRITING = "习作题"          # 主观
    ORAL = "口语交际"           # 主观


class ExamStatusEnum(str, enum.Enum):
    DRAFT = "草稿"
    PUBLISHED = "已发布"
    CLOSED = "已关闭"


class SubmissionStatusEnum(str, enum.Enum):
    IN_PROGRESS = "答题中"
    SUBMITTED = "已提交"
    PARTIALLY_GRADED = "部分批改"
    FULLY_GRADED = "批改完成"


# ---------------------------------------------------------------------------
# 声明基类
# ---------------------------------------------------------------------------
class Base(DeclarativeBase):
    pass


# ---------------------------------------------------------------------------
# 模型定义
# ---------------------------------------------------------------------------

class Grade(Base):
    """年级"""
    __tablename__ = "grades"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(20), nullable=False, unique=True, comment="年级名称")
    sort_order = Column(Integer, nullable=False, unique=True, comment="排序")
    level = Column(
        SAEnum(DifficultyEnum, name="grade_difficulty_enum", create_constraint=True),
        nullable=False, comment="所属难度梯度",
    )

    semesters = relationship("Semester", back_populates="grade", cascade="all, delete-orphan")
    exams = relationship("Exam", back_populates="grade")

    def __repr__(self) -> str:
        return f"<Grade {self.name}>"


class Semester(Base):
    """册次（上册/下册）"""
    __tablename__ = "semesters"
    __table_args__ = (
        UniqueConstraint("grade_id", "name", name="uq_semester_grade_name"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(10), nullable=False, comment="上册/下册")
    grade_id = Column(Integer, ForeignKey("grades.id", ondelete="CASCADE"), nullable=False)

    grade = relationship("Grade", back_populates="semesters")
    units = relationship("Unit", back_populates="semester", cascade="all, delete-orphan")
    exams = relationship("Exam", back_populates="semester")

    def __repr__(self) -> str:
        return f"<Semester {self.grade.name if self.grade else ''}{self.name}>"


class Unit(Base):
    """单元"""
    __tablename__ = "units"
    __table_args__ = (
        UniqueConstraint("semester_id", "unit_number", name="uq_unit_semester_number"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    semester_id = Column(Integer, ForeignKey("semesters.id", ondelete="CASCADE"), nullable=False)
    unit_number = Column(Integer, nullable=False, comment="第几单元")
    title = Column(String(100), nullable=False, comment="单元标题")
    description = Column(Text, comment="单元描述/语文要素")

    semester = relationship("Semester", back_populates="units")
    knowledge_points = relationship("KnowledgePoint", back_populates="unit", cascade="all, delete-orphan")
    questions = relationship("Question", back_populates="unit")

    def __repr__(self) -> str:
        return f"<Unit 第{self.unit_number}单元 {self.title}>"


class KnowledgeCategory(Base):
    """知识点大类（拼音、字词、古诗、阅读、习作、口语交际、综合）"""
    __tablename__ = "knowledge_categories"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(20), nullable=False, unique=True, comment="知识点大类名称")
    sort_order = Column(Integer, nullable=False, default=0)

    knowledge_points = relationship("KnowledgePoint", back_populates="category")

    def __repr__(self) -> str:
        return f"<KnowledgeCategory {self.name}>"


class KnowledgePoint(Base):
    """核心知识点"""
    __tablename__ = "knowledge_points"

    id = Column(Integer, primary_key=True, autoincrement=True)
    unit_id = Column(Integer, ForeignKey("units.id", ondelete="CASCADE"), nullable=False)
    category_id = Column(Integer, ForeignKey("knowledge_categories.id", ondelete="RESTRICT"), nullable=False)
    content = Column(String(500), nullable=False, comment="知识点内容")
    requirement_level = Column(String(50), comment="掌握程度：识记/理解/运用/分析")
    chinese_element = Column(String(200), comment="对应语文要素")

    unit = relationship("Unit", back_populates="knowledge_points")
    category = relationship("KnowledgeCategory", back_populates="knowledge_points")
    questions = relationship("Question", back_populates="knowledge_point")

    def __repr__(self) -> str:
        return f"<KnowledgePoint {self.content[:40]}...>"


class QuestionType(Base):
    """题型"""
    __tablename__ = "question_types"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(30), nullable=False, unique=True, comment="题型名称")
    is_objective = Column(Boolean, nullable=False, default=True, comment="是否客观题")
    category = Column(
        SAEnum(CategoryEnum, name="qt_category_enum", create_constraint=True),
        nullable=False,
    )

    questions = relationship("Question", back_populates="question_type")

    def __repr__(self) -> str:
        return f"<QuestionType {self.name} {'客观' if self.is_objective else '主观'}>"


class DifficultyLevel(Base):
    """难度梯度"""
    __tablename__ = "difficulty_levels"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(20), nullable=False, unique=True, comment="低/中/高年级")
    description = Column(String(100))
    value = Column(Integer, nullable=False, default=1, comment="难度系数 1-3")

    questions = relationship("Question", back_populates="difficulty_level")

    def __repr__(self) -> str:
        return f"<DifficultyLevel {self.name} L{self.value}>"


class Question(Base):
    """题库"""
    __tablename__ = "questions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    uuid = Column(Uuid, default=uuid.uuid4, unique=True, nullable=False, index=True)

    unit_id = Column(Integer, ForeignKey("units.id", ondelete="SET NULL"), nullable=True, index=True)
    knowledge_point_id = Column(Integer, ForeignKey("knowledge_points.id", ondelete="SET NULL"), nullable=True, index=True)
    question_type_id = Column(Integer, ForeignKey("question_types.id", ondelete="RESTRICT"), nullable=False, index=True)
    difficulty_level_id = Column(Integer, ForeignKey("difficulty_levels.id", ondelete="RESTRICT"), nullable=False, index=True)

    stem = Column(Text, nullable=False, comment="题干")
    options = Column(JSON, comment="选项（选择题）/ 填空元信息")
    answer = Column(Text, nullable=False, comment="参考答案")
    analysis = Column(Text, comment="解析")
    score = Column(Float, nullable=False, default=2.0, comment="默认分值")
    tags = Column(JSON, comment="标签数组")

    is_subjective = Column(Boolean, nullable=False, default=False, comment="是否主观题（需人工批改）")

    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    # Relationships
    unit = relationship("Unit", back_populates="questions")
    knowledge_point = relationship("KnowledgePoint", back_populates="questions")
    question_type = relationship("QuestionType", back_populates="questions")
    difficulty_level = relationship("DifficultyLevel", back_populates="questions")
    exam_questions = relationship("ExamQuestion", back_populates="question", cascade="all, delete-orphan")

    def __repr__(self) -> str:
        return f"<Question {self.uuid}: {self.stem[:30]}...>"


class Exam(Base):
    """试卷"""
    __tablename__ = "exams"

    id = Column(Integer, primary_key=True, autoincrement=True)
    uuid = Column(Uuid, default=uuid.uuid4, unique=True, nullable=False, index=True)

    title = Column(String(200), nullable=False, comment="试卷标题")
    grade_id = Column(Integer, ForeignKey("grades.id", ondelete="RESTRICT"), nullable=False, index=True)
    semester_id = Column(Integer, ForeignKey("semesters.id", ondelete="RESTRICT"), nullable=False, index=True)
    unit_ids = Column(JSON, comment="包含的单元 ID 列表")
    total_score = Column(Float, nullable=False, default=100.0)
    duration_minutes = Column(Integer, nullable=False, default=60, comment="考试时长（分钟）")
    status = Column(
        SAEnum(ExamStatusEnum, name="exam_status_enum", create_constraint=True),
        default=ExamStatusEnum.PUBLISHED, nullable=False,
    )
    config = Column(JSON, comment="组卷配置快照（题型配比等）")

    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    # Relationships
    grade = relationship("Grade", back_populates="exams")
    semester = relationship("Semester", back_populates="exams")
    exam_questions = relationship("ExamQuestion", back_populates="exam", cascade="all, delete-orphan",
                                  order_by="ExamQuestion.question_number")
    submissions = relationship("Submission", back_populates="exam", cascade="all, delete-orphan")

    def __repr__(self) -> str:
        return f"<Exam {self.title}>"


class ExamQuestion(Base):
    """试卷-题目关联"""
    __tablename__ = "exam_questions"
    __table_args__ = (
        UniqueConstraint("exam_id", "question_number", name="uq_exam_question_number"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    exam_id = Column(Integer, ForeignKey("exams.id", ondelete="CASCADE"), nullable=False, index=True)
    question_id = Column(Integer, ForeignKey("questions.id", ondelete="RESTRICT"), nullable=False)
    question_number = Column(Integer, nullable=False, comment="题目序号")
    score = Column(Float, nullable=False, comment="该题分值")

    exam = relationship("Exam", back_populates="exam_questions")
    question = relationship("Question", back_populates="exam_questions")
    submission_answers = relationship("SubmissionAnswer", back_populates="exam_question", cascade="all, delete-orphan")

    def __repr__(self) -> str:
        return f"<ExamQuestion #{self.question_number}>"


class Submission(Base):
    """答题记录"""
    __tablename__ = "submissions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    uuid = Column(Uuid, default=uuid.uuid4, unique=True, nullable=False, index=True)

    exam_id = Column(Integer, ForeignKey("exams.id", ondelete="RESTRICT"), nullable=False, index=True)
    student_name = Column(String(50), nullable=False, comment="考生姓名")
    status = Column(
        SAEnum(SubmissionStatusEnum, name="submission_status_enum", create_constraint=True),
        default=SubmissionStatusEnum.IN_PROGRESS, nullable=False,
    )
    total_score = Column(Float, default=0.0)
    objective_score = Column(Float, default=0.0, comment="客观题得分")
    subjective_score = Column(Float, default=0.0, comment="主观题得分（人工批改后更新）")

    started_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    submitted_at = Column(DateTime)
    graded_at = Column(DateTime)

    # Relationships
    exam = relationship("Exam", back_populates="submissions")
    answers = relationship("SubmissionAnswer", back_populates="submission", cascade="all, delete-orphan")

    def __repr__(self) -> str:
        return f"<Submission {self.student_name}>"


class SubmissionAnswer(Base):
    """答题详情"""
    __tablename__ = "submission_answers"
    __table_args__ = (
        UniqueConstraint("submission_id", "exam_question_id", name="uq_submission_answer"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    submission_id = Column(Integer, ForeignKey("submissions.id", ondelete="CASCADE"), nullable=False, index=True)
    exam_question_id = Column(Integer, ForeignKey("exam_questions.id", ondelete="CASCADE"), nullable=False)

    student_answer = Column(Text, comment="学生作答内容")
    is_correct = Column(Boolean, comment="是否答对（客观题自动判定）")
    score = Column(Float, default=0.0, comment="本题得分")
    needs_review = Column(Boolean, default=False, comment="是否需要人工批改")
    reviewer_comment = Column(Text, comment="批改评语")

    # Relationships
    submission = relationship("Submission", back_populates="answers")
    exam_question = relationship("ExamQuestion", back_populates="submission_answers")

    def __repr__(self) -> str:
        return f"<SubmissionAnswer exam_q#{self.exam_question_id}>"
