# Design

## Context

现有 CRM 把客户定义为商城导出账号，并要求线下业务客户实名且会员有效。本变更把 CRM 客户扩展为独立档案，来源可为商城 Excel 或 App 手工创建。商城数据仍由 Web 导入和管理；线下业务和跟进记录由 App 管理。

## Goals / Non-Goals

**Goals**

- 让没有商城账号或会员的客户也能建立档案并关联线下业务。
- 保留商城导入数据与 App 手工数据的来源，限制 Web 只读商城导入客户和订单。
- 为客户保存可回顾的跟进记录，并把创建员工从认证上下文自动写入。

**Non-Goals**

- 不定义 App 新客户表单的完整字段或 App 手工档案内部的重复提示方式。
- 不跨来源识别、关联或合并同一个自然人的 App 手工档案和商城 Excel 档案。
- 不设计跟进记录导出和留存策略。
- 不重做 App 的全局角色授权或创始人委派授权。

## Data Model

- `crm_customer.source`: `mall_import` 或 `app_manual`。`mall_username` 改为可空唯一；商城导入档案必须有值，App 手工档案可为空。App 手工档案新增必填 `manual_display_name`、选填 `contact_phone` 和 `profile_note`。Excel 只在商城来源档案中按用户名匹配。同一自然人从另一来源出现时保留为另一条档案，不做关联或合并。
- App 创始人可按来源编辑客户资料：`app_manual` 可编辑 `manual_display_name`、`contact_phone`、`profile_note`；`mall_import` 可编辑 `real_name`、`member_expires_on`、`member_saved_amount`、`member_activity_count`、`member_unwon_count`。`source` 与 `mall_username` 不可编辑。PATCH 未提供的字段保留原值；可空资料显式提交空值时清空。后续 Excel 导入对商城资料仍逐字段以非空值覆盖、空白值保留。
- App 客户列表的姓名筛选将必填姓名／称呼的 `app_manual` 档案归入“已实名/已登记姓名”；“未实名”只筛选没有 `real_name` 的商城档案。手工姓名登记不代表商城身份验证。
- `crm_online_order.source`: `mall_import` 或 `app_manual`。Web 客户与订单查询仅返回 `mall_import`；App 手工客户和订单不出现在 Web。迁移按现有 App CRM 订单创建审计记录识别 `app_manual`；没有对应创建审计记录的历史订单保留 `mall_import` 默认值。
- 新增 `crm_customer_followup`: 客户、标题、跟进时间、正文、可选关联说明、创建员工、创建时间和更新时间。`association_note` 是纯文本，不关联线下业务表。删除客户时级联删除跟进记录；创建员工从当前认证账号取得，编辑时保持原创建员工。
- 线下业务客户关系不再校验客户来源、实名或会员状态。
- 保留订单号全局唯一约束。App 手工订单与 Excel 导入跨来源撞号时，导入行返回字段级冲突并跳过，现有订单及客户归属不变；同一工作簿内重复订单仍按最后一条有效行处理。

## API and UI

- 新增 `POST /api/v1/app/crm/customers/` 创建 App 来源档案，请求含必填 `manual_display_name`、选填 `contact_phone` 和 `profile_note`。
- 新增 `PATCH /api/v1/app/crm/customers/{id}/`，创始人按客户来源编辑允许字段；不能修改来源或商城用户名。
- 新增 `DELETE /api/v1/app/crm/customers/{id}/`，创始人可从客户资料卡编辑按钮旁的删除操作永久删除任一来源档案并触发一致的级联清理。
- 新增 `GET, POST /api/v1/app/crm/customers/{id}/follow-ups/` 查看和创建客户跟进记录，以及 `PATCH, DELETE /api/v1/app/crm/customers/{id}/follow-ups/{follow_up_id}/` 编辑和永久删除单条记录。写操作仅创始人可用；编辑不接受员工 ID 且不改变原创建员工；删除前 App 二次确认。
- App 线下业务客户搜索返回所有 CRM 客户，不再以会员资格过滤。
- App 手工客户可以创建和查看 `app_manual` 线上订单；这些订单不会通过 Web CRM 查询。
- 客户档案新增“跟进记录”界面；创建按钮与“为某客户创建新业务”按钮并排。跟进员工显示为当前创建者。
- 客户档案提供资料编辑入口；商城来源字段编辑后，未来 Excel 导入仍按现有非空覆盖规则同步。
- 跟进记录卡片为创始人提供编辑和删除操作；删除需二次确认，编辑只更改标题、时间、正文和关联说明。
- 客户资料卡中的删除按钮与编辑按钮并排且仅对创始人显示；确认提示说明客户、订单、跟进和业务关联影响，并保留仍有其他客户的共享业务。
- Web 通过来源过滤客户及订单，不展示 App 手工数据。

## Authorization

本 change 不修改既有 App 全局授权要求。CRM 新建、编辑、删除操作限定创始人；服务端在创建跟进记录时使用当前认证员工作为创建者，编辑不允许改写创建者。

## Migration and Rollout

1. 增加客户及订单来源字段；既有客户按商城导入来源回填。迁移根据 `crm` 模块、`crm_order` 对象类型、`create` 操作的 App 审计记录识别历史 App 手工订单，其余历史订单使用 `mall_import` 默认来源。
2. 允许 `mall_username` 为空，但继续对非空值施加唯一约束。
3. 建立跟进记录表及客户、员工外键和查询索引。
4. 发布后端 API 后启用 App 建档、线下业务候选调整与跟进记录 UI；Web 查询继续只呈现导入来源数据。

## Resolved Decisions

- App 手工档案不做重复匹配或自动合并；同一人从商城 Excel 出现时建立独立商城档案。
- 既有 App 订单通过创建审计记录回填来源；无对应记录的存量订单沿用 `mall_import` 默认值。
- App 手工订单与商城 Excel 订单号跨来源撞号时，Excel 行报冲突并跳过，不改动已有订单。
- 跟进记录本轮不提供导出或保留期限设置。
