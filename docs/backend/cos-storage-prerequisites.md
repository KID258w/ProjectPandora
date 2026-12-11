# COS 对象存储接入与服务器配置

更新时间：2026-12-04

## 当前状态

- COS 桶位于 `ap-beijing`，Pandora 专用 CAM 子账号、开发环境密钥和 COS Python SDK 已完成配置。
- 本地已用 COS 凭据验证 PUT、HEAD、GET；测试对象保留在桶内：`pandora-smoke-test/cos-connectivity-20261203T052404Z-8771cd68.txt`。
- 桶 CORS 已包含 `http://localhost:5173`、`http://127.0.0.1:5173` 和 `https://pandora.xinphotoshare.click`，并允许 PUT、GET、HEAD、DELETE；Allow-Headers 为 `*`，Expose-Headers 包含 ETag、Content-Length、x-cos-request-id。
- 附件业务代码已接入 Web、Android 和后端。代码会通过环境变量读取 COS 凭据，数据库存元数据；附件正文保持私有并直传 COS。真实浏览器、Android 手机和生产桶联调尚未执行。
- `backend/db.sqlite3` 本地没有旧公司事项附件行，仓库内也没有 `backend/media/`；生产服务器数据尚未检查。部署命令会保守迁移服务器上的旧行和文件。

CORS 只决定浏览器能否跨来源调用 COS，不提供认证或授权。Android 原生网络请求和后端 Python SDK 不依赖浏览器 CORS。文件删除由后端签名 SDK 执行；Web 直传只需要 PUT。当前桶规则可以继续用于联调。

## 上传和下载方式

1. Web/App 通过认证 API 申请一个文件的上传意向。后端校验用途、文件名、类型、大小和业务权限，生成随机对象键并返回短时 PUT 地址。
2. Web/App 直接把文件传到私有 COS。浏览器必须发送意向响应中返回的 `Content-Type` 请求头。
3. 客户端调用完成接口；后端对 COS 对象执行 HEAD，校验实际字节数和 Content-Type。
4. 创建或更新事项/任务、提交任务成果时，客户端一并提交 `attachment_ids`。后端校验归属和业务用途后保存关联。
5. 详情只返回文件名、类型、大小和附件 ID。用户点下载时，后端重新检查业务权限并签发五分钟有效的 GET 地址。

