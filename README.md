# INQ V3 - 询盘管理系统后端

客户询盘邮件管理系统 V3 版本后端 API 服务。

## 技术栈

- Python 3.11+
- FastAPI
- Uvicorn
- SQLite
- PyJWT (HS256 认证)
- httpx (DeepSeek AI 调用)
- openpyxl (Excel 导出)

## API 路由

| 路由 | 说明 |
|------|------|
| `POST /api/auth/login` | 登录 |
| `GET /api/auth/me` | 当前用户信息 |
| `GET /api/auth/users` | 用户列表 |
| `POST /api/auth/users` | 创建用户 |
| `PUT /api/auth/users/{id}` | 更新用户 |
| `DELETE /api/auth/users/{id}` | 删除用户 |
| `GET /api/inquiries` | 询盘列表（分页/筛选） |
| `POST /api/inquiries` | 新增询盘 |
| `GET /api/inquiries/{id}` | 询盘详情 |
| `PUT /api/inquiries/{id}` | 更新询盘 |
| `POST /api/inquiries/batch-delete` | 批量删除 |
| `POST /api/export/excel` | 导出 Excel |
| `POST /api/analyze` | AI 分析邮件内容 |
| `GET /api/settings/api` | API 配置 |
| `PUT /api/settings/api` | 更新 API 配置 |
| `GET /api/settings/staff-duty` | 业务员配置+排班 |
| `PUT /api/settings/staff-duty` | 更新业务员配置/排班 |
| `GET /api/schedule` | 排班表 |
| `GET /api/schedule/today` | 今日值班 |
| `GET /api/dashboard/stats` | 仪表盘统计 |
| `GET /api/dashboard/analytics/overview` | 分析概览 |
| `GET /api/dashboard/analytics/trend` | 趋势数据 |

## 业务员分配规则

| 大区 | 分配方式 |
|------|----------|
| 亚太 | 排班轮换（按排班表顺序） |
| 美洲 | 权重随机 |
| 欧非 | 权重随机 |

## 快速开始

```bash
pip install fastapi uvicorn pyjwt python-multipart httpx openpyxl

# 首次启动会自动创建数据库
python main.py
```

默认运行在 `http://localhost:8001`，默认管理员账号 `admin / admin123`。

## 认证

JWT Token (HS256)，登录后在请求头携带：
```
Authorization: Bearer <token>
```

## 环境要求

- Python >= 3.11
- 前端服务运行在 3000 端口，通过 Vite proxy 代理 `/api` 请求
