# AI 助手后端（DeepSeek）部署与配置说明

> 关联：Issue #65、OpenSpec `ai-work-assistant`、[需求 06](../requirements/06-ai-map-and-assistant.md)、
> [API 设计 §3.6 / §4.8](api-design.md)、[数据库设计 §3.6](database-design.md)
> 实现：`backend/apps/ai`（迁移 `ai.0001_initial`）

## 1. 组件与职责

| 组件 | 职责 |
|---|---|
| Android App | 对话列表、聊天界面、附件选择与上传、流式显示、停止/复制/重新生成 |
| Pandora 后端（`apps/ai`） | 对话/消息/附件/同意记录持久化、用户隔离、COS 短时签名、DeepSeek 服务端代理、SSE 流式响应 |
| 私有 COS | 保存附件原件（`ai-attachments/<uuid>`），是 Pandora 侧唯一副本 |
| DeepSeek | `/chat/completions` 生成回答、`/files` 解析附件文件；不接触 Pandora 业务数据 |

后端只把**当前对话的历史消息**与**本条消息的附件**发给 DeepSeek。代码中不存在对任务、日志、组织或员工数据的查询。

## 2. 服务端环境变量

写入服务器 `/opt/pandora/shared/.env`（`deploy.sh` 会把它软链成 `backend/.env`），**不要提交仓库**：

```ini
# DeepSeek 服务端凭证（只在后端进程内使用，绝不下发 App 或 Web）
DEEPSEEK_API_BASE_URL=https://api.deepseek.com
DEEPSEEK_API_KEY=sk-xxxxxxxxxxxxxxxxxxxxxxxx
DEEPSEEK_CHAT_MODEL=deepseek-chat
DEEPSEEK_TITLE_MODEL=deepseek-chat
# 引用 Files API 文件块必须使用支持文件的模型
DEEPSEEK_FILE_MODEL=deepseek-flash
# 文档类（PDF/Word/PPT）上传 purpose：text_recognition 或 rich_layout_recognition
DEEPSEEK_DOCUMENT_PURPOSE=text_recognition
DEEPSEEK_TIMEOUT_SECONDS=120
DEEPSEEK_CONNECT_TIMEOUT_SECONDS=10
DEEPSEEK_MAX_RETRIES=1
DEEPSEEK_FILE_TTL_SECONDS=172800

# AI 限制
AI_CONSENT_POLICY_VERSION=1.0
AI_MESSAGE_MAX_CHARS=8000
AI_ATTACHMENTS_PER_MESSAGE=5
AI_ATTACHMENT_MAX_BYTES=20971520
AI_ATTACHMENT_ORPHAN_TTL_HOURS=24
AI_CONTEXT_MAX_MESSAGES=40
AI_CONTEXT_MAX_CHARS=24000
AI_TITLE_MAX_CHARS=30
```

私有 COS 复用既有 `COS_SECRET_ID` / `COS_SECRET_KEY` / `COS_REGION` / `COS_BUCKET`，无需为 AI 另开凭据。桶必须保持**私有读**，客户端仅通过后端签发的短时 PUT/GET 访问。若要让 Android 直接 PUT，需确认桶 CORS 允许生产域名与 `Content-Type`（原生网络请求不受浏览器 CORS 限制）。

缺 `DEEPSEEK_API_KEY` 时不会崩溃：`GET /api/v1/app/ai/consent/` 与对话接口照常工作，发送消息会返回可重试的 `503`/错误事件（`ai_service_not_configured`）。

### 2.1 与 DeepSeek 官方接口的对应关系（按 2026 版文档核实）

| 环节 | 实现 |
|---|---|
| 上传 | `POST /files`（multipart）：`purpose` + `expires_after[anchor]=created_at` + `expires_after[seconds]`，`purpose` 必须排在 `file` 之前（requests 先编码 data 再编码 files） |
| purpose | 图片 / TXT / XLS(X) → `user_data`；PDF / Word / PowerPoint → `text_recognition`（图文混排可改 `rich_layout_recognition`）。对文档用 `user_data` 会被官方 400 拒绝 |
| 有效期 | 官方允许 3600–2592000 秒，**不传即永久保留**；本项目强制传 48 小时并做上下界夹取 |
| 对话引用 | 消息 content 使用内容块 `{"type":"text",...}` + `{"type":"file","file_id":"file-api-…"}`，并把模型切换为 `DEEPSEEK_FILE_MODEL`（`deepseek-flash`） |
| 解析结果 | 服务商在上传时就完成解析，**没有**“下载解析文本”的接口，因此后端不缓存解析内容，只保存 `file_id` 与 `expires_at` |
| 过期/失效 | `expires_at` 到期前主动重传；请求被拒（400/404 且错误信息含 file）时清空引用、从 COS 重传并自动重试一次 |
| 删除 | 删除对话或附件清理时调用 `DELETE /files/{file_id}`（尽力而为，失败只记日志） |

## 3. 部署与重启（生产）

```bash
# 1) 更新 .env（追加第 2 节的变量）
vi /opt/pandora/shared/.env

# 2) 拉取代码并部署（deploy.sh 会安装依赖、迁移、构建前端、重启后端）
/opt/pandora/deploy.sh main

# 3) 只改了 .env 时，必须重启后端（load_dotenv 只在进程启动时读取一次）
systemctl restart pandora-backend

# 4) 验证
curl -s https://pandora.xinphotoshare.click/api/health/
curl -s -o /dev/null -w '%{http_code}\n' https://pandora.xinphotoshare.click/api/v1/app/ai/consent/   # 401 表示路由就绪
```