员工合同上传使用 `business-attachments/employee-contracts/` 下的私有对象。浏览器 PUT 需携带签发响应中的 `Content-Type` 和 `x-cos-forbid-overwrite`。按[腾讯云 PUT Object 说明](https://www-sg.tencentcloud.com/document/product/436/7749)，后一个头在开启版本控制的桶中不生效。合同桶需保持私有且未启用版本控制。移除关联后，旧文件不再签发访问地址。若旧文件的 PUT 地址仍有效，清理在该地址过期后删除对象，以免地址被重用时重建旧文件。用隔离的测试配置完成 PUT、HEAD、预览、下载和清理联调后再发布。

目前限制为每个附件组最多 10 个文件、单文件最多 10 MiB；类型为 PDF、PNG、JPEG、TXT、DOC、DOCX、XLS、XLSX。未关联文件超过 24 小时后由清理命令删除。具体接口和响应见 [API 设计文档的 COS 业务附件章节](api-design.md#51-cos-业务附件已实现)。

## 服务器配置与首次部署

生产服务器与开发电脑各自使用独立环境配置。服务器 COS 凭据放在 Jenkins 部署使用的 `/opt/pandora/shared/.env`，不要写入仓库、Web 的 `.env`、Android 配置或命令行参数。至少配置：

```dotenv
COS_SECRET_ID=服务器使用的CAM子账号SecretId
COS_SECRET_KEY=服务器使用的CAM子账号SecretKey
COS_REGION=ap-beijing
COS_BUCKET=控制台显示的完整存储桶名称
```

其中 `COS_BUCKET` 填控制台完整桶名（包括名称后的 APPID 后缀），`COS_REGION` 与桶所在地域一致。部署账号需要在该桶对象范围内拥有 `PutObject`、`GetObject`、`HeadObject`、`DeleteObject`；对象保持私有。不要给浏览器或 App 配置这组长期密钥。

首次部署前按以下顺序处理：

1. 在服务器安全地编辑 `/opt/pandora/shared/.env`，确认上述四项存在。保留现有 `DJANGO_SECRET_KEY`、`DJANGO_DEBUG=False`、`IDENTITY_NUMBER_ENCRYPTION_KEY` 和数据库配置，不要覆盖整份文件。
2. 检查桶的 CORS 来源包含实际 Web 域名 `https://pandora.xinphotoshare.click`，允许 PUT，Allow-Headers 至少允许 `Content-Type`。不要为浏览器开放 CAM 密钥；删除仍由后端执行。
3. 按 [`Jenkins 部署文档`](../cicd/jenkins-deploy.md)把数据库/媒体备份、`migrate` 和 `migrate_legacy_company_item_attachments` 步骤同步到服务器的 `/opt/pandora/deploy.sh`，再部署代码。该脚本是服务器外部运维文件，更新仓库文档不会自动修改线上脚本。部署时应先备份数据库及 `/var/lib/pandora/media`；若服务器没有旧附件，迁移命令会提示无需迁移；若有记录，会把旧文件复制到 COS 并用 HEAD 校验。只有服务健康检查通过后，才执行 `--prune-local` 清理已迁移的本地副本。
4. 首次验证时在 Web 新建一条草稿并附加一个小文件，保存后确认详情返回附件元数据；在 App 打开已发布事项或任务详情下载该文件。另验证任务创建和成果提交的附件关联。确认可下载后再开放给实际员工使用。
5. 配置定时清理。建议每小时执行一次；可在服务器 crontab 加入下面一行（本部署的 `prod_settings`、虚拟环境和路径与 Jenkins 部署文档一致）：

```cron
15 * * * * cd /opt/pandora/app/backend && PYTHONPATH=/opt/pandora:/opt/pandora/app/backend DJANGO_SETTINGS_MODULE=prod_settings /opt/pandora/venv/bin/python manage.py cleanup_business_attachments --limit 500 >> /var/log/pandora-attachment-cleanup.log 2>&1
```

`cleanup_business_attachments` 会删除过期未关联对象，并重试已进入删除队列的对象；失败记录留在数据库中等待下次执行。检查日志确认成功后，再定期观察失败数和 COS 账单。

如果生产服务健康检查失败，部署脚本会回滚代码，且本地媒体副本尚未清理。修复问题并重新部署即可重试迁移。若 COS 返回 403，检查 CAM 子账号的桶资源范围、地域、桶名和服务端 `.env`；若浏览器 PUT 报 CORS 错误，检查浏览器 Origin、PUT 方法和 `Content-Type` Allow-Headers。

## 环境变量说明

`backend/.env.example` 提供变量模板。代码默认上传签名有效期 15 分钟、下载签名有效期 5 分钟、未关联附件保留 24 小时。开发/生产环境都可用以下变量覆盖限制；日常部署无需额外设置：

```dotenv
COS_UPLOAD_URL_TTL_SECONDS=900
COS_DOWNLOAD_URL_TTL_SECONDS=300
BUSINESS_ATTACHMENT_MAX_BYTES=10485760
BUSINESS_ATTACHMENT_ORPHAN_TTL_HOURS=24
```

COS Bucket CORS 规则和后端 Web API 的 `CORS_ALLOWED_ORIGINS` 是两套不同配置：前者供浏览器直连 COS，后者供浏览器访问 Pandora API。

## 相关文档

- [API 设计与 Swagger 契约](api-design.md)
- [附件数据库设计](database-design.md#issue-22--业务附件数据模型)
- [OpenSpec 附件功能设计](../../openspec/changes/business-file-attachments/design.md)
- [Jenkins 部署脚本与回滚流程](../cicd/jenkins-deploy.md)
