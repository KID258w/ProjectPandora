package com.projectpandora.app.feature.crm

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.TextButton
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.unit.dp
import com.google.gson.JsonObject
import com.projectpandora.app.core.network.array
import com.projectpandora.app.core.network.json
import com.projectpandora.app.core.network.long
import com.projectpandora.app.core.network.string
import kotlinx.coroutines.launch
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

@Composable
internal fun CrmAuthorizationScreen(repo: CrmRepository, onBack: () -> Unit) {
    var showCreate by remember { mutableStateOf(false) }
    var refresh by remember { mutableIntStateOf(0) }
    var revokeTarget by remember { mutableStateOf<JsonObject?>(null) }
    var revokeBusy by remember { mutableStateOf(false) }
    var revokeError by remember { mutableStateOf("") }
    val scope = rememberCoroutineScope()
    CrmLayout("授权客户信息", onBack, actions = {
        CrmPrimary("新增授权", { showCreate = true }, Modifier.testTag("crm-add-authorization"))
    }) {
        CrmPages(
            queryKey = refresh,
            empty = "目前没有有效或待生效的授权。",
            load = { repo.grants(it) },
            row = { row ->
                val customerName = row.string("customer_name")
                val global = row.string("scope") == "global"
                CrmGroup(Modifier.fillMaxWidth().padding(horizontal = CrmDesign.gutter, vertical = 5.dp)) {
                    CrmText(row.string("employee_name"), type = CrmType.Section)
                    CrmFact("授权范围", if (global) "全部客户与业务" else "客户：$customerName")
                    if (!global) {
                        CrmFact("生效时间", crmTimeLabel(row.string("starts_at")))
                        CrmFact("结束时间", crmTimeLabel(row.string("ends_at")))
                        CrmFact("状态", if (row.string("status") == "pending") "待生效" else "生效中")
                    } else CrmFact("状态", "长期有效")
                    TextButton(
                        onClick = { revokeTarget = row; revokeError = "" },
                        modifier = Modifier.testTag("crm-revoke-authorization-${row.long("id")}"),
                    ) { CrmText("撤销授权", type = CrmType.Action) }
                }
            },
        )
    }
    if (showCreate) CrmAuthorizationEditor(repo, close = { showCreate = false }) {
        showCreate = false
        refresh++
    }
    revokeTarget?.let { target ->
        AlertDialog(
            onDismissRequest = { if (!revokeBusy) revokeTarget = null },
            title = { CrmText("撤销客户权限？", type = CrmType.Section) },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    CrmText("${target.string("employee_name")} 将立即失去此项 CRM 权限。")
                    if (revokeError.isNotBlank()) CrmProblem(revokeError)
                }
            },
            confirmButton = {
                TextButton(enabled = !revokeBusy, onClick = {
                    revokeBusy = true
                    scope.launch {
                        try {
                            repo.revokeGrant(target.long("id"))
                            revokeTarget = null
                            refresh++
                        } catch (e: Exception) {
                            revokeError = e.crmMessage()
                        } finally { revokeBusy = false }
                    }
                }) { CrmText(if (revokeBusy) "撤销中…" else "确认撤销", type = CrmType.Action) }
            },
            dismissButton = { TextButton(enabled = !revokeBusy, onClick = { revokeTarget = null }) { CrmText("取消", type = CrmType.Action) } },
        )
    }
}

