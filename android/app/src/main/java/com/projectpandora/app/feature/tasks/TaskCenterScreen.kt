package com.projectpandora.app.feature.tasks

import android.widget.NumberPicker
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.Alignment
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.viewinterop.AndroidView
import com.google.gson.JsonElement
import com.google.gson.JsonNull
import com.google.gson.JsonObject
import com.projectpandora.app.core.attachments.BusinessAttachmentList
import com.projectpandora.app.core.attachments.BusinessAttachmentPicker
import com.projectpandora.app.core.attachments.PickedBusinessFile
import com.projectpandora.app.core.attachments.uploadPickedBusinessFiles
import com.projectpandora.app.core.network.*
import com.projectpandora.app.feature.tags.TagChipList
import com.projectpandora.app.feature.tags.TagSelectionDialog
import com.projectpandora.app.ui.*
import com.projectpandora.app.ui.theme.PandoraColors as C
import kotlinx.coroutines.launch
import kotlinx.coroutines.delay
import java.text.SimpleDateFormat
import java.util.Calendar
import java.util.Locale

private const val ROOT = "api/v1/app/"
private val taskDateTimeFormat get() = SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ssXXX", Locale.US)
private val taskDateFormat get() = SimpleDateFormat("yyyy-MM-dd", Locale.US)
private val taskDateTimeDisplayFormat get() = SimpleDateFormat("yyyy-MM-dd HH:mm", Locale.US)

private fun parseTaskDateTime(value: String?): Calendar = Calendar.getInstance().apply {
    if (!value.isNullOrBlank()) runCatching { taskDateTimeFormat.parse(value) }.getOrNull()?.let { time = it }
}

private fun parseTaskTimestamp(value: String): Long? {
    val normalized = value.replace(Regex("\\.(\\d{3})\\d+(?=Z|[+-]\\d{2}:\\d{2}$)"), ".$1")
    return listOf("yyyy-MM-dd'T'HH:mm:ss.SSSXXX", "yyyy-MM-dd'T'HH:mm:ssXXX")
        .firstNotNullOfOrNull { pattern ->
            runCatching {
                SimpleDateFormat(pattern, Locale.US).apply { isLenient = false }.parse(normalized)?.time
            }.getOrNull()
        }
}

private fun isOverdueTask(row: JsonObject, nowMillis: Long): Boolean =
    row.string("approval_status") == "approved" &&
        row.string("lifecycle_status") == "active" &&
        row.string("completion_status") == "unfinished" &&
        (parseTaskTimestamp(row.string("due_at"))?.let { it < nowMillis } == true)

private fun parseTaskDate(value: String?): Calendar = Calendar.getInstance().apply {
    if (!value.isNullOrBlank()) runCatching { taskDateFormat.parse(value) }.getOrNull()?.let { time = it }
}

private fun formatTaskDateTime(value: String?): String =
    value?.takeIf(String::isNotBlank)?.let { runCatching { taskDateTimeDisplayFormat.format(taskDateTimeFormat.parse(it)!!) }.getOrNull() }.orEmpty()

private fun formatTaskDateTimeApi(calendar: Calendar): String = taskDateTimeFormat.format(calendar.time)
private fun formatTaskDateApi(calendar: Calendar): String = taskDateFormat.format(calendar.time)

private fun businessRoleLabel(role: String): String = when (role) {
    "founder" -> "创始人"
    "department_manager" -> "部门经理"
    "team_leader" -> "团队长"
    "employee" -> "员工"
    else -> role.ifBlank { "职位未知" }
}
private fun assigneeOptionLabel(person: JsonObject, currentUserId: Long, currentUserRole: String): String {
    val name = person.string("display_name")
    if (person.long("id") == currentUserId) return "$name（你）"

    val personRole = person.string("business_role")
    val organization = when {
        currentUserRole == "department_manager" && personRole == "team_leader" -> person.string("team_name")
        currentUserRole == "founder" && personRole == "department_manager" -> person.string("department_name")
        personRole == "team_leader" || personRole == "employee" -> person.string("team_name")
        personRole == "department_manager" -> person.string("department_name")
        else -> ""
    }
    val roleAndOrg = listOf(businessRoleLabel(personRole), organization).filter(String::isNotBlank).joinToString(" · ")
    return if (roleAndOrg.isBlank()) name else "$name（$roleAndOrg）"
}

