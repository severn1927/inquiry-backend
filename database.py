# -*- coding: utf-8 -*-
"""
数据库管理 - SQLite 持久化存储
"""
import sqlite3
import json
import os
import threading
from datetime import datetime

import config

_thread_local = threading.local()


def get_conn():
    """获取数据库连接（线程安全）"""
    if not hasattr(_thread_local, "conn"):
        conn = sqlite3.connect(config.DB_PATH, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        _thread_local.conn = conn
    return _thread_local.conn


def init_db():
    """初始化数据库表结构"""
    conn = get_conn()
    c = conn.cursor()

    # 用户表
    c.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            display_name TEXT DEFAULT '',
            role TEXT DEFAULT 'user',
            channel TEXT DEFAULT '',
            info_source TEXT DEFAULT '',
            created_at TEXT DEFAULT '',
            updated_at TEXT DEFAULT ''
        )
    """)

    # 设置表
    c.execute("""
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        )
    """)

    # 业务员配置表
    c.execute("""
        CREATE TABLE IF NOT EXISTS staff_config (
            region TEXT PRIMARY KEY,
            staff_list TEXT NOT NULL
        )
    """)

    # 排班配置表
    c.execute("""
        CREATE TABLE IF NOT EXISTS duty_config (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        )
    """)

    # 询盘登记表
    c.execute("""
        CREATE TABLE IF NOT EXISTS inquiries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            inquiry_no TEXT UNIQUE,
            is_spam INTEGER DEFAULT 0,
            spam_reason TEXT DEFAULT '',
            staff TEXT DEFAULT '',
            staff_email TEXT DEFAULT '',
            region TEXT DEFAULT '',
            customer_name TEXT DEFAULT '',
            company_name TEXT DEFAULT '',
            info_source TEXT DEFAULT '',
            channel TEXT DEFAULT '',
            phone TEXT DEFAULT '',
            email TEXT DEFAULT '',
            other_contact TEXT DEFAULT '',
            order_no TEXT DEFAULT '',
            sale_order_no TEXT DEFAULT '',
            continent TEXT DEFAULT '',
            country TEXT DEFAULT '',
            visitor_need TEXT DEFAULT '',
            raw_need TEXT DEFAULT '',
            product_category TEXT DEFAULT '',
            email_subject TEXT DEFAULT '',
            sender TEXT DEFAULT '',
            remark TEXT DEFAULT '',
            inquiry_month TEXT DEFAULT '',
            inquiry_time TEXT DEFAULT '',
            created_at TEXT DEFAULT '',
            updated_at TEXT DEFAULT ''
        )
    """)

    # 字典表
    c.execute("""
        CREATE TABLE IF NOT EXISTS dict (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            category TEXT NOT NULL,
            name TEXT NOT NULL,
            sort_order INTEGER DEFAULT 0,
            created_at TEXT DEFAULT '',
            updated_at TEXT DEFAULT '',
            UNIQUE(category, name)
        )
    """)

    # 国家专属分配表
    c.execute("""
        CREATE TABLE IF NOT EXISTS country_staff (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            country TEXT NOT NULL UNIQUE,
            staff_name TEXT NOT NULL,
            staff_email TEXT DEFAULT '',
            created_at TEXT DEFAULT ''
        )
    """)

    # 分配规则表
    c.execute("""
        CREATE TABLE IF NOT EXISTS assign_rules (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        )
    """)

    # 数据库迁移
    _migrate_db(conn, c)

    # 初始化默认管理员
    _init_admin(conn, c)

    # 初始化默认设置
    for key, value in config.DEFAULT_SETTINGS.items():
        c.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)",
                  (key, json.dumps(value) if isinstance(value, (dict, list)) else str(value)))

    # 初始化默认业务员配置
    for region, staff_list in config.DEFAULT_STAFF.items():
        c.execute("INSERT OR IGNORE INTO staff_config (region, staff_list) VALUES (?, ?)",
                  (region, json.dumps(staff_list)))

    # 初始化默认排班配置
    for key, value in config.DEFAULT_DUTY_CONFIG.items():
        c.execute("INSERT OR IGNORE INTO duty_config (key, value) VALUES (?, ?)",
                  (key, json.dumps(value) if isinstance(value, (dict, list)) else str(value)))

    # 初始化默认分配规则
    for key, value in config.DEFAULT_ASSIGN_RULES.items():
        c.execute("INSERT OR IGNORE INTO assign_rules (key, value) VALUES (?, ?)",
                  (key, json.dumps(value) if isinstance(value, (dict, list)) else str(value)))

    # 初始化默认字典数据
    _init_dicts(conn, c)

    conn.commit()


def _migrate_db(conn, c):
    """数据库迁移"""
    existing_cols = set()
    c.execute("PRAGMA table_info(inquiries)")
    for row in c.fetchall():
        existing_cols.add(row[1])

    migrations = [
        ("staff_email", "TEXT DEFAULT ''"),
    ]
    for col_name, col_def in migrations:
        if col_name not in existing_cols:
            c.execute("ALTER TABLE inquiries ADD COLUMN {} {}".format(col_name, col_def))
            print("[migrate] Added column: {}".format(col_name))

    # 迁移 users 表：添加 channel 和 info_source 列
    c.execute("PRAGMA table_info(users)")
    user_cols = set(row[1] for row in c.fetchall())
    if "channel" not in user_cols:
        c.execute("ALTER TABLE users ADD COLUMN channel TEXT DEFAULT ''")
        print("[migrate] Added column: channel to users")
    if "info_source" not in user_cols:
        c.execute("ALTER TABLE users ADD COLUMN info_source TEXT DEFAULT ''")
        print("[migrate] Added column: info_source to users")

    # 迁移 inquiries 表：添加 inquiry_time 列
    if "inquiry_time" not in existing_cols:
        c.execute("ALTER TABLE inquiries ADD COLUMN inquiry_time TEXT DEFAULT ''")
        print("[migrate] Added column: inquiry_time to inquiries")

    # 迁移 continent_overrides 格式：旧格式 {"中东": "欧非"} -> 新格式 {"中东": {"region": "欧非", "countries": [...]}}
    c.execute("SELECT value FROM assign_rules WHERE key = 'continent_overrides'")
    row = c.fetchone()
    if row:
        try:
            val = json.loads(row["value"])
            if val and isinstance(val, dict):
                need_update = False
                for k, v in val.items():
                    if isinstance(v, str):
                        # 旧格式，需要自动匹配国家
                        val[k] = {"region": v, "countries": _auto_match_countries(k, v)}
                        need_update = True
                if need_update:
                    c.execute("UPDATE assign_rules SET value = ? WHERE key = 'continent_overrides'",
                              (json.dumps(val, ensure_ascii=False),))
                    print("[migrate] Upgraded continent_overrides to new format with countries")
        except (json.JSONDecodeError, TypeError):
            pass


def _auto_match_countries(area_name, region):
    """根据地区名和目标大区，从COUNTRY_REGION_MAP中自动匹配国家"""
    countries = []
    # 中东国家关键词
    middle_east_keywords = ["阿联酋", "沙特", "以色列", "伊拉克", "科威特", "卡塔尔",
                            "约旦", "黎巴嫩", "阿曼", "巴林", "伊朗", "叙利亚", "也门",
                            "巴勒斯坦", "土耳其"]
    for cn, r in config.COUNTRY_REGION_MAP.items():
        if r == region:
            # 检查是否是中东国家
            for kw in middle_east_keywords:
                if kw in cn or cn in kw:
                    if cn not in countries:
                        countries.append(cn)
                    break
    return countries


def _init_admin(conn, c):
    """初始化默认管理员"""
    try:
        import bcrypt
    except ImportError:
        import hashlib
        password_hash = hashlib.sha256(config.DEFAULT_ADMIN["password"].encode()).hexdigest()
    else:
        password_hash = bcrypt.hashpw(
            config.DEFAULT_ADMIN["password"].encode(), bcrypt.gensalt()
        ).decode()

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    c.execute("""
        INSERT OR IGNORE INTO users (username, password_hash, display_name, role, channel, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (
        config.DEFAULT_ADMIN["username"],
        password_hash,
        config.DEFAULT_ADMIN["display_name"],
        config.DEFAULT_ADMIN["role"],
        config.DEFAULT_ADMIN.get("channel", "英文官网"),
        now_str, now_str,
    ))


