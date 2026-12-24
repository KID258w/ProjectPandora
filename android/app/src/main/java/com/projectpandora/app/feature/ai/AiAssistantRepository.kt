package com.projectpandora.app.feature.ai

import android.content.ContentResolver
import android.net.Uri
import android.provider.OpenableColumns
import android.webkit.MimeTypeMap
import com.google.gson.JsonObject
import com.google.gson.JsonParser
import com.projectpandora.app.core.network.AiAttachmentUploadApi
import com.projectpandora.app.core.network.AiStreamingApi
import com.projectpandora.app.core.network.BusinessApi
import com.projectpandora.app.core.network.all
import com.projectpandora.app.core.network.array
import com.projectpandora.app.core.network.bool
import com.projectpandora.app.core.network.data
import com.projectpandora.app.core.network.json
import com.projectpandora.app.core.network.long
import com.projectpandora.app.core.network.obj
import com.projectpandora.app.core.network.string
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.CoroutineStart
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.awaitCancellation
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import okhttp3.MediaType.Companion.toMediaTypeOrNull
import okhttp3.RequestBody
import okio.BufferedSink
import okio.BufferedSource
import java.io.IOException
import java.util.Locale

data class AiConsent(val hasConsented: Boolean, val policyVersion: String)

data class AiConversation(
    val id: Long,
    val title: String,
    val preview: String,
    val updatedAt: String,
    val titleIsEdited: Boolean,
)

data class AiAttachment(
    val id: Long,
    val name: String,
    val mimeType: String,
    val sizeBytes: Long,
)

data class AiMessage(
    val id: Long,
    val role: String,
    val content: String,
    val status: String,
    val attachments: List<AiAttachment>,
    val createdAt: String,
    val errorMessage: String = "",
)

data class AiAttachmentSelection(
    val uri: Uri,
    val name: String,
    val mimeType: String,
    val sizeBytes: Long,
)

sealed interface AiStreamEvent {
    data class Started(val userMessageId: Long, val assistantMessageId: Long) : AiStreamEvent
    data class Delta(val text: String) : AiStreamEvent
    data class Completed(val assistantMessageId: Long, val title: String, val titleIsEdited: Boolean) : AiStreamEvent
    data class Failed(val message: String) : AiStreamEvent
}

interface AiAssistantRepository {
    suspend fun getConsent(): AiConsent
    suspend fun acceptConsent(policyVersion: String): AiConsent
    suspend fun listConversations(): List<AiConversation>
    suspend fun createConversation(): AiConversation
    suspend fun renameConversation(id: Long, title: String): AiConversation
    suspend fun deleteConversation(id: Long)
    suspend fun listMessages(conversationId: Long): List<AiMessage>
    suspend fun uploadAttachment(
        conversationId: Long,
        attachment: AiAttachmentSelection,
        onProgress: (Long, Long) -> Unit,
    ): AiAttachment
    suspend fun sendMessage(
        conversationId: Long,
        content: String,
        attachmentIds: List<Long>,
        onEvent: (AiStreamEvent) -> Unit,
    ): Boolean
    suspend fun regenerate(
        conversationId: Long,
        userMessageId: Long,
        onEvent: (AiStreamEvent) -> Unit,
    ): Boolean
}