@Composable
fun TaskCenterScreen(api: BusinessApi, onBack: () -> Unit, initialTaskId: Long? = null, initialApprovalContext: Boolean = false, initialApprovalCenter: Boolean = false, initialSubordinateId: Long? = null, forceReadOnly: Boolean = false) {
    val scope = rememberCoroutineScope()
    var page by remember { mutableStateOf(if (initialTaskId != null) "detail" else if (initialApprovalCenter) "approval" else "list") }
    var approvalCenterDestination by remember { mutableStateOf(initialApprovalCenter) }
    var section by remember { mutableStateOf(if (initialApprovalCenter) "inbox" else if (initialSubordinateId != null) "subordinates" else "mine") }
    var role by remember { mutableStateOf("") }
    var detailOrigin by remember { mutableStateOf(if (initialTaskId != null) "external" else "list") }
    var approvalVerified by remember { mutableStateOf(false) }
    var showFilter by remember { mutableStateOf(false) }
    var taskId by remember { mutableLongStateOf(initialTaskId ?: 0L) }
    var task by remember { mutableStateOf<JsonObject?>(null) }
    var rows by remember { mutableStateOf<List<JsonObject>>(emptyList()) }
    var pinnedRows by remember { mutableStateOf<List<JsonObject>>(emptyList()) }
    var pinTarget by remember { mutableStateOf<JsonObject?>(null) }
    var pinActionError by remember { mutableStateOf("") }
    var pinBusy by remember { mutableStateOf(false) }
    var history by remember { mutableStateOf<List<JsonObject>>(emptyList()) }
    var me by remember { mutableLongStateOf(0L) }
    var error by remember { mutableStateOf("") }; var busy by remember { mutableStateOf(false) }
    var reload by remember { mutableIntStateOf(0) }
    var currentTimeMillis by remember { mutableLongStateOf(System.currentTimeMillis()) }
    var status by remember { mutableStateOf("all") }; var lifecycle by remember { mutableStateOf("active") }
    var startDate by remember { mutableStateOf("") }; var endDate by remember { mutableStateOf("") }
    var estimatedStartFromDate by remember { mutableStateOf("") }; var estimatedStartToDate by remember { mutableStateOf("") }
    var subordinateScope by remember { mutableStateOf("assigned") }
    var selectedPerson by remember { mutableStateOf<JsonObject?>(null) }
    var targetLoading by remember(initialSubordinateId) { mutableStateOf(initialSubordinateId != null) }
    var targetReload by remember { mutableIntStateOf(0) }
    LaunchedEffect(Unit) { try { val current = api.get(ROOT + "me/").data(); me = current.long("id"); role = current.string("business_role") } catch (e: Exception) { error = e.businessMessage() } }
    LaunchedEffect(page) {
        if (page == "list") {
            while (true) {
                currentTimeMillis = System.currentTimeMillis()
                delay(30_000L)
            }
        }
    }
    LaunchedEffect(initialSubordinateId, targetReload) {
        if (initialSubordinateId != null) {
            targetLoading = true
            try {
                selectedPerson = api.get(ROOT + "organization/members/$initialSubordinateId/").data()
            } catch (e: Exception) {
                error = e.businessMessage()
            } finally {
                targetLoading = false
            }
        }
    }
    LaunchedEffect(section, reload, page, selectedPerson, targetLoading) {
        if (page != "list" && page != "approval") return@LaunchedEffect
        if (section == "subordinates" && (selectedPerson == null || targetLoading)) {
            busy = targetLoading
            return@LaunchedEffect
        }
        busy = true; error = ""; rows = emptyList(); pinnedRows = emptyList()
        try {
            val filters = mutableMapOf("completion_status" to status, "lifecycle_status" to lifecycle)
            if (startDate.isNotBlank()) filters["due_from"] = startDate
            if (endDate.isNotBlank()) filters["due_to"] = endDate
            if (estimatedStartFromDate.isNotBlank()) filters["estimated_start_from"] = estimatedStartFromDate
            if (estimatedStartToDate.isNotBlank()) filters["estimated_start_to"] = estimatedStartToDate
            rows = when (section) {
                "inbox", "outbox" -> api.all(ROOT + "task-approvals/$section/")
                "subordinates" -> { filters["task_scope"] = subordinateScope; selectedPerson?.let { filters["user_id"] = it.long("id").toString() }; api.all(ROOT + "tasks/subordinates/", filters) }
                else -> { filters["scope"] = section; api.all(ROOT + "tasks/", filters) }
            }
            if (page == "list" && section != "subordinates") {
                pinnedRows = api.all(ROOT + "tasks/pinned/")
            }
        } catch (e: Exception) { error = e.businessMessage() } finally { busy = false }
    }
    LaunchedEffect(taskId, page, reload) {
        if (page != "detail" || taskId == 0L) return@LaunchedEffect
        busy = true; error = ""; task = null; approvalVerified = false
        try {
            task = api.get(ROOT + "tasks/$taskId/").data()
            if ((detailOrigin == "approval" && section == "inbox") || (detailOrigin == "external" && initialApprovalContext)) {
                approvalVerified = api.all(ROOT + "task-approvals/inbox/").any { it.long("task_id") == taskId && it.string("approval_status") == "pending" }
            }
            history = api.get(ROOT + "tasks/$taskId/history/").data().array("results")
        }
        catch (e: Exception) {
            if (initialApprovalContext && e is retrofit2.HttpException && e.code() == 404) {
                // If the approval ended after the notification was loaded, return to that
                // notification list instead of exposing a dead task-detail route.
                onBack()
            } else {
                error = e.businessMessage()
            }
        } finally { busy = false }
    }
    fun open(id: Long) { taskId = id; detailOrigin = page; page = "detail" }
    fun back() { when { page == "list" -> onBack(); page == "approval" && approvalCenterDestination -> onBack(); page == "approval" -> { section = "mine"; page = "list"; reload++ }; page == "detail" && detailOrigin == "external" -> onBack(); page == "detail" -> { page = detailOrigin; reload++ }; page == "form" && task != null -> { page = "detail"; reload++ }; else -> { page = "list"; reload++ } } }
    BackHandler(enabled = page != "list" && !showFilter) { back() }
    if (page == "form") {
        TaskForm(api, task, me, role, onBack = ::back, onSaved = { page = if (task == null) "list" else "detail"; reload++ })
        return
    }
    if (page == "detail") {
        TaskDetail(api, task, history, me, approvalVerified, forceReadOnly || (detailOrigin == "list" && section == "subordinates"), busy, error, onBack = ::back,
            onEdit = { page = "form" }, onRefresh = { reload++ }, onApprovalReturned = ::back)
        return
    }
    val canInspect = role in setOf("founder", "department_manager", "team_leader")
    val canInbox = canInspect
    val canOutbox = role in setOf("department_manager", "team_leader", "employee")
    val pinnedTaskIds = remember(pinnedRows) { pinnedRows.mapTo(mutableSetOf()) { it.long("id") } }
    val ordinaryRows = if (section == "subordinates") rows else rows.filterNot { it.long("id") in pinnedTaskIds }
    Box(Modifier.fillMaxSize()) {
        PageColumn {
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                BackButton(::back)
                Spacer(Modifier.weight(1f))
                if (page == "list" && (canInbox || canOutbox)) {
                    OutlinedButton(onClick = { section = if (canInbox) "inbox" else "outbox"; page = "approval" }) { Text("审批中心") }
                }
            }
            PageTitle(if (page == "approval") "审批中心" else if (section == "subordinates") "下属任务" else "任务中心", small = true)
            if (page == "list" && section != "subordinates" && pinnedRows.isNotEmpty()) {
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    Text("置顶任务", color = C.Ink, fontWeight = FontWeight.SemiBold, fontSize = 15.sp)
                    Spacer(Modifier.width(8.dp))
                    Text("长按可取消置顶 · 不受当前筛选影响", color = C.Muted, fontSize = 11.sp)
                }
                TaskTable(
                    pinnedRows,
                    currentTimeMillis,
                    onOpen = { row -> open(row.long("id")) },
                    onLongPress = { row -> pinActionError = ""; pinTarget = row },
                )
            }
            if (page == "approval") {
                Text("按审批流程处理任务；待审批任务不会进入普通任务列表。", color = C.Muted, fontSize = 13.sp)
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    if (canInbox) FilterChip(selected = section == "inbox", onClick = { section = "inbox" }, label = { Text("待你审批${if (section == "inbox") " · ${rows.size}" else ""}") })
                    if (canOutbox) FilterChip(selected = section == "outbox", onClick = { section = "outbox" }, label = { Text("待上级审批${if (section == "outbox") " · ${rows.size}" else ""}") })
                }
            } else {
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                    Text(if (section == "subordinates") selectedPerson?.let { "${it.string("display_name")} · ${businessRoleLabel(it.string("business_role"))}" } ?: "下属" else when (section) { "created" -> "我创建的"; "all" -> "全部任务"; else -> "我的任务" }, Modifier.weight(1f), fontWeight = FontWeight.SemiBold, color = C.Ink)
                    OutlinedButton(onClick = { showFilter = true }) { Text("筛选") }
                }
                if (section == "subordinates") Text("下属任务 · 只读", color = C.Muted, fontSize = 12.sp)
            }
            if (busy) CircularProgressIndicator()
            if (error.isNotBlank()) {
                Note(error)
                TextButton(onClick = {
                    if (section == "subordinates" && selectedPerson == null) targetReload++ else reload++
                }) { Text("重试") }
            }
            if (!busy && ordinaryRows.isEmpty() && error.isBlank()
                && !(page == "list" && section != "subordinates" && pinnedRows.isNotEmpty() && rows.isEmpty())) TaskEmptyState(
                when {
                    page == "approval" && section == "inbox" -> "目前没有待你审批的任务。"
                    page == "approval" -> "目前没有待上级审批或退回待修改的任务。"
                    section == "subordinates" -> "当前筛选下没有已审批的下属任务。"
                    pinnedRows.isNotEmpty() && rows.isNotEmpty() -> "当前筛选下没有其他任务。"
                    else -> "没有符合条件的任务。"
                },
            )
            if (page == "approval") {
                rows.forEach { row ->
                    val id = row.long("task_id", row.long("id"))
                    ApprovalQueueCard(row, section == "inbox") { open(id) }
                }
            } else if (ordinaryRows.isNotEmpty()) {
                Text(
                    if (section == "subordinates") "左右滑动查看完整信息" else "左右滑动查看 · 长按任务可置顶",
                    color = C.Muted,
                    fontSize = 12.sp,
                )
                TaskTable(
                    ordinaryRows,
                    currentTimeMillis,
                    onOpen = { row -> open(row.long("task_id", row.long("id"))) },
                    onLongPress = if (section == "subordinates") null else { row -> pinActionError = ""; pinTarget = row },
                )
            }
            Spacer(Modifier.height(80.dp))
        }
        if (page == "list" && section != "subordinates") FloatingActionButton(onClick = { task = null; detailOrigin = "list"; page = "form" }, modifier = Modifier.align(Alignment.BottomEnd).padding(16.dp).testTag("create-task").semantics { contentDescription = "创建任务" }, shape = androidx.compose.foundation.shape.CircleShape) { Text("＋") }
    }
    pinTarget?.let { target ->
        val selectedTaskId = target.long("id")
        val isPinned = selectedTaskId in pinnedTaskIds
        AlertDialog(
            onDismissRequest = { if (!pinBusy) { pinTarget = null; pinActionError = "" } },
            title = { Text(if (isPinned) "取消置顶任务" else "置顶任务") },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text(target.string("title", "未命名任务"), color = C.Ink)
                    if (pinActionError.isNotBlank()) Text(pinActionError, color = C.Error, fontSize = 12.sp)
                }
            },
            confirmButton = {
                TextButton(enabled = !pinBusy, onClick = {
                    scope.launch {
                        pinBusy = true
                        pinActionError = ""
                        try {
                            val path = ROOT + "tasks/$selectedTaskId/pin/"
                            if (isPinned) api.delete(path) else api.postEmpty(path)
                            pinTarget = null
                            reload++
                        } catch (e: Exception) {
                            pinActionError = e.businessMessage()
                        } finally {
                            pinBusy = false
                        }
                    }
                }) { Text(if (pinBusy) "处理中…" else if (isPinned) "取消置顶" else "置顶任务") }
            },
            dismissButton = { TextButton(enabled = !pinBusy, onClick = { pinTarget = null; pinActionError = "" }) { Text("取消") } },
        )
    }
    if (showFilter && page == "list") {
        var draftSection by remember { mutableStateOf(section) }
        var draftStatus by remember { mutableStateOf(status) }
        var draftLifecycle by remember { mutableStateOf(lifecycle) }
        var draftStart by remember { mutableStateOf(startDate) }
        var draftEnd by remember { mutableStateOf(endDate) }
        var draftEstimatedStartFrom by remember { mutableStateOf(estimatedStartFromDate) }
        var draftEstimatedStartTo by remember { mutableStateOf(estimatedStartToDate) }
        var draftScope by remember { mutableStateOf(subordinateScope) }
        var showStartDateWheel by remember { mutableStateOf(false) }
        var showEndDateWheel by remember { mutableStateOf(false) }
        var showEstimatedStartFromWheel by remember { mutableStateOf(false) }
        var showEstimatedStartToWheel by remember { mutableStateOf(false) }
        val rangeError = when {
            draftEstimatedStartFrom.isNotBlank() && draftEstimatedStartTo.isNotBlank() && draftEstimatedStartFrom > draftEstimatedStartTo -> "预计开始日期结束日不能早于起始日。"
            draftStart.isNotBlank() && draftEnd.isNotBlank() && draftStart > draftEnd -> "截止日期结束日不能早于起始日。"
            else -> null
        }
        AlertDialog(onDismissRequest = { showFilter = false }, title = { Text("筛选任务") }, text = {
        Column(Modifier.heightIn(max = 520.dp).verticalScroll(rememberScrollState())) {
            Text("任务范围")
            if (section == "subordinates") {
                Row { listOf("assigned" to "承担的", "created" to "创建的").forEach { (v, label) -> TextButton(onClick = { draftScope = v }) { Text(if (draftScope == v) "✓$label" else label) } } }
            } else Row { listOf("mine" to "我的任务", "created" to "我创建的", "all" to "全部").forEach { (v, label) -> TextButton(onClick = { draftSection = v }) { Text(if (draftSection == v) "✓$label" else label) } } }
            Text("完成状态")
            Row { listOf("all" to "全部", "unfinished" to "未完成", "completed" to "已完成").forEach { (v, label) -> TextButton(onClick = { draftStatus = v }) { Text(if (draftStatus == v) "✓$label" else label) } } }
            Row { listOf("active" to "进行中", "cancelled" to "已归档", "all" to "全部").forEach { (v, label) -> TextButton(onClick = { draftLifecycle = v }) { Text(if (draftLifecycle == v) "✓$label" else label) } } }
            WheelDateFilterField("预计开始日期起", draftEstimatedStartFrom, onClick = { showEstimatedStartFromWheel = true }, onClear = { draftEstimatedStartFrom = "" })
            WheelDateFilterField("预计开始日期止", draftEstimatedStartTo, onClick = { showEstimatedStartToWheel = true }, onClear = { draftEstimatedStartTo = "" })
            WheelDateFilterField("截止日期起", draftStart, onClick = { showStartDateWheel = true }, onClear = { draftStart = "" })
            WheelDateFilterField("截止日期止", draftEnd, onClick = { showEndDateWheel = true }, onClear = { draftEnd = "" })
            if (rangeError != null) Text(rangeError, color = MaterialTheme.colorScheme.error, fontSize = 12.sp)
        }
    }, confirmButton = { TextButton(onClick = { if (rangeError == null) { if (section != "subordinates") section = draftSection; status = draftStatus; lifecycle = draftLifecycle; startDate = draftStart; endDate = draftEnd; estimatedStartFromDate = draftEstimatedStartFrom; estimatedStartToDate = draftEstimatedStartTo; subordinateScope = draftScope; showFilter = false; reload++ } }) { Text("应用筛选") } }, dismissButton = { TextButton(onClick = { showFilter = false }) { Text("取消") } })
        if (showEstimatedStartFromWheel) {
            TaskDateWheelDialog(
                title = "选择预计开始起始日",
                initialDate = draftEstimatedStartFrom,
                onDismiss = { showEstimatedStartFromWheel = false },
                onConfirm = { draftEstimatedStartFrom = it; showEstimatedStartFromWheel = false },
            )
        }
        if (showEstimatedStartToWheel) {
            TaskDateWheelDialog(
                title = "选择预计开始结束日",
                initialDate = draftEstimatedStartTo,
                onDismiss = { showEstimatedStartToWheel = false },
                onConfirm = { draftEstimatedStartTo = it; showEstimatedStartToWheel = false },
            )
        }
        if (showStartDateWheel) {
            TaskDateWheelDialog(
                title = "选择截止起始日",
                initialDate = draftStart,
                onDismiss = { showStartDateWheel = false },
                onConfirm = { draftStart = it; showStartDateWheel = false },
            )
        }
        if (showEndDateWheel) {
            TaskDateWheelDialog(
                title = "选择截止结束日",
                initialDate = draftEnd,
                onDismiss = { showEndDateWheel = false },
                onConfirm = { draftEnd = it; showEndDateWheel = false },
            )
        }
    }

}

