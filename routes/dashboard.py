"""仪表盘路由 - 统计数据 + 分析图表"""
from fastapi import APIRouter, Depends, Query
from routes.auth import get_current_user

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("/stats")
async def get_dashboard_stats(user: dict = Depends(get_current_user)):
    """获取仪表盘统计数据"""
    import database
    from datetime import datetime, timedelta

    conn = database.get_conn()
    c = conn.cursor()

    # 总询盘数
    total = c.execute("SELECT COUNT(*) FROM inquiries").fetchone()[0]

    # 有效询盘（非垃圾）
    valid = c.execute("SELECT COUNT(*) FROM inquiries WHERE is_spam = 0").fetchone()[0]

    # 垃圾/无效
    invalid = total - valid

    # 本月
    now = datetime.now()
    month_start = now.strftime("%Y-%m-01")
    month_count = c.execute(
        "SELECT COUNT(*) FROM inquiries WHERE created_at >= ?", (month_start,)
    ).fetchone()[0]

    # 本周
    week_start = (now - timedelta(days=now.weekday())).strftime("%Y-%m-%d")
    week_count = c.execute(
        "SELECT COUNT(*) FROM inquiries WHERE created_at >= ?", (week_start,)
    ).fetchone()[0]

    # 最近10条
    rows = c.execute(
        "SELECT * FROM inquiries ORDER BY id DESC LIMIT 10"
    ).fetchall()
    recent = [dict(row) for row in rows]

    return {
        "total_inquiries": total,
        "valid_count": valid,
        "invalid_count": invalid,
        "spam_count": invalid,
        "this_month_count": month_count,
        "this_week_count": week_count,
        "recent_inquiries": recent,
    }


@router.get("/analytics/overview")
async def get_analytics_overview(
    start_date: str = "",
    end_date: str = "",
    user: dict = Depends(get_current_user),
):
    """获取分析概览数据（大区/大洲/产品/业务员分布）"""
    import database

    conn = database.get_conn()
    c = conn.cursor()

    where = "WHERE is_spam = 0"
    params = []
    if start_date:
        where += " AND created_at >= ?"
        params.append(start_date)
    if end_date:
        where += " AND created_at <= ?"
        params.append(end_date + " 23:59:59")

    # 总数
    total = c.execute(f"SELECT COUNT(*) FROM inquiries {where}", params).fetchone()[0]

    # 大区分布
    rows = c.execute(
        f"SELECT region, COUNT(*) as cnt FROM inquiries {where} AND region != '' GROUP BY region ORDER BY cnt DESC",
        params,
    ).fetchall()
    by_region = [{"name": r["region"], "count": r["cnt"]} for r in rows]

    # 大洲分布
    rows = c.execute(
        f"SELECT continent, COUNT(*) as cnt FROM inquiries {where} AND continent != '' GROUP BY continent ORDER BY cnt DESC",
        params,
    ).fetchall()
    by_continent = [{"name": r["continent"], "count": r["cnt"]} for r in rows]

    # 产品类别
    rows = c.execute(
        f"SELECT product_category, COUNT(*) as cnt FROM inquiries {where} AND product_category != '' GROUP BY product_category ORDER BY cnt DESC",
        params,
    ).fetchall()
    by_product = [{"name": r["product_category"], "count": r["cnt"]} for r in rows]

    # 业务员分布
    rows = c.execute(
        f"SELECT staff, COUNT(*) as cnt FROM inquiries {where} AND staff != '' GROUP BY staff ORDER BY cnt DESC",
        params,
    ).fetchall()
    by_staff = [{"name": r["staff"], "count": r["cnt"]} for r in rows]

    # 渠道分布
    rows = c.execute(
        f"SELECT channel, COUNT(*) as cnt FROM inquiries {where} AND channel != '' GROUP BY channel ORDER BY cnt DESC",
        params,
    ).fetchall()
    by_channel = [{"name": r["channel"], "count": r["cnt"]} for r in rows]

    return {
        "total": total,
        "by_region": by_region,
        "by_continent": by_continent,
        "by_product": by_product,
        "by_staff": by_staff,
        "by_channel": by_channel,
    }


@router.get("/analytics/trend")
async def get_analytics_trend(
    period: str = "monthly",
    start_date: str = "",
    end_date: str = "",
    user: dict = Depends(get_current_user),
):
    """获取询盘趋势数据"""
    import database
    from datetime import datetime, timedelta

    conn = database.get_conn()

    # 确定时间范围
    end_dt = datetime.now()
    if end_date:
        try:
            end_dt = datetime.strptime(end_date, "%Y-%m-%d")
        except ValueError:
            pass

    if period == "daily":
        start_dt = end_dt - timedelta(days=30)
        fmt = "%Y-%m-%d"
    elif period == "weekly":
        start_dt = end_dt - timedelta(weeks=12)
        fmt = "%Y-W%W"
    else:  # monthly
        start_dt = end_dt - timedelta(days=365)
        fmt = "%Y-%m"

    if start_date:
        try:
            start_dt = datetime.strptime(start_date, "%Y-%m-%d")
        except ValueError:
            pass

    rows = conn.execute(
        "SELECT created_at FROM inquiries WHERE is_spam = 0 AND created_at >= ? AND created_at <= ?",
        (start_dt.strftime("%Y-%m-%d"), end_dt.strftime("%Y-%m-%d 23:59:59")),
    ).fetchall()

    # 按时间周期聚合
    buckets = {}
    for row in rows:
        try:
            dt = datetime.strptime(row["created_at"][:19], "%Y-%m-%d %H:%M:%S")
            if period == "daily":
                key = dt.strftime("%Y-%m-%d")
            elif period == "weekly":
                key = dt.strftime("%Y") + "-W" + str(dt.isocalendar()[1]).zfill(2)
            else:
                key = dt.strftime("%Y-%m")
            buckets[key] = buckets.get(key, 0) + 1
        except (ValueError, TypeError):
            pass

    data = [{"period": k, "count": v} for k, v in sorted(buckets.items())]

    return {"period": period, "data": data}
