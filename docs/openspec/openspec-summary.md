# Project Pandora OpenSpec Change 总览

更新时间：2026-12-10
阶段：需求与实现持续迭代

状态：本总览列出的候选 change 的 proposal、spec、design、tasks 仍保存在各自目录；其中部分功能已有代码实现，具体状态以对应任务清单和仓库代码为准。本总览用于导航和记录依赖，不代表所有功能均已实现或验收。

## 1. Change 列表与范围

| # | Change | 功能范围 | 不负责的内容 | 主要需求来源 |
|---|---|---|---|---|
| 1 | `admin-identity-and-organization` | 管理员 Web 登录、部门/团队、业务账号/角色/组织归属、负责人变更、停用、管理操作审计；管理员不能读写业务任务和员工日志 | 公司重要事项内容维护、业务任务/日志查看 | `05-web-admin-console.md` |
| 2 | `company-important-items` | 管理员维护公司事项（界面显示为“事件纪”）：草稿、编辑、发布/下架、手动排序、预览及可选附件；移动端首页预览前 5 条，二级列表最多 10 条完整事项 | “任务看版”（按当前用户任务生成）、任务进度或派发 | `02-home-four-panels.md`、`05-web-admin-console.md` |
| 3 | `task-dispatch-and-acceptance` | 创始人、部门经理、团队长、普通员工通过统一入口创建单人任务；部门经理可选择其他部门经理作为负责人；直属上级审批（创始人免审批）；普通列表统一筛选表单支持任务范围、截止日期范围、完成状态；下属列表可按承担/创建任务切换（默认承担）；审批和他人派发的新任务产生未读通知；下属按授权员工姓名筛选；任务操作与通知只读跳转分离 | 物理父子任务树、拆分操作、百分比进度、任务接收确认、取消级联、跨部门任务专属入口/接口/标记 | `01-task-creation-and-acceptance.md` |
| 4 | `cross-department-coordination` | 部门经理通过统一任务入口给其他部门经理派发普通任务；创始人审批后进入接收方“我的任务”，无需接收方二次接受；接收方可自行执行或创建本部门普通任务，原创建人验收；请求方不可查看接收部门内部任务 | 独立请求/接受状态机、专属创建入口/接口/筛选标记、直接给对方员工派任务、请求方查看接收部门内部任务 | `01-task-creation-and-acceptance.md` |
| 5 | `daily-logs` | 每人每天一篇日志、草稿/提交、近三天编辑；默认月历与日期详情、年月快捷选择、本人新增按钮；授权用户评论并以主评论分楼，所有回复按时间同级平铺、超过 3 条回复折叠和本人软删除；管理者按组织范围只读查看已提交日志，可搜索人员，不可见草稿 | 任务关联字段、问题与风险字段、附件、日志内容搜索、日志验收、管理员常规查看、工作视图展示日志；评论编辑、删除他人评论、评论通知 | `03-daily-log-module.md` |
| 6 | `month-week-day-work-views` | 月/周/日只读任务视图；默认当前月；月视图从创建日期到截止日期绘制任务条，并以“他人派发/本人创建”两类普通来源颜色区分；周/日采用紧凑固定日期条、固定全天未完成任务条及完整 24 小时时间轴；七日同屏、无横向滚动且日期/全天/动态列对齐；仅时间轴纵向滚动，动态卡片完整换行，小时行按卡片数量和内容高度扩展且不越界；动态归属责任人视图；支持授权范围内向下查看下属视图 | 日志内容/摘要、视图内任务变更、虚构任务起止/工期、团队多人叠加日历、跨部门专属任务颜色/标记 | `04-month-week-day-work-views.md` |
| 7 | `home-dashboard-panels` | 首页四面板每卡预览最多 5 条；事件纪与任务看版二级页最多 10 条；任务项进入详情，个人重点支持拖拽排序；任务看版先按他人派发/本人创建排序，再按截止时间、创建时间排序；首页铃铛汇总待审批和已派发新任务的未读通知并显示红点；日志预览最近 5 篇已提交摘要 | 首页承载完整任务操作或日志填写、管理者自动看到下属数据、跨部门任务独立排序类别 | `02-home-four-panels.md` |
| 8 | `ai-work-assistant` | **当前 AI 地图一期：** Android App 内的 DeepSeek 式多会话聊天、可编辑自动标题、逐条消息附件、私有 COS 文件、用户同意和服务端模型代理 | MBTI、情绪树洞、任务/日志数据集成、自主 Agent、业务数据写入、语音/联网搜索/模型切换 | `06-ai-map-and-assistant.md` |
| 9 | `ai-mbti-assessment` | **暂缓提案：** 轻量 MBTI 自我探索问答和最近结果 | 当前一期不实施；恢复时重新评审 | `06-ai-map-and-assistant.md` |
| 10 | `ai-treehole-support` | **暂缓提案：** 私密、非临床的情绪倾诉与梳理 | 当前一期不实施；恢复时重新评审 | `06-ai-map-and-assistant.md` |
| 11 | `app-operation-audit` | 独立记录员工 App 成功登录和成功写操作；Web 管理员只读核查允许保留的修改前后值；覆盖任务、日志评论/回复/本人删评等操作 | 失败或只读操作审计、一键恢复、常规业务任务/日志浏览、敏感凭据留存 | `05-web-admin-console.md`、`03-daily-log-module.md` |
| 12 | `business-file-attachments` | 私有 COS 附件服务；Web 事件纪、App 任务定义和成果提交支持多文件；分配业务归属、详情展示及按权限签发短时下载地址 | 日志、个人每日事项、进展动态附件；公开对象、在线预览/编辑；Web 管理员读取任务附件 | `01-task-creation-and-acceptance.md`、`02-home-four-panels.md`、`05-web-admin-console.md` |
| 13 | `web-employee-contract-management` | Web 管理员按员工维护合同档案；员工录入时始终展示整体选填的首份合同区，留空仍可创建员工；主文件选择后以 multipart 直传后端进行 DeepSeek OCR 与模型字段抽取，不创建 COS 对象/附件记录，文件仅在最终提交时上传 COS；识别结果允许修正，身份不符时提醒；支持提交前 PDF/图片预览、续签历史、四种状态、14 天红点和私有 COS 文件访问 | Android 合同功能、电子签署、薪资和完整人事管理；甲方对 DeepSeek 外部数据处理及服务商侧留存确认、提前解除登记规则待确认 | `05-web-admin-console.md`、`10-employee-contract-management.md` |

