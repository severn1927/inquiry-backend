# -*- coding: utf-8 -*-
"""
分析引擎 - OCR识别 + DeepSeek AI分析 + 业务员分配
"""
import json
import os
import base64
import io
import random
import traceback
from datetime import datetime, timedelta

import requests
import numpy as np
import config
from database import get_setting, get_staff_config, get_duty_config

# 全局OCR引擎单例（避免每次请求重新加载模型）
_ocr_engine = None

def get_ocr_engine():
    global _ocr_engine
    if _ocr_engine is None:
        from rapidocr_onnxruntime import RapidOCR
        _ocr_engine = RapidOCR()
    return _ocr_engine

# AI 返回的中文字段名 -> 英文字段名映射
FIELD_MAP = {
    "客户名字": "customer_name",
    "公司名字": "company_name",
    "Email": "email",
    "email": "email",
    "联系方式": "phone",
    "电话": "phone",
    "其他联系方式": "other_contact",
    "国家": "country",
    "大洲": "continent",
    "大区": "region",
    "访客需求": "visitor_need",
    "客户需求原文": "raw_need",
    "客户需求": "raw_need",
    "产品需求类别": "product_category",
    "信息来源": "info_source",
    "渠道": "channel",
    "邮件主题": "email_subject",
    "发件人": "sender",
}


def ocr_image(image_base64: str) -> str:
    """OCR识别 base64 图片"""
    try:
        from PIL import Image

        # 去掉 data:image/xxx;base64, 前缀
        if ',' in image_base64:
            image_base64 = image_base64.split(',', 1)[1]

        engine = get_ocr_engine()
        image_data = base64.b64decode(image_base64)
        img = Image.open(io.BytesIO(image_data))
        img_array = np.array(img)
        results, elapsed = engine(img_array)
        if results:
            lines = [item[1] for item in results if item[1].strip()]
            return "\n".join(lines)
        return ""
    except Exception:
        log_error("OCR")
        return ""


def call_deepseek(text: str) -> dict:
    """调用 DeepSeek API 分析邮件内容"""
    api_key = get_setting("deepseek_api_key", config.DEFAULT_SETTINGS["deepseek_api_key"])
    model = get_setting("deepseek_model", config.DEFAULT_SETTINGS["deepseek_model"])
    api_url = get_setting("deepseek_api_url", config.DEFAULT_SETTINGS["deepseek_api_url"])
    max_tokens = int(get_setting("deepseek_max_tokens", config.DEFAULT_SETTINGS["deepseek_max_tokens"]))
    temperature = float(get_setting("deepseek_temperature", config.DEFAULT_SETTINGS["deepseek_temperature"]))

    user_content = "以下是邮件内容，请分析：\n\n{}".format(text)
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": config.SYSTEM_PROMPT},
            {"role": "user", "content": user_content}
        ],
        "max_tokens": max_tokens,
        "temperature": temperature,
    }
    headers = {
        "Content-Type": "application/json",
        "Authorization": "Bearer {}".format(api_key),
    }
    resp = requests.post(api_url, headers=headers, json=payload, timeout=60)
    resp.raise_for_status()
    content = resp.json()["choices"][0]["message"]["content"]

    clean = content.strip()
    if clean.startswith("```"):
        clean = clean.split("\n", 1)[1] if "\n" in clean else clean[3:]
    if clean.endswith("```"):
        clean = clean[:-3]
    if clean.startswith("json"):
        clean = clean[4:]
    return json.loads(clean.strip())


def normalize_extracted(raw: dict) -> dict:
    """将 AI 返回的中文字段名映射为英文字段名"""
    extracted = {}
    for cn_key, value in raw.items():
        en_key = FIELD_MAP.get(cn_key)
        if en_key:
            extracted[en_key] = value
        elif cn_key in ("is_inquiry", "spam_reason", "staff", "staff_email",
                         "customer_name", "company_name", "email", "phone",
                         "country", "continent", "region", "visitor_need",
                         "raw_need", "product_category"):
            extracted[cn_key] = value
    return extracted