def _init_dicts(conn, c):
    """初始化默认字典数据"""
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    default_dicts = {
        "continent": ["亚洲", "欧洲", "非洲", "北美洲", "南美洲", "大洋洲", "中东"],
        "region": ["美洲", "欧非", "亚太"],
        "product_category": config.PRODUCT_CATEGORIES,
    }
    for category, items in default_dicts.items():
        for idx, name in enumerate(items):
            c.execute("INSERT OR IGNORE INTO dict (category, name, sort_order, created_at) VALUES (?, ?, ?, ?)",
                      (category, name, idx, now_str))


# ============================================================
# 设置 CRUD
# ============================================================

def get_setting(key, default=None):
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT value FROM settings WHERE key = ?", (key,))
    row = c.fetchone()
    if row:
        val = row["value"]
        try:
            return json.loads(val)
        except (json.JSONDecodeError, TypeError):
            return val
    return default


def set_setting(key, value):
    conn = get_conn()
    conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
                 (key, json.dumps(value) if isinstance(value, (dict, list)) else str(value)))
    conn.commit()


# ============================================================
# 业务员配置 CRUD
# ============================================================

def get_staff_config():
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT region, staff_list FROM staff_config")
    result = {}
    for row in c.fetchall():
        try:
            data = json.loads(row["staff_list"])
        except (json.JSONDecodeError, TypeError):
            data = []
        normalized = []
        if isinstance(data, list):
            for item in data:
                if isinstance(item, dict):
                    normalized.append({
                        "name": item.get("name", ""),
                        "email": item.get("email", ""),
                        "weight": int(item.get("weight", 1) or 1),
                    })
                elif isinstance(item, str):
                    normalized.append({"name": item, "email": "", "weight": 1})
        result[row["region"]] = normalized
    return result


