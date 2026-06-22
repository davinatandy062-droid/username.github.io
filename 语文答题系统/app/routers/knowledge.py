"""
知识点溯源路由 —— 错题分析 / 学习建议
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.schemas import TraceKnowledgeResponse
from app.services.knowledge_service import trace_wrong_answers

router = APIRouter(prefix="/api/knowledge", tags=["知识点溯源"])


@router.get("/trace/{submission_id}", response_model=TraceKnowledgeResponse, summary="错题知识点溯源")
async def trace_knowledge(submission_id: int, db: AsyncSession = Depends(get_db)):
    """
    根据错题查询对应单元语文要素和核心知识点：
    - 返回所有错题详情及关联的知识点、单元、类别
    - 统计最薄弱的知识领域
    - 生成针对性学习建议
    """
    try:
        return await trace_wrong_answers(db, submission_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"溯源分析失败: {str(e)}")
