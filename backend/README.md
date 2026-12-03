# Pandora Backend

Django + Django REST Framework 后端。当前使用 SQLite，暂不配置 MySQL；管理员/业务账号、组织与两端登录、Issue #20 日志/标签及 Issue #21 任务/审批/通知接口已实现。

## 本地运行

建议使用 Python 3.11 或更新版本。Windows PowerShell 示例：

```powershell
cd backend
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
python manage.py migrate
python manage.py runserver
```

访问以下地址检查运行状态：

- 健康检查：<http://127.0.0.1:8000/api/health/>
- Swagger UI：<http://127.0.0.1:8000/api/docs/>
- ReDoc：<http://127.0.0.1:8000/api/redoc/>
- Django Admin：<http://127.0.0.1:8000/admin/>

运行自动化测试：

```powershell
python manage.py test
```

Linux/Docker 生产运行入口预留为 Gunicorn：

```sh
gunicorn config.wsgi:application --bind 0.0.0.0:8000
```

部署前需设置正式 `DJANGO_SECRET_KEY`、关闭 `DJANGO_DEBUG`，并为 SQLite 数据文件配置持久化存储；正式环境再按部署方案切换到 MySQL。

## 当前骨架包含

- SQLite 本地数据库，文件默认为 `backend/db.sqlite3`。
- DRF JSON API 和公开健康检查接口。
- Simple JWT 获取/刷新令牌接口：`POST /api/v1/admin/auth/token/`、`POST /api/v1/admin/auth/token/refresh/`、`POST /api/v1/app/auth/token/`、`POST /api/v1/app/auth/token/refresh/`。
- drf-spectacular OpenAPI、Swagger UI 和 ReDoc 文档。
- 可供后续扩展的自定义用户模型；登录名使用 Django 的 `username`，并已落地 `account_type`、`business_role`、部门/团队/上级关系及账号录入、当前用户、部门/团队接口。契约见 `../docs/backend/account-provisioning.md`。
- App 日志、标签、任务中心、直属上级审批、完成验收、任务定义历史及站内通知接口；请求与权限规则见 `../docs/backend/api-design.md`。
- 公司重要事项管理（草稿/发布/下线/排序/附件）、App 首页四面板聚合、个人十大重点工作。
- 公司事项、任务定义和任务成果附件使用私有 COS；文件由 Web/App 直传，后端保存附件元数据并按业务权限签发短时下载地址。旧版本地公司事项附件字段仅保留给迁移命令；部署前状态与服务器步骤见[对象存储接入指南](../docs/backend/cos-storage-prerequisites.md)。
- Vue 开发服务器默认允许 `localhost:5173` 和 `127.0.0.1:5173` 跨域访问；可通过 `.env` 中的 `CORS_ALLOWED_ORIGINS` 调整。

### 业务附件的 COS 配置

本地或服务器后端需提供 `COS_SECRET_ID`、`COS_SECRET_KEY`、`COS_REGION` 和完整 `COS_BUCKET`。密钥只放在服务端 `.env` 或部署密钥管理中，不能放入 Web/App 配置。COS 桶应保持私有，并按文档为后端 CAM 子账号限制对象读写权限。浏览器直传还需在桶上配置前端来源 CORS。

生产服务器的具体配置、迁移、验证和孤儿清理步骤见[对象存储接入指南](../docs/backend/cos-storage-prerequisites.md)。数据库结构由正常的 `python manage.py migrate` 创建；如果服务器仍有旧版 `MEDIA_ROOT` 公司事项附件，部署流程需先将其复制到 COS，再清理本地副本。

生产环境不要使用默认开发密钥或 `DEBUG=True`。本地 SQLite 文件适合原型开发；将来部署 Docker 时需要配置持久化卷，正式协作环境再切换 MySQL。

