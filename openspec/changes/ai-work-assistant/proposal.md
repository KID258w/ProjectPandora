## Why

AI 地图一期已收敛为一个直接集成在 Pandora App 内的通用 AI 助手。现有工作助手方案包含任务咨询、日志草稿和工作总结等业务数据场景，与产品负责人确认的 DeepSeek 式多会话聊天及逐条消息附件需求不一致，需要据此更新范围和实现计划。

## What Changes

- AI 地图入口打开通用 AI 助手，不提供任务/日志专属场景、MBTI 或情绪树洞入口。
- 支持新建、列出、继续、重命名和删除本人对话；首条消息后自动生成标题，用户可手动修改。
- 支持文本聊天、逐步显示回答、停止生成、复制回答和重新生成回答。
- 每条消息最多附加 5 个受支持文件，每个不超过 20 MB；原文件保存在私有 COS，并由服务端交给 DeepSeek 处理。
- 保留首用数据处理说明、服务端 API 凭证、用户隔离和服务端模型代理；聊天不得自动读取或修改 Pandora 业务数据。
- 将消息、附件和对话生命周期写入 API、数据库及 Swagger/OpenAPI 设计文档。

## Non-Goals

- MBTI、情绪树洞、任务咨询、日志草稿整理和工作总结。
- 自动查询任务、日志、组织或员工数据；Agent、自主操作和业务数据写入。
- 语音、联网搜索、模型切换、AI 图片生成和 Web 管理端 AI 对话管理。

## Capabilities

### Modified Capabilities
- `ai-work-assistant`: 将场景化工作助手调整为通用 AI 对话、对话历史与附件处理。

## Impact

- 更新 `docs/requirements/06-ai-map-and-assistant.md`、后端 API 与数据库设计以及 OpenSpec 总览。
- 影响 Android AI 地图/聊天界面、Django 对话与附件接口、私有 COS 对象存储及 DeepSeek 服务端调用。
- 继续使用账号认证和 COS 上传授权基础；不依赖任务或日志 API。

## Deferred Proposals

`ai-mbti-assessment` 与 `ai-treehole-support` 暂缓，不属于当前 AI 地图一期。其 change 文件保留为后续可重新评审的历史提案，不应据此开始实现。
