"""Excel 导出路由"""
from fastapi import APIRouter, HTTPException, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from typing import Optional
import database
import io

router = APIRouter(prefix="/api/export", tags=["export"])


class ExportRequest(BaseModel):
    ids: Optional[list[int]] = None


@router.post("/excel")
async def export_excel(
    body: ExportRequest = ExportRequest(),
    user: dict = Depends(lambda: None),  # 保留认证扩展能力
):
    """导出询盘记录为 Excel 文件。传 ids 则导出选中记录，不传则导出全部。"""
    import tempfile
    import os
    from datetime import datetime

    try:
        filepath = tempfile.mktemp(suffix=".xlsx")

        if body.ids:
            # 导出选中记录
            conn = database.get_conn()
            placeholders = ",".join(["?"] * len(body.ids))
            rows = conn.execute(
                f"SELECT * FROM inquiries WHERE id IN ({placeholders}) ORDER BY created_at DESC",
                body.ids,
            ).fetchall()
            records = [dict(row) for row in rows]
            database.export_records_to_excel(records, filepath)
        else:
            # 导出全部
            database.export_to_excel(filepath)

        with open(filepath, "rb") as f:
            buffer = io.BytesIO(f.read())

        if os.path.exists(filepath):
            os.unlink(filepath)

        buffer.seek(0)
        filename = f"inquiry_export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"

        return StreamingResponse(
            buffer,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f"attachment; filename={filename}"},
        )
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="没有可导出的数据")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"导出失败: {str(e)}")
