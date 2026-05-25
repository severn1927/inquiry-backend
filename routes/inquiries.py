"""询盘 CRUD 路由"""
from fastapi import APIRouter, HTTPException, Depends, Query
from pydantic import BaseModel
import database
from routes.auth import get_current_user

router = APIRouter(prefix="/api/inquiries", tags=["inquiries"])


class InquiryCreate(BaseModel):
    customer_name: str = ""
    company_name: str = ""
    email: str = ""
    phone: str = ""
    other_contact: str = ""
    continent: str = ""
    country: str = ""
    region: str = ""
    visitor_need: str = ""
    raw_need: str = ""
    product_category: str = ""
    email_subject: str = ""
    sender: str = ""
    staff: str = ""
    staff_email: str = ""
    is_spam: bool = False
    spam_reason: str = ""
    remark: str = ""
    inquiry_time: str = ""


class InquiryUpdate(BaseModel):
    customer_name: str | None = None
    company_name: str | None = None
    email: str | None = None
    phone: str | None = None
    other_contact: str | None = None
    continent: str | None = None
    country: str | None = None
    region: str | None = None
    visitor_need: str | None = None
    raw_need: str | None = None
    product_category: str | None = None
    email_subject: str | None = None
    sender: str | None = None
    staff: str | None = None
    staff_email: str | None = None
    is_spam: bool | None = None
    spam_reason: str | None = None
    remark: str | None = None
    inquiry_time: str | None = None
    order_no: str | None = None
    sale_order_no: str | None = None


class BatchDeleteRequest(BaseModel):
    ids: list[int]


@router.get("")
async def list_inquiries(
    keyword: str = "",
    region: str = "",
    staff: str = "",
    is_spam: str = "",
    start_date: str = "",
    end_date: str = "",
    page: int = 1,
    page_size: int = 20,
    user: dict = Depends(get_current_user),
):
    """获取询盘列表（分页、搜索、筛选）"""
    conn = database.get_conn()
    conditions = []
    params = []

    if keyword:
        conditions.append(
            "(customer_name LIKE ? OR company_name LIKE ? OR email LIKE ? OR visitor_need LIKE ? OR inquiry_no LIKE ?)"
        )
        kw = f"%{keyword}%"
        params.extend([kw, kw, kw, kw, kw])

    if region:
        conditions.append("region = ?")
        params.append(region)

    if staff:
        conditions.append("staff LIKE ?")
        params.append(f"%{staff}%")

    if is_spam:
        conditions.append("is_spam = ?")
        params.append(is_spam == "true")

    if start_date:
        conditions.append("created_at >= ?")
        params.append(start_date)

    if end_date:
        conditions.append("created_at <= ?")
        params.append(end_date + " 23:59:59")

    where = " AND ".join(conditions) if conditions else "1=1"

    # Count
    count_sql = f"SELECT COUNT(*) FROM inquiries WHERE {where}"
    total = conn.execute(count_sql, params).fetchone()[0]

    # Pagination
    offset = (page - 1) * page_size
    query_sql = f"""
        SELECT * FROM inquiries WHERE {where}
        ORDER BY created_at DESC
        LIMIT ? OFFSET ?
    """
    rows = conn.execute(query_sql, params + [page_size, offset]).fetchall()

    items = [dict(row) for row in rows]

    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.get("/{inquiry_id}")
async def get_inquiry(inquiry_id: int, user: dict = Depends(get_current_user)):
    """获取单条询盘详情"""
    conn = database.get_conn()
    row = conn.execute("SELECT * FROM inquiries WHERE id = ?", (inquiry_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="记录不存在")
    return dict(row)


@router.post("")
async def create_inquiry(data: InquiryCreate, user: dict = Depends(get_current_user)):
    """创建询盘记录"""
    try:
        record_id, inquiry_no = database.add_inquiry(data.model_dump())
        conn = database.get_conn()
        row = conn.execute("SELECT * FROM inquiries WHERE id = ?", (record_id,)).fetchone()
        return dict(row) if row else {"id": record_id, "message": "创建成功"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"创建失败: {str(e)}")


@router.put("/{inquiry_id}")
async def update_inquiry(inquiry_id: int, data: InquiryUpdate, user: dict = Depends(get_current_user)):
    """更新询盘记录（仅更新传入的字段）"""
    try:
        update_data = {k: v for k, v in data.model_dump().items() if v is not None}
        database.update_inquiry(inquiry_id, update_data)
        conn = database.get_conn()
        row = conn.execute("SELECT * FROM inquiries WHERE id = ?", (inquiry_id,)).fetchone()
        return dict(row) if row else {"id": inquiry_id, "message": "更新成功"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"更新失败: {str(e)}")


@router.delete("/{inquiry_id}")
async def delete_inquiry(inquiry_id: int, user: dict = Depends(get_current_user)):
    """删除单条询盘"""
    try:
        database.delete_inquiry(inquiry_id)
        return {"message": "删除成功"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"删除失败: {str(e)}")


@router.post("/batch-delete")
async def batch_delete(req: BatchDeleteRequest, user: dict = Depends(get_current_user)):
    """批量删除询盘"""
    conn = database.get_conn()
    try:
        placeholders = ",".join(["?"] * len(req.ids))
        conn.execute(f"DELETE FROM inquiries WHERE id IN ({placeholders})", req.ids)
        conn.commit()
        return {"message": f"成功删除 {len(req.ids)} 条记录"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"批量删除失败: {str(e)}")