def set_staff_config(region, staff_list):
    conn = get_conn()
    conn.execute("INSERT OR REPLACE INTO staff_config (region, staff_list) VALUES (?, ?)",
                 (region, json.dumps(staff_list)))
    conn.commit()


# ============================================================
# 排班配置 CRUD
# ============================================================

def get_duty_config():
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT key, value FROM duty_config")
    result = {}
    for row in c.fetchall():
        val = row["value"]
        try:
            result[row["key"]] = json.loads(val)
        except (json.JSONDecodeError, TypeError):
            result[row["key"]] = val
    return result


def set_duty_config(key, value):
    conn = get_conn()
    conn.execute("INSERT OR REPLACE INTO duty_config (key, value) VALUES (?, ?)",
                 (key, json.dumps(value) if isinstance(value, (dict, list)) else str(value)))
    conn.commit()


# ============================================================
# 分配规则 CRUD
# ============================================================

def get_assign_rules():
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT key, value FROM assign_rules")
    result = {}
    for row in c.fetchall():
        val = row["value"]
        try:
            result[row["key"]] = json.loads(val)
        except (json.JSONDecodeError, TypeError):
            result[row["key"]] = val
    return result


def set_assign_rule(key, value):
    conn = get_conn()
    conn.execute("INSERT OR REPLACE INTO assign_rules (key, value) VALUES (?, ?)",
                 (key, json.dumps(value) if isinstance(value, (dict, list)) else str(value)))
    conn.commit()


# ============================================================
# 国家专属分配 CRUD
# ============================================================

