package com.projectpandora.app.core.attachments

import android.Manifest
import android.app.DownloadManager
import android.content.Context
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.os.Environment
import android.provider.OpenableColumns
import android.widget.Toast
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.content.ContextCompat
import com.google.gson.JsonObject
import com.projectpandora.app.core.network.BusinessApi
import com.projectpandora.app.core.network.data
import com.projectpandora.app.core.network.json
import com.projectpandora.app.core.network.long
import com.projectpandora.app.core.network.obj
import com.projectpandora.app.core.network.string
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import java.util.Locale

private const val MAX_FILE_BYTES = 10L * 1024 * 1024
private val directCosClient = OkHttpClient()

data class PickedBusinessFile(
    val uri: Uri,
    val name: String,
    val mimeType: String,
    val sizeBytes: Long,
)

private val mimeByExtension = mapOf(
    "pdf" to "application/pdf",
    "png" to "image/png",
    "jpg" to "image/jpeg",
    "jpeg" to "image/jpeg",
    "txt" to "text/plain",
    "doc" to "application/msword",
    "docx" to "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "xls" to "application/vnd.ms-excel",
    "xlsx" to "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
)

private val pickerMimeTypes = arrayOf(
    "application/pdf", "image/png", "image/jpeg", "text/plain", "application/msword",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.ms-excel", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
)

@Composable
fun BusinessAttachmentPicker(
    files: List<PickedBusinessFile>,
    onFilesChanged: (List<PickedBusinessFile>) -> Unit,
    existingAttachments: List<JsonObject> = emptyList(),
    onRemoveExisting: (JsonObject) -> Unit = {},
    enabled: Boolean = true,
) {
    val context = LocalContext.current
    val launcher = rememberLauncherForActivityResult(ActivityResultContracts.OpenMultipleDocuments()) { uris ->
        val remainingSlots = (10 - existingAttachments.size - files.size).coerceAtLeast(0)
        val available = uris.distinct().filter { uri -> files.none { it.uri == uri } }
        if (available.size > remainingSlots) {
            Toast.makeText(context, "一个附件组最多选择 10 个文件。", Toast.LENGTH_SHORT).show()
        }
        val additions = available.take(remainingSlots).mapNotNull { uri -> readPickedFile(context, uri) }
        onFilesChanged(files + additions)
    }

    Column(verticalArrangement = Arrangement.spacedBy(7.dp)) {
        Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            Text("附件（选填，最多 10 个，每个不超过 10 MiB）", color = Color(0xFF67748B), fontSize = 12.sp)
            OutlinedButton(
                enabled = enabled && existingAttachments.size + files.size < 10,
                onClick = { launcher.launch(pickerMimeTypes) },
            ) { Text("选择文件") }
        }
        existingAttachments.forEach { attachment ->
            AttachmentNameRow(
                name = attachment.string("original_name"),
                mimeType = attachment.string("mime_type"),
                sizeBytes = attachment.long("size_bytes"),
                action = "移除",
                enabled = enabled,
                onAction = { onRemoveExisting(attachment) },
            )
        }
        files.forEach { file ->
            AttachmentNameRow(
                name = file.name,
                mimeType = file.mimeType,
                sizeBytes = file.sizeBytes,
                action = "移除",
                enabled = enabled,
                onAction = { onFilesChanged(files.filterNot { it.uri == file.uri }) },
            )
        }
    }
}

@Composable
fun BusinessAttachmentList(api: BusinessApi, attachments: List<JsonObject>) {
    val context = LocalContext.current.applicationContext
    val scope = rememberCoroutineScope()
    var pendingAttachment by remember { mutableStateOf<JsonObject?>(null) }
    val startDownload: (JsonObject) -> Unit = { attachment ->
        scope.launch {
            try {
                val path = "api/v1/app/attachments/${attachment.long("id")}/download-url/"
                val signed = api.get(path).data()
                enqueueDownload(
                    context = context,
                    url = signed.string("url"),
                    name = attachment.string("original_name"),
                    mimeType = attachment.string("mime_type"),
                )
            } catch (failure: Exception) {
                Toast.makeText(context, "获取附件下载地址失败：${failure.message.orEmpty()}", Toast.LENGTH_LONG).show()
            }
        }
    }
    val storagePermissionLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.RequestPermission(),
    ) { granted ->
        val attachment = pendingAttachment
        pendingAttachment = null
        if (granted && attachment != null) startDownload(attachment)
        else Toast.makeText(context, "需要存储权限才能将文件保存到下载目录。", Toast.LENGTH_LONG).show()
    }
    if (attachments.isEmpty()) return
    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Text("附件", color = Color(0xFF758198), fontSize = 12.sp)
        attachments.forEach { attachment ->
            AttachmentNameRow(
                name = attachment.string("original_name"),
                mimeType = attachment.string("mime_type"),
                sizeBytes = attachment.long("size_bytes"),
                action = "下载",
                onAction = {
                    if (Build.VERSION.SDK_INT <= Build.VERSION_CODES.P &&
                        ContextCompat.checkSelfPermission(
                            context, Manifest.permission.WRITE_EXTERNAL_STORAGE,
                        ) != PackageManager.PERMISSION_GRANTED
                    ) {
                        pendingAttachment = attachment
                        storagePermissionLauncher.launch(Manifest.permission.WRITE_EXTERNAL_STORAGE)
                    } else {
                        startDownload(attachment)
                    }
                },
            )
        }
    }
}

