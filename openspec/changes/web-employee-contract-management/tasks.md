# Tasks

关联 [GitHub Issue #69](https://github.com/KID258w/ProjectPandora/issues/69)。后端分支为 `feature/16-employee-contract-backend`，Web 分支为 `feature/16-employee-contract-web`，PR 目标均为 `dev`。

## 1. 后端数据模型与文件生命周期

- [x] 1.1 新增员工合同记录和合同文件关联模型及迁移；字段、外键、有效日期约束和索引与 `docs/backend/database-design.md` 的需求 10 草案一致，合同记录不提供硬删除。
- [x] 1.2 将 `employee_contract` 接入现有 COS 附件用途校验，支持主文件/补充文件关联、每合同 10 文件及每文件 10 MiB 限制；完成后核对现有事项和任务附件用途未改变。
- [x] 1.3 实现合同文件替换和移除的关联更新与 COS 清理重试；新文件关联成功前保留旧文件，删除失败进入既有 `delete_pending` 流程。

## 2. 管理端 API、权限与审计

- [x] 2.1 实现员工合同摘要和档案查询、登记、续签、编辑接口；日期状态、历史顺序、文件元数据和字段名与需求 10 及 `docs/backend/api-design.md` 一致。
- [x] 2.2 为合同文件预览和下载实现管理员、员工、合同及文件关联校验；只签发短时 COS 地址，不在列表返回地址或开放 Android 合同接口。
- [x] 2.3 将登记、续签和编辑写入 `AdminAuditLog` 的 `employee_contracts` 模块；审计仅保留日期与文件元数据，不保留文件内容、凭据或签名 URL。
- [x] 2.4 更新 OpenAPI/Swagger 契约，使管理端路由、请求字段、响应状态、上传完成流程及预览/下载地址与已实现 API 一致。

## 3. Web 员工合同档案界面

- [x] 3.1 在员工列表操作栏增加「合同」入口和到期红点；红点按当前合同 14 天窗口计算，下一份续签已登记时关闭。
- [x] 3.2 实现右侧合同档案抽屉，展示未签订、有合同、已失效三种状态，以及当前、待生效续签和按日期倒序的历史记录。
- [x] 3.3 实现登记、续签和编辑表单；支持必传主合同、可选补充文件、文件限制、校验错误和重试，不显示百分比上传进度。
- [x] 3.4 实现 PDF/PNG/JPEG 内联预览和其他允许格式的下载；前端不保存永久公开地址或短时签名地址到持久化存储。

Web 任务已使用浏览器模拟接口验证。真实后端、COS 和权限的端到端联调仍待后端接口可用。

## 4. 需求与实现文档同步

- [ ] 4.1 按最终 API、数据模型和界面实现同步 `docs/requirements/10-employee-contract-management.md`、`docs/requirements/05-web-admin-console.md`、`docs/web/account-management-ui.md`、`docs/backend/api-design.md`、`docs/backend/database-design.md` 和 `openspec/config.yaml`。
- [ ] 4.2 将本 change 的 Issue 编号补入任务清单和相关 PR；实现完成并通过团队评审后更新 OpenSpec 总览和归档状态。

## Workflow follow-up

- 后端接口与数据库文档已更新。Web 接入、真实 COS 联调和团队验收后再归档。
- 完成实现、团队验收和评审后同步主规格并归档本 change。
