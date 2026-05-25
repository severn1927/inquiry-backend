# -*- coding: utf-8 -*-
"""
配置常量 - 询盘邮件管理系统 Web版
"""
import json
import os
from datetime import datetime, timedelta

APP_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(APP_DIR, "inquiry.db")
ERROR_LOG = os.path.join(APP_DIR, "error.log")

# JWT 配置
JWT_SECRET = os.environ.get("JWT_SECRET", "inquiry-web-secret-key-2026")
JWT_ALGORITHM = "HS256"
JWT_EXPIRE_HOURS = 24

# 默认管理员账号（首次启动时创建）
DEFAULT_ADMIN = {
    "username": "admin",
    "password": "admin123",  # bcrypt hash 会在启动时生成
    "display_name": "管理员",
    "role": "admin",
    "channel": "英文官网",
}

# 用户角色定义
USER_ROLES = ["admin", "英文官网", "阿里国际站", "社媒"]

# 渠道列表
CHANNELS = ["英文官网", "阿里国际站", "社媒"]

# 默认设置
DEFAULT_SETTINGS = {
    "deepseek_api_key": "sk-2129f0a6f8324bc78c7e72e65d37067e",
    "deepseek_model": "deepseek-chat",
    "deepseek_api_url": "https://api.deepseek.com/chat/completions",
    "deepseek_max_tokens": 2048,
    "deepseek_temperature": 0.1,
    "fixed_source": "email官网",
    "fixed_channel": "英文官网",
}

# 默认业务员配置（带邮箱和随机比重）
DEFAULT_STAFF = {
    "欧非": [
        {"name": "Sugar", "email": "sugar@seeworldgps.com", "weight": 1},
        {"name": "Chloe", "email": "chloe@seeworldgps.com", "weight": 1},
        {"name": "Vivian", "email": "vivian@seeworldgps.com", "weight": 1},
        {"name": "Victor", "email": "victor@seeworldgps.com", "weight": 1},
        {"name": "Emily", "email": "emily@seeworldgps.com", "weight": 1},
        {"name": "Roxanne", "email": "roxanne@seeworldgps.com", "weight": 1},
    ],
    "美洲": [
        {"name": "Poppy", "email": "poppy@seeworldgps.com", "weight": 1},
        {"name": "Rainbow", "email": "rainbow@seeworldgps.com", "weight": 1},
        {"name": "Mandy", "email": "mandy@seeworldgps.com", "weight": 1},
        {"name": "Angel", "email": "angel@seeworldgps.com", "weight": 1},
    ],
    "亚太": [
        {"name": "Bell", "email": "bell@seeworldgps.com", "weight": 1},
        {"name": "Sybil", "email": "sybil@seeworldgps.com", "weight": 1},
        {"name": "Joycelyn", "email": "joycelyn@seeworldgps.com", "weight": 1},
        {"name": "Chant", "email": "chant@seeworldgps.com", "weight": 1},
    ],
}

# 默认亚太排班配置
DEFAULT_DUTY_CONFIG = {
    "base_date": "2026-05-05",
    "staff_order": ["Bell", "Sybil", "Joycelyn", "Chant"],
    "days_per_person": 2,
}

# 默认分配规则
DEFAULT_ASSIGN_RULES = {
    # 需要排班的大区列表（排班区域内按排班表分配，否则按权重随机）
    "schedule_regions": ["亚太"],
    # 地区归属设置：自定义地区 -> {region: 归属大区, countries: [属于该地区的国家列表]}
    # key=自定义地区名, value={"region": "大区名", "countries": ["国家1", "国家2"]}
    # 设置后，这些国家的大洲字段将显示为该自定义地区名
    "continent_overrides": {
        "中东": {"region": "欧非", "countries": ["沙特阿拉伯", "阿联酋", "以色列", "伊拉克", "科威特", "卡塔尔", "约旦", "黎巴嫩", "阿曼", "巴林"]},
    },
}

# 产品需求类别
PRODUCT_CATEGORIES = [
    "4线设备", "视频", "软件", "SIM", "未知", "硬件", "纯无线",
    "OBD", "宠物", "多线（录音&SOS&测油）", "卫星类",
    "Tag类", "其他/技术/售后", "OBD2", "太阳能"
]

