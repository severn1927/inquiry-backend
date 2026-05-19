"""AI 分析路由"""
from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from typing import Optional
import analyzer
from routes.auth import get_current_user

router = APIRouter(prefix="/api/analyze", tags=["analyze"])


class AnalyzeRequest(BaseModel):
    text: str = ""
    image: Optional[str] = None  # base64


@router.post("")
async def analyze_inquiry(req: AnalyzeRequest, user: dict = Depends(get_current_user)):
    """AI 分析询盘内容（支持文字和截图OCR）"""
    if not req.text.strip() and not req.image:
        raise HTTPException(status_code=400, detail="请提供分析内容（文字或截图）")

    try:
        # 如果只有图片没有文字，传空文字让 OCR 处理
        text = req.text or "" ""
        result = analyzer.analyze_inquiry(text, req.image)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"分析失败: {str(e)}")
