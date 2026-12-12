package com.projectpandora.app.feature.ai

import android.net.Uri
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.mikepenz.markdown.m3.Markdown
import com.mikepenz.markdown.model.rememberMarkdownState
import com.projectpandora.app.core.network.businessMessage
import com.projectpandora.app.ui.theme.PandoraColors
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

private data class QueuedAttachment(
    val selection: AiAttachmentSelection,
    val uploaded: AiAttachment? = null,
)

private data class PendingMessage(val content: String, val attachments: List<QueuedAttachment>)

@Composable
fun AiMapScreen(repository: AiAssistantRepository) {
    val context = LocalContext.current
    val clipboard = LocalClipboardManager.current
    val scope = rememberCoroutineScope()
    var conversations by remember { mutableStateOf<List<AiConversation>>(emptyList()) }
    var selectedConversation by remember { mutableStateOf<AiConversation?>(null) }
    var messages by remember { mutableStateOf<List<AiMessage>>(emptyList()) }
    var consent by remember { mutableStateOf<AiConsent?>(null) }
    var loading by remember { mutableStateOf(true) }
    var busy by remember { mutableStateOf(false) }
    var streaming by remember { mutableStateOf(false) }
    var screenError by remember { mutableStateOf("") }
    var draft by remember { mutableStateOf("") }
    var attachmentError by remember { mutableStateOf("") }
    var uploadProgress by remember { mutableStateOf<Pair<Long, Long>?>(null) }
    var showConsentDialog by remember { mutableStateOf(false) }
    var pendingConsentAction by remember { mutableStateOf<(() -> Unit)?>(null) }
    var editConversation by remember { mutableStateOf<AiConversation?>(null) }
    var deleteConversation by remember { mutableStateOf<AiConversation?>(null) }
    var titleDraft by remember { mutableStateOf("") }
    var menuConversationId by remember { mutableLongStateOf(-1L) }
    var sendJob by remember { mutableStateOf<Job?>(null) }
    var refreshKey by remember { mutableLongStateOf(0L) }
    val queuedAttachments = remember { mutableStateListOf<QueuedAttachment>() }

    suspend fun reloadConversations() {
        conversations = repository.listConversations()
    }

    suspend fun reloadMessages(conversationId: Long) {
        messages = repository.listMessages(conversationId)
    }

    LaunchedEffect(repository, refreshKey) {
        loading = true
        screenError = ""
        try {
            consent = repository.getConsent()
            reloadConversations()
        } catch (error: Exception) {
            screenError = error.businessMessage()
        } finally {
            loading = false
        }
    }

    fun openConversation(conversation: AiConversation) {
        scope.launch {
            selectedConversation = conversation
            messages = emptyList()
            draft = ""
            queuedAttachments.clear()
            screenError = ""
            busy = true
            try {
                reloadMessages(conversation.id)
            } catch (error: Exception) {
                screenError = error.businessMessage()
            } finally {
                busy = false
            }
        }
    }

    fun startNewConversation() {
        if (busy) return
        scope.launch {
            busy = true
            screenError = ""
            try {
                val created = repository.createConversation()
                reloadConversations()
                selectedConversation = created
                messages = emptyList()
                queuedAttachments.clear()
                draft = ""
            } catch (error: Exception) {
                screenError = error.businessMessage()
            } finally {
                busy = false
            }
        }
    }

    suspend fun submit(pending: PendingMessage) {
        var conversation = selectedConversation
        if (conversation == null) {
            conversation = repository.createConversation()
            selectedConversation = conversation
        }
        val target = conversation
        busy = true
        streaming = false
        screenError = ""
        attachmentError = ""
        var serverStarted = false
        try {
            val uploaded = mutableListOf<AiAttachment>()
            pending.attachments.forEach { item ->
                val serverAttachment = item.uploaded ?: repository.uploadAttachment(target.id, item.selection) { done, total ->
                    scope.launch {
                        uploadProgress = done to total
                    }
                }
                uploaded += serverAttachment
                val queuedIndex = queuedAttachments.indexOfFirst { it.selection.uri == item.selection.uri }
                if (queuedIndex >= 0) queuedAttachments[queuedIndex] = queuedAttachments[queuedIndex].copy(uploaded = serverAttachment)
                uploadProgress = null
            }
            streaming = true
            val completed = repository.sendMessage(target.id, pending.content, uploaded.map { it.id }) { event ->
                when (event) {
                    is AiStreamEvent.Started -> {
                        serverStarted = true
                        val attachmentRows = uploaded.map { it.copy() }
                        messages = messages + AiMessage(event.userMessageId, "user", pending.content, "completed", attachmentRows, "")
                        messages = messages + AiMessage(event.assistantMessageId, "assistant", "", "streaming", emptyList(), "")
                    }
                    is AiStreamEvent.Delta -> {
                        val assistant = messages.lastOrNull { it.role == "assistant" }
                        if (assistant != null) messages = messages.map {
                            if (it.id == assistant.id) it.copy(content = it.content + event.text, status = "streaming") else it
                        }
                    }
                    is AiStreamEvent.Completed -> {
                        if (event.title.isNotBlank() && !event.titleIsEdited) {
                            selectedConversation = target.copy(title = event.title, titleIsEdited = false)
                        }
                    }
                    is AiStreamEvent.Failed -> screenError = event.message
                }
            }
            reloadMessages(target.id)
            reloadConversations()
            if (serverStarted) queuedAttachments.clear()
            if (!completed && screenError.isBlank()) screenError = "回复没有完整接收，请重试。"
        } catch (cancelled: CancellationException) {
            if (!serverStarted) draft = pending.content
            throw cancelled
        } catch (error: Exception) {
            screenError = error.businessMessage()
            runCatching { reloadMessages(target.id) }
            if (serverStarted) queuedAttachments.clear() else draft = pending.content
        } finally {
            uploadProgress = null
            streaming = false
            busy = false
            sendJob = null
        }
    }

    fun requireConsent(action: () -> Unit) {
        val current = consent
        if (current == null) {
            screenError = "暂时无法确认 AI 使用授权状态，请点右上角重试。"
        } else if (current.hasConsented) {
            action()
        } else {
            pendingConsentAction = action
            showConsentDialog = true
        }
    }

    fun requestSend() {
        if (busy) return
        val request = PendingMessage(draft.trim(), queuedAttachments.toList())
        if (request.content.isBlank() && request.attachments.isEmpty()) return
        requireConsent {
            draft = ""
            sendJob = scope.launch { submit(request) }
        }
    }

    fun requestRegenerate(userMessageId: Long) {
        val conversation = selectedConversation ?: return
        if (busy) return
        requireConsent {
            sendJob = scope.launch {
                busy = true
                streaming = true
                screenError = ""
                try {
                    val completed = repository.regenerate(conversation.id, userMessageId) { event ->
                        when (event) {
                            is AiStreamEvent.Started -> messages = messages + AiMessage(event.assistantMessageId, "assistant", "", "streaming", emptyList(), "")
                            is AiStreamEvent.Delta -> {
                                val assistant = messages.lastOrNull { it.role == "assistant" }
                                if (assistant != null) messages = messages.map {
                                    if (it.id == assistant.id) it.copy(content = it.content + event.text, status = "streaming") else it
                                }
                            }
                            is AiStreamEvent.Failed -> screenError = event.message
                            is AiStreamEvent.Completed -> Unit
                        }
                    }
                    reloadMessages(conversation.id)
                    reloadConversations()
                    if (!completed && screenError.isBlank()) screenError = "回复没有完整接收，请重试。"
                } catch (cancelled: CancellationException) {
                    throw cancelled
                } catch (error: Exception) {
                    screenError = error.businessMessage()
                } finally {
                    streaming = false
                    busy = false
                    sendJob = null
                }
            }
        }
    }

    fun stopResponse() {
        val conversationId = selectedConversation?.id ?: return
        val runningJob = sendJob ?: return
        runningJob.cancel()
        scope.launch {
            runningJob.join()
            if (selectedConversation?.id == conversationId) {
                runCatching { reloadMessages(conversationId) }
                runCatching { reloadConversations() }
            }
        }
    }

    fun retryChatAction() {
        val assistantIndex = messages.indexOfLast {
            it.role == "assistant" && it.status in setOf("failed", "error", "stopped")
        }
        val failedUserId = if (assistantIndex > 0) messages.take(assistantIndex).lastOrNull { it.role == "user" }?.id else null
        when {
            failedUserId != null -> requestRegenerate(failedUserId)
            draft.isNotBlank() || queuedAttachments.isNotEmpty() -> requestSend()
            selectedConversation?.id != null -> {
                val conversationId = selectedConversation!!.id
                scope.launch {
                    screenError = ""
                    try { reloadMessages(conversationId) } catch (error: Exception) { screenError = error.businessMessage() }
                }
            }
        }
    }

    val picker = rememberLauncherForActivityResult(ActivityResultContracts.OpenMultipleDocuments()) { uris: List<Uri> ->
        if (uris.isEmpty()) return@rememberLauncherForActivityResult
        scope.launch {
            attachmentError = ""
            val selections = withContext(Dispatchers.IO) { uris.map { readAiAttachmentSelection(context.contentResolver, it) } }
            val countError = AiAttachmentRules.validateCount(queuedAttachments.size, selections.size)
            if (countError != null) {
                attachmentError = countError
                return@launch
            }
            selections.forEach { selection ->
                runCatching { context.contentResolver.takePersistableUriPermission(selection.uri, android.content.Intent.FLAG_GRANT_READ_URI_PERMISSION) }
                val validation = AiAttachmentRules.validate(selection.name, selection.mimeType, selection.sizeBytes)
                if (validation != null) attachmentError = listOf(attachmentError, validation).filter(String::isNotBlank).joinToString("\n")
                else queuedAttachments += QueuedAttachment(selection)
            }
        }
    }

    if (showConsentDialog) {
        AlertDialog(
            onDismissRequest = { showConsentDialog = false; pendingConsentAction = null },
            title = { Text("使用 AI 助手前请确认") },
            text = {
                Text("你发送的文字和附件会提交给 AI 服务，用于生成回答。请勿上传不应分享的敏感信息。确认后才会发送本次内容。")
            },
            confirmButton = {
                TextButton(enabled = !busy, onClick = {
                    val action = pendingConsentAction
                    scope.launch {
                        busy = true
                        try {
                            val accepted = repository.acceptConsent(consent?.policyVersion ?: "1.0")
                            if (accepted.hasConsented) {
                                consent = accepted
                                showConsentDialog = false
                                pendingConsentAction = null
                                action?.invoke()
                            } else screenError = "授权没有保存成功，请重试。"
                        } catch (error: Exception) {
                            screenError = error.businessMessage()
                        } finally {
                            busy = false
                        }
                    }
                }) { Text("同意并继续") }
            },
            dismissButton = { TextButton(onClick = { showConsentDialog = false; pendingConsentAction = null }) { Text("取消") } },
        )
    }

    editConversation?.let { conversation ->
        AlertDialog(
            onDismissRequest = { editConversation = null },
            title = { Text("修改对话名称") },
            text = { OutlinedTextField(value = titleDraft, onValueChange = { titleDraft = it }, label = { Text("对话名称") }, singleLine = true, modifier = Modifier.testTag("ai-rename-input")) },
            confirmButton = {
                TextButton(enabled = titleDraft.isNotBlank() && !busy, onClick = {
                    scope.launch {
                        busy = true
                        try {
                            val updated = repository.renameConversation(conversation.id, titleDraft.trim())
                            conversations = conversations.map { if (it.id == updated.id) updated else it }
                            if (selectedConversation?.id == updated.id) selectedConversation = updated
                            editConversation = null
                        } catch (error: Exception) { screenError = error.businessMessage() }
                        finally { busy = false }
                    }
                }) { Text("保存") }
            },
            dismissButton = { TextButton(onClick = { editConversation = null }) { Text("取消") } },
        )
    }

    deleteConversation?.let { conversation ->
        AlertDialog(
            onDismissRequest = { deleteConversation = null },
            title = { Text("删除这条对话？") },
            text = { Text("删除后，这条对话和其中的附件将从会话列表中移除。") },
            confirmButton = {
                TextButton(enabled = !busy, onClick = {
                    scope.launch {
                        busy = true
                        try {
                            repository.deleteConversation(conversation.id)
                            conversations = conversations.filterNot { it.id == conversation.id }
                            if (selectedConversation?.id == conversation.id) {
                                selectedConversation = null
                                messages = emptyList()
                            }
                            deleteConversation = null
                        } catch (error: Exception) { screenError = error.businessMessage() }
                        finally { busy = false }
                    }
                }) { Text("删除", color = MaterialTheme.colorScheme.error) }
            },
            dismissButton = { TextButton(onClick = { deleteConversation = null }) { Text("取消") } },
        )
    }

    Column(Modifier.fillMaxSize().background(MaterialTheme.colorScheme.background)) {
        val current = selectedConversation
        if (current == null) {
            ConversationList(
                conversations = conversations,
                loading = loading,
                busy = busy || loading,
                error = screenError,
                menuConversationId = menuConversationId,
                onNew = ::startNewConversation,
                onRetry = { refreshKey++ },
                onOpen = ::openConversation,
                onMenu = { menuConversationId = it },
                onRename = { editConversation = it; titleDraft = it.title; menuConversationId = -1L },
                onDelete = { deleteConversation = it; menuConversationId = -1L },
                onDismissMenu = { menuConversationId = -1L },
            )
        } else {
            ChatScreen(
                conversation = current,
                messages = messages,
                draft = draft,
                onDraftChange = { draft = it },
                attachments = queuedAttachments,
                attachmentError = attachmentError,
                uploadProgress = uploadProgress,
                error = screenError,
                busy = busy,
                streaming = streaming,
                onBack = {
                    sendJob?.cancel()
                    selectedConversation = null
                    messages = emptyList()
                    screenError = ""
                },
                onTitleClick = { editConversation = current; titleDraft = current.title },
                onDelete = { deleteConversation = current },
                onRetry = ::retryChatAction,
                onPickFiles = {
                    picker.launch(arrayOf(
                        "image/*", "application/pdf", "text/plain", "application/msword",
                        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        "application/vnd.ms-excel", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        "application/vnd.ms-powerpoint", "application/vnd.openxmlformats-officedocument.presentationml.presentation",
                    ))
                },
                onRemoveAttachment = { queuedAttachments.remove(it) },
                onSend = ::requestSend,
                onStop = ::stopResponse,
                onCopy = { clipboard.setText(AnnotatedString(it)) },
                onRegenerate = ::requestRegenerate,
            )
        }
    }
}