@Composable
private fun AttachmentNameRow(
    name: String,
    mimeType: String,
    sizeBytes: Long,
    action: String? = null,
    enabled: Boolean = true,
    onAction: () -> Unit = {},
) {
    val extension = remember(name) { name.substringAfterLast('.', "FILE").uppercase(Locale.ROOT).take(4) }
    Row(
        Modifier.fillMaxWidth().background(Color(0xFFF5F7FA), RoundedCornerShape(10.dp)).padding(start = 8.dp, end = 4.dp, top = 5.dp, bottom = 5.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        Surface(color = if (mimeType.startsWith("image/")) Color(0xFFE9F4FF) else Color(0xFFFFF1E3), shape = RoundedCornerShape(6.dp)) {
            Text(extension, Modifier.padding(horizontal = 7.dp, vertical = 5.dp), color = Color(0xFF45628D), fontWeight = FontWeight.Bold, fontSize = 9.sp)
        }
        Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(1.dp)) {
            Text(name, color = Color(0xFF344158), fontSize = 12.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
            if (sizeBytes >= 0) Text(formatAttachmentSize(sizeBytes), color = Color(0xFF8A94A7), fontSize = 10.sp)
        }
        if (action != null) TextButton(enabled = enabled, onClick = onAction) { Text(action, fontSize = 12.sp) }
    }
}

suspend fun uploadPickedBusinessFiles(
    context: Context,
    api: BusinessApi,
    files: List<PickedBusinessFile>,
    purpose: String,
    taskId: Long? = null,
    cachedIds: Map<String, Long> = emptyMap(),
    onUploaded: (uri: String, id: Long) -> Unit = { _, _ -> },
): List<Long> {
    val result = mutableListOf<Long>()
    for (file in files) {
        val cacheKey = file.uri.toString()
        val cached = cachedIds[cacheKey]
        if (cached != null) {
            result += cached
            continue
        }
        val bytes = withContext(Dispatchers.IO) {
            context.contentResolver.openInputStream(file.uri)?.use { it.readBytes() }
        } ?: throw IllegalStateException("无法读取文件：${file.name}")
        if (bytes.size > MAX_FILE_BYTES) throw IllegalArgumentException("${file.name} 超过 10 MiB。")
        val ext = file.name.substringAfterLast('.', "").lowercase(Locale.ROOT)
        val mime = mimeByExtension[ext] ?: file.mimeType
        val intentBody = json {
            addProperty("purpose", purpose)
            addProperty("original_name", file.name)
            addProperty("mime_type", mime)
            addProperty("size_bytes", bytes.size)
            taskId?.let { addProperty("task_id", it) }
        }
        val intent = api.post("api/v1/app/attachments/upload-intents/", intentBody).data()
        val attachmentId = intent.long("attachment_id")
        if (attachmentId <= 0L) throw IllegalStateException("服务器没有返回附件编号。")
        val headers = intent.obj("headers")
        val requestBuilder = Request.Builder().url(intent.string("upload_url"))
            .put(bytes.toRequestBody(mime.toMediaType()))
        headers?.entrySet()?.forEach { (header, value) -> requestBuilder.header(header, value.asString) }
        val uploadResponse = withContext(Dispatchers.IO) {
            directCosClient.newCall(requestBuilder.build()).execute().use { response ->
                Triple(response.isSuccessful, response.code, response.body?.string().orEmpty())
            }
        }
        if (!uploadResponse.first) throw IllegalStateException("COS 上传失败（HTTP ${uploadResponse.second}）。")
        api.post("api/v1/app/attachments/$attachmentId/complete/")
        result += attachmentId
        onUploaded(cacheKey, attachmentId)
    }
    return result
}

private fun readPickedFile(context: Context, uri: Uri): PickedBusinessFile? {
    var name = ""
    var size = -1L
    context.contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE), null, null, null)?.use { cursor ->
        if (cursor.moveToFirst()) {
            val nameColumn = cursor.getColumnIndex(OpenableColumns.DISPLAY_NAME)
            val sizeColumn = cursor.getColumnIndex(OpenableColumns.SIZE)
            if (nameColumn >= 0) name = cursor.getString(nameColumn).orEmpty()
            if (sizeColumn >= 0) size = cursor.getLong(sizeColumn)
        }
    }
    if (name.isBlank()) name = uri.lastPathSegment?.substringAfterLast('/') ?: "附件"
    val ext = name.substringAfterLast('.', "").lowercase(Locale.ROOT)
    val mime = mimeByExtension[ext] ?: context.contentResolver.getType(uri).orEmpty()
    return PickedBusinessFile(uri, name, mime, size)
}

private fun enqueueDownload(context: Context, url: String, name: String, mimeType: String) {
    if (url.isBlank()) throw IllegalStateException("服务器没有返回下载地址。")
    val safeName = name.replace(Regex("[\\\\/\\r\\n]"), "_").ifBlank { "attachment" }
    val request = DownloadManager.Request(Uri.parse(url))
        .setTitle(safeName)
        .setDescription("Pandora 附件")
        .setMimeType(mimeType)
        .setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED)
        .setDestinationInExternalPublicDir(Environment.DIRECTORY_DOWNLOADS, safeName)
    val manager = context.getSystemService(Context.DOWNLOAD_SERVICE) as DownloadManager
    manager.enqueue(request)
    Toast.makeText(context, "已开始下载，完成后可在“下载”中查看。", Toast.LENGTH_SHORT).show()
}

private fun formatAttachmentSize(bytes: Long): String = when {
    bytes >= 1024 * 1024 -> "%.1f MiB".format(Locale.ROOT, bytes / (1024.0 * 1024.0))
    bytes >= 1024 -> "%.0f KiB".format(Locale.ROOT, bytes / 1024.0)
    else -> "$bytes B"
}
