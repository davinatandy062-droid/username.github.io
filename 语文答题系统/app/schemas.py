"""
Pydantic Schema 数据校验层
"""
from __future__ import annotations
from datetime import datetime
from decimal import Decimal
from typing import Dict, List, Optional, Union
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from app.models import (
    CategoryEnum,
    DifficultyEnum,
    ExamStatusEnum,
    GradeEnum,
    SemesterEnum,
    SubmissionStatusEnum,
)


# ============================== 年级/册次/单元 ==============================

class GradeOut(BaseModel):
    model_config = {"from_attributes": True}
    id: int
    name: str
    sort_order: int
    level: DifficultyEnum


class SemesterOut(BaseModel):
    model_config = {"from_attributes": True}
    id: int
    name: str
    grade_id: int


class UnitOut(BaseModel):
    model_config = {"from_attributes": True}
    id: int
    semester_id: int
    unit_number: int
    title: str
    description: Optional[str] = None


# ============================== 知识点/题型/难度 ==============================

class KnowledgeCategoryOut(BaseModel):
    model_config = {"from_attributes": True}
    id: int
    name: str
    sort_order: int


class KnowledgePointOut(BaseModel):
    model_config = {"from_attributes": True}
    id: int
    unit_id: int
    category_id: int
    content: str
    requirement_level: Optional[str] = None
    chinese_element: Optional[str] = None


class KnowledgePointDetail(KnowledgePointOut):
    unit: Optional[UnitOut] = None
    category: Optional[KnowledgeCategoryOut] = None


class QuestionTypeOut(BaseModel):
    model_config = {"from_attributes": True}
    id: int
    name: str
    is_objective: bool
    category: CategoryEnum


class DifficultyLevelOut(BaseModel):
    model_config = {"from_attributes": True}
    id: int
    name: str
    description: Optional[str] = None
    value: int


# ============================== 题目 ==============================

class QuestionOut(BaseModel):
    model_config = {"from_attributes": True}
    id: int
    uuid: UUID
    unit_id: Optional[int] = None
    knowledge_point_id: Optional[int] = None
    question_type_id: int
    difficulty_level_id: int
    stem: str
    options: Optional[Union[dict, list]] = None
    score: float
    tags: Optional[list] = None
    is_subjective: bool


class QuestionDetail(QuestionOut):
    unit: Optional[UnitOut] = None
    knowledge_point: Optional[KnowledgePointDetail] = None
    question_type: Optional[QuestionTypeOut] = None
    difficulty_level: Optional[DifficultyLevelOut] = None


# ============================== 组卷 ==============================

class DistributionItem(BaseModel):
    """题型配比项"""
    category: CategoryEnum
    ratio: float = Field(ge=0.0, le=1.0, description="比例 0.0~1.0, 发送前应确保总和≈1.0")

    @field_validator("ratio")
    @classmethod
    def ratio_must_be_valid(cls, v: float) -> float:
        if v < 0 or v > 1:
            raise ValueError("ratio must be between 0 and 1")
        return round(v, 6)


class GenerateExamRequest(BaseModel):
    """组卷请求"""
    grade: GradeEnum = Field(..., description="年级")
    semester: SemesterEnum = Field(..., description="册次")
    unit_numbers: Optional[List[int]] = Field(default=None, description="单元序号列表，不填则包含该册所有单元")
    distribution: List[DistributionItem] = Field(..., min_length=1, description="题型配比")
    total_score: float = Field(default=100.0, ge=10.0, le=200.0)
    question_count: Optional[int] = Field(default=None, ge=1, description="题目总数，不填则按配比自动计算")
    title: Optional[str] = Field(default=None, description="试卷自定义标题")

    @field_validator("distribution")
    @classmethod
    def normalize_distribution(cls, v: List[DistributionItem]) -> List[DistributionItem]:
        """自动归一化配比：等比例缩放至总和=1.0，处理浮点累积误差与全零边界"""
        if not v:
            raise ValueError("题型配比数组不能为空")

        raw_sum = sum(item.ratio for item in v)

        # 总和已在可接受精度范围内，仅四舍五入
        if abs(raw_sum - 1.0) < 1e-6:
            for item in v:
                item.ratio = round(item.ratio, 6)
            return v

        # 全零 → 平均分配
        if raw_sum < 1e-9:
            avg = round(1.0 / len(v), 6)
            for item in v:
                item.ratio = avg
            return v

        # 等比例缩放至1.0，误差补偿到第一项
        for item in v:
            item.ratio = round(item.ratio / raw_sum, 6)
        new_sum = sum(item.ratio for item in v)
        epsilon = 1.0 - new_sum
        v[0].ratio = round(v[0].ratio + epsilon, 6)

        return v