@Composable
private fun TaskEmptyState(message: String) {
    Card(
        modifier = Modifier.fillMaxWidth(),
        shape = RoundedCornerShape(18.dp),
        colors = CardDefaults.cardColors(containerColor = Color.White),
        border = BorderStroke(1.dp, C.Line),
    ) {
        Text(message, Modifier.fillMaxWidth().padding(20.dp), color = C.Muted, textAlign = androidx.compose.ui.text.style.TextAlign.Center)
    }
}

@Composable
private fun WheelDateTimeField(label: String, value: String, modifier: Modifier = Modifier, onClick: () -> Unit) {
    OutlinedButton(
        onClick = onClick,
        modifier = modifier.heightIn(min = 64.dp),
        shape = RoundedCornerShape(14.dp),
        contentPadding = PaddingValues(horizontal = 12.dp, vertical = 8.dp),
    ) {
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                Text(label, color = C.Muted, fontSize = 11.sp)
                Text(value.takeIf(String::isNotBlank)?.let(::formatTaskDateTime) ?: "选择日期和时间", color = C.Ink, fontSize = 13.sp)
            }
            Text("转盘选择", color = C.Blue, fontSize = 11.sp)
        }
    }
}

@Composable
private fun WheelDateFilterField(label: String, value: String, onClick: () -> Unit, onClear: () -> Unit) {
    Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
        Text(label, color = C.Muted, fontSize = 12.sp)
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            OutlinedButton(
                onClick = onClick,
                modifier = Modifier.weight(1f).height(48.dp),
                shape = RoundedCornerShape(12.dp),
                contentPadding = PaddingValues(horizontal = 12.dp),
            ) {
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                    Text(value.ifBlank { "不限日期" }, color = if (value.isBlank()) C.Muted else C.Ink)
                    Text("选择日期", color = C.Blue, fontSize = 11.sp)
                }
            }
            if (value.isNotBlank()) TextButton(onClick = onClear) { Text("清除") }
        }
    }
}

@Composable
private fun TaskWheelNumberPicker(
    label: String,
    value: Int,
    minValue: Int,
    maxValue: Int,
    modifier: Modifier,
    wrap: Boolean = false,
    displayValue: (Int) -> String = { it.toString() },
    onValueChange: (Int) -> Unit,
) {
    Column(modifier, horizontalAlignment = Alignment.CenterHorizontally) {
        Text(label, color = C.Muted, fontSize = 11.sp)
        AndroidView(
            modifier = Modifier.fillMaxWidth().height(132.dp),
            factory = { context ->
                NumberPicker(context).apply {
                    wrapSelectorWheel = wrap
                    descendantFocusability = NumberPicker.FOCUS_BLOCK_DESCENDANTS
                    setOnValueChangedListener { _, _, newValue -> onValueChange(newValue) }
                }
            },
            update = { picker ->
                if (picker.minValue != minValue || picker.maxValue != maxValue) {
                    picker.displayedValues = null
                    picker.maxValue = maxValue
                    picker.minValue = minValue
                }
                val safeValue = value.coerceIn(minValue, maxValue)
                if (picker.value != safeValue) picker.value = safeValue
                picker.wrapSelectorWheel = wrap
                val labels = (minValue..maxValue).map(displayValue).toTypedArray()
                if (picker.displayedValues?.contentEquals(labels) != true) picker.displayedValues = labels
            },
        )
    }
}

@Composable
private fun TaskDateTimeWheelDialog(
    title: String,
    initialValue: String,
    onDismiss: () -> Unit,
    onConfirm: (String) -> Unit,
) {
    val initial = remember(initialValue) { parseTaskDateTime(initialValue) }
    var year by remember(initialValue) { mutableIntStateOf(initial.get(Calendar.YEAR)) }
    var month by remember(initialValue) { mutableIntStateOf(initial.get(Calendar.MONTH) + 1) }
    var day by remember(initialValue) { mutableIntStateOf(initial.get(Calendar.DAY_OF_MONTH)) }
    var hour by remember(initialValue) { mutableIntStateOf(initial.get(Calendar.HOUR_OF_DAY)) }
    var minute by remember(initialValue) { mutableIntStateOf(initial.get(Calendar.MINUTE)) }

    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(title) },
        text = {
            Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("日期", color = C.Ink, fontWeight = FontWeight.SemiBold, fontSize = 13.sp)
                Row(Modifier.fillMaxWidth()) {
                    TaskWheelNumberPicker("年", year, 1900, 2100, Modifier.weight(1f)) { year = it; day = minOf(day, daysInTaskMonth(year, month)) }
                    TaskWheelNumberPicker("月", month, 1, 12, Modifier.weight(1f), wrap = true, displayValue = { "%02d".format(Locale.US, it) }) { month = it; day = minOf(day, daysInTaskMonth(year, month)) }
                    TaskWheelNumberPicker("日", day, 1, daysInTaskMonth(year, month), Modifier.weight(1f), displayValue = { "%02d".format(Locale.US, it) }) { day = it }
                }
                Text("时间（精确到分钟）", color = C.Ink, fontWeight = FontWeight.SemiBold, fontSize = 13.sp)
                Row(Modifier.fillMaxWidth()) {
                    TaskWheelNumberPicker("时", hour, 0, 23, Modifier.weight(1f), wrap = true, displayValue = { "%02d".format(Locale.US, it) }) { hour = it }
                    TaskWheelNumberPicker("分", minute, 0, 59, Modifier.weight(1f), wrap = true, displayValue = { "%02d".format(Locale.US, it) }) { minute = it }
                }
            }
        },
        confirmButton = {
            TextButton(onClick = {
                val calendar = Calendar.getInstance().apply {
                    clear()
                    set(year, month - 1, day, hour, minute, 0)
                }
                onConfirm(formatTaskDateTimeApi(calendar))
            }) { Text("确定") }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text("取消") } },
    )
}

