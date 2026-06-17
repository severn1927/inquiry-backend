# -*- coding: utf-8 -*-
"""
WordPress 官网询盘接收路由
接收 Elementor 表单通过 JS 提交的原始字段，映射后调用 AI 分析并保存。
"""
from fastapi import APIRouter, HTTPException, Request
from datetime import datetime

import analyzer
import database

router = APIRouter(prefix="/api/website", tags=["website"])

# Elementor 表单字段名 → 内部字段名 映射
ELEMENTOR_FIELD_MAP = {
    "form_fields[field_0c291d3]": "topic",
    "form_fields[field_7241151]": "fleet_size",
    "form_fields[name]": "customer_name",
    "form_fields[field_c59f9e0]": "company_name",
    "form_fields[field_c4534d0]": "phone",
    "form_fields[email]": "email",
    "form_fields[field_527a0a8]": "country",
    "form_fields[message]": "message",
}


def _parse_raw_fields(body: dict) -> dict:
    """将 Elementor 表单字段名映射为内部字段"""
    result = {}
    for elem_key, value in body.items():
        if elem_key in ELEMENTOR_FIELD_MAP:
            internal_key = ELEMENTOR_FIELD_MAP[elem_key]
            result[internal_key] = str(value).strip() if value else ""
    return result


def _build_analysis_text(fields: dict) -> str:
    """将映射后的表单数据拼接为 AI 分析文本"""
    parts = []

    # 基本信息
    if fields.get("customer_name"):
        parts.append(f"客户名字：{fields['customer_name']}")
    if fields.get("company_name"):
        parts.append(f"公司名字：{fields['company_name']}")
    if fields.get("email"):
        parts.append(f"Email：{fields['email']}")
    if fields.get("phone"):
        parts.append(f"联系方式(Phone/WhatsApp)：{fields['phone']}")
    if fields.get("country"):
        parts.append(f"国家：{fields['country']}")

    # 需求描述：topic + fleet_size + message 合并
    need_parts = []
    if fields.get("topic"):
        need_parts.append(f"咨询主题：{fields['topic']}")
    if fields.get("fleet_size"):
        need_parts.append(f"车队规模：{fields['fleet_size']}")
    if fields.get("message"):
        need_parts.append(f"客户留言：{fields['message']}")
    if need_parts:
        parts.append(f"客户需求：{'；'.join(need_parts)}")

    return "\n".join(parts)


async def _parse_body(request: Request) -> dict:
    """解析请求体，兼容 JSON 和 form-urlencoded"""
    content_type = request.headers.get("content-type", "")
    if "application/json" in content_type:
        return await request.json()
    # form-urlencoded
    form = await request.form()
    return dict(form)


@router.post("/inquiry")
async def receive_website_inquiry(request: Request):
    """
    接收 WordPress Elementor 表单提交的询盘数据。

    接收的原始字段名（与表单 name 属性一致）：
      form_fields[field_0c291d3]  - 咨询主题/业务类型
      form_fields[field_7241151]  - 车队规模
      form_fields[name]           - 客户姓名
      form_fields[field_c59f9e0]  - 公司名称
      form_fields[field_c4534d0]  - 电话/WhatsApp
      form_fields[email]          - 邮箱
      form_fields[field_527a0a8]  - 国家/地区
      form_fields[message]        - 留言

    处理流程：
      1. 解析原始字段 → 内部映射
      2. 拼接分析文本 → AI 分析（判断垃圾/有效 + 提取字段 + 分配业务员）
      3. AI 提取为基础，表单原始值优先 → 保存数据库
    """
    # 1. 解析请求体
    try:
        raw_body = await _parse_body(request)
    except Exception:
        raise HTTPException(status_code=400, detail="无法解析请求数据")

    # 2. 字段映射
    fields = _parse_raw_fields(raw_body)
    if not fields:
        raise HTTPException(status_code=400, detail="未收到有效的表单字段")

    # 3. 拼接分析文本
    analysis_text = _build_analysis_text(fields)

    # 4. 调用 AI 分析（失败则降级保存原始数据）
    is_spam = False
    spam_reason = ""
    ai_extracted = {}
    if analysis_text.strip():
        try:
            result = analyzer.analyze_inquiry(analysis_text, image=None)
            is_spam = not result.get("is_inquiry", True)
            spam_reason = result.get("spam_reason", "")
            ai_extracted = result.get("extracted", {})
        except Exception:
            analyzer.log_error("WebsiteInquiry")

    # 5. 合并数据：AI 提取为基础，表单原始字段优先
    def pick(form_val, ai_val=""):
        return form_val if form_val else ai_val

    # visitor_need 合并 topic + fleet_size + message
    visitor_need_parts = []
    if pick(fields.get("topic", "")):
        visitor_need_parts.append(pick(fields.get("topic", "")))
    if pick(fields.get("fleet_size", "")):
        visitor_need_parts.append(f"Fleet size: {pick(fields.get('fleet_size', ''))}")
    if pick(fields.get("message", "")):
        visitor_need_parts.append(pick(fields.get("message", "")))
    form_visitor_need = " | ".join(visitor_need_parts) if visitor_need_parts else ""

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    save_data = {
        "customer_name": pick(fields.get("customer_name", ""), ai_extracted.get("customer_name", "")),
        "company_name": pick(fields.get("company_name", ""), ai_extracted.get("company_name", "")),
        "email": pick(fields.get("email", ""), ai_extracted.get("email", "")),
        "phone": pick(fields.get("phone", ""), ai_extracted.get("phone", "")),
        "other_contact": pick("", ai_extracted.get("other_contact", "")),
        "country": pick(fields.get("country", ""), ai_extracted.get("country", "")),
        "continent": pick("", ai_extracted.get("continent", "")),
        "region": pick("", ai_extracted.get("region", "")),
        "visitor_need": pick(form_visitor_need, ai_extracted.get("visitor_need", "")),
        "raw_need": pick(fields.get("message", ""), ai_extracted.get("raw_need", "")),
        "product_category": pick("", ai_extracted.get("product_category", "")),
        "email_subject": pick("", ai_extracted.get("email_subject", "")),
        "sender": pick("", ai_extracted.get("sender", "")),
        "remark": "",
        "order_no": "",
        "sale_order_no": "",
        "is_spam": is_spam,
        "spam_reason": spam_reason,
        "staff": ai_extracted.get("staff", ""),
        "staff_email": ai_extracted.get("staff_email", ""),
        "info_source": "官网",
        "channel": "英文官网",
        "inquiry_time": now_str,
    }

    # 6. 保存
    try:
        database.add_inquiry(save_data)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"保存失败: {str(e)}")

    return {"success": True}
