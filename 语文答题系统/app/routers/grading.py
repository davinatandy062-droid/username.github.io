"""判分路由 —— 提交答题 / 自动判分 / 人工批改"""
from __future__ import annotations
from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database import get_db
from app.models import Submission
from app.schemas import (
    GradingReviewRequest,
    SubmissionDetail,
    SubmissionOut,
    SubmitExamRequest,
)
from app.services.grading_service import manual_review, submit_and_grade

router = APIRouter(prefix="/api/submissions", tags=["答题判分"])


@router.post("/submit", response_model=SubmissionDetail, summary="提交答题并自动判分")
async def submit_answers(request: SubmitExamRequest, db: AsyncSession = Depends(get_db)):
    """
    提交答题：
    - 客观题（拼音选择、古诗填空等）自动判分
    - 主观题（口语交际、小练笔/习作、阅读简答）标记待人工批改
    """
    try:
        submission = await submit_and_grade(db, request)
        return submission
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"判分失败: {str(e)}")


@router.get("/", response_model=List[SubmissionOut], summary="答题记录列表")
async def list_submissions(
    db: AsyncSession = Depends(get_db),
    skip: int = 0,
    limit: int = 20,
):
    stmt = (
        select(Submission)
        .offset(skip)
        .limit(limit)
        .order_by(Submission.started_at.desc())
    )
    result = await db.execute(stmt)
    return result.scalars().all()


@router.get("/{submission_id}", response_model=SubmissionDetail, summary="查看答题详情")
async def get_submission(submission_id: int, db: AsyncSession = Depends(get_db)):
    stmt = (
        select(Submission)
        .where(Submission.id == submission_id)
        .options(selectinload(Submission.answers), selectinload(Submission.exam))
    )
    result = await db.execute(stmt)
    sub = result.scalar_one_or_none()
    if sub is None:
        raise HTTPException(status_code=404, detail="答题记录不存在")
    return sub


@router.post("/{submission_id}/review", response_model=SubmissionDetail, summary="人工批改主观题")
async def review_submission(
    submission_id: int,
    reviews: List[GradingReviewRequest],
    db: AsyncSession = Depends(get_db),
):
    """
    对主观题进行人工批改，传入每道题的分值与评语。
    """
    try:
        submission = await manual_review(db, submission_id, reviews)
        # 重新加载
        stmt = (
            select(Submission)
            .where(Submission.id == submission.id)
            .options(selectinload(Submission.answers), selectinload(Submission.exam))
        )
        result = await db.execute(stmt)
        return result.scalar_one()
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