class ExamQuestionOut(BaseModel):
    model_config = {"from_attributes": True}
    id: int
    question_id: int
    question_number: int
    score: float
    question: Optional[QuestionDetail] = None


class ExamOut(BaseModel):
    model_config = {"from_attributes": True}
    id: int
    uuid: UUID
    title: str
    grade_id: int
    semester_id: int
    unit_ids: Optional[list] = None
    total_score: float
    duration_minutes: int
    status: ExamStatusEnum
    config: Optional[dict] = None
    created_at: datetime


class ExamDetail(ExamOut):
    grade: Optional[GradeOut] = None
    semester: Optional[SemesterOut] = None
    exam_questions: List[ExamQuestionOut] = []


# ============================== AI智能出题 ==============================

class GenerateAIRequest(BaseModel):
    """AI智能出题请求"""
    grade: GradeEnum = Field(..., description="年级")
    semester: SemesterEnum = Field(..., description="册次")
    count: int = Field(default=10, ge=1, le=200, description="题目数量")
    title: Optional[str] = Field(default=None, description="试卷标题")


class RecommendDistributionRequest(BaseModel):
    """推荐配比请求"""
    grade: GradeEnum = Field(..., description="年级")


class RecommendDistributionResponse(BaseModel):
    """推荐配比响应"""
    grade: str
    distribution: List[DistributionItem]
    description: str


# ============================== 答题/判分 ==============================

class SubmitAnswerItem(BaseModel):
    exam_question_id: int
    student_answer: Optional[str] = None


class SubmitExamRequest(BaseModel):
    student_name: str = Field(..., min_length=1, max_length=50)
    answers: List[SubmitAnswerItem] = Field(..., min_length=1)


class SubmissionAnswerOut(BaseModel):
    model_config = {"from_attributes": True}
    id: int
    exam_question_id: int
    student_answer: Optional[str] = None
    is_correct: Optional[bool] = None
    score: float
    needs_review: bool
    reviewer_comment: Optional[str] = None


class SubmissionOut(BaseModel):
    model_config = {"from_attributes": True}
    id: int
    uuid: UUID
    exam_id: int
    student_name: str
    status: SubmissionStatusEnum
    total_score: float
    objective_score: float
    subjective_score: float
    started_at: datetime
    submitted_at: Optional[datetime] = None
    graded_at: Optional[datetime] = None


class SubmissionDetail(SubmissionOut):
    answers: List[SubmissionAnswerOut] = []
    exam: Optional[ExamOut] = None


class GradingReviewRequest(BaseModel):
    """人工批改请求"""
    exam_question_id: int
    score: float = Field(ge=0)
    reviewer_comment: Optional[str] = None


# ============================== 知识点溯源 ==============================

class TraceKnowledgeRequest(BaseModel):
    """错题溯源请求"""
    submission_id: int


class TraceKnowledgeItem(BaseModel):
    exam_question_id: int
    question_number: int
    stem: str
    student_answer: Optional[str] = None
    correct_answer: Optional[str] = None
    is_correct: Optional[bool] = None
    score: float
    unit_id: Optional[int] = None
    unit_title: Optional[str] = None
    unit_number: Optional[int] = None
    knowledge_point_id: Optional[int] = None
    knowledge_content: Optional[str] = None
    chinese_element: Optional[str] = None
    category_name: Optional[str] = None
    requirement_level: Optional[str] = None


class TraceKnowledgeResponse(BaseModel):
    submission_id: int
    student_name: str
    wrong_items: List[TraceKnowledgeItem] = []
    summary: dict = Field(default_factory=dict)