class ApiAiAssistantRepository(
    private val businessApi: BusinessApi,
    private val streamingApi: AiStreamingApi,
    private val uploadApi: AiAttachmentUploadApi,
    private val contentResolver: ContentResolver,
) : AiAssistantRepository {
    override suspend fun getConsent(): AiConsent {
        val data = businessApi.get(ROOT + "consent/").data()
        return AiConsent(data.bool("has_consented"), data.string("current_policy_version", "1.0"))
    }

    override suspend fun acceptConsent(policyVersion: String): AiConsent {
        val data = businessApi.post(ROOT + "consent/", json {
            addProperty("policy_version", policyVersion)
            addProperty("consent", true)
        }).data()
        return AiConsent(data.bool("has_consented"), data.string("policy_version", policyVersion))
    }

    override suspend fun listConversations(): List<AiConversation> =
        businessApi.all(ROOT + "conversations/").map(::conversation)

    override suspend fun createConversation(): AiConversation =
        conversation(businessApi.post(ROOT + "conversations/", JsonObject()).data())

    override suspend fun renameConversation(id: Long, title: String): AiConversation =
        conversation(businessApi.patch(conversationPath(id), json { addProperty("title", title) }).data())

    override suspend fun deleteConversation(id: Long) {
        businessApi.delete(conversationPath(id))
    }

    override suspend fun listMessages(conversationId: Long): List<AiMessage> =
        businessApi.all(messagesPath(conversationId)).map(::message)

    override suspend fun uploadAttachment(
        conversationId: Long,
        attachment: AiAttachmentSelection,
        onProgress: (Long, Long) -> Unit,
    ): AiAttachment {
        val intent = businessApi.post(
            "${conversationPath(conversationId)}attachments/upload-intents/",
            json {
                addProperty("original_name", attachment.name)
                addProperty("mime_type", attachment.mimeType)
                addProperty("size_bytes", attachment.sizeBytes)
            },
        ).data()
        val uploadUrl = intent.string("upload_url")
        if (uploadUrl.isBlank()) throw IOException("服务器没有返回附件上传地址，请重试。")
        val headers = intent.obj("headers")?.entrySet()?.associate { (name, value) -> name to value.asString }.orEmpty()
        val body = UriRequestBody(contentResolver, attachment, onProgress)
        val uploadResponse = uploadApi.put(uploadUrl, headers, body)
        if (!uploadResponse.isSuccessful) {
            uploadResponse.errorBody()?.close()
            throw IOException("附件上传失败（${uploadResponse.code()}），请重试。")
        }
        uploadResponse.body()?.close()

        val completed = businessApi.postEmpty("${ROOT}attachments/${intent.long("attachment_id")}/complete/").data()
        return AiAttachment(
            id = completed.long("attachment_id"),
            name = completed.string("original_name", attachment.name),
            mimeType = completed.string("mime_type", attachment.mimeType),
            sizeBytes = completed.long("size_bytes", attachment.sizeBytes),
        )
    }

    override suspend fun sendMessage(
        conversationId: Long,
        content: String,
        attachmentIds: List<Long>,
        onEvent: (AiStreamEvent) -> Unit,
    ): Boolean = stream(
        path = messagesPath(conversationId),
        body = json {
            addProperty("content", content)
            add("attachment_ids", com.google.gson.JsonArray().apply { attachmentIds.forEach(::add) })
        },
        onEvent = onEvent,
    )

    override suspend fun regenerate(
        conversationId: Long,
        userMessageId: Long,
        onEvent: (AiStreamEvent) -> Unit,
    ): Boolean = stream(
        path = "${messagesPath(conversationId)}$userMessageId/regenerate/",
        body = null,
        onEvent = onEvent,
    )

    private suspend fun stream(path: String, body: JsonObject?, onEvent: (AiStreamEvent) -> Unit): Boolean {
        val response = if (body == null) streamingApi.regenerate(path) else streamingApi.send(path, body)
        if (!response.isSuccessful) {
            val detail = response.errorBody()?.use { body ->
                runCatching { JsonParser.parseString(body.string()).asJsonObject.string("message") }.getOrNull()
            }.orEmpty()
            throw IOException(detail.ifBlank { "AI 请求失败（${response.code()}），请重试。" })
        }
        val responseBody = response.body() ?: throw IOException("AI 服务没有返回流式响应，请重试。")
        // Keep a child watcher alive while reading the blocking Okio source. Parent
        // cancellation cancels this watcher immediately, closing the socket and
        // unblocking readUtf8Line instead of waiting for the stream to finish.
        val closeOnCancellation = CoroutineScope(currentCoroutineContext()).launch(
            start = CoroutineStart.UNDISPATCHED,
        ) {
            try {
                awaitCancellation()
            } finally {
                runCatching { responseBody.close() }
            }
        }
        return try {
            withContext(Dispatchers.IO) {
                responseBody.source().use { source -> AiSseParser.read(source, onEvent) }
            }
        } finally {
            closeOnCancellation.cancel()
            runCatching { responseBody.close() }
        }
    }

    private fun conversation(value: JsonObject) = AiConversation(
        id = value.long("id"),
        title = value.string("title").ifBlank { "新对话" },
        preview = value.string("last_message_preview"),
        updatedAt = value.string("updated_at", value.string("created_at")),
        titleIsEdited = value.bool("title_is_edited"),
    )

    private fun message(value: JsonObject) = AiMessage(
        id = value.long("id"),
        role = value.string("role"),
        content = value.string("content"),
        status = value.string("status"),
        attachments = value.array("attachments").map { item ->
            AiAttachment(item.long("id"), item.string("original_name"), item.string("mime_type"), item.long("size_bytes"))
        },
        createdAt = value.string("created_at"),
        errorMessage = value.string("error_message"),
    )

    private class UriRequestBody(
        private val resolver: ContentResolver,
        private val selection: AiAttachmentSelection,
        private val onProgress: (Long, Long) -> Unit,
    ) : RequestBody() {
        override fun contentType() = selection.mimeType.toMediaTypeOrNull()
        override fun contentLength() = selection.sizeBytes

        override fun writeTo(sink: BufferedSink) {
            val input = resolver.openInputStream(selection.uri) ?: throw IOException("无法读取附件 ${selection.name}，请重新选择。")
            input.use { stream ->
                val buffer = ByteArray(DEFAULT_BUFFER_SIZE)
                var uploaded = 0L
                while (true) {
                    val read = stream.read(buffer)
                    if (read < 0) break
                    sink.write(buffer, 0, read)
                    uploaded += read
                    onProgress(uploaded.coerceAtMost(selection.sizeBytes), selection.sizeBytes)
                }
                if (uploaded != selection.sizeBytes) throw IOException("附件 ${selection.name} 读取不完整，请重试。")
            }
        }
    }

    private companion object {
        const val ROOT = "api/v1/app/ai/"
        fun conversationPath(id: Long) = "${ROOT}conversations/$id/"
        fun messagesPath(id: Long) = "${conversationPath(id)}messages/"
    }
}