@Composable
private fun TaskDateWheelDialog(
    title: String,
    initialDate: String,
    onDismiss: () -> Unit,
    onConfirm: (String) -> Unit,
) {
    val initial = remember(initialDate) { parseTaskDate(initialDate) }
    var year by remember(initialDate) { mutableIntStateOf(initial.get(Calendar.YEAR)) }
    var month by remember(initialDate) { mutableIntStateOf(initial.get(Calendar.MONTH) + 1) }
    var day by remember(initialDate) { mutableIntStateOf(initial.get(Calendar.DAY_OF_MONTH)) }

    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(title) },
        text = {
            Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("日期筛选只精确到日", color = C.Muted, fontSize = 12.sp)
                Row(Modifier.fillMaxWidth()) {
                    TaskWheelNumberPicker("年", year, 1900, 2100, Modifier.weight(1f)) { year = it; day = minOf(day, daysInTaskMonth(year, month)) }
                    TaskWheelNumberPicker("月", month, 1, 12, Modifier.weight(1f), wrap = true, displayValue = { "%02d".format(Locale.US, it) }) { month = it; day = minOf(day, daysInTaskMonth(year, month)) }
                    TaskWheelNumberPicker("日", day, 1, daysInTaskMonth(year, month), Modifier.weight(1f), displayValue = { "%02d".format(Locale.US, it) }) { day = it }
                }
            }
        },
        confirmButton = {
            TextButton(onClick = {
                val calendar = Calendar.getInstance().apply {
                    clear()
                    set(year, month - 1, day, 0, 0, 0)
                }
                onConfirm(formatTaskDateApi(calendar))
            }) { Text("确定") }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text("取消") } },
    )
}

private fun daysInTaskMonth(year: Int, month: Int): Int = Calendar.getInstance().apply {
    clear()
    set(year, month - 1, 1)
}.getActualMaximum(Calendar.DAY_OF_MONTH)

@Composable
private fun ApprovalQueueCard(row: JsonObject, inbox: Boolean, onClick: () -> Unit) {
    val status = when {
        inbox -> "待你审批"
        row.string("approval_status") == "returned" -> "已退回待修改"
        else -> "待上级审批"
    }
    val creator = row.obj("creator")?.string("display_name").orEmpty()
    val assigneeNames = row.array("assignees").map { it.string("display_name") }.filter(String::isNotBlank)
        .ifEmpty { listOfNotNull(row.obj("assignee")?.string("display_name")?.takeIf(String::isNotBlank)) }
    val approver = row.obj("approver")?.string("display_name").orEmpty()
    Card(
        modifier = Modifier.fillMaxWidth().clickable(onClick = onClick),
        shape = RoundedCornerShape(18.dp),
        colors = CardDefaults.cardColors(containerColor = Color.White),
        border = BorderStroke(1.dp, C.Line),
    ) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(9.dp)) {
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.Top) {
                Text(row.string("title", "未命名任务"), Modifier.weight(1f).padding(end = 8.dp), fontWeight = FontWeight.SemiBold, color = C.Ink, maxLines = 2, overflow = TextOverflow.Ellipsis)
                TaskStatusBadge(status)
            }
            HorizontalDivider(color = C.Line)
            TaskMetadata("创建人", creator.ifBlank { "未知" })
            TaskMetadata("负责人", assigneeNames.joinToString("、").ifBlank { "未知" })
            TaskMetadata(if (inbox) "审批人" else "当前审批人", approver.ifBlank { "未知" })
            TaskMetadata("送审时间", displayTimestamp(row.string("submitted_at")))
            if (!inbox && row.string("approval_status") == "returned") {
                Text("已被上级退回，打开任务查看原因并修改后重新送审。", color = C.Error, fontSize = 12.sp)
            }
            Text("点击查看任务详情", color = C.Blue, fontSize = 12.sp)
        }
    }
}

