"""设置管理路由"""
from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from typing import Optional
import database
from routes.auth import get_current_user

router = APIRouter(prefix="/api/settings", tags=["settings"])


class StaffItem(BaseModel):
    name: str
    email: str
    weight: int = 1
    region: str


class DutyConfigItem(BaseModel):
    base_date: str
    staff_order: list[str]
    days_per_person: int


class StaffDutyUpdate(BaseModel):
    staff: Optional[list[StaffItem]] = None
    duty: Optional[DutyConfigItem] = None


class ApiSettingsUpdate(BaseModel):
    deepseek_api_key: Optional[str] = None
    deepseek_api_url: Optional[str] = None
    deepseek_model: Optional[str] = None
    deepseek_max_tokens: Optional[int] = None
    deepseek_temperature: Optional[float] = None


# ============================================================
# API 设置
# ============================================================

@router.get("/api")
async def get_api_settings(user: dict = Depends(get_current_user)):
    """获取 API 设置"""
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="仅管理员可操作")
    return {
        "deepseek_api_key": database.get_setting("deepseek_api_key", ""),
        "deepseek_api_url": database.get_setting("deepseek_api_url", "https://api.deepseek.com/chat/completions"),
        "deepseek_model": database.get_setting("deepseek_model", "deepseek-chat"),
        "deepseek_max_tokens": database.get_setting("deepseek_max_tokens", 2048),
        "deepseek_temperature": database.get_setting("deepseek_temperature", 0.1),
    }


@router.put("/api")
async def update_api_settings(data: ApiSettingsUpdate, user: dict = Depends(get_current_user)):
    """更新 API 设置"""
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="仅管理员可操作")
    try:
        updates = data.model_dump(exclude_none=True)
        for key, value in updates.items():
            database.set_setting(key, value)
        return {"message": "API 设置已保存"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"保存失败: {str(e)}")


# ============================================================
# 业务员 & 排班设置
# ============================================================

@router.get("/staff-duty")
async def get_staff_duty(user: dict = Depends(get_current_user)):
    """获取业务员和排班配置"""
    staff_by_region = database.get_staff_config()
    # 扁平化为 [{name, email, weight, region}, ...]
    flat_staff = []
    for region, staff_list in staff_by_region.items():
        for s in staff_list:
            if isinstance(s, dict):
                flat_staff.append({
                    "name": s.get("name", ""),
                    "email": s.get("email", ""),
                    "weight": s.get("weight", 1),
                    "region": region,
                })
            else:
                flat_staff.append({
                    "name": str(s),
                    "email": "",
                    "weight": 1,
                    "region": region,
                })

    duty_data = database.get_duty_config()
    duty_item = duty_data.get("asia", {})

    return {
        "staff": flat_staff,
        "duty": {
            "base_date": duty_item.get("base_date", "2026-05-05"),
            "staff_order": duty_item.get("staff_order", []),
            "days_per_person": duty_item.get("days_per_person", 2),
        },
    }


@router.put("/staff-duty")
async def update_staff_duty(data: StaffDutyUpdate, user: dict = Depends(get_current_user)):
    """更新业务员和排班配置"""
    try:
        if data.staff is not None:
            # 按区域分组保存，保留 weight
            staff_by_region = {}
            for s in data.staff:
                region = s.region
                if region not in staff_by_region:
                    staff_by_region[region] = []
                staff_by_region[region].append({
                    "name": s.name,
                    "email": s.email,
                    "weight": s.weight,
                })

            for region, staff_list in staff_by_region.items():
                database.set_staff_config(region, staff_list)

        if data.duty is not None:
            database.set_duty_config("asia", {
                "base_date": data.duty.base_date,
                "staff_order": data.duty.staff_order,
                "days_per_person": data.duty.days_per_person,
            })

        return {"message": "设置已保存"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"保存失败: {str(e)}")


# ============================================================
# 分配规则
# ============================================================

@router.get("/assign-rules")
async def get_assign_rules(user: dict = Depends(get_current_user)):
    """获取分配规则"""
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="仅管理员可操作")
    rules = database.get_assign_rules()
    return rules


@router.put("/assign-rules")
async def update_assign_rules(data: dict, user: dict = Depends(get_current_user)):
    """更新分配规则"""
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="仅管理员可操作")
    try:
        for key, value in data.items():
            database.set_assign_rule(key, value)
        return {"message": "分配规则已保存"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"保存失败: {str(e)}")


# ============================================================
# 国家专属分配
# ============================================================

@router.get("/country-staff")
async def get_country_staff(user: dict = Depends(get_current_user)):
    """获取国家专属分配列表"""
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="仅管理员可操作")
    return database.get_country_staff_list()


class CountryStaffItem(BaseModel):
    country: str
    staff_name: str
    staff_email: str = ""


@router.post("/country-staff")
async def add_country_staff(data: CountryStaffItem, user: dict = Depends(get_current_user)):
    """新增国家专属分配"""
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="仅管理员可操作")
    try:
        database.set_country_staff(data.country, data.staff_name, data.staff_email)
        return {"message": "已添加"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"保存失败: {str(e)}")


@router.delete("/country-staff/{country}")
async def remove_country_staff(country: str, user: dict = Depends(get_current_user)):
    """删除国家专属分配"""
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="仅管理员可操作")
    try:
        database.delete_country_staff(country)
        return {"message": "已删除"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"删除失败: {str(e)}")


# ============================================================
# 字典表 CRUD
# ============================================================

@router.get("/dict/{category}")
async def get_dict_items(category: str, user: dict = Depends(get_current_user)):
    """获取指定分类的字典项"""
    return database.get_dict_items(category)


@router.get("/dict")
async def get_dict_categories(user: dict = Depends(get_current_user)):
    """获取所有字典分类"""
    return database.get_all_dict_categories()


class DictItemCreate(BaseModel):
    category: str
    name: str
    sort_order: int = 0


class DictItemUpdate(BaseModel):
    name: Optional[str] = None
    sort_order: Optional[int] = None


@router.post("/dict")
async def add_dict_item(data: DictItemCreate, user: dict = Depends(get_current_user)):
    """新增字典项"""
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="仅管理员可操作")
    try:
        item_id = database.add_dict_item(data.category, data.name, data.sort_order)
        return {"id": item_id, "message": "已添加"}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"保存失败: {str(e)}")


@router.put("/dict/{item_id}")
async def update_dict_item(item_id: int, data: DictItemUpdate, user: dict = Depends(get_current_user)):
    """更新字典项"""
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="仅管理员可操作")
    try:
        database.update_dict_item(item_id, name=data.name, sort_order=data.sort_order)
        return {"message": "已更新"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"更新失败: {str(e)}")


@router.delete("/dict/{item_id}")
async def delete_dict_item(item_id: int, user: dict = Depends(get_current_user)):
    """删除字典项"""
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="仅管理员可操作")
    try:
        database.delete_dict_item(item_id)
        return {"message": "已删除"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"删除失败: {str(e)}")
