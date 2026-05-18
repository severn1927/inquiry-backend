# -*- coding: utf-8 -*-
"""
Pydantic 数据模型 - 请求/响应类型定义
"""
from pydantic import BaseModel
from typing import Optional


# ============================================================
# 认证
# ============================================================

class LoginRequest(BaseModel):
    username: str
    password: str


class UserOut(BaseModel):
    id: int
    username: str
    display_name: str
    role: str
    created_at: str

    class Config:
        from_attributes = True


class LoginResponse(BaseModel):
    token: str
    user: UserOut


# ============================================================
# AI 分析
# ============================================================

class AnalyzeRequest(BaseModel):
    text: str  # 纯文本内容
    image_base64: Optional[str] = None  # 可选 base64 图片


class AnalyzeResponse(BaseModel):
    success: bool
    message: str
    is_spam: bool = False
    spam_reason: str = ""
    extracted: dict = {}
    staff_info: Optional[dict] = None


# ============================================================
# 询盘记录
# ============================================================

class InquiryCreate(BaseModel):
    customer_name: Optional[str] = ""
    company_name: Optional[str] = ""
    email: Optional[str] = ""
    phone: Optional[str] = ""
    other_contact: Optional[str] = ""
    continent: Optional[str] = ""
    country: Optional[str] = ""
    region: Optional[str] = ""
    staff: Optional[str] = ""
    staff_email: Optional[str] = ""
    visitor_need: Optional[str] = ""
    raw_need: Optional[str] = ""
    product_category: Optional[str] = ""
    email_subject: Optional[str] = ""
    sender: Optional[str] = ""
    remark: Optional[str] = ""
    is_spam: Optional[bool] = False
    spam_reason: Optional[str] = ""


class InquiryUpdate(BaseModel):
    customer_name: Optional[str] = None
    company_name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    other_contact: Optional[str] = None
    continent: Optional[str] = None
    country: Optional[str] = None
    region: Optional[str] = None
    staff: Optional[str] = None
    staff_email: Optional[str] = None
    visitor_need: Optional[str] = None
    raw_need: Optional[str] = None
    product_category: Optional[str] = None
    email_subject: Optional[str] = None
    sender: Optional[str] = None
    remark: Optional[str] = None


# ============================================================
# 设置
# ============================================================

class StaffMember(BaseModel):
    name: str
    email: str = ""


class StaffConfigUpdate(BaseModel):
    region: str
    staff_list: list[StaffMember]


class DutyConfigUpdate(BaseModel):
    base_date: str
    staff_order: list[str]
    days_per_person: int


# ============================================================
# 通用
# ============================================================

class MessageResponse(BaseModel):
    success: bool
    message: str