@Composable
private fun CrmAuthorizationEditor(repo: CrmRepository, close: () -> Unit, onSaved: () -> Unit) {
    var employeeId by remember { mutableLongStateOf(0L) }
    var employeeName by remember { mutableStateOf("") }
    var showEmployeePicker by remember { mutableStateOf(false) }
    var scopeType by remember { mutableStateOf("customer") }
    var showCustomerPicker by remember { mutableStateOf(false) }
    var customerId by remember { mutableLongStateOf(0L) }
    var selectedCustomerName by remember { mutableStateOf("") }
    var start by remember { mutableStateOf("") }
    var end by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf("") }
    val coroutine = rememberCoroutineScope()

    AlertDialog(
        onDismissRequest = { if (!busy) close() },
        title = { CrmText("新增授权", type = CrmType.Section) },
        text = {
            Column(Modifier.heightIn(max = 500.dp).verticalScroll(rememberScrollState()),
                verticalArrangement = Arrangement.spacedBy(8.dp)) {
                CrmOutline(
                    "授权员工：${employeeName.ifBlank { "请选择" }}",
                    { showEmployeePicker = true },
                    Modifier.testTag("crm-pick-authorization-employee"),
                )

                CrmChoice("权限类型", scopeType, linkedMapOf("customer" to "单客户权限", "global" to "全局权限")) {
                    scopeType = it
                }
                if (scopeType == "customer") {
                    CrmOutline(
                        "选择客户：${selectedCustomerName.ifBlank { "请选择" }}",
                        { showCustomerPicker = true },
                        Modifier.testTag("crm-pick-authorization-customer"),
                    )
                    CrmDateField("生效时间（北京时间）", start, { start = it })
                    CrmDateField("结束时间（北京时间）", end, { end = it })
                }
                if (error.isNotBlank()) CrmProblem(error)
                if (busy) LinearProgressIndicator(Modifier.fillMaxWidth())
            }
        },
        confirmButton = {
            TextButton(enabled = !busy, onClick = {
                error = ""
                if (employeeId <= 0) { error = "请选择员工。"; return@TextButton }
                if (scopeType == "customer" && customerId <= 0) { error = "请选择客户。"; return@TextButton }
                val body = try {
                    json {
                        addProperty("employee_id", employeeId)
                        addProperty("scope", scopeType)
                        if (scopeType == "customer") {
                            addProperty("customer_id", customerId)
                            addProperty("starts_at", crmTime(start))
                            addProperty("ends_at", crmTime(end))
                        }
                    }
                } catch (e: IllegalArgumentException) {
                    error = e.message.orEmpty()
                    return@TextButton
                }
                busy = true
                coroutine.launch {
                    try { repo.createGrant(body); onSaved() }
                    catch (e: Exception) { error = e.crmMessage() }
                    finally { busy = false }
                }
            }, modifier = Modifier.testTag("crm-save-authorization")) {
                CrmText(if (busy) "授权中…" else "授权", type = CrmType.Action)
            }
        },
        dismissButton = { TextButton(enabled = !busy, onClick = close) { CrmText("取消", type = CrmType.Action) } },
    )
    if (showEmployeePicker) CrmPeoplePicker(
        repo = repo,
        single = true,
        initial = listOfNotNull(employeeId.takeIf { it > 0 }),
        title = "选择授权员工",
        excludeFounder = true,
        close = { showEmployeePicker = false },
    ) { ids, labels ->
        employeeId = ids.singleOrNull() ?: 0L
        employeeName = labels[employeeId].orEmpty()
        showEmployeePicker = false
    }
    if (showCustomerPicker) CrmGrantCustomerPicker(
        repo = repo,
        selectedId = customerId,
        selectedName = selectedCustomerName,
        close = { showCustomerPicker = false },
    ) { id, name ->
        customerId = id
        selectedCustomerName = name
        showCustomerPicker = false
    }
}

@Composable
private fun CrmGrantCustomerPicker(
    repo: CrmRepository,
    selectedId: Long,
    selectedName: String,
    close: () -> Unit,
    onSelect: (Long, String) -> Unit,
) {
    var keyword by remember { mutableStateOf("") }
    var pickedId by remember(selectedId) { mutableLongStateOf(selectedId) }
    var pickedName by remember(selectedId, selectedName) { mutableStateOf(selectedName) }

    AlertDialog(
        onDismissRequest = close,
        title = { CrmText("选择客户", type = CrmType.Section) },
        text = {
            Column(Modifier.heightIn(max = 500.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                CrmField("搜索姓名、商城用户名或手机号", keyword, { keyword = it })
                CrmPages(
                    queryKey = keyword.trim(),
                    empty = if (keyword.isBlank()) "暂无客户" else "没有匹配的客户",
                    load = { page -> repo.grantCustomers(page, keyword.trim()) },
                    row = { row ->
                        val id = row.long("id")
                        val secondary = listOf(
                            row.string("mall_username"), row.string("contact_phone"),
                            if (id == pickedId) "已选" else "",
                        ).filter(String::isNotBlank).joinToString(" · ")
                        CrmRow(
                            title = row.string("display_name"),
                            secondary = secondary,
                            tag = "crm-grant-customer-$id",
                            open = {
                                pickedId = id
                                pickedName = row.string("display_name")
                            },
                        )
                    },
                )
            }
        },
        confirmButton = {
            TextButton(
                enabled = pickedId > 0,
                onClick = { onSelect(pickedId, pickedName) },
                modifier = Modifier.testTag("crm-confirm-authorization-customer"),
            ) { CrmText("确定", type = CrmType.Action) }
        },
        dismissButton = { TextButton(onClick = close) { CrmText("取消", type = CrmType.Action) } },
    )
}