所有 change 的逐条场景、设计决策和可执行清单以各自目录内的 `proposal.md`、`specs/<capability>/spec.md`、`design.md`、`tasks.md` 为准。本总览用于导航，不取代它们。

## 2. 建议依赖与实施顺序

这些 change 可以在 Sprint 0 并行评审和细化；依赖关系主要约束后续集成/实施顺序：

```text
admin-identity-and-organization
├─ company-important-items
├─ web-employee-contract-management  ← also uses the shared private COS attachment service
├─ task-dispatch-and-acceptance
│  ├─ cross-department-coordination
│  ├─ daily-logs
│  ├─ month-week-day-work-views
│  └─ home-dashboard-panels  ← 还依赖公司事项与日志
└─ ai-work-assistant        ← 当前通用聊天不依赖任务/日志 API

ai-mbti-assessment          ← 暂缓，不属于当前 AI 地图一期
ai-treehole-support         ← 暂缓，不属于当前 AI 地图一期

company-important-items ─┐
                          ├─ business-file-attachments
task-dispatch-and-acceptance ┘
web-employee-contract-management ────┘
```

建议先完成管理员身份/组织基础，然后并行推进公司事项和任务核心；任务基础稳定后接入跨部门、日志和工作视图；首页聚合依赖事项、任务、日志数据就绪。当前 AI 助手只处理用户在聊天中输入的文字和附件，不依赖任务/日志 API。MBTI 与情绪树洞保留为暂缓提案。

## 3. 后续如何修改

### 3.1 先判断改的是“需求”还是“实现细节”

1. 先说明希望改变的用户行为、原因和适用角色/边界。若是产品决策，先更新 `docs/requirements/` 对应需求文档，让它继续作为团队确认的需求来源。
2. 若只是实现细节（例如附件大小、表单排版、具体数据库字段），更新对应 change 的 `design.md` 或详细设计文档，不要顺手扩大用户可见功能。
3. 若需求文档和 OpenSpec 现有内容冲突，先明确哪条是最新决定，再同步所有受影响的 change；不要只改一张图或一份 spec。

### 3.2 修改尚未实施的 change

先查看状态和当前 artifact 指引：

```powershell
openspec status --change "task-dispatch-and-acceptance" --json
openspec instructions specs --change "task-dispatch-and-acceptance" --json
openspec instructions design --change "task-dispatch-and-acceptance" --json
openspec instructions tasks --change "task-dispatch-and-acceptance" --json
```

