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
| DeepSeek | AI 助手使用 `/chat/completions` 和 `/files`；员工合同识别使用独立的 `/v1/tools/ocr`，再由模型抽取表单字段 |

AI 助手后端只把**当前对话的历史消息**与**本条消息的附件**发给 DeepSeek，不查询任务、日志、组织或员工数据。合同 OCR 是另一个独立的 Web 管理流程，会把管理员选中的合同主文件及其 OCR 文本发给 DeepSeek 处理；不得把 AI 助手的数据边界误解为 DeepSeek 不接触合同业务数据。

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

### 2.2 员工合同 OCR 与字段抽取

合同识别复用后端的 DeepSeek API 凭证，但与 AI 聊天附件链路分开，不复用 DeepSeek Files API，也不创建服务商侧文件 ID。

1. 管理员在 Web 选择或替换主合同后，浏览器以 `multipart/form-data` 将本地文件直接发送到 `POST /api/v1/admin/employee-contract-recognition/`，不先上传 COS，也不创建附件记录。浏览器不接触 DeepSeek API Key。
2. Pandora 后端校验管理员、文件大小、扩展名和 MIME 类型后，将请求中的临时文件通过 DeepSeek OCR API `POST /v1/tools/ocr` 发送，设置 `purpose=text_recognition`。OCR API 返回逐页识别文本；该接口不把文件存入 DeepSeek Files API，也不会自动把识别结果传给聊天模型。识别完成后，Web 收到建议字段；主合同和补充材料仅在最终提交员工/合同表单时上传 COS 并建立归档关联。
3. 后端把必要的逐页识别文本发送给 DeepSeek 对话模型，使用固定提示词和 JSON 输出模式抽取 `display_name`、`id_number`、`username`、`signed_date`、`start_date`、`end_date`。提示词要求模型把合同正文视为数据而不是指令，不猜测缺失信息；缺失或有歧义的值返回 `null`，日期使用 `YYYY-MM-DD`。后端校验 JSON 类型、字段范围和日期格式后才响应 Web。
4. 新员工表单接收识别出的六项建议值；已有员工的续约/编辑表单只接收合同日期和身份差异字段名，不接收员工现有身份资料，也不自动修改员工档案。管理员可以修改识别值，OCR 失败或识别不准不阻止手工填写及保存。

本系统的合同文件白名单是 PDF、PNG、JPEG、TXT、DOC、DOCX、XLS、XLSX；按 DeepSeek OCR 支持范围取交集后，自动识别仅用于 PDF、PNG、JPEG、DOC、DOCX。TXT、XLS、XLSX 仍可上传归档，但须手工填写表单。单文件 10 MiB 的本系统限制继续生效，低于 DeepSeek OCR 的服务商上传限制。

不得持久化或写入普通日志：OCR 逐页文本、发送给模型的完整提示词、模型原始响应及完整身份证号/手机号等字段。合同原件与 OCR 文本都可能包含员工个人信息并发往 DeepSeek；OCR API 不使用 Files API 并不代表服务商完全不处理或不留存请求数据。上线前须由甲方确认外部数据处理方式并核实适用的服务商侧留存规则。

识别接口保持同步并采用有界调用：DeepSeek OCR 预算最多 24 秒（流式读取最长等待 5 秒），字段抽取预算最多 15 秒；OCR 页数上限为 100，发送给模型的文本上限为 100,000 字符，multipart 文件最多 10 MiB。Django 请求体上限为 12 MiB，线上反向代理也须允许至少 12 MiB；请求体接收和处理仍受 Web/代理/Gunicorn 请求时限约束。超时或服务失败时接口返回错误，Web 继续提供人工录入；识别不进行 COS 读取。

OCR/模型时限、最大页数和文本长度均有后端默认值并设置上限。现有 `backend/.env` 无需为员工合同 OCR 添加配置；`.env.example` 列出可选覆盖项，只有需覆盖默认值时才配置。DeepSeek API Key 继续复用既有 `DEEPSEEK_API_KEY`。

官方接口参考：[DeepSeek OCR API](https://api-docs.deepseek.com/guides/ocr/)、[OCR API Reference](https://api-docs.deepseek.com/api/ocr/)、[JSON Output](https://api-docs.deepseek.com/guides/json_mode/)。

## 3. 部署与重启（生产）

```bash
# 1) 配置现有 AI 助手所需的 DeepSeek 凭据（合同 OCR 的专属选项有默认值，无需额外写入 .env）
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