@Composable
private fun TaskTable(
    rows: List<JsonObject>,
    nowMillis: Long,
    onOpen: (JsonObject) -> Unit,
    onLongPress: ((JsonObject) -> Unit)? = null,
) {
    val columns = listOf(
        "任务标题" to 220.dp,
        "创建人" to 128.dp,
        "负责人" to 128.dp,
        "预计开始" to 155.dp,
        "截止时间" to 155.dp,
        "完成状态" to 120.dp,
    )
    val tableWidth = columns.fold(0.dp) { total, column -> total + column.second }
    val horizontalState = rememberScrollState()

    Card(
        modifier = Modifier.fillMaxWidth(),
        shape = RoundedCornerShape(16.dp),
        colors = CardDefaults.cardColors(containerColor = Color.White),
        border = BorderStroke(1.dp, C.Line),
        elevation = CardDefaults.cardElevation(defaultElevation = 1.dp),
    ) {
        Column(Modifier.fillMaxWidth().horizontalScroll(horizontalState)) {
            Column(Modifier.width(tableWidth)) {
                Row(
                    Modifier.fillMaxWidth().background(C.BluePale).padding(vertical = 12.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    columns.forEach { (label, width) ->
                        Text(
                            label,
                            Modifier.width(width).padding(horizontal = 12.dp),
                            color = C.Blue,
                            fontSize = 12.sp,
                            fontWeight = FontWeight.SemiBold,
                            maxLines = 1,
                        )
                    }
                }
                rows.forEachIndexed { index, row ->
                    val cancelled = row.string("lifecycle_status") == "cancelled"
                    Row(
                        Modifier.fillMaxWidth()
                            .background(if (index % 2 == 0) Color.White else C.BluePale.copy(alpha = 0.16f))
                            .then(
                                if (onLongPress == null) Modifier.clickable { onOpen(row) }
                                else Modifier.combinedClickable(
                                    onClick = { onOpen(row) },
                                    onLongClick = { onLongPress(row) },
                                ),
                            )
                            .padding(vertical = 13.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        TaskTableCell(row.string("title", "未命名任务"), columns[0].second, emphasized = true)
                        TaskTableCell(row.string("creator_name").ifBlank { "未知" }, columns[1].second)
                        TaskTableCell(row.string("assignee_names").ifBlank { row.string("assignee_name").ifBlank { "未知" } }, columns[2].second)
                        TaskTableCell(row.string("estimated_start_at").takeIf { it.isNotBlank() }?.let(::displayTimestamp) ?: "未设置", columns[3].second)
                        TaskTableCell(row.string("due_at").takeIf { it.isNotBlank() }?.let(::displayTimestamp) ?: "—", columns[4].second)
                        Column(Modifier.width(columns[5].second).padding(horizontal = 8.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                            Row(
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(4.dp),
                            ) {
                                TaskStatusBadge(
                                    if (row.string("completion_status") == "completed") "已完成" else "未完成",
                                    horizontalPadding = 6.dp,
                                )
                                if (cancelled) TaskStatusBadge("已取消", horizontalPadding = 6.dp)
                                if (isOverdueTask(row, nowMillis)) {
                                    Surface(color = C.ErrorPale, shape = RoundedCornerShape(50)) {
                                        Text("逾期", Modifier.padding(horizontal = 6.dp, vertical = 5.dp), color = C.Error, fontSize = 10.sp, fontWeight = FontWeight.SemiBold, maxLines = 1)
                                    }
                                }
                            }
                        }
                    }
                    if (index < rows.lastIndex) HorizontalDivider(color = C.Line.copy(alpha = 0.72f))
                }
            }
        }
    }
}

@Composable
private fun TaskTableCell(value: String, width: androidx.compose.ui.unit.Dp, emphasized: Boolean = false) {
    Text(
        value,
        Modifier.width(width).padding(horizontal = 12.dp),
        color = if (emphasized) C.Ink else C.Muted,
        fontSize = if (emphasized) 13.sp else 12.sp,
        fontWeight = if (emphasized) FontWeight.SemiBold else FontWeight.Medium,
        maxLines = 1,
        overflow = TextOverflow.Ellipsis,
    )
}

@Composable
private fun TaskMetadata(label: String, value: String) {
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        Text(label, color = C.Muted, fontSize = 12.sp)
        Text(value, color = C.Ink, fontSize = 12.sp, fontWeight = FontWeight.Medium)
    }
}

@Composable
private fun TaskStatusBadge(label: String, horizontalPadding: Dp = 10.dp) {
    val (background, foreground) = when (label) {
        "已完成", "验收通过", "完成：已完成" -> C.TealPale to C.Teal
        "已取消", "已退回待修改" -> C.ErrorPale to C.Error
        "待你审批", "待上级审批" -> C.BluePale to C.Blue
        "待验收" -> C.VioletPale to C.Violet
        else -> C.AmberPale to C.Orange
    }
    Surface(color = background, contentColor = foreground, shape = RoundedCornerShape(50)) {
        Text(label, Modifier.padding(horizontal = horizontalPadding, vertical = 5.dp), fontSize = 11.sp, fontWeight = FontWeight.Medium, maxLines = 1)
    }
}

@Composable
private fun TaskForm(api: BusinessApi, existing: JsonObject?, currentUserId: Long, currentUserRole: String, onBack: () -> Unit, onSaved: () -> Unit) {
    var title by remember(existing) { mutableStateOf(existing?.string("title") ?: "") }
    var description by remember(existing) { mutableStateOf(existing?.string("description") ?: "") }
    var materials by remember(existing) { mutableStateOf(existing?.string("required_materials") ?: "") }
    var association by remember(existing) { mutableStateOf(existing?.string("association_note") ?: "") }
    var due by remember(existing) { mutableStateOf(existing?.string("due_at") ?: "") }
    var estimatedStart by remember(existing) { mutableStateOf(existing?.string("estimated_start_at") ?: "") }
    var selectedAssignees by remember(existing) {
        val current = existing?.array("assignees")?.map { it.long("id") }.orEmpty()
        val legacy = listOfNotNull(existing?.obj("assignee")?.long("id")) +
            existing?.array("secondary_assignees")?.map { it.long("id") }.orEmpty()
        mutableStateOf((current.ifEmpty { legacy }).filter { it > 0 }.toSet())
    }
    var people by remember { mutableStateOf<List<JsonObject>>(emptyList()) }; var tags by remember { mutableStateOf<List<JsonObject>>(emptyList()) }
    var organizationTree by remember { mutableStateOf<JsonObject?>(null) }
    var showAssigneePicker by remember { mutableStateOf(false) }
    var showTagPicker by remember { mutableStateOf(false) }
    var showEstimatedStartWheel by remember { mutableStateOf(false) }
    var showDueWheel by remember { mutableStateOf(false) }
    var selectedTags by remember(existing) { mutableStateOf(existing?.array("tags") ?: emptyList()) }
    var taskAttachments by remember(existing) { mutableStateOf(existing?.array("attachments") ?: emptyList()) }
    var pickedFiles by remember(existing) { mutableStateOf<List<PickedBusinessFile>>(emptyList()) }
    var uploadedAttachmentIds by remember(existing) { mutableStateOf<Map<String, Long>>(emptyMap()) }
    var error by remember { mutableStateOf("") }; var busy by remember { mutableStateOf(false) }; val scope = rememberCoroutineScope()
    val context = LocalContext.current.applicationContext
    LaunchedEffect(Unit) {
        try {
            people = api.all(ROOT + "organization/assignable-users/")
            tags = api.all(ROOT + "tags/")
            if (currentUserRole == "founder") organizationTree = api.get(ROOT + "organization/tree/").data()
        } catch (e: Exception) { error = e.businessMessage() }
    }
    PageColumn {
        BackButton(onBack); PageTitle(if (existing == null) "创建任务" else "编辑任务", small = true)
        OutlinedTextField(title, { title = it }, Modifier.fillMaxWidth(), label = { Text("标题 *") })
        OutlinedTextField(description, { description = it }, Modifier.fillMaxWidth(), label = { Text("任务说明 *") }, minLines = 3)
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            OutlinedButton(onClick = { showAssigneePicker = true }) { Text("选择负责人 *") }
            val selectedNames = selectedAssignees.mapNotNull { id ->
                val person = people.firstOrNull { it.long("id") == id }
                    ?: existing?.array("assignees")?.firstOrNull { it.long("id") == id }
                    ?: existing?.obj("assignee")?.takeIf { it.long("id") == id }
                    ?: existing?.array("secondary_assignees")?.firstOrNull { it.long("id") == id }
                person?.let { assigneeOptionLabel(it, currentUserId, currentUserRole) }
            }
            Text(
                selectedNames.joinToString("、").ifBlank { "未选择" },
                Modifier.weight(1f).padding(start = 12.dp).testTag("assignee_selection"),
            )
        }
        if (selectedAssignees.isEmpty()) Text("可选择多位负责人", color = C.Muted, fontSize = 13.sp)
        else Row(
            Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            selectedAssignees.sorted().mapNotNull { id ->
                val person = people.firstOrNull { it.long("id") == id }
                    ?: existing?.array("assignees")?.firstOrNull { it.long("id") == id }
                    ?: existing?.obj("assignee")?.takeIf { it.long("id") == id }
                    ?: existing?.array("secondary_assignees")?.firstOrNull { it.long("id") == id }
                person?.let { id to it }
            }.forEach { (id, person) ->
                Surface(color = C.BluePale, contentColor = C.Ink, shape = RoundedCornerShape(50)) {
                    Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.padding(start = 12.dp, end = 2.dp)) {
                        Text(assigneeOptionLabel(person, currentUserId, currentUserRole), fontSize = 13.sp)
                        IconButton(
                            onClick = { selectedAssignees = selectedAssignees - id },
                            modifier = Modifier.size(32.dp).testTag("remove_assignee_$id")
                                .semantics { contentDescription = "移除负责人${person.string("display_name")}" },
                        ) { Text("×", color = C.Muted, fontSize = 18.sp, fontWeight = FontWeight.Medium) }
                    }
                }
            }
        }
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            WheelDateTimeField("预计开始时间（选填）", estimatedStart, Modifier.weight(1f)) { showEstimatedStartWheel = true }
            if (estimatedStart.isNotBlank()) TextButton(onClick = { estimatedStart = "" }) { Text("清除") }
        }
        WheelDateTimeField("截止时间 *", due, Modifier.fillMaxWidth()) { showDueWheel = true }
        if (estimatedStart.isNotBlank() && due.isNotBlank() &&
            (parseTaskDateTime(estimatedStart).timeInMillis > parseTaskDateTime(due).timeInMillis)
        ) {
            Text("预计开始时间不能晚于截止时间。", color = C.Error, fontSize = 12.sp)
        }
        OutlinedTextField(materials, { materials = it }, Modifier.fillMaxWidth(), label = { Text("预期交付材料") })
        OutlinedTextField(association, { association = it }, Modifier.fillMaxWidth(), label = { Text("关联说明") })
        Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
            OutlinedButton(onClick = { showTagPicker = true }) { Text("选择标签") }
            TagChipList(selectedTags, emptyText = "未选择")
        }
        BusinessAttachmentPicker(
            files = pickedFiles,
            onFilesChanged = { pickedFiles = it },
            existingAttachments = taskAttachments,
            onRemoveExisting = { removed -> taskAttachments = taskAttachments.filterNot { it.long("id") == removed.long("id") } },
            enabled = !busy,
        )
        if (error.isNotEmpty()) Note(error)
        PrimaryButton("保存", {
            if (title.isBlank() || description.isBlank() || due.isBlank() || selectedAssignees.isEmpty()) {
                error = "请填写标题、说明、至少一位负责人和截止时间。"
            } else if (estimatedStart.isNotBlank() && parseTaskDateTime(estimatedStart).timeInMillis > parseTaskDateTime(due).timeInMillis) {
                error = "预计开始时间不能晚于截止时间。"
            } else scope.launch {
                busy = true
                error = ""
                try {
                    val uploadedIds = uploadPickedBusinessFiles(
                        context = context,
                        api = api,
                        files = pickedFiles,
                        purpose = "task_definition",
                        taskId = existing?.long("id"),
                        cachedIds = uploadedAttachmentIds,
                        onUploaded = { uri, attachmentId -> uploadedAttachmentIds = uploadedAttachmentIds + (uri to attachmentId) },
                    )
                    val attachmentIds = taskAttachments.map { it.long("id") } + uploadedIds
                    val body = json {
                        addProperty("title", title.trim())
                        addProperty("description", description.trim())
                        add("assignee_ids", ids(selectedAssignees.toList()))
                        if (estimatedStart.isBlank()) add("estimated_start_at", JsonNull.INSTANCE) else addProperty("estimated_start_at", estimatedStart.trim())
                        addProperty("due_at", due.trim())
                        addProperty("required_materials", materials)
                        addProperty("association_note", association)
                        add("tag_ids", ids(selectedTags.map { it.long("id") }))
                        add("attachment_ids", ids(attachmentIds))
                    }
                    if (existing == null) api.post(ROOT + "tasks/", body)
                    else api.patch(ROOT + "tasks/${existing.long("id")}/", body)
                    onSaved()
                } catch (failure: Exception) {
                    error = failure.businessMessage()
                } finally {
                    busy = false
                }
            }
        }, enabled = !busy)
    }
    if (showAssigneePicker) {
        AssigneePickerDialog(
            title = "选择负责人", people = people, organizationTree = organizationTree,
            currentUserId = currentUserId, currentUserRole = currentUserRole,
            selectedIds = selectedAssignees, multiple = true,
            excludedIds = emptySet(),
            showClearAction = true,
            onDismiss = { showAssigneePicker = false },
            onConfirm = { selected -> selectedAssignees = selected; showAssigneePicker = false },
            onClear = { selectedAssignees = emptySet(); showAssigneePicker = false },
        )
    }
    if (showTagPicker) {
        TagSelectionDialog(
            activeTags = tags,
            selectedTags = selectedTags,
            onDismiss = { showTagPicker = false },
            onConfirm = { selectedTags = it; showTagPicker = false },
        )
    }
    if (showEstimatedStartWheel) {
        TaskDateTimeWheelDialog(
            title = "预计开始时间",
            initialValue = estimatedStart,
            onDismiss = { showEstimatedStartWheel = false },
            onConfirm = { estimatedStart = it; showEstimatedStartWheel = false },
        )
    }
    if (showDueWheel) {
        TaskDateTimeWheelDialog(
            title = "截止时间",
            initialValue = due,
            onDismiss = { showDueWheel = false },
            onConfirm = { due = it; showDueWheel = false },
        )
    }
}