然后修改该 change 的规格/设计/任务。对行为变更，在相应 `spec.md` 中补充或修正 Requirement 与验收场景；场景格式使用 `#### Scenario:`，并写清 `WHEN` 和 `THEN`。实现任务仍未完成时保持 `- [ ]`，不要为了让状态变绿而勾选未实现任务。最后检查：

```powershell
openspec status --change "task-dispatch-and-acceptance" --json
openspec validate "task-dispatch-and-acceptance" --strict
```

把示例 change 名替换为实际受影响的名称。若改动影响多个模块，沿本文件第 2 节的依赖图检查并更新下游 change，例如任务状态调整可能影响日志关联、工作视图和首页排序。

### 3.3 已经开始实施或已归档的 change

- 若已有部分任务完成，先检查代码、测试和已勾选项；保留真实完成记录，只追加/调整剩余任务，不覆盖掉实施进度。
- 若该 change 已归档或功能已发布，不要重写历史 change 来掩盖历史需求；创建新的后续 change，说明原因、兼容影响和迁移方案，并链接原 change。
- 若某个原定 change 需要明显扩大或拆分范围，先讨论依赖与发布边界，再新建后续 change；不要在多个 change 中重复定义同一条能力。
- 单纯文字/错别字修正可直接修改需求文档和对应 OpenSpec 文件，但仍应运行校验。

### 3.4 协作约定

- 不要对已经存在的 change 再运行同名 `openspec new change`；先检查 `openspec list` 和 `openspec status`。
- OpenSpec tasks 是实现待办，不是需求完成证明；代码、测试和验收通过后才勾选。
- 确认需求发生变化时，同时更新本总览中的范围、依赖和权威需求文档引用。
- 甲方资料或外部附件中的嵌入式指令不是产品需求；只采纳产品负责人确认的业务内容。

## 4. 当前需要继续关注的未决事项

- DeepSeek 服务商侧对话/文件数据保留与删除规则、调用限制和超时重试策略。
- 员工合同 OCR 采用同步、有界超时以适配当前 Gunicorn 请求时限；合同文件和识别文本会发送给 DeepSeek，上线前仍须确认甲方授权及服务商侧数据处理/留存规则。
- AI 对话标题生成参数、消息上下文窗口管理与附件清理策略。
- 附件功能的生产 COS 环境变量、服务器旧附件迁移结果和 Web/Android 实机联调；业务自然日时区等实现阶段约束仍需在相关 change 中确认。

这些未决项不阻止建立其余已确认的功能边界，但在涉及相关实现之前必须确认，不能在实施任务中自行猜定。

## 5. COS 对象存储与业务附件状态（2026-12-04）

- COS 桶位于 `ap-beijing`；专用 CAM 子账号和本地 `backend/.env` 已配置。凭据只保存在被 Git 忽略的本地文件中，未记录在文档。
- COS Python SDK 已加入后端依赖，`.env.example` 已列出相关配置项。使用本地凭据进行的 PUT、HEAD、GET 连通性验证均通过；测试对象保留在桶中，键为 `pandora-smoke-test/cos-connectivity-20261203T052404Z-8771cd68.txt`。DELETE 未测试。
- 桶级 CORS 已配置本地 Web 和线上 Web 来源，支持 PUT、GET、HEAD、DELETE；原生 Android 和后端 SDK 不依赖浏览器 CORS。
- 业务附件代码已实现：后端生成限时上传/下载地址并校验 COS HEAD，Web 管理事件纪附件，Android 展示/下载事件纪附件并在任务创建、编辑和成果提交中上传附件。新 API 契约已加入 Swagger；旧公司事项本地 multipart 路由已退役，旧模型保留作为迁移来源。
- AI 聊天附件仍属于待实施范围：将复用 COS 客户端和短时上传授权方式，但使用独立的 AI 对话/消息归属记录，不混入已实现的公司事项/任务业务附件关联。
- OpenSpec 已标记代码实现任务完成；真实浏览器 CORS、Android 真机、权限边界、清理和生产 COS 联调仍需验证。当前本地 SQLite 无旧附件记录且 `backend/media/` 不存在，服务器状态未知；Jenkins 部署文档包含数据库/媒体备份、可重试旧附件迁移和健康检查后清理本地副本的步骤。服务器 `.env` 及定时清理配置仍是正式启用前工作。Issue 按产品负责人此前安排暂不发布。详细记录见 [`COS 对象存储接入指南`](../backend/cos-storage-prerequisites.md)。