@Composable
private fun ConversationList(
    conversations: List<AiConversation>,
    loading: Boolean,
    busy: Boolean,
    error: String,
    menuConversationId: Long,
    onNew: () -> Unit,
    onRetry: () -> Unit,
    onOpen: (AiConversation) -> Unit,
    onMenu: (Long) -> Unit,
    onRename: (AiConversation) -> Unit,
    onDelete: (AiConversation) -> Unit,
    onDismissMenu: () -> Unit,
) {
    Column(Modifier.fillMaxSize()) {
        Row(
            Modifier.fillMaxWidth().padding(horizontal = 20.dp, vertical = 18.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween,
        ) {
            Column(Modifier.weight(1f)) {
                Text("AI 助手", style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
                Text("问问题、读附件，继续你的每次对话", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
            Button(enabled = !busy, onClick = onNew, shape = RoundedCornerShape(18.dp)) { Text("＋ 新对话") }
        }
        HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.65f))
        if (error.isNotBlank()) ErrorNotice(error, onRetry)
        if (loading) {
            Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) { CircularProgressIndicator() }
        } else if (conversations.isEmpty()) {
            Column(
                Modifier.fillMaxSize().padding(28.dp),
                horizontalAlignment = Alignment.CenterHorizontally,
                verticalArrangement = Arrangement.Center,
            ) {
                Surface(color = PandoraColors.AmberPale, shape = CircleShape, modifier = Modifier.size(72.dp)) {
                    Box(contentAlignment = Alignment.Center) { Text("AI", fontWeight = FontWeight.Bold, style = MaterialTheme.typography.titleLarge) }
                }
                Spacer(Modifier.height(16.dp))
                Text("开始一段新对话", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
                Spacer(Modifier.height(6.dp))
                Text("可以提问，也可以添加图片或文档。", color = MaterialTheme.colorScheme.onSurfaceVariant)
                Spacer(Modifier.height(18.dp))
                Button(enabled = !busy, onClick = onNew) { Text("新建对话") }
            }
        } else {
            LazyColumn(Modifier.fillMaxSize(), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                items(conversations, key = { it.id }) { conversation ->
                    Row(Modifier.fillMaxWidth().padding(start = 14.dp, end = 8.dp), verticalAlignment = Alignment.CenterVertically) {
                        Column(
                            Modifier.weight(1f).clip(RoundedCornerShape(16.dp)).clickable { onOpen(conversation) }
                                .padding(horizontal = 12.dp, vertical = 13.dp),
                        ) {
                            Text(conversation.title, fontWeight = FontWeight.SemiBold, maxLines = 1, overflow = TextOverflow.Ellipsis)
                            Spacer(Modifier.height(4.dp))
                            Text(
                                conversation.preview.ifBlank { "暂无消息" },
                                style = MaterialTheme.typography.bodySmall,
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                                maxLines = 2,
                                overflow = TextOverflow.Ellipsis,
                            )
                        }
                        Box {
                            TextButton(onClick = { onMenu(conversation.id) }) { Text("⋯", style = MaterialTheme.typography.titleLarge) }
                            DropdownMenu(expanded = menuConversationId == conversation.id, onDismissRequest = onDismissMenu) {
                                DropdownMenuItem(text = { Text("修改名称") }, onClick = { onRename(conversation) })
                                DropdownMenuItem(text = { Text("删除对话", color = MaterialTheme.colorScheme.error) }, onClick = { onDelete(conversation) })
                            }
                        }
                    }
                    HorizontalDivider(Modifier.padding(start = 26.dp, end = 18.dp), color = MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.5f))
                }
            }
        }
    }
}

@Composable
private fun ChatScreen(
    conversation: AiConversation,
    messages: List<AiMessage>,
    draft: String,
    onDraftChange: (String) -> Unit,
    attachments: List<QueuedAttachment>,
    attachmentError: String,
    uploadProgress: Pair<Long, Long>?,
    error: String,
    busy: Boolean,
    streaming: Boolean,
    onBack: () -> Unit,
    onTitleClick: () -> Unit,
    onDelete: () -> Unit,
    onRetry: () -> Unit,
    onPickFiles: () -> Unit,
    onRemoveAttachment: (QueuedAttachment) -> Unit,
    onSend: () -> Unit,
    onStop: () -> Unit,
    onCopy: (String) -> Unit,
    onRegenerate: (Long) -> Unit,
) {
    val listState = rememberLazyListState()
    var menuExpanded by remember { mutableStateOf(false) }
    LaunchedEffect(messages.size, messages.lastOrNull()?.content) {
        if (messages.isNotEmpty()) listState.animateScrollToItem(messages.lastIndex)
    }
    Column(Modifier.fillMaxSize().imePadding()) {
        Row(
            Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 8.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            TextButton(onClick = onBack) { Text("‹", style = MaterialTheme.typography.headlineMedium, color = MaterialTheme.colorScheme.onSurface) }
            Column(Modifier.weight(1f).clickable(onClick = onTitleClick).padding(horizontal = 8.dp, vertical = 4.dp)) {
                Text(conversation.title, style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold, maxLines = 1, overflow = TextOverflow.Ellipsis)
                Text(if (conversation.titleIsEdited) "已自定义名称" else "AI 对话", style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
            Box {
                TextButton(onClick = { menuExpanded = true }) { Text("⋯", style = MaterialTheme.typography.titleLarge, color = MaterialTheme.colorScheme.onSurface) }
                DropdownMenu(expanded = menuExpanded, onDismissRequest = { menuExpanded = false }) {
                    DropdownMenuItem(text = { Text("修改名称") }, onClick = { menuExpanded = false; onTitleClick() })
                    DropdownMenuItem(text = { Text("删除对话", color = MaterialTheme.colorScheme.error) }, onClick = { menuExpanded = false; onDelete() })
                }
            }
        }
        HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.65f))
        if (error.isNotBlank()) ErrorNotice(error, onRetry)
        if (busy && messages.isEmpty()) {
            Box(Modifier.weight(1f).fillMaxWidth(), contentAlignment = Alignment.Center) { CircularProgressIndicator() }
        } else if (messages.isEmpty()) {
            Column(
                Modifier.weight(1f).fillMaxWidth().padding(24.dp),
                horizontalAlignment = Alignment.CenterHorizontally,
                verticalArrangement = Arrangement.Center,
            ) {
                Surface(color = PandoraColors.AmberPale, shape = CircleShape, modifier = Modifier.size(64.dp)) {
                    Box(contentAlignment = Alignment.Center) { Text("AI", fontWeight = FontWeight.Bold, style = MaterialTheme.typography.titleLarge) }
                }
                Spacer(Modifier.height(14.dp))
                Text("你想聊些什么？", style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.SemiBold)
                Spacer(Modifier.height(6.dp))
                Text("发送消息，或添加附件让 AI 帮你阅读。", color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
        } else {
            LazyColumn(
                modifier = Modifier.weight(1f).fillMaxWidth().padding(horizontal = 12.dp),
                state = listState,
                verticalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                items(messages, key = { "${it.role}-${it.id}" }) { message ->
                    val index = messages.indexOf(message)
                    val regenerateId = if (message.role == "assistant" && index > 0) {
                        messages.take(index).lastOrNull { it.role == "user" }?.id
                    } else null
                    MessageBubble(
                        message = message,
                        onCopy = onCopy,
                        onRegenerate = regenerateId?.let { { onRegenerate(it) } },
                    )
                }
                if (streaming && messages.lastOrNull()?.content.isNullOrEmpty()) {
                    item { Text("AI 正在思考…", color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(start = 12.dp, bottom = 8.dp)) }
                }
            }
        }
        if (attachmentError.isNotBlank()) Text(attachmentError, color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodySmall, modifier = Modifier.padding(horizontal = 14.dp, vertical = 4.dp))
        if (attachments.isNotEmpty()) {
            LazyColumn(Modifier.fillMaxWidth().height(if (attachments.size > 2) 100.dp else 58.dp).padding(horizontal = 12.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                items(attachments, key = { it.selection.uri.toString() }) { item ->
                    Row(
                        Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp)).background(MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.55f)).padding(horizontal = 10.dp, vertical = 6.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Text("▧", color = MaterialTheme.colorScheme.primary)
                        Spacer(Modifier.width(8.dp))
                        Text(item.selection.name, Modifier.weight(1f), maxLines = 1, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.bodySmall)
                        if (item.uploaded != null) Text("已上传", style = MaterialTheme.typography.labelSmall, color = PandoraColors.Teal)
                        else Text("${(item.selection.sizeBytes / 1024).coerceAtLeast(1)} KB", style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                        TextButton(enabled = !busy, onClick = { onRemoveAttachment(item) }) { Text("×") }
                    }
                }
            }
        }
        uploadProgress?.let { (done, total) ->
            Text("正在上传附件… ${if (total > 0) (done * 100 / total).coerceIn(0, 100) else 0}%", style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(horizontal = 18.dp, vertical = 2.dp))
        }
        Surface(tonalElevation = 2.dp, color = MaterialTheme.colorScheme.surface) {
            Row(
                Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 10.dp),
                verticalAlignment = Alignment.Bottom,
            ) {
                TextButton(enabled = !busy, onClick = onPickFiles) {
                    Text("＋", style = MaterialTheme.typography.titleLarge)
                }
                BasicTextField(
                    value = draft,
                    onValueChange = onDraftChange,
                    enabled = !busy,
                    modifier = Modifier.weight(1f).testTag("ai-message-input").clip(RoundedCornerShape(22.dp)).background(MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.6f)).padding(horizontal = 15.dp, vertical = 12.dp),
                    textStyle = MaterialTheme.typography.bodyLarge.copy(color = MaterialTheme.colorScheme.onSurface),
                    maxLines = 5,
                    decorationBox = { inner ->
                        Box {
                            if (draft.isBlank()) Text("发消息给 AI 助手…", color = MaterialTheme.colorScheme.onSurfaceVariant)
                            inner()
                        }
                    },
                )
                Spacer(Modifier.width(6.dp))
                if (streaming) {
                    TextButton(onClick = onStop) { Text("停止", color = MaterialTheme.colorScheme.error) }
                } else {
                    Button(enabled = !busy && (draft.isNotBlank() || attachments.isNotEmpty()), onClick = onSend, shape = CircleShape) { Text("发送") }
                }
            }
        }
    }
}

@Composable
private fun MessageBubble(message: AiMessage, onCopy: (String) -> Unit, onRegenerate: (() -> Unit)?) {
    val isUser = message.role == "user"
    Column(Modifier.fillMaxWidth(), horizontalAlignment = if (isUser) Alignment.End else Alignment.Start) {
        Text(if (isUser) "你" else "AI", style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(horizontal = 8.dp, vertical = 2.dp))
        Card(
            modifier = Modifier.widthIn(max = 340.dp),
            shape = RoundedCornerShape(if (isUser) 20.dp else 16.dp),
            colors = CardDefaults.cardColors(containerColor = if (isUser) PandoraColors.AmberPale else MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.65f)),
        ) {
            Column(Modifier.padding(horizontal = 14.dp, vertical = 11.dp)) {
                if (message.content.isNotBlank()) {
                    if (isUser) {
                        Text(message.content, style = MaterialTheme.typography.bodyLarge)
                    } else {
                        Markdown(
                            markdownState = rememberMarkdownState(message.content, retainState = true),
                            modifier = Modifier.fillMaxWidth(),
                        )
                    }
                }
                if (message.attachments.isNotEmpty()) {
                    if (message.content.isNotBlank()) Spacer(Modifier.height(8.dp))
                    message.attachments.forEach { attachment ->
                        Text("▧  ${attachment.name}", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                }
                if (message.status in setOf("failed", "error", "stopped")) {
                    Spacer(Modifier.height(6.dp))
                    val fallback = if (message.status == "stopped") "回答已停止" else "回答未完成"
                    Text(message.errorMessage.ifBlank { fallback }, color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.labelSmall)
                }
            }
        }
        val canRegenerate = message.status in setOf("failed", "error", "stopped")
        if (!isUser && (message.content.isNotBlank() || canRegenerate)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                if (message.content.isNotBlank()) {
                    TextButton(onClick = { onCopy(message.content) }) { Text("复制") }
                }
                if (onRegenerate != null) TextButton(onClick = onRegenerate) { Text("重新生成") }
            }
        }
    }
}

@Composable
private fun ErrorNotice(message: String, onRetry: () -> Unit) {
    Row(
        Modifier.fillMaxWidth().padding(horizontal = 14.dp, vertical = 8.dp).clip(RoundedCornerShape(12.dp)).background(MaterialTheme.colorScheme.errorContainer).padding(start = 12.dp, end = 6.dp, top = 8.dp, bottom = 8.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Text(message, Modifier.weight(1f), color = MaterialTheme.colorScheme.onErrorContainer, style = MaterialTheme.typography.bodySmall)
        TextButton(onClick = onRetry) { Text("重试") }
    }
}