internal object AiSseParser {
    fun read(source: BufferedSource, onEvent: (AiStreamEvent) -> Unit): Boolean {
        var eventName = "message"
        val dataLines = mutableListOf<String>()
        var completed = false
        while (!source.exhausted()) {
            val line = source.readUtf8Line() ?: break
            if (line.isEmpty()) {
                if (dispatch(eventName, dataLines.joinToString("\n"), onEvent)) completed = true
                eventName = "message"
                dataLines.clear()
            } else if (line.startsWith("event:")) {
                eventName = line.substringAfter(':').trim()
            } else if (line.startsWith("data:")) {
                dataLines += line.substringAfter(':').trimStart()
            }
        }
        if (dataLines.isNotEmpty() && dispatch(eventName, dataLines.joinToString("\n"), onEvent)) completed = true
        return completed
    }

    private fun dispatch(name: String, data: String, onEvent: (AiStreamEvent) -> Unit): Boolean {
        if (data.isBlank()) return false
        val payload = runCatching { JsonParser.parseString(data).asJsonObject }.getOrNull() ?: return false
        when (name) {
            "message_started" -> onEvent(AiStreamEvent.Started(payload.long("user_message_id"), payload.long("assistant_message_id")))
            "assistant_delta" -> onEvent(AiStreamEvent.Delta(payload.string("delta")))
            "message_completed" -> {
                val conversation = payload.obj("conversation")
                onEvent(AiStreamEvent.Completed(
                    assistantMessageId = payload.long("assistant_message_id"),
                    title = conversation?.string("title").orEmpty(),
                    titleIsEdited = conversation?.bool("title_is_edited") ?: false,
                ))
                return true
            }
            "error" -> onEvent(AiStreamEvent.Failed(payload.string("message", "AI 服务暂时不可用，请稍后重试。")))
        }
        return false
    }
}

object AiAttachmentRules {
    const val MAX_FILES = 5
    const val MAX_SIZE_BYTES = 20L * 1024L * 1024L

    fun validate(name: String, mimeType: String, sizeBytes: Long): String? {
        val mime = mimeType.lowercase(Locale.ROOT).substringBefore(';').trim()
        val extension = name.substringAfterLast('.', "").lowercase(Locale.ROOT)
        val allowed = mime in ALLOWED_MIME_TYPES || extension in ALLOWED_EXTENSIONS
        return when {
            !allowed -> "暂不支持此文件类型：$name"
            sizeBytes <= 0 -> "无法读取文件大小：$name"
            sizeBytes > MAX_SIZE_BYTES -> "${name} 超过 20 MB 限制"
            else -> null
        }
    }

    fun validateCount(currentCount: Int, addedCount: Int): String? =
        if (currentCount + addedCount > MAX_FILES) "每条消息最多添加 5 个附件" else null

    private val ALLOWED_MIME_TYPES = setOf(
        "image/png", "image/jpeg", "image/gif", "image/webp",
        "application/pdf", "text/plain", "application/msword",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/vnd.ms-excel", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "application/vnd.ms-powerpoint", "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    )
    private val ALLOWED_EXTENSIONS = setOf("png", "jpg", "jpeg", "gif", "webp", "pdf", "txt", "doc", "docx", "xls", "xlsx", "ppt", "pptx")
}

fun readAiAttachmentSelection(contentResolver: ContentResolver, uri: Uri): AiAttachmentSelection {
    var name = "附件"
    var size = -1L
    contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE), null, null, null)?.use { cursor ->
        if (cursor.moveToFirst()) {
            val nameIndex = cursor.getColumnIndex(OpenableColumns.DISPLAY_NAME)
            if (nameIndex >= 0) name = cursor.getString(nameIndex) ?: name
            val sizeIndex = cursor.getColumnIndex(OpenableColumns.SIZE)
            if (sizeIndex >= 0 && !cursor.isNull(sizeIndex)) size = cursor.getLong(sizeIndex)
        }
    }
    val extension = name.substringAfterLast('.', "").lowercase(Locale.ROOT)
    val inferredMime = MimeTypeMap.getSingleton().getMimeTypeFromExtension(extension)
    val mime = contentResolver.getType(uri).orEmpty().ifBlank { inferredMime ?: "application/octet-stream" }
    if (size < 0) {
        contentResolver.openAssetFileDescriptor(uri, "r")?.use { size = it.length }
    }
    return AiAttachmentSelection(uri, name, mime, size)
}