def get_country_staff_list():
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT country, staff_name, staff_email FROM country_staff ORDER BY id")
    return [dict(row) for row in c.fetchall()]


def set_country_staff(country, staff_name, staff_email=""):
    conn = get_conn()
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn.execute("INSERT OR REPLACE INTO country_staff (country, staff_name, staff_email, created_at) VALUES (?, ?, ?, ?)",
                 (country, staff_name, staff_email, now_str))
    conn.commit()


def delete_country_staff(country):
    conn = get_conn()
    conn.execute("DELETE FROM country_staff WHERE country = ?", (country,))
    conn.commit()


# ============================================================
# 字典表 CRUD
# ============================================================

def get_dict_items(category):
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT id, category, name, sort_order, created_at, updated_at FROM dict WHERE category = ? ORDER BY sort_order, id", (category,))
    return [dict(row) for row in c.fetchall()]


def get_all_dict_categories():
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT DISTINCT category FROM dict ORDER BY category")
    return [row["category"] for row in c.fetchall()]


def add_dict_item(category, name, sort_order=0):
    conn = get_conn()
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    c = conn.cursor()
    try:
        c.execute("INSERT INTO dict (category, name, sort_order, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
                  (category, name, sort_order, now_str, now_str))
        conn.commit()
        return c.lastrowid
    except sqlite3.IntegrityError:
        raise ValueError(f"'{name}' 在 '{category}' 中已存在")


