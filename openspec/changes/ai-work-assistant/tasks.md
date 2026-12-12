## 1. Backend conversation and consent foundation

- [x] 1.1 Add owner-scoped AI conversation, message, attachment, and consent persistence with migrations.
- [x] 1.2 Implement authenticated conversation create/list/detail/title-update/delete APIs with owner-only access.
- [x] 1.3 Implement message-history pagination and attachment metadata in message responses.
- [x] 1.4 Implement the versioned data-processing notice and prevent all DeepSeek calls before consent.

> 后端（PR 1）已实现于 `backend/apps/ai`，迁移 `ai.0001_initial`；部署与配置见 `docs/backend/ai-assistant.md`。

## 2. COS attachments and DeepSeek gateway

- [x] 2.1 Implement AI-specific COS upload intents and completion checks using short-lived signed URLs.
- [x] 2.2 Validate supported file formats, a maximum of five files per message, and a 20 MB per-file limit on the backend.
- [x] 2.3 Implement owner/conversation checks for uploads and message attachment association; clean abandoned uploads and retry COS deletion failures.
- [x] 2.4 Implement a server-side DeepSeek gateway that keeps credentials off clients, uploads supported files through the Files API, and handles provider file expiration.
- [x] 2.5 Send only the current conversation history and its attachments to DeepSeek; never query task, log, organization, or employee repositories.
- [x] 2.6 Implement streamed responses, persistence of generation state, cancellation, retry, and answer regeneration without duplicate user messages.
- [x] 2.7 Document AI routes and request/response or streaming event schemas in DRF OpenAPI/Swagger.

## 3. Android AI assistant experience

- [ ] 3.1 Replace the AI Map placeholder with a conversation list, new-conversation flow, and resume behavior.
- [ ] 3.2 Implement automatic conversation titles, user title editing, and conversation deletion.
- [ ] 3.3 Build the mobile chat view with message history, composer, attachment previews, and file picker.
- [ ] 3.4 Implement multi-file upload, progress/error feedback, and attachment metadata display in the conversation.
- [ ] 3.5 Implement first-use data-processing notice, streaming answers, stop, copy, regenerate, and model-failure states.

## 4. Verification and documentation

- [x] 4.1 Verify owner-only access for conversations, messages, uploads, title updates, deletes, and COS operations.
- [x] 4.2 Verify consent gating, file format/size/count validation, abandoned-upload cleanup, and expired provider-file refresh.
- [x] 4.3 Verify conversation isolation, no automatic business-data reads/writes, stream cancellation, retry, and regeneration behavior.
- [ ] 4.4 Verify OpenAPI/Swagger schemas and complete an Android-to-backend-to-DeepSeek chat with attachments.（OpenAPI 已校验通过；Android 端到端联调随 PR 2 完成）
- [x] 4.5 Document server-side DeepSeek configuration, private COS configuration, and the user-facing data-processing notice.
