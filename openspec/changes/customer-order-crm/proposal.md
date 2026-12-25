# Proposal

## Why

商城客户资料、线上订单和 App 记录的线下业务分散在不同入口。公司员工需要从一个客户档案查看商城会员信息、商城订单以及该客户参与的线下服务；一次服务也可能关联多位客户，因此需要把共享活动信息与每位客户自己的交易明细分别保存。

## What Changes

- 建立独立于系统员工账号的 CRM 客户档案，以商城 Excel 中的“用户名称”作为当前约定的唯一商城账号 ID。
- 在 Web 管理端增加客户列表、客户详情、商城订单搜索筛选和 Excel 批量导入；Web 复用现有管理员权限规则。
- 在 Android App 增加“客户与业务”入口、客户及线下业务列表、客户详情、单条线上订单录入和通用线下业务录入。
- 支持共享一条线下业务/活动并关联一位或多位会员客户；每位客户单独保存数量/人数、金额和备注。
- App 中只有创始人可以写入，其他业务账号只读；服务端同时执行该限制。
- 明确客户及订单的物理删除、共享业务客户关联的影响范围，并同步接口和数据库设计草案。

## MVP Scope

- 订单列表直接显示订单和支付状态的商城原始文本（如“已退款”“售后中”“已关闭”）；订单状态筛选分为“正常/其它状态”，支付状态筛选仍为“已支付/未支付”。所有非正常订单状态都归入“其它状态”，分类不覆盖原文。
- 单次导入最多接受 50,000 条非空订单行；`.xlsx` 默认最大 100 MiB。后端配置 `CRM_IMPORT_MAX_FILE_BYTES` 变化时同步调整 Web 上传和生产入口反向代理限制。
- 已有客户的会员字段按字段更新：非空单元格覆盖旧值，空白单元格保留旧值，数字 `0` 是有效值；新客户的空白字段保持为空。

- Web 导入商城 Excel 时按用户名称建立/匹配客户；订单编号全局唯一，重复记录按最新导入数据更新。
- 客户列表及订单列表支持已讨论的搜索、筛选和默认排序。
- App 仅可在既有客户档案中录入线上订单或线下业务，不提供新建客户档案和批量导入。
- 线下业务在活动结束后录入；不提供票务销售、支付、核销或关联已有活动功能。
- 线下业务共用字段为类型、名称、发生时间、主要负责人、参与员工和说明；逐客户字段为数量/人数、交易金额和备注。

## Non-Goals

- 客户自助使用系统、线上支付、售票或预约。
- App 新建客户档案或 Excel 导入。
- 线下收款状态、按业务类型扩展字段、员工绩效/奖金及经营报表。
- 新增 Web CRM 专属的创始人授权规则；Web 沿用现有管理员端规则。
- 新增 CRM 专属审计留存策略；沿用现有客户端的审计规则。

## Assumptions and Implementation Notes

会员资料空白单元格按字段保留已有值，数字 `0` 视为有效值。生活化测试数据（6 客户 / 20 订单）已核验：20 条非空数据行全部导入有效、0 错误行，订单状态和支付状态原文保存与展示，日期格式与表头列顺序按实际导出兼容；未配置的新订单状态仍自动归入“其它状态”，支付状态原文可保存和展示。

- “会员备注”映射为客户实名；会员到期日不早于 `Asia/Shanghai` 当前日期时视为有效，截止日当天仍可录入线下业务。
- Excel 有效行可逐行导入并返回无效行错误；结构无法解析的文件整体拒绝。
- 删除客户后重新导入该商城账号时，按新客户建立档案。共享业务只移除被删除客户的关系，仍关联其他客户时保留。
- Web 管理端继续使用现有管理员认证和授权；App 使用业务账号认证，写请求只允许 `business_role=founder`。

## Relevant Documents

- Requirements: [`docs/requirements/11-crm-management.md`](../../../docs/requirements/11-crm-management.md)
- API design: [`docs/backend/api-design.md`](../../../docs/backend/api-design.md)
- Database design: [`docs/backend/database-design.md`](../../../docs/backend/database-design.md)
- GitHub issue: development issue will be written after this change and design documents are reviewed.

## Capabilities

### New Capabilities

- `crm-management`: unified customer profiles, mall order import and maintenance, App customer browsing, online order entry and shared offline business records.

### Modified Capabilities

None. The CRM is a new capability and does not change existing task, log, attachment, or employee-contract behavior.

## Impact

- Django REST Framework: CRM customer/order/business models, Excel parser, Web/App APIs, permissions and migrations.
- Vue 3 Web console: customer navigation, customer/order views, filters, edit/delete and Excel import.
- Kotlin Android app: Company-tab CRM entry, customer/business lists, details and entry/edit flows.
- API and database design documentation; automated coverage for imports, record relationships, deletion scope and App permissions.
