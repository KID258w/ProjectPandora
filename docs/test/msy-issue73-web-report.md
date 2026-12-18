# Issue #73：Web CRM 个人测试报告

## 范围

- 负责人：闵世宇（`@msy410`）
- 分支：`feature/17-crm-web`
- OpenSpec：`customer-order-crm`
- 覆盖：客户列表与导航、客户资料、线上订单搜索/筛选/修改/删除、商城 `.xlsx` 导入反馈。
- App 线下业务列表、线下业务详情和线下业务录入不属于 Web 页面范围。

## 验证结果

| 验证 | 结果 |
|---|---|
| `cd web && npm run test:crm` | 5 项通过 |
| `cd web && npm run test:profile-validation` | 5 项通过 |
| `cd web && npm run build` | 通过；Vite 提示既有主包超过 500 kB，CRM 页面已拆为独立懒加载 chunk |
| Chromium 页面验收（Playwright Core，模拟 CRM API） | 11 项通过，浏览器无页面异常、控制台警告或错误 |
| Django CRM API（隔离内存数据库，真实 JWT 与 APIClient） | 12 项请求检查通过：认证拒绝、导入去重与行错误、筛选、详情、修改、删除、坏工作簿拒绝；按模型建表绕过了冲突迁移 |
| `npx --yes @fission-ai/openspec@1.14.1 validate customer-order-crm --strict` | `Change 'customer-order-crm' is valid` |
| `git diff --check` | 通过 |

Chromium 验收覆盖未登录路由保护、实名优先排序、会员筛选、手机号搜索、客户资料与订单展示、订单关键词/状态/金额/日期组合筛选、客户资料编辑、订单编辑、订单删除确认、Excel 汇总与无效行反馈，以及客户级联删除提示和其他客户保留。

页面截图使用虚构客户、订单和手机号，并由模拟 API 响应生成：

- [客户列表](evidence/msy/issue73-web-customer-list.png)
- [客户详情与线上订单](evidence/msy/issue73-web-customer-detail.png)
- [Excel 导入统计与无效行](evidence/msy/issue73-web-import-result.png)

## 联调边界与阻塞

- Chromium 流程通过本地模拟 API 验证页面请求参数、交互和反馈。另用虚构账号、真实 JWT 与 Django APIClient 在隔离内存库验证接口及权限；尚未进行浏览器连接正常迁移数据库的完整端到端联调。
- 仓库需求说明提供的商城模板只有表头；没有实际商城订单工作簿。本次验证了 `.xlsx` 选择和逐行错误反馈界面，未据此声称实际 Excel 字段/状态解析已核验。
- 已合入 `dev` 的后端 PR [#76](https://github.com/KID258w/ProjectPandora/pull/76) 的 `CI Backend` 迁移检查失败：`accounts` 中 `0015_alter_adminauditlog_module_and_more` 与 `0015_alter_appoperationauditlog_module` 形成两个迁移叶节点；该任务的后续迁移和自动化测试步骤因此被跳过。Web PR 可按已合入后端的 API 契约开发，但真实联调与合并门禁需待后端解决迁移冲突后再验证。
