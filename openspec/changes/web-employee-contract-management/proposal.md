# Proposal

## Why

员工劳动合同目前以线下签署和分散文件为主，Web 管理端缺少按员工归档、查看续签历史和跟进到期情况的统一入口。增加合同档案可帮助管理员维护合同资料并及时识别临近到期的合同。

## What Changes

- 在 Web 员工列表操作栏增加「合同」入口，以右侧抽屉查看每位员工的合同档案。
- 支持首次登记、续签、编辑合同日期和文件；续签创建独立记录并保留旧合同历史。
- 按合同有效日期计算「未签订」「有合同」「已失效」状态，并在符合条件时显示 14 天到期红点。
- 合同文件保存在私有 COS；通过管理员授权进行 PDF/图片预览和其他文件下载。
- Android App 不提供合同查询、文件访问或管理功能。

**用户与范围：** Web 管理员为唯一操作者；员工档案由现有员工管理流程创建，合同档案随后单独登记。

**非目标：** 电子签署、合同审批、薪资和完整人事管理、批量历史合同导入、Android 合同功能。提前解除登记及其状态规则仍待产品确认，不纳入本次已确认行为。

**假设：** 复用现有私有 COS 能力和附件白名单；合同状态按业务时区 `Asia/Shanghai` 的自然日期与合同有效日期计算。详细需求见 [`docs/requirements/10-employee-contract-management.md`](../../../docs/requirements/10-employee-contract-management.md) 和 [`docs/requirements/05-web-admin-console.md`](../../../docs/requirements/05-web-admin-console.md)。

## Capabilities

### New Capabilities

- `employee-contract-management`: Web 管理员维护员工劳动合同档案、续签历史、状态提醒和私有合同文件访问。

### Modified Capabilities

无。当前主规格库没有已注册的 capability，本 change 新增一项完整能力。

## Impact

- Web 员工管理列表、合同档案抽屉、上传表单、合同编辑与文件预览/下载。
- Django REST Framework 管理端 API、合同模型、附件关联与 COS 权限校验。
- Web 管理操作审计及 API/OpenAPI、数据库设计文档。
- 仅复用现有 COS 存储设施；不新增 Android 端合同接口或 UI。