# 国家 -> 大区映射
COUNTRY_REGION_MAP = {
    "英国": "欧非", "德国": "欧非", "法国": "欧非", "意大利": "欧非",
    "西班牙": "欧非", "荷兰": "欧非", "比利时": "欧非", "瑞士": "欧非",
    "奥地利": "欧非", "波兰": "欧非", "葡萄牙": "欧非", "瑞典": "欧非",
    "挪威": "欧非", "丹麦": "欧非", "芬兰": "欧非", "爱尔兰": "欧非",
    "俄罗斯": "欧非", "罗马尼亚": "欧非", "捷克": "欧非", "匈牙利": "欧非",
    "希腊": "欧非", "乌克兰": "欧非", "土耳其": "欧非",
    "南非": "欧非", "埃及": "欧非", "尼日利亚": "欧非", "肯尼亚": "欧非",
    "摩洛哥": "欧非", "阿尔及利亚": "欧非", "加纳": "欧非", "坦桑尼亚": "欧非",
    "埃塞俄比亚": "欧非",
    "美国": "美洲", "加拿大": "美洲", "墨西哥": "美洲",
    "巴西": "美洲", "阿根廷": "美洲", "智利": "美洲", "哥伦比亚": "美洲",
    "秘鲁": "美洲", "委内瑞拉": "美洲", "厄瓜多尔": "美洲",
    "日本": "亚太", "韩国": "亚太", "印度": "亚太", "泰国": "亚太",
    "越南": "亚太", "马来西亚": "亚太", "印度尼西亚": "亚太",
    "菲律宾": "亚太", "新加坡": "亚太", "缅甸": "亚太",
    "柬埔寨": "亚太", "老挝": "亚太", "巴基斯坦": "亚太",
    "孟加拉": "亚太", "斯里兰卡": "亚太", "尼泊尔": "亚太",
    "阿联酋": "亚太", "沙特阿拉伯": "亚太", "以色列": "亚太",
    "伊拉克": "亚太", "科威特": "亚太", "卡塔尔": "亚太", "约旦": "亚太",
    "黎巴嫩": "亚太", "阿曼": "亚太", "巴林": "亚太",
    "澳大利亚": "亚太", "新西兰": "亚太",
}

SYSTEM_PROMPT = """你是一个专业的外贸询盘邮件分析助手。用户会给你一封邮件的文字内容（通过OCR从截图中提取，或直接粘贴的原文），请精准分析。

## 任务

### 1. 判断邮件类型
- **询盘邮件**：客户有明确的采购意向、产品咨询、报价请求、合作意向等
- **垃圾/无关邮件**：广告推广、钓鱼邮件、系统通知、自动回复、密码过期提醒、SEO推广等

### 2. 提取客户信息（询盘邮件和垃圾邮件都要提取基本信息）
- 客户名字：发件人姓名
- 公司名字：客户所在公司
- Email：客户邮箱地址
- 联系方式：电话号码
- 其他联系方式：WhatsApp / WeChat / Skype / Telegram 等
- 国家：客户所在国家（用中文）
- 大洲：亚洲/欧洲/北美洲/南美洲/非洲/大洋洲/中东
- 邮件时间：邮件发送时间，格式 "YYYY-MM-DD HH:MM:SS"。如果邮件中有明确的时间信息则提取，否则返回空字符串
- 产品需求类别：客户询价的产品类别（如GPS追踪器、对讲机等）
- 访客需求：客户核心需求描述（中文，简洁，100字以内）
- 客户需求原文：邮件正文中的需求原话（保留原文语言，不要翻译或改写）
- 信息来源：根据上下文判断（如"阿里企业邮箱"、"Gmail"等）
- 渠道：邮件询盘

### 3. 分配大区
- **欧非**：欧洲+非洲+中东
- **美洲**：美国/加拿大/墨西哥+南美
- **亚太**：日本/韩国/印度/东南亚/澳洲/新西兰

## 产品需求类别
请从以下选项中选择最匹配的一个：
4线设备、视频、软件、SIM、未知、硬件、纯无线、OBD、宠物、多线（录音&SOS&测油）、卫星类、Tag类、其他/技术/售后、OBD2、太阳能

## 输出格式
严格按以下 JSON 输出，不要输出其他任何内容：
{"is_inquiry":true,"spam_reason":"","客户名字":"","公司名字":"","Email":"","联系方式":"","其他联系方式":"","国家":"","大洲":"","邮件时间":"","访客需求":"","客户需求原文":"","产品需求类别":""}

垃圾邮件时：{"is_inquiry":false,"spam_reason":"具体原因","客户名字":"","公司名字":"","Email":"","联系方式":"","其他联系方式":"","国家":"","大洲":"","邮件时间":"","访客需求":"","客户需求原文":"","产品需求类别":""}"""