@Composable
private fun AssigneePickerDialog(
    title: String,
    people: List<JsonObject>,
    organizationTree: JsonObject?,
    currentUserId: Long,
    currentUserRole: String,
    selectedIds: Set<Long>,
    multiple: Boolean,
    excludedIds: Set<Long>,
    showClearAction: Boolean = false,
    onDismiss: () -> Unit,
    onConfirm: (Set<Long>) -> Unit,
    onClear: () -> Unit = {},
) {
    var keyword by remember(title) { mutableStateOf("") }
    var pending by remember(title) { mutableStateOf(selectedIds) }
    var expanded by remember(title) { mutableStateOf(emptySet<String>()) }
    val eligiblePeople = people.filter { it.long("id") !in excludedIds }
    val eligibleIds = eligiblePeople.map { it.long("id") }.toSet()
    val byId = eligiblePeople.associateBy { it.long("id") }
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(title, color = C.Ink) },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedTextField(
                    keyword, { keyword = it }, Modifier.fillMaxWidth().testTag(if (multiple) "secondary_assignee_search" else "primary_assignee_search"),
                    label = { Text("搜索姓名或职位") }, singleLine = true,
                )
                Column(Modifier.heightIn(max = 360.dp).verticalScroll(rememberScrollState())) {
                    if (keyword.isNotBlank()) {
                        val matches = eligiblePeople.filter { person ->
                            listOf(person.string("display_name"), businessRoleLabel(person.string("business_role")))
                                .any { it.contains(keyword.trim(), ignoreCase = true) }
                        }
                        if (matches.isEmpty()) Text("没有找到符合条件的负责人。", Modifier.padding(vertical = 12.dp), color = C.Muted)
                        matches.forEach { person -> AssigneeChoiceRow(person, currentUserId, currentUserRole, person.long("id") in pending) {
                            pending = toggleAssignee(pending, person.long("id"), multiple)
                        } }
                    } else if (currentUserRole == "founder" && organizationTree != null) {
                        val roots = organizationTree.array("roots")
                        if (roots.isEmpty()) Text("当前没有可显示的组织成员。", color = C.Muted)
                        roots.forEach { node ->
                            AssigneeTreeNode(
                                node = node, depth = 0, eligibleIds = eligibleIds, byId = byId,
                                currentUserId = currentUserId, currentUserRole = currentUserRole,
                                selectedIds = pending, expanded = expanded,
                                onToggleNode = { key -> expanded = if (key in expanded) expanded - key else expanded + key },
                                onTogglePerson = { id -> pending = toggleAssignee(pending, id, multiple) },
                            )
                        }
                    } else {
                        eligiblePeople.forEach { person -> AssigneeChoiceRow(person, currentUserId, currentUserRole, person.long("id") in pending) {
                            pending = toggleAssignee(pending, person.long("id"), multiple)
                        } }
                    }
                }
            }
        },
        confirmButton = { TextButton(onClick = { onConfirm(pending) }) { Text("完成") } },
        dismissButton = {
            Row(horizontalArrangement = Arrangement.spacedBy(4.dp), verticalAlignment = Alignment.CenterVertically) {
                if (showClearAction && pending.isNotEmpty()) TextButton(onClick = onClear) { Text("取消选择") }
                TextButton(onClick = onDismiss) { Text("取消") }
            }
        },
    )
}

private fun toggleAssignee(current: Set<Long>, id: Long, multiple: Boolean): Set<Long> =
    if (!multiple) setOf(id) else if (id in current) current - id else current + id

