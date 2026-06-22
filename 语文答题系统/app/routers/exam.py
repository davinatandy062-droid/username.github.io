"""
考试路由 —— 组卷 / 查看试卷 / 试卷列表
"""
from __future__ import annotations
import asyncio
from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload, joinedload

from app.database import async_session_factory, get_db
from app.models import Exam, ExamQuestion, Question
from app.schemas import (ExamDetail, ExamOut, GenerateAIRequest, GenerateExamRequest,
                         RecommendDistributionRequest, RecommendDistributionResponse)
from app.services.exam_service import generate_ai_exam, generate_exam, recommend_distribution

router = APIRouter(prefix="/api/exams", tags=["考试管理"])

# 组卷重试配置
MAX_GENERATE_RETRIES = 3
RETRY_DELAY_BASE = 0.5


async def _retry_generate(request, generate_fn, error_tag: str):
    """带重试机制的组卷执行器，处理 SQLite 并发锁冲突"""
    last_err = None
    for attempt in range(1, MAX_GENERATE_RETRIES + 1):
        async with async_session_factory() as session:
            try:
                result = await generate_fn(session, request)
                await session.commit()
                return result
            except Exception as e:
                await session.rollback()
                err_str = str(e).lower()
                # 仅对数据库锁/超时错误进行重试
                if "locked" in err_str or "timeout" in err_str or "busy" in err_str:
                    last_err = e
                    if attempt < MAX_GENERATE_RETRIES:
                        await asyncio.sleep(RETRY_DELAY_BASE * attempt)
                        continue
                raise  # 非锁错误直接抛出
    raise HTTPException(status_code=503, detail=f"{error_tag}：数据库繁忙，请稍后重试。({last_err})")


@router.post("/generate", response_model=ExamDetail, summary="自动组卷")
async def create_exam(request: GenerateExamRequest):
    """根据年级、册次、单元及题型配比自动组卷"""
    try:
        exam = await _retry_generate(request, generate_exam, "组卷失败")
        return exam
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/generate-ai", response_model=ExamDetail, summary="AI智能出题")
async def create_ai_exam(request: GenerateAIRequest):
    """使用题目生成器按年级/册次智能出题，无需预置题库"""
    try:
        exam = await _retry_generate(request, generate_ai_exam, "AI出题失败")
        return exam
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/recommend-distribution", response_model=RecommendDistributionResponse, summary="AI智能配比推荐")
async def get_recommended_distribution(request: RecommendDistributionRequest):
    """根据年级智能推荐题型配比"""
    try:
        result = await recommend_distribution(request)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"配比推荐失败: {str(e)}")


@router.get("/", response_model=List[ExamOut], summary="试卷列表")
async def list_exams(
    db: AsyncSession = Depends(get_db),
    skip: int = 0,
    limit: int = 20,
):
    stmt = (
        select(Exam)
        .offset(skip)
        .limit(limit)
        .order_by(Exam.created_at.desc())
    )
    result = await db.execute(stmt)
    return result.scalars().all()


@router.get("/{exam_id}", response_model=ExamDetail, summary="查看试卷详情")
async def get_exam(exam_id: int, db: AsyncSession = Depends(get_db)):
    stmt = (
        select(Exam)
        .where(Exam.id == exam_id)
        .options(
            selectinload(Exam.exam_questions)
            .joinedload(ExamQuestion.question)
            .selectinload(Question.question_type),
            selectinload(Exam.exam_questions)
            .joinedload(ExamQuestion.question)
            .selectinload(Question.difficulty_level),
            selectinload(Exam.exam_questions)
            .joinedload(ExamQuestion.question)
            .selectinload(Question.knowledge_point),
            selectinload(Exam.grade),
            selectinload(Exam.semester),
        )
    )
    result = await db.execute(stmt)
    exam = result.unique().scalar_one_or_none()
    if exam is None:
        raise HTTPException(status_code=404, detail="试卷不存在")
    return exam
