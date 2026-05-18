"""排班表路由"""
from fastapi import APIRouter, Depends
from datetime import datetime
import analyzer
from routes.auth import get_current_user

router = APIRouter(prefix="/api/schedule", tags=["schedule"])


@router.get("")
async def get_schedule(days: int = 14, user: dict = Depends(get_current_user)):
    """获取排班表"""
    schedule = analyzer.get_duty_schedule(days=days)
    return schedule


@router.get("/today")
async def get_today_schedule(user: dict = Depends(get_current_user)):
    """获取今日值班信息（三区域）"""
    today_str = datetime.now().strftime("%Y-%m-%d")
    schedule = analyzer.get_duty_schedule(days=500)  # 获取足够多的天数

    today_schedules = [
        item for item in schedule if item["date"] == today_str
    ]

    region_names = {
        "asia": "亚太",
        "americas": "美洲",
        "europe": "欧非",
    }

    return {
        "date": today_str,
        "schedules": [
            {
                "region": item["region"],
                "region_name": region_names.get(item["region"], item["region"]),
                "staff_name": item["staff_name"],
            }
            for item in today_schedules
        ],
    }