@Composable
private fun AssigneeChoiceRow(person: JsonObject, currentUserId: Long, currentUserRole: String, selected: Boolean, onClick: () -> Unit) {
    Row(
        Modifier.fillMaxWidth().padding(vertical = 2.dp).background(if (selected) C.BluePale else Color.White, RoundedCornerShape(10.dp))
            .clickable(onClick = onClick).padding(horizontal = 10.dp, vertical = 7.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Checkbox(checked = selected, onCheckedChange = null, colors = CheckboxDefaults.colors(checkedColor = C.Blue))
        Column(Modifier.weight(1f)) {
            Text(assigneeOptionLabel(person, currentUserId, currentUserRole), color = C.Ink, fontWeight = if (selected) FontWeight.SemiBold else FontWeight.Normal)
            Text(businessRoleLabel(person.string("business_role")), color = C.Muted, fontSize = 12.sp)
        }
        if (selected) Text("已选", color = C.Blue, fontSize = 12.sp)
    }
}

@Composable
private fun AssigneeTreeNode(
    node: JsonObject,
    depth: Int,
    eligibleIds: Set<Long>,
    byId: Map<Long, JsonObject>,
    currentUserId: Long,
    currentUserRole: String,
    selectedIds: Set<Long>,
    expanded: Set<String>,
    onToggleNode: (String) -> Unit,
    onTogglePerson: (Long) -> Unit,
) {
    val type = node.string("node_type")
    val id = node.long("id")
    val isPerson = type == "person"
    val children = node.array("children").filter { child ->
        child.string("node_type") != "person" || child.long("id") in eligibleIds || child.array("children").isNotEmpty()
    }
    fun containsEligiblePerson(item: JsonObject): Boolean =
        (item.string("node_type") == "person" && item.long("id") in eligibleIds) || item.array("children").any(::containsEligiblePerson)
    val visibleChildren = children.filter(::containsEligiblePerson)
    if (isPerson) {
        val person = byId[id] ?: return
        AssigneeChoiceRow(person, currentUserId, currentUserRole, id in selectedIds) { onTogglePerson(id) }
        return
    }
    if (visibleChildren.isEmpty()) return
    val key = "${type}_${id}_${node.string("name")}"
    val isExpanded = key in expanded
    Row(
        Modifier.fillMaxWidth().padding(start = (depth * 14).dp, top = 2.dp, bottom = 2.dp)
            .background(Color(0xFFF3F6FA), RoundedCornerShape(10.dp)).clickable { onToggleNode(key) }
            .padding(horizontal = 12.dp, vertical = 10.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Text(if (isExpanded) "⌄" else "›", color = C.Blue, fontWeight = FontWeight.Bold, modifier = Modifier.padding(end = 8.dp))
        Text(node.string("name"), color = C.Ink, fontWeight = FontWeight.SemiBold, modifier = Modifier.weight(1f))
        Text(if (type == "department") "部门" else "团队", color = C.Muted, fontSize = 12.sp)
    }
    if (isExpanded) visibleChildren.forEach { child ->
        AssigneeTreeNode(child, depth + 1, eligibleIds, byId, currentUserId, currentUserRole, selectedIds, expanded, onToggleNode, onTogglePerson)
    }
}

@Composable
private fun TaskDetail(api: BusinessApi, task: JsonObject?, history: List<JsonObject>, me: Long, inInbox: Boolean, readOnly: Boolean, busy: Boolean, error: String, onBack: () -> Unit, onEdit: () -> Unit, onRefresh: () -> Unit, onApprovalReturned: () -> Unit) {
    val scope = rememberCoroutineScope(); var operation by remember { mutableStateOf("") }; var message by remember { mutableStateOf("") }; var materials by remember { mutableStateOf("") }; var actionError by remember { mutableStateOf("") }; var running by remember { mutableStateOf(false) }
    val id = task?.long("id") ?: 0L
    val context = LocalContext.current.applicationContext
    var submissionFiles by remember(id) { mutableStateOf<List<PickedBusinessFile>>(emptyList()) }
    var uploadedSubmissionAttachmentIds by remember(id) { mutableStateOf<Map<String, Long>>(emptyMap()) }
    val creator = me != 0L && task?.obj("creator")?.long("id") == me
    val assigneeIds = task?.array("assignees")?.map { it.long("id") }?.toSet()
        ?.takeIf { it.isNotEmpty() }
        ?: buildSet {
            task?.obj("assignee")?.long("id")?.takeIf { it > 0 }?.let(::add)
            task?.array("secondary_assignees")?.map { it.long("id") }?.forEach(::add)
        }
    val assignee = me != 0L && me in assigneeIds
    val active = task?.string("lifecycle_status") == "active" && task.string("completion_status") == "unfinished"
    val approved = task?.string("approval_status") == "approved"
    val submissions = task?.array("submissions").orEmpty()
    val firstSubmitterId = submissions.firstOrNull()?.obj("submitted_by")?.long("id")
    val latestSubmission = submissions.lastOrNull()
    val submission = latestSubmission?.takeIf { it.string("review_status") == "waiting" }
    val returnedSubmission = latestSubmission?.takeIf { it.string("review_status") == "returned" }
    val canSubmit = assignee && (submissions.isEmpty() ||
        (returnedSubmission != null && firstSubmitterId == me))
    fun action(path: String, body: JsonObject = JsonObject()) { scope.launch { running = true; try { if (path == "resubmit/") api.postEmpty(ROOT + "tasks/$id/$path") else api.post(ROOT + "tasks/$id/$path", body); operation = ""; message = ""; materials = ""; if (path == "approval/" && body.string("decision") == "returned") onApprovalReturned() else onRefresh() } catch (e: Exception) { actionError = e.businessMessage() } finally { running = false } } }
    PageColumn {
        BackButton(onBack); PageTitle("任务详情", small = true)
        if (busy) CircularProgressIndicator()
        if (error.isNotEmpty()) { Note(error); TextButton(onClick = onRefresh) { Text("重试") } }
        task?.let { t ->
            val approvalHistory = t.array("approval_history")
            val showApprovalDetails = approvalHistory.isNotEmpty() &&
                (creator || approvalHistory.any { it.obj("approver")?.long("id") == me })
            TaskDetailSection {
                Text(t.string("title"), fontSize = 21.sp, fontWeight = FontWeight.Bold, color = C.Ink)
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    if (t.string("lifecycle_status") == "cancelled") TaskStatusBadge("已取消")
                    else if (showApprovalDetails) TaskStatusBadge("审批：${approvalStatusLabel(t.string("approval_status"))}")
                    if (approved) TaskStatusBadge("完成：${completionStatusLabel(t.string("completion_status"))}")
                }
                Text(t.string("description"), color = C.Ink, lineHeight = 22.sp)
                BusinessAttachmentList(api, t.array("attachments"))
                HorizontalDivider(color = C.Line)
                TaskMetadata("创建人", t.obj("creator")?.string("display_name") ?: "未知")
                val assigneeNames = t.array("assignees").map { it.string("display_name") }.filter(String::isNotBlank)
                    .ifEmpty {
                        listOfNotNull(t.obj("assignee")?.string("display_name")?.takeIf(String::isNotBlank)) +
                            t.array("secondary_assignees").map { it.string("display_name") }.filter(String::isNotBlank)
                    }
                TaskMetadata("负责人", assigneeNames.joinToString("、").ifBlank { "未知" })
                if (t.string("estimated_start_at").isNotBlank()) TaskMetadata("预计开始时间", displayTimestamp(t.string("estimated_start_at")))
                TaskMetadata("截止时间", displayTimestamp(t.string("due_at")))
                if (t.string("required_materials").isNotBlank()) TaskMetadata("预期提交材料", t.string("required_materials"))
                if (t.string("association_note").isNotBlank()) TaskMetadata("关联说明", t.string("association_note"))
                val tags = t.array("tags")
                if (tags.isNotEmpty()) {
                    Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                        Text("关联标签", color = C.Muted, fontSize = 12.sp)
                        TagChipList(tags)
                    }
                }
                if (t.string("lifecycle_status") == "cancelled" && t.string("cancellation_reason").isNotBlank()) {
                    Note("取消原因：${t.string("cancellation_reason")}", background = C.ErrorPale, color = C.Error)
                }
            }
            if (showApprovalDetails) {
                TaskDetailSection("审批记录") {
                    approvalHistory.forEach { row ->
                        Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                            Text("第 ${row.long("round")} 轮 · ${approvalDecisionLabel(row.string("decision"))}", fontWeight = FontWeight.SemiBold, color = C.Ink)
                            Text("审批人：${row.obj("approver")?.string("display_name") ?: "未知审批人"}", color = C.Muted, fontSize = 13.sp)
                            if (row.string("submitted_at").isNotBlank()) Text("送审：${displayTimestamp(row.string("submitted_at"))}", color = C.Muted, fontSize = 12.sp)
                            if (row.string("decided_at").isNotBlank()) Text("处理：${displayTimestamp(row.string("decided_at"))}", color = C.Muted, fontSize = 12.sp)
                            if (row.string("comment").isNotBlank()) Note("审批意见：${row.string("comment")}", background = if (row.string("decision") == "returned") C.ErrorPale else C.BluePale, color = if (row.string("decision") == "returned") C.Error else C.Blue)
                        }
                        if (row != approvalHistory.lastOrNull()) HorizontalDivider(color = C.Line)
                    }
                }
            }
            if (approved) {
                TaskDetailSection("执行进展") {
                    if (t.array("updates").isEmpty()) Text("暂无执行进展。", color = C.Muted)
                    t.array("updates").forEach { row ->
                        Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                            Text(row.obj("author")?.string("display_name") ?: "未知成员", fontWeight = FontWeight.SemiBold, color = C.Ink)
                            Text(displayTimestamp(row.string("created_at")), color = C.Muted, fontSize = 12.sp)
                            Text(row.string("content"), color = C.Ink, lineHeight = 21.sp)
                        }
                        if (row != t.array("updates").lastOrNull()) HorizontalDivider(color = C.Line)
                    }
                }
                TaskDetailSection("完成提交与验收") {
                    if (t.array("submissions").isEmpty()) Text("尚未提交完成结果。", color = C.Muted)
                    t.array("submissions").forEach { row ->
                        Column(verticalArrangement = Arrangement.spacedBy(5.dp)) {
                            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                                Text("${row.obj("submitted_by")?.string("display_name") ?: "未知成员"} · ${displayTimestamp(row.string("submitted_at"))}", color = C.Muted, fontSize = 12.sp)
                                TaskStatusBadge(submissionStatusLabel(row.string("review_status")))
                            }
                            Text("完成说明：${row.string("completion_note")}", color = C.Ink, lineHeight = 21.sp)
                            if (row.string("materials_note").isNotBlank()) Text("交付材料说明：${row.string("materials_note")}", color = C.Ink)
                            BusinessAttachmentList(api, row.array("attachments"))
                            if (row.string("review_comment").isNotBlank()) {
                                val label = if (row.string("review_status") == "returned") "退回原因" else "验收意见"
                                Note("$label：${row.string("review_comment")}", background = if (row.string("review_status") == "returned") C.ErrorPale else C.TealPale, color = if (row.string("review_status") == "returned") C.Error else C.Teal)
                            }
                            row.obj("reviewed_by")?.let { reviewer -> Text("验收人：${reviewer.string("display_name")} · ${displayTimestamp(row.string("reviewed_at"))}", color = C.Muted, fontSize = 12.sp) }
                        }
                        if (row != t.array("submissions").lastOrNull()) HorizontalDivider(color = C.Line)
                    }
                }
            }
            if (history.isNotEmpty()) TaskDetailSection("任务变更记录") {
                history.forEach { row ->
                    Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                        Text("${changeTypeLabel(row.string("change_type"))} · ${row.obj("actor")?.string("display_name") ?: "未知成员"}", fontWeight = FontWeight.SemiBold, color = C.Ink)
                        Text(displayTimestamp(row.string("created_at")), color = C.Muted, fontSize = 12.sp)
                        Text(formatTaskChanges(row.obj("changes")), color = C.Muted, fontSize = 12.sp, lineHeight = 18.sp)
                    }
                    if (row != history.lastOrNull()) HorizontalDivider(color = C.Line)
                }
            }
            if (!readOnly && active) {
                TaskDetailSection("可用操作") {
                    if (creator && submission == null) OutlinedButton(onClick = onEdit, modifier = Modifier.fillMaxWidth()) { Text("编辑任务") }
                    if (creator && t.string("approval_status") == "returned") Button(onClick = { action("resubmit/") }, modifier = Modifier.fillMaxWidth()) { Text("修改完成，重新送审") }
                    if (inInbox && t.string("approval_status") == "pending") {
                        Button(onClick = { action("approval/", json { addProperty("decision", "approved"); addProperty("comment", "") }) }, modifier = Modifier.fillMaxWidth()) { Text("审批通过") }
                        OutlinedButton(onClick = { operation = "approval-return" }, modifier = Modifier.fillMaxWidth()) { Text("退回并填写原因") }
                    }
                if (assignee && approved) {
                    OutlinedButton(onClick = { operation = "update" }, modifier = Modifier.fillMaxWidth()) { Text("追加执行进展") }
                    if (canSubmit) {
                        Button(onClick = {
                            message = returnedSubmission?.string("completion_note").orEmpty()
                            materials = returnedSubmission?.string("materials_note").orEmpty()
                            submissionFiles = emptyList()
                            uploadedSubmissionAttachmentIds = emptyMap()
                            operation = "submit"
                        }, modifier = Modifier.fillMaxWidth()) {
                            Text(if (submissions.isEmpty()) "提交完成结果" else "修改并重新提交")
                        }
                    } else if (submission != null) {
                        Note("完成结果已由 ${submission.obj("submitted_by")?.string("display_name") ?: "负责人"} 提交，等待创建人验收。", background = C.BluePale, color = C.Blue)
                    } else if (returnedSubmission != null) {
                        Note("成果已退回，只能由首次提交人修改并重新提交。", background = C.ErrorPale, color = C.Error)
                    }
                }
                    if (creator && approved && submission != null &&
                        submission.obj("submitted_by")?.long("id") != me) {
                        Button(onClick = { action("submissions/${submission.long("id")}/review/", json { addProperty("decision", "accepted"); addProperty("comment", "") }) }, modifier = Modifier.fillMaxWidth()) { Text("验收通过") }
                        OutlinedButton(onClick = { operation = "review-return" }, modifier = Modifier.fillMaxWidth()) { Text("退回并填写原因") }
                    }
                    if (creator) TextButton(onClick = { operation = "cancel" }, modifier = Modifier.fillMaxWidth()) { Text("取消任务") }
                }
            }
        }
        if (actionError.isNotEmpty()) Note(actionError)
    }
    if (operation.isNotEmpty()) AlertDialog(onDismissRequest = { if (!running) operation = "" }, title = { Text(when (operation) { "update" -> "追加执行进展"; "submit" -> "提交完成结果"; "cancel" -> "取消任务"; else -> "退回任务" }) }, text = { Column(verticalArrangement = Arrangement.spacedBy(10.dp)) { OutlinedTextField(message, { message = it }, Modifier.fillMaxWidth(), label = { Text(when (operation) { "submit" -> "完成说明（必填）"; "cancel" -> "取消原因（必填）"; "update" -> "进展内容（必填）"; else -> "退回原因（必填）" }) }, minLines = 3); if (operation == "submit" && task?.string("required_materials")?.isNotBlank() == true) OutlinedTextField(materials, { materials = it }, Modifier.fillMaxWidth(), label = { Text("交付材料说明（必填）") }); if (operation == "submit") BusinessAttachmentPicker(files = submissionFiles, onFilesChanged = { submissionFiles = it }, enabled = !running); if (actionError.isNotBlank()) Text(actionError, color = C.Error) } }, confirmButton = { TextButton(enabled = !running, onClick = {
        if (message.isBlank()) { actionError = "请填写内容或原因。"; return@TextButton }
        if (operation == "submit" && task?.string("required_materials")?.isNotBlank() == true && materials.isBlank()) { actionError = "请填写交付材料说明。"; return@TextButton }
        when (operation) {
            "update" -> action("updates/", json { addProperty("content", message) })
            "submit" -> scope.launch {
                running = true
                actionError = ""
                try {
                    val attachmentIds = uploadPickedBusinessFiles(
                        context = context,
                        api = api,
                        files = submissionFiles,
                        purpose = "task_submission",
                        taskId = id,
                        cachedIds = uploadedSubmissionAttachmentIds,
                        onUploaded = { uri, attachmentId -> uploadedSubmissionAttachmentIds = uploadedSubmissionAttachmentIds + (uri to attachmentId) },
                    )
                    api.post(ROOT + "tasks/$id/submissions/", json {
                        addProperty("completion_note", message)
                        addProperty("materials_note", materials)
                        add("attachment_ids", ids(attachmentIds))
                    })
                    operation = ""
                    message = ""
                    materials = ""
                    onRefresh()
                } catch (failure: Exception) {
                    actionError = failure.businessMessage()
                } finally {
                    running = false
                }
            }
            "cancel" -> action("cancel/", json { addProperty("reason", message) })
            "approval-return" -> action("approval/", json { addProperty("decision", "returned"); addProperty("comment", message) })
            "review-return" -> submission?.let { action("submissions/${it.long("id")}/review/", json { addProperty("decision", "returned"); addProperty("comment", message) }) }
        }
    }) { Text("确定") } }, dismissButton = { TextButton(onClick = { operation = "" }) { Text("取消") } })
}