def analyze_inquiry(text: str, image: str | None = None) -> dict:
    """分析询盘：OCR + AI + 业务员分配"""
    # 如果有图片先做 OCR
    full_text = text
    ocr_text = ""
    if image:
        ocr_text = ocr_image(image)
        if ocr_text:
            full_text = ocr_text + "\n\n" + text

    # 调用 AI 分析
    ai_result = call_deepseek(full_text)

    is_inquiry = ai_result.get("is_inquiry", False)
    spam_reason = ai_result.get("spam_reason", "")

    # 字段映射：中文 -> 英文
    extracted = normalize_extracted(ai_result)

    # 如果不是垃圾询盘，分配业务员
    if is_inquiry:
        region = extracted.get("region", "")
        country = extracted.get("country", "")
        staff_info = assign_staff(region, country)

        if staff_info:
            extracted["staff"] = staff_info.get("name", "")
            extracted["staff_email"] = staff_info.get("email", "")
            if not extracted.get("region"):
                extracted["region"] = staff_info.get("region", "")

    return {
        "is_inquiry": is_inquiry,
        "spam_reason": spam_reason,
        "extracted": extracted,
        "ai_raw": ai_result,
        "ocr_text": ocr_text,
    }


def guess_region(country):
    if not country:
        return ""
    for cn, region in config.COUNTRY_REGION_MAP.items():
        if cn in country or country in cn:
            return region
    return ""


def assign_staff(region, country=""):
    """返回 {name, email, region} 或 None"""
    if not region:
        region = guess_region(country)
    if not region:
        return None

    staff_config = get_staff_config()
    if region not in staff_config:
        return None

    staff_list = staff_config[region]
    if not staff_list:
        return None

    if region == "亚太":
        assigned = _assign_asia_duty(staff_list)
    else:
        # 美洲和欧非：随机分配，根据 weight 权重
        assigned = _assign_by_weight(staff_list)

    if isinstance(assigned, dict):
        return {"name": assigned.get("name", ""), "email": assigned.get("email", ""), "region": region}
    elif isinstance(assigned, str):
        return {"name": assigned, "email": "", "region": region}
    return None


def _assign_by_weight(staff_list):
    """根据权重随机分配业务员"""
    weights = [s.get("weight", 1) if isinstance(s, dict) else 1 for s in staff_list]
    total = sum(weights)
    if total <= 0:
        return staff_list[0] if staff_list else None
    r = random.uniform(0, total)
    cumulative = 0
    for i, w in enumerate(weights):
        cumulative += w
        if r <= cumulative:
            return staff_list[i]
    return staff_list[-1]


def _assign_asia_duty(staff_list):
    duty_cfg = get_duty_config()
    base_date_str = duty_cfg.get("base_date", config.DEFAULT_DUTY_CONFIG["base_date"])
    days_per = int(duty_cfg.get("days_per_person", config.DEFAULT_DUTY_CONFIG["days_per_person"]))

    try:
        base = datetime.strptime(base_date_str, "%Y-%m-%d")
        now = datetime.now()
        days = (now - base).days
        if days < 0:
            days = 0
        cycle = len(staff_list) * days_per
        pos = days % cycle
        idx = pos // days_per
        return staff_list[idx % len(staff_list)]
    except (ValueError, ZeroDivisionError):
        pass
    return staff_list[0] if staff_list else None


def get_duty_schedule(days=14):
    """生成排班表 - 仅包含亚太（值班表大区）"""
    staff_config = get_staff_config()
    schedule = []

    weekday_names = ["一", "二", "三", "四", "五", "六", "日"]

    # 亚太排班
    asia_staff = staff_config.get("亚太", [])
    duty_cfg = get_duty_config()
    base_date_str = duty_cfg.get("base_date", config.DEFAULT_DUTY_CONFIG["base_date"])
    days_per = int(duty_cfg.get("days_per_person", config.DEFAULT_DUTY_CONFIG["days_per_person"]))
    try:
        asia_base = datetime.strptime(base_date_str, "%Y-%m-%d")
    except ValueError:
        asia_base = datetime(2026, 5, 5)

    if asia_staff:
        for i in range(days):
            d = asia_base + timedelta(days=i)
            cycle = len(asia_staff) * days_per
            pos = i % cycle
            idx = pos // days_per
            staff_info = asia_staff[idx % len(asia_staff)]
            if isinstance(staff_info, dict):
                staff_name = staff_info.get("name", "")
            else:
                staff_name = str(staff_info)
            schedule.append({
                "date": d.strftime("%Y-%m-%d"),
                "weekday": weekday_names[d.weekday()],
                "staff_name": staff_name,
                "region": "亚太",
            })

    return schedule


def log_error(context=""):
    log_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "error.log")
    with open(log_path, "a", encoding="utf-8") as f:
        f.write("{} [{}] {}\n".format(
            datetime.now().strftime("%Y-%m-%d %H:%M:%S"), context, traceback.format_exc()))
