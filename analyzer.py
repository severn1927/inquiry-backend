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
from database import (
    get_setting, get_staff_config, get_duty_config,
    get_assign_rules, get_country_staff_list,
)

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
    "邮件时间": "email_time",
    "email_time": "email_time",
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
                         "raw_need", "product_category", "email_time"):
            extracted[cn_key] = value
    return extracted


def get_continent_overrides():
    """获取地区归属设置（带缓存）"""
    rules = get_assign_rules()
    return rules.get("continent_overrides", {})


def get_continent_for_country(country):
    """
    根据国家名查找对应的大洲。
    优先使用地区归属设置（continent_overrides），否则返回空字符串让AI的原始判断保留。
    返回 (大洲名称, 大区名称)
    """
    if not country:
        return "", ""

    overrides = get_continent_overrides()
    # 遍历所有自定义地区，检查国家是否属于该地区
    for area_name, area_config in overrides.items():
        if isinstance(area_config, dict):
            countries = area_config.get("countries", [])
            region = area_config.get("region", "")
        else:
            # 兼容旧格式（纯字符串，表示大区）
            countries = []
            region = str(area_config) if area_config else ""

        for c in countries:
            if c and (c in country or country in c):
                return area_name, region

    return "", ""


def apply_continent_override(extracted):
    """
    对AI提取的结果应用地区归属覆盖。
    如果国家匹配到自定义地区，则将大洲字段改为该地区名。
    """
    country = extracted.get("country", "")
    if not country:
        return extracted

    area_name, _ = get_continent_for_country(country)
    if area_name:
        extracted["continent"] = area_name
        # 同时根据地区归属设置修正大区
        overrides = get_continent_overrides()
        area_config = overrides.get(area_name, {})
        if isinstance(area_config, dict):
            target_region = area_config.get("region", "")
            if target_region:
                extracted["region"] = target_region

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

    # 应用地区归属覆盖（修正大洲和大区）
    extracted = apply_continent_override(extracted)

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
    """根据国家猜测大区（考虑地区归属设置）"""
    if not country:
        return ""

    # 先检查地区归属设置
    _, override_region = get_continent_for_country(country)
    if override_region:
        return override_region

    # 再用静态映射
    for cn, region in config.COUNTRY_REGION_MAP.items():
        if cn in country or country in cn:
            return region
    return ""


def assign_staff(region, country=""):
    """
    业务员分配优先级：
    1. 国家专属分配（country_staff 表）
    2. 排班区域按排班表分配
    3. 非排班区域按权重随机
    返回 {name, email, region} 或 None
    """
    if not region:
        region = guess_region(country)
    if not region:
        return None

    # 1. 检查国家专属分配
    country_staff_list = get_country_staff_list()
    for cs in country_staff_list:
        cs_country = cs.get("country", "")
        if cs_country and (cs_country in country or country in cs_country):
            return {
                "name": cs.get("staff_name", ""),
                "email": cs.get("staff_email", ""),
                "region": region,
            }

    staff_config = get_staff_config()
    if region not in staff_config:
        return None

    staff_list = staff_config[region]
    if not staff_list:
        return None

    # 2. 检查是否是排班区域
    assign_rules = get_assign_rules()
    schedule_regions = assign_rules.get("schedule_regions", config.DEFAULT_ASSIGN_RULES["schedule_regions"])

    if region in schedule_regions:
        assigned = _assign_by_duty(staff_list, region)
    else:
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


def _assign_by_duty(staff_list, region):
    """按排班表分配业务员（支持多区域排班）"""
    duty_cfg = get_duty_config()
    base_date_str = duty_cfg.get("base_date", config.DEFAULT_DUTY_CONFIG["base_date"])
    days_per = int(duty_cfg.get("days_per_person", config.DEFAULT_DUTY_CONFIG["days_per_person"]))
    staff_order = duty_cfg.get("staff_order", config.DEFAULT_DUTY_CONFIG["staff_order"])

    try:
        base = datetime.strptime(base_date_str, "%Y-%m-%d")
        now = datetime.now()
        days = (now - base).days
        if days < 0:
            days = 0
        cycle = len(staff_order) * days_per
        if cycle <= 0:
            return staff_list[0] if staff_list else None
        pos = days % cycle
        idx = pos // days_per
        duty_name = staff_order[idx % len(staff_order)]

        # 从 staff_list 中找到对应业务员
        for s in staff_list:
            if isinstance(s, dict) and s.get("name") == duty_name:
                return s
            elif isinstance(s, str) and s == duty_name:
                return s

        # 未找到则回退到随机
        return _assign_by_weight(staff_list)
    except (ValueError, ZeroDivisionError):
        pass
    return staff_list[0] if staff_list else None


def get_duty_schedule(days=14):
    """生成排班表 - 支持所有排班区域，自动按区域过滤staff_order"""
    staff_config = get_staff_config()
    assign_rules = get_assign_rules()
    schedule_regions = assign_rules.get("schedule_regions", config.DEFAULT_ASSIGN_RULES["schedule_regions"])
    schedule = []

    weekday_names = ["一", "二", "三", "四", "五", "六", "日"]

    duty_cfg = get_duty_config()
    base_date_str = duty_cfg.get("base_date", config.DEFAULT_DUTY_CONFIG["base_date"])
    days_per = int(duty_cfg.get("days_per_person", config.DEFAULT_DUTY_CONFIG["days_per_person"]))
    staff_order = duty_cfg.get("staff_order", config.DEFAULT_DUTY_CONFIG["staff_order"])

    try:
        base = datetime.strptime(base_date_str, "%Y-%m-%d")
    except ValueError:
        base = datetime(2026, 5, 5)

    for region_name in schedule_regions:
        staff_list = staff_config.get(region_name, [])
        if not staff_list:
            continue

        # 过滤staff_order，只保留属于当前区域的业务员（保持原始顺序）
        region_staff_names = set()
        for s in staff_list:
            if isinstance(s, dict):
                region_staff_names.add(s.get("name", ""))
            elif isinstance(s, str):
                region_staff_names.add(s)

        region_order = [n for n in staff_order if n in region_staff_names]
        # 如果staff_order中没有该区域的人，使用该区域全部业务员
        if not region_order:
            region_order = [s.get("name", "") if isinstance(s, dict) else str(s) for s in staff_list]

        if not region_order:
            continue

        cycle = len(region_order) * days_per if days_per > 0 else len(region_order)

        for i in range(days):
            d = base + timedelta(days=i)
            pos = i % cycle
            idx = pos // days_per if days_per > 0 else i % len(region_order)
            duty_name = region_order[idx % len(region_order)]

            # 从该区域的业务员列表中查找详细信息
            staff_info = None
            for s in staff_list:
                if isinstance(s, dict) and s.get("name") == duty_name:
                    staff_info = s
                    break
                elif isinstance(s, str) and s == duty_name:
                    staff_info = {"name": s, "email": ""}
                    break

            if not staff_info:
                staff_info = staff_list[0] if staff_list else {}

            staff_name = staff_info.get("name", "") if isinstance(staff_info, dict) else str(staff_info)
            schedule.append({
                "date": d.strftime("%Y-%m-%d"),
                "weekday": weekday_names[d.weekday()],
                "staff_name": staff_name,
                "region": region_name,
            })

    return schedule


def log_error(context=""):
    log_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "error.log")
    with open(log_path, "a", encoding="utf-8") as f:
        f.write("{} [{}] {}\n".format(
            datetime.now().strftime("%Y-%m-%d %H:%M:%S"), context, traceback.format_exc()))