@Composable
private fun TaskDetailSection(title: String? = null, content: @Composable ColumnScope.() -> Unit) {
    Card(
        modifier = Modifier.fillMaxWidth(),
        shape = RoundedCornerShape(18.dp),
        colors = CardDefaults.cardColors(containerColor = Color.White),
        border = BorderStroke(1.dp, C.Line),
    ) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            if (title != null) Text(title, fontWeight = FontWeight.SemiBold, color = C.Ink, fontSize = 15.sp)
            content()
        }
    }
}

private fun displayTimestamp(value: String): String = value.replace('T', ' ').take(16)

private fun approvalStatusLabel(value: String): String = when (value) {
    "pending" -> "待审批"
    "approved" -> "已通过"
    "returned" -> "已退回"
    else -> "未知"
}

private fun completionStatusLabel(value: String): String = when (value) {
    "unfinished" -> "未完成"
    "completed" -> "已完成"
    else -> "未知"
}

private fun changeTypeLabel(value: String): String = when (value) {
    "created" -> "创建任务"
    "updated" -> "修改任务"
    else -> "任务变更"
}

private fun formatTaskChanges(changes: JsonObject?): String {
    if (changes == null || changes.entrySet().isEmpty()) return "没有记录字段变更。"
    val labels = mapOf(
        "title" to "标题", "description" to "任务详情", "assignee_ids" to "负责人",
        "assignee_id" to "负责人", "secondary_assignee_ids" to "负责人",
        "estimated_start_at" to "预计开始时间", "due_at" to "截止时间", "required_materials" to "预期提交材料",
        "association_note" to "关联说明", "tag_ids" to "关联标签", "attachment_ids" to "附件",
    )
    return changes.entrySet().joinToString("\n") { (key, value) ->
        val diff = value.takeIf { it.isJsonObject }?.asJsonObject
        val before = formatTaskChangeValue(key, diff?.get("before"))
        val after = formatTaskChangeValue(key, diff?.get("after"))
        "${labels[key] ?: key}：$before → $after"
    }
}

private fun formatTaskChangeValue(field: String, value: JsonElement?): String =
    when (field) {
        "tag_ids" -> formatTagSnapshots(value)
        "assignee_ids" -> formatPeopleSnapshots(value)
        "assignee_id" -> formatPersonSnapshot(value)
        "secondary_assignee_ids" -> formatPeopleSnapshots(value)
        "attachment_ids" -> formatAttachmentSnapshots(value)
        else -> formatJsonValue(value)
    }

private fun formatAttachmentSnapshots(value: JsonElement?): String {
    if (value == null || value.isJsonNull) return "无"
    val entries = if (value.isJsonArray) value.asJsonArray.toList() else listOf(value)
    return entries.mapNotNull { entry ->
        val attachment = entry.takeIf { it.isJsonObject }?.asJsonObject
        attachment?.get("original_name")
            ?.takeUnless { it.isJsonNull }
            ?.asStringOrNull()
            ?.takeIf { it.isNotBlank() }
    }.joinToString("、").ifBlank { "无" }
}

private fun formatPeopleSnapshots(value: JsonElement?): String {
    if (value == null || value.isJsonNull) return "无"
    if (!value.isJsonArray) return formatPersonSnapshot(value)
    return value.asJsonArray
        .map(::formatPersonSnapshot)
        .filter { it != "无" }
        .joinToString("、")
        .ifBlank { "无" }
}

private fun formatPersonSnapshot(value: JsonElement?): String {
    if (value == null || value.isJsonNull) return "无"
    val person = value.takeIf { it.isJsonObject }?.asJsonObject
    val id = person?.get("id")?.let { formatJsonValue(it) }
        ?: value.takeIf { it.isJsonPrimitive }?.asStringOrValue().orEmpty()
    val name = person?.get("display_name")?.takeUnless { it.isJsonNull }?.asStringOrNull()
        ?: person?.get("name")?.takeUnless { it.isJsonNull }?.asStringOrNull()
    val label = name?.takeIf { it.isNotBlank() } ?: "未知成员"
    return if (id.isBlank()) label else "$label（ID $id）"
}

private fun formatTagSnapshots(value: JsonElement?): String {
    if (value == null || value.isJsonNull) return "无"
    if (!value.isJsonArray) return "未知标签（ID ${value.asStringOrValue()}）"
    return value.asJsonArray.joinToString("、") { item ->
        val tag = item.takeIf { it.isJsonObject }?.asJsonObject
        val id = tag?.get("id")?.let { formatJsonValue(it) }
            ?: item.takeIf { it.isJsonPrimitive }?.asStringOrValue().orEmpty()
        val name = tag?.get("name")?.takeUnless { it.isJsonNull }?.asStringOrNull().orEmpty()
        val label = name.ifBlank { "未知标签" }
        if (id.isBlank()) label else "$label（ID $id）"
    }.ifBlank { "无" }
}

private fun JsonElement.asStringOrValue(): String =
    if (isJsonPrimitive) asString else toString()

private fun JsonElement.asStringOrNull(): String? =
    if (isJsonPrimitive) asString else null

private fun formatJsonValue(value: JsonElement?): String = when {
    value == null || value.isJsonNull -> "无"
    value.isJsonArray -> value.asJsonArray.joinToString("、") { formatJsonValue(it) }.ifBlank { "无" }
    value.isJsonPrimitive -> value.asJsonPrimitive.asString
    else -> value.toString()
}

private fun approvalDecisionLabel(value: String): String = when (value) {
    "pending" -> "待审批"
    "approved" -> "已通过"
    "returned" -> "已退回"
    else -> value
}

private fun submissionStatusLabel(value: String): String = when (value) {
    "waiting" -> "待验收"
    "accepted" -> "验收通过"
    "returned" -> "已退回"
    "self_completed" -> "本人完成"
    else -> value
}

internal fun taskStatusLabel(row: JsonObject, approval: Boolean): String = if (approval) {
    when (row.string("approval_status")) { "pending" -> "待审批"; "returned" -> "已退回"; "approved" -> "已通过"; else -> "审批状态未知" }
} else if (row.string("lifecycle_status") == "cancelled") "已取消" else when (row.string("completion_status")) { "completed" -> "已完成"; "unfinished" -> "未完成"; else -> "状态未知" }