`requests` 已加入 `backend/requirements.txt`（DeepSeek 的 HTTP 调用）。

## 4. 依赖的外部服务限制

- **SSE 流式响应**：接口返回 `text/event-stream` 并带 `X-Accel-Buffering: no`。如果前面还有其它代理层，必须关闭该层的响应缓冲，否则 App 收不到增量。
- **Gunicorn 超时**：当前 systemd 单元为 `--timeout 60`。流式响应持续写入，正常不会触发；若后续把单次回答时长放到 60s 以上，需要同步调大 `--timeout`。
- **Worker 占用**：`sync` worker 在流式回答期间一直被占用。并发用户变多时优先增加 `--workers` 或改用异步 worker，而不是压缩超时。

## 5. 定时清理

未关联附件与删除失败对象的清理命令（幂等，可重复执行）：

```bash
cd /opt/pandora/app/backend
PYTHONPATH=/opt/pandora:/opt/pandora/app/backend DJANGO_SETTINGS_MODULE=prod_settings \
  /opt/pandora/venv/bin/python manage.py cleanup_ai_attachments --limit 200
```

建议加入 root 的 crontab（每小时一次）：

```cron
17 * * * * cd /opt/pandora/app/backend && PYTHONPATH=/opt/pandora:/opt/pandora/app/backend DJANGO_SETTINGS_MODULE=prod_settings /opt/pandora/venv/bin/python manage.py cleanup_ai_attachments --limit 200 >> /var/log/pandora-ai-cleanup.log 2>&1
```

## 6. 数据处理说明（App 首用弹窗文案）

首次调用 AI 前，App 必须展示并取得用户明确同意；服务端通过 `POST /api/v1/app/ai/consent/` 记录版本号。建议文案：

> **使用 AI 助手前的数据处理说明**
>
> 你在 AI 助手中发送的文字，以及你选择上传的图片、PDF、Word、Excel、PowerPoint 和 TXT 文件，
> 会通过 Pandora 后端发送给 DeepSeek（深度求索）用于生成回答，文件也会交由 DeepSeek 解析处理。
>
> - 只有你自己能看到你的对话和附件；系统管理员、部门经理和其他同事都没有查看入口。
> - 原件保存在公司私有云存储；删除对话后，附件会进入清理流程。
> - AI 助手**不会**读取或修改 Pandora 中的任务、日志、组织架构和员工资料。
> - 我们上传给 DeepSeek 的文件会显式设置 48 小时有效期，到期由服务商自动删除；删除对话时我们也会主动调用删除接口。
> - 但对话请求本身的内容，DeepSeek 开放平台协议并未明确承诺“不用于训练”或“多久删除”，Pandora 无法控制服务商侧的留存与处理。
> - 请勿上传与工作无关的敏感个人信息。
>
> 点击「同意并继续」表示你已阅读并同意上述说明。

版本变更时修改 `AI_CONSENT_POLICY_VERSION`，用户需要重新确认。

## 7. 自检与联调

```bash
cd /opt/pandora/app/backend
# 单模块测试（不产生外部调用，DeepSeek/COS 全部 mock）
PYTHONPATH=/opt/pandora:/opt/pandora/app/backend DJANGO_SETTINGS_MODULE=prod_settings \
  /opt/pandora/venv/bin/python manage.py test apps.ai
```

接口与事件的完整契约见 [api-design.md §4.8](api-design.md)，Swagger 见 `https://pandora.xinphotoshare.click/api/docs/`（`AI 助手` 分组）。

## 8. 服务商侧保留策略核实结果（2026-12 查阅官方文档）

| 项 | 结论 | 依据 |
|---|---|---|
| 上传文件有效期 | 由调用方通过 `expires_after` 指定，范围 1 小时–30 天；**不传即永久保留** | [Files API](https://api-docs.deepseek.com/zh-cn/guides/files_api/) |
| 本项目策略 | 强制 48 小时，并在需要时从 COS 原件重新上传；删除对话时尽力调用 `DELETE /files/{id}` | 代码 `apps/ai/services/deepseek.py` |
| 对话请求内容（prompt/回答） | 开放平台协议未给出明确保留期限，也未承诺不用于训练；属**未披露** | [开放平台服务协议](https://cdn.deepseek.com/policies/zh-CN/deepseek-open-platform-terms-of-service.html)、[开放平台隐私政策](https://cdn.deepseek.com/policies/zh-CN/deepseek-open-platform-privacy-policy.html) |
| 解析结果/原文下载 | 官方明确“上传的原始文件和解析结果都不支持下载” | Files API 指南 |

结论：文件侧可控（显式有效期 + 主动删除），请求内容侧不可控，必须在数据处理说明中如实告知（第 6 节文案已写入）。若公司要求更严格，可考虑改用私有化/境内合规模型，这属于产品决策。

仍需业务确认：DeepSeek 套餐额度与限流；真实长对话下 `AI_CONTEXT_MAX_MESSAGES` / `AI_CONTEXT_MAX_CHARS` 的表现。
