# COS 对象存储前置记录

更新时间：2026-12-03

本文记录 COS 云资源、本地开发环境和业务附件方案状态。云端连通性前置已完成；业务范围已经明确，并在 `business-file-attachments` OpenSpec change 中形成待评审方案。该 change 尚未实施，GitHub Issue 按产品负责人此前安排暂不发布，待前置事项统一完成后再发布。

## 已完成的前置工作

- 已创建位于 `ap-beijing` 的 COS 桶，并为 Pandora 专用 CAM 子账号配置限定到该桶对象范围的访问策略。
- 本地 `backend/.env` 已配置 `COS_SECRET_ID`、`COS_SECRET_KEY`、`COS_REGION` 和 `COS_BUCKET`。该文件受 Git 忽略；仓库文档和样例不得记录密钥值。
- `backend/requirements.txt` 已加入 `cos-python-sdk-v5`，`backend/.env.example` 已列出所需变量。新环境可通过 `pip install -r requirements.txt` 安装依赖。
- 使用本地凭据完成了对象上传（PUT）、元数据读取（HEAD）和下载（GET）验证，下载内容与上传内容一致。未执行删除操作。
- 测试对象按要求保留在桶中，控制台对象键为 `pandora-smoke-test/cos-connectivity-20261203T052404Z-8771cd68.txt`。
- 已在桶级别保存 CORS 规则：来源包括 `http://localhost:5173`、`http://127.0.0.1:5173` 和 `https://pandora.xinphotoshare.click`；允许方法含 PUT、GET、HEAD、DELETE；Allow-Headers 为 `*`；Expose-Headers 含 ETag、Content-Length、x-cos-request-id；Max-Age 为 60 秒；Vary 已启用。若 Web 删除始终经由后端处理，可在确认后移除 CORS 的 DELETE 方法。

CORS 用于浏览器 Web 直接访问 COS 的跨来源请求。后端 Python SDK 和原生 Android 网络请求不依赖 CORS；Android 仍需后端提供有时效限制的授权 URL。CORS 规则不代替 CAM 权限或对象签名。

## 当前业务实现状态

- COS SDK 依赖和环境变量模板已准备，但 Pandora 后端尚未使用 SDK，也没有生成 COS 预签名 URL 的业务接口。
- Issue #22 的公司事项附件接口仍通过 `multipart/form-data` 写入本地 `MEDIA_ROOT`；当前 Web 和 App 尚无事项附件操作入口。现有本地接口/模型属于历史技术实现，尚未替换为 COS。
- 业务范围已确定：Web 管理员给事件纪事项添加多个可选附件；App 用户在展开已发布事件时查看和下载；App 用户创建任务时可添加多个可选任务附件；提交任务成果时也可添加多个可选成果附件。附件分别归属事项、任务定义或单次成果提交，显示文件类型图标、名称和下载操作。
- 下载权限跟随事项发布可见性及现有任务/成果详情权限。对象保持私有，后端检查业务权限后才签发短时下载地址；数据库保存元数据和关联，不保存文件二进制或永久 URL。范围不包含日志、个人每日事项、进展动态和 Web 管理员查看任务附件。
- 文件上限暂定每个业务附件组最多 10 个、每个文件最多 10 MiB；类型复用现有 PDF、PNG、JPEG、TXT、DOC、DOCX、XLS、XLSX 白名单；取消表单后未关联文件在 24 小时后清理。接口与数据方案详见 [`business-file-attachments`](../../openspec/changes/business-file-attachments/proposal.md)。
- 当前后端本地附件记录和文件是否存在尚未盘点。COS 改造前应核查；若没有数据则无需搬迁，若有则先决定迁移或保留，不能静默删除。
- 正式部署接入 COS 前，需确认生产环境并将变量安全地加入 Jenkins 共享环境文件 `/opt/pandora/shared/.env`，不得将密钥提交到仓库。

## 后续实施事项

业务范围与附件生命周期已形成文档方案。后续发布统一 GitHub Issue 后，按 OpenSpec tasks 实施；部署前配置生产环境变量、核查本地旧附件、联调真实 Web PUT/GET CORS 及 Android 上传/下载，并确认失败删除的重试和孤儿清理任务可运行。