def update_dict_item(dict_id, name=None, sort_order=None):
    conn = get_conn()
    sets = []
    vals = []
    if name is not None:
        sets.append("name = ?")
        vals.append(name)
    if sort_order is not None:
        sets.append("sort_order = ?")
        vals.append(sort_order)
    if sets:
        sets.append("updated_at = ?")
        vals.append(datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        vals.append(dict_id)
        conn.execute("UPDATE dict SET {} WHERE id = ?".format(", ".join(sets)), vals)
        conn.commit()


def delete_dict_item(dict_id):
    conn = get_conn()
    conn.execute("DELETE FROM dict WHERE id = ?", (dict_id,))
    conn.commit()


# ============================================================
# 询盘记录 CRUD
# ============================================================

def next_inquiry_no(inquiry_time=None):
    conn = get_conn()
    c = conn.cursor()
    # 优先使用邮件时间，没有则用当前时间
    if inquiry_time:
        try:
            dt = datetime.strptime(inquiry_time, "%Y-%m-%d %H:%M:%S")
            today_short = dt.strftime("%y%m%d")
        except ValueError:
            today_short = datetime.now().strftime("%y%m%d")
    else:
        today_short = datetime.now().strftime("%y%m%d")
    prefix = "A" + today_short
    c.execute("SELECT inquiry_no FROM inquiries WHERE inquiry_no LIKE ? ORDER BY inquiry_no DESC LIMIT 1",
              (prefix + "%",))
    row = c.fetchone()
    max_seq = 0
    if row:
        try:
            max_seq = int(row["inquiry_no"][len(prefix):])
        except ValueError:
            pass
    return "{}{:02d}".format(prefix, max_seq + 1)


def add_inquiry(data):
    conn = get_conn()
    c = conn.cursor()
    inquiry_time = data.get("inquiry_time", "")
    inquiry_no = data.get("inquiry_no") or next_inquiry_no(inquiry_time or None)
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    # 询盘月份基于邮件时间
    if inquiry_time:
        try:
            month_str = datetime.strptime(inquiry_time, "%Y-%m-%d %H:%M:%S").strftime("%Y-%m")
        except ValueError:
            month_str = datetime.now().strftime("%Y-%m")
    else:
        month_str = datetime.now().strftime("%Y-%m")

    c.execute("""
        INSERT INTO inquiries (
            inquiry_no, is_spam, spam_reason, staff, staff_email, region,
            customer_name, company_name, info_source, channel,
            phone, email, other_contact, order_no, sale_order_no,
            continent, country, visitor_need, raw_need,
            product_category, email_subject, sender, remark,
            inquiry_month, inquiry_time, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        inquiry_no,
        1 if data.get("is_spam") else 0,
        data.get("spam_reason", ""),
        data.get("staff", ""),
        data.get("staff_email", ""),
        data.get("region", ""),
        data.get("customer_name", ""),
        data.get("company_name", ""),
        data.get("info_source", config.DEFAULT_SETTINGS["fixed_source"]),
        data.get("channel", config.DEFAULT_SETTINGS["fixed_channel"]),
        data.get("phone", ""),
        data.get("email", ""),
        data.get("other_contact", ""),
        data.get("order_no", ""),
        data.get("sale_order_no", ""),
        data.get("continent", ""),
        data.get("country", ""),
        data.get("visitor_need", ""),
        data.get("raw_need", ""),
        data.get("product_category", ""),
        data.get("email_subject", ""),
        data.get("sender", ""),
        data.get("remark", ""),
        month_str,
        inquiry_time,
        now_str,
        now_str,
    ))
    conn.commit()
    record_id = c.lastrowid
    return record_id, inquiry_no


def update_inquiry(record_id, data):
    conn = get_conn()
    sets = []
    vals = []
    field_map = {
        "staff": "staff", "staff_email": "staff_email", "region": "region",
        "customer_name": "customer_name", "company_name": "company_name",
        "phone": "phone", "email": "email", "other_contact": "other_contact",
        "continent": "continent", "country": "country",
        "visitor_need": "visitor_need", "raw_need": "raw_need",
        "product_category": "product_category", "remark": "remark",
        "order_no": "order_no", "sale_order_no": "sale_order_no",
        "email_subject": "email_subject", "sender": "sender",
        "is_spam": "is_spam", "spam_reason": "spam_reason",
        "inquiry_time": "inquiry_time",
    }
    for k, col in field_map.items():
        if k in data:
            sets.append("{} = ?".format(col))
            vals.append(data[k])
    # 如果更新了 inquiry_time，同步更新 inquiry_month
    if "inquiry_time" in data and data["inquiry_time"]:
        try:
            month_str = datetime.strptime(data["inquiry_time"], "%Y-%m-%d %H:%M:%S").strftime("%Y-%m")
            sets.append("inquiry_month = ?")
            vals.append(month_str)
        except ValueError:
            pass
    if sets:
        sets.append("updated_at = ?")
        vals.append(datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        vals.append(record_id)
        conn.execute("UPDATE inquiries SET {} WHERE id = ?".format(", ".join(sets)), vals)
        conn.commit()


def get_all_inquiries():
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT * FROM inquiries ORDER BY id DESC")
    rows = c.fetchall()
    return [dict(row) for row in rows]


def get_inquiry(record_id):
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT * FROM inquiries WHERE id = ?", (record_id,))
    row = c.fetchone()
    return dict(row) if row else None


def delete_inquiry(record_id):
    conn = get_conn()
    conn.execute("DELETE FROM inquiries WHERE id = ?", (record_id,))
    conn.commit()


def export_to_excel(filepath, records=None):
    import openpyxl
    from openpyxl.styles import Font, Alignment, Border, Side

    if records is None:
        records = get_all_inquiries()
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "询盘登记"

    headers = [
        "业务员", "业务员邮箱", "询盘编号", "大区", "销售订单编号", "客户名字", "公司名字",
        "信息来源", "渠道", "联系方式", "Email", "其他联系方式", "订单号",
        "大洲", "国家", "访客需求", "客户需求原文", "产品需求类别",
        "询盘月份", "邮件时间", "登记时间", "邮件主题", "发件人"
    ]
    db_to_excel = {
        "staff": "业务员", "staff_email": "业务员邮箱",
        "inquiry_no": "询盘编号", "region": "大区",
        "sale_order_no": "销售订单编号", "customer_name": "客户名字",
        "company_name": "公司名字", "info_source": "信息来源",
        "channel": "渠道", "phone": "联系方式", "email": "Email",
        "other_contact": "其他联系方式", "order_no": "订单号",
        "continent": "大洲", "country": "国家", "visitor_need": "访客需求",
        "raw_need": "客户需求原文", "product_category": "产品需求类别",
        "inquiry_month": "询盘月份", "inquiry_time": "邮件时间", "created_at": "登记时间",
        "email_subject": "邮件主题", "sender": "发件人",
    }

    header_fill = openpyxl.styles.PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
    header_font = Font(name="微软雅黑", bold=True, size=11, color="FFFFFF")
    data_font = Font(name="微软雅黑", size=9)
    data_align = Alignment(vertical="top", wrap_text=True)
    thin_border = Border(
        left=Side(style="thin"), right=Side(style="thin"),
        top=Side(style="thin"), bottom=Side(style="thin")
    )

    for col_idx, h in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col_idx, value=h)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = thin_border

    for row_idx, rec in enumerate(records, 2):
        for db_col, excel_col in db_to_excel.items():
            if excel_col in headers:
                col_idx = headers.index(excel_col) + 1
                val = str(rec.get(db_col, "") or "")
                cell = ws.cell(row=row_idx, column=col_idx, value=val)
                cell.font = data_font
                cell.alignment = data_align
                cell.border = thin_border

    col_widths = [10, 24, 14, 8, 16, 14, 20, 10, 10, 16, 28, 16, 14, 10, 12, 30, 40, 16, 10, 20, 20, 20, 16]
    for i, w in enumerate(col_widths, 1):
        ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width = w

    ws.auto_filter.ref = ws.dimensions
    ws.freeze_panes = "A2"
    wb.save(filepath)
    return len(records)


def export_records_to_excel(records, filepath):
    """导出指定记录列表为 Excel（与 export_to_excel 格式一致）"""
    export_to_excel(filepath, records=records)


# ============================================================
# 用户管理
# ============================================================

def get_user_by_username(username):
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT * FROM users WHERE username = ?", (username,))
    row = c.fetchone()
    return dict(row) if row else None


def verify_password(plain_password, password_hash):
    try:
        import bcrypt
        return bcrypt.checkpw(plain_password.encode(), password_hash.encode())
    except ImportError:
        import hashlib
        return hashlib.sha256(plain_password.encode()).hexdigest() == password_hash


def get_all_users():
    """获取所有用户列表"""
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT id, username, display_name, role, channel, info_source, created_at, updated_at FROM users ORDER BY id")
    return [dict(row) for row in c.fetchall()]


def create_user(username, password_hash, display_name, role, channel="", info_source=""):
    """创建新用户"""
    conn = get_conn()
    c = conn.cursor()
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    c.execute("""
        INSERT INTO users (username, password_hash, display_name, role, channel, info_source, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (username, password_hash, display_name, role, channel, info_source, now_str, now_str))
    conn.commit()
    return c.lastrowid


def update_user(user_id, display_name=None, role=None, channel=None, info_source=None, password_hash=None):
    """更新用户信息"""
    conn = get_conn()
    sets = []
    vals = []
    if display_name is not None:
        sets.append("display_name = ?")
        vals.append(display_name)
    if role is not None:
        sets.append("role = ?")
        vals.append(role)
    if channel is not None:
        sets.append("channel = ?")
        vals.append(channel)
    if info_source is not None:
        sets.append("info_source = ?")
        vals.append(info_source)
    if password_hash is not None:
        sets.append("password_hash = ?")
        vals.append(password_hash)
    if sets:
        sets.append("updated_at = ?")
        vals.append(datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        vals.append(user_id)
        conn.execute("UPDATE users SET {} WHERE id = ?".format(", ".join(sets)), vals)
        conn.commit()


def delete_user(user_id):
    """删除用户（不能删除自己）"""
    conn = get_conn()
    conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
    conn.commit()
