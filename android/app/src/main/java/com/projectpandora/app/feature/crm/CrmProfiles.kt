package com.projectpandora.app.feature.crm

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import com.google.gson.JsonObject
import com.projectpandora.app.core.network.array
import com.projectpandora.app.core.network.bool
import com.projectpandora.app.core.network.json
import com.projectpandora.app.core.network.obj
import com.projectpandora.app.core.network.long
import com.projectpandora.app.core.network.string
import kotlinx.coroutines.launch

@Composable
internal fun CrmFact(label: String, value: String) {
    Row(Modifier.fillMaxWidth().padding(vertical = 4.dp), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        CrmText(label, Modifier.weight(.42f), color = MaterialTheme.colorScheme.onSurfaceVariant, type = CrmType.Detail)
        CrmText(value.ifBlank { "未记录" }, Modifier.weight(.58f), type = CrmType.Detail)
    }
}

@Composable
internal fun CustomerProfile(repo: CrmRepository, id: Long, access: CrmAccess, back: () -> Unit,
                             openBusiness: (Long) -> Unit, online: () -> Unit, offline: () -> Unit,
                             editOrder: (Long) -> Unit, editCustomer: () -> Unit,
                             onCustomerDeleted: () -> Unit, orderRefreshKey: Int,
                             customerRefreshKey: Int, businessRefreshKey: Int) {
    var tab by rememberSaveable { mutableIntStateOf(0) }
    var showRecord by remember { mutableStateOf(false) }
    var profileExpanded by rememberSaveable { mutableStateOf(true) }
    var filterDialog by remember { mutableStateOf(false) }
    var filter by remember { mutableStateOf(emptyMap<String, String>()) }
    var order by remember { mutableStateOf<JsonObject?>(null) }
    var deleteOrderTarget by remember { mutableStateOf<JsonObject?>(null) }
    var deleteOrderBusy by remember { mutableStateOf(false) }
    var deleteOrderError by remember { mutableStateOf("") }
    var orderRefresh by rememberSaveable { mutableIntStateOf(0) }
    var followupRefresh by rememberSaveable { mutableIntStateOf(0) }
    var followupEditorVisible by remember { mutableStateOf(false) }
    var followupEditorTarget by remember { mutableStateOf<JsonObject?>(null) }
    var deleteFollowupTarget by remember { mutableStateOf<JsonObject?>(null) }
    var deleteFollowupBusy by remember { mutableStateOf(false) }
    var deleteFollowupError by remember { mutableStateOf("") }
    var deleteCustomerConfirm by remember { mutableStateOf(false) }
    var deleteCustomerBusy by remember { mutableStateOf(false) }
    var deleteCustomerError by remember { mutableStateOf("") }
    val orderActionScope = rememberCoroutineScope()
    val customerActionScope = rememberCoroutineScope()
    val canCreateForCustomer = access.canViewCustomer(id)
    CrmLayout("客户档案", back, actions = {
        if (canCreateForCustomer) {
            CrmPrimary("新建跟进", {
                tab = 2
                followupEditorTarget = null
                followupEditorVisible = true
            }, Modifier.testTag("crm-add-followup"))
            CrmPrimary("录入新业务", { showRecord = true }, Modifier.testTag("crm-add-record"))
        }
    }) {
        CrmLoad(repo, id, customerRefreshKey, load = { repo.getCustomer(id) }) { c ->
            CrmGroup(Modifier.padding(horizontal = CrmDesign.gutter, vertical = 10.dp)) {
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                    Column(Modifier.weight(1f).padding(top = 4.dp),
                        verticalArrangement = Arrangement.spacedBy(CrmDesign.titleSubtitleSpacing)) {
                        CrmText(c.displayName, type = CrmType.Section)
                        CrmText(c.membershipLabel, type = CrmType.Meta, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                    TextButton({ profileExpanded = !profileExpanded }) { CrmText(if (profileExpanded) "收起资料" else "商城资料", type = CrmType.Action) }
                }
                if (profileExpanded) {
                    CrmSeparator()
                    Column(Modifier.heightIn(max = 230.dp).verticalScroll(rememberScrollState())) {
                        if (c.isManual) {
                            CrmFact("档案来源", "App 手工")
                            CrmFact("客户姓名／称呼", c.manualName)
                            CrmFact("手机号", c.phone)
                            CrmFact("备注", c.note)
                            CrmFact("商城账号", "未关联")
                        } else {
                            CrmFact("档案来源", "商城导入")
                            CrmFact("商城用户名", c.username)
                            CrmFact("会员备注（实名）", c.realName)
                            CrmFact("会员到期日", c.expires)
                            CrmFact("会员权益已省", c.saved)
                            CrmFact("活动参与次数", c.activityCount)
                            CrmFact("未中奖次数", c.unwon)
                        }
                    }
                }
                if (access.globalAccess) {
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
                        CrmOutline("编辑客户资料", editCustomer, Modifier.testTag("crm-edit-customer-profile"))
                        TextButton(onClick = {
                            deleteCustomerError = ""
                            deleteCustomerConfirm = true
                        }, modifier = Modifier.testTag("crm-delete-customer")) {
                            CrmText("删除客户", type = CrmType.Action, color = MaterialTheme.colorScheme.error)
                        }
                    }
                }
            }
            SecondaryTabRow(selectedTabIndex = tab) {
                Tab(tab == 0, { tab = 0 }, text = { CrmText("线上订单", type = CrmType.Action) })
                Tab(tab == 1, { tab = 1 }, text = { CrmText("线下业务与活动", type = CrmType.Action) })
                Tab(tab == 2, { tab = 2 }, text = { CrmText("跟进记录", type = CrmType.Action) })
            }
            if (tab == 0) {
                CrmOutline(if (filter.values.any(String::isNotBlank)) "订单筛选（已启用）" else "搜索与筛选订单",
                    { filterDialog = true }, Modifier.padding(horizontal = CrmDesign.gutter, vertical = 8.dp))
                CrmPages(
                    queryKey = filter to (orderRefreshKey to orderRefresh),
                    empty = "没有找到订单",
                    load = { repo.orders(id, it, filter) },
                    row = { row ->
                        CrmRow(row.string("order_number"), listOf(row.string("goods_info"), row.string("order_amount").takeIf(String::isNotBlank)?.let { "¥$it" }.orEmpty(),
                            row.string("order_status"), row.string("payment_status"))
                            .filter(String::isNotBlank).joinToString(" · ")) { order = row }
                    },
                )
            } else if (tab == 1) {
                CrmPages(
                    queryKey = id to businessRefreshKey,
                    empty = "没有线下业务记录",
                    load = { repo.businesses(it, id) },
                    row = { row ->
                        val link = row.obj("customer_detail") ?: row.array("customer_details").firstOrNull { it.long("customer_id") == id }
                        val shared = row.obj("business") ?: row
                        val subtitle = listOf(businessSummary(shared), link?.string("amount").orEmpty().takeIf(String::isNotBlank)?.let { "本客户 ¥$it" }.orEmpty())
                            .filter(String::isNotBlank).joinToString(" · ")
                        CrmRow(shared.string("name"), subtitle) { openBusiness(shared.long("id", row.long("business_id"))) }
                    },
                )
            } else {
                CrmPages(
                    queryKey = followupRefresh,
                    empty = "暂无跟进记录",
                    load = { repo.followups(id, it) },
                    row = { row ->
                        CrmGroup(Modifier.fillMaxWidth().padding(horizontal = CrmDesign.gutter, vertical = 5.dp)) {
                            CrmText(row.string("title"), type = CrmType.Section)
                            CrmFact("跟进时间", crmTimeLabel(row.string("followed_up_at")))
                            CrmFact("跟进员工", row.obj("followed_by")?.string("display_name").orEmpty())
                            CrmFact("跟进正文", row.string("content"))
                            CrmFact("关联说明", row.string("association_note"))
                            if (access.canEditRecord(row.obj("followed_by")?.long("id"))) {
                                Row(horizontalArrangement = Arrangement.spacedBy(5.dp)) {
                                    TextButton(onClick = {
                                        followupEditorTarget = row
                                        followupEditorVisible = true
                                    }, modifier = Modifier.testTag("crm-edit-followup-${row.long("id")}")) {
                                        CrmText("编辑", type = CrmType.Action)
                                    }
                                    TextButton(onClick = {
                                        deleteFollowupTarget = row
                                        deleteFollowupError = ""
                                    }, modifier = Modifier.testTag("crm-delete-followup-${row.long("id")}")) {
                                        CrmText("删除", type = CrmType.Action, color = MaterialTheme.colorScheme.error)
                                    }
                                }
                            }
                        }
                    },
                )
            }
            if (showRecord && canCreateForCustomer) AlertDialog(
                onDismissRequest = { showRecord = false }, title = { CrmText("为 ${c.displayName} 录入", type = CrmType.Section) },
                text = {
                    Column {
                        CrmText("客户从当前档案关联。")
                        TextButton({ showRecord = false; online() }, Modifier.testTag("crm-add-order")) { CrmText("线上订单") }
                        TextButton({ showRecord = false; offline() }, Modifier.testTag("crm-add-single-offline")) { CrmText("线下业务与活动") }
                    }
                }, confirmButton = { TextButton({ showRecord = false }) { CrmText("取消", type = CrmType.Action) } },
            )
        }
    }
    if (filterDialog) OrderFilters(filter, { filterDialog = false }) { filter = it; filterDialog = false }
    if (followupEditorVisible) CustomerFollowUpEditor(
        repo = repo,
        customerId = id,
        record = followupEditorTarget,
        close = { followupEditorVisible = false },
        onSaved = {
            followupRefresh++
            followupEditorVisible = false
            followupEditorTarget = null
        },
    )
    if (deleteCustomerConfirm) AlertDialog(
            onDismissRequest = { if (!deleteCustomerBusy) deleteCustomerConfirm = false },
            title = { CrmText("永久删除客户？", type = CrmType.Section) },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    CrmText("将永久删除此客户档案、所有线上订单、跟进记录及该客户的线下业务关联。共享业务若仍有关联其他客户则保留；无客户关联的业务会一并清理。")
                    if (deleteCustomerError.isNotBlank()) CrmProblem(deleteCustomerError)
                    if (deleteCustomerBusy) LinearProgressIndicator(Modifier.fillMaxWidth())
                }
            },
            confirmButton = {
                TextButton(enabled = !deleteCustomerBusy, onClick = {
                    deleteCustomerBusy = true
                    deleteCustomerError = ""
                    customerActionScope.launch {
                        try {
                            repo.deleteCustomer(id)
                            deleteCustomerConfirm = false
                            onCustomerDeleted()
                        } catch (e: Exception) {
                            deleteCustomerError = e.crmMessage()
                        } finally { deleteCustomerBusy = false }
                    }
                }, modifier = Modifier.testTag("crm-confirm-delete-customer")) {
                    CrmText(if (deleteCustomerBusy) "删除中…" else "确认删除", type = CrmType.Action, color = MaterialTheme.colorScheme.error)
                }
            },
            dismissButton = {
                TextButton(enabled = !deleteCustomerBusy, onClick = { deleteCustomerConfirm = false }) {
                    CrmText("取消", type = CrmType.Action)
                }
            },
        )
    deleteFollowupTarget?.let { target ->
        AlertDialog(
            onDismissRequest = { if (!deleteFollowupBusy) deleteFollowupTarget = null },
            title = { CrmText("删除跟进记录？", type = CrmType.Section) },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    CrmText("将永久删除“${target.string("title")}”，此操作无法撤销。")
                    if (deleteFollowupError.isNotBlank()) CrmProblem(deleteFollowupError)
                    if (deleteFollowupBusy) LinearProgressIndicator(Modifier.fillMaxWidth())
                }
            },
            confirmButton = {
                TextButton(enabled = !deleteFollowupBusy, onClick = {
                    deleteFollowupBusy = true
                    deleteFollowupError = ""
                    orderActionScope.launch {
                        try {
                            repo.deleteFollowup(id, target.long("id"))
                            deleteFollowupTarget = null
                            followupRefresh++
                        } catch (e: Exception) {
                            deleteFollowupError = e.crmMessage()
                        } finally { deleteFollowupBusy = false }
                    }
                }, modifier = Modifier.testTag("crm-confirm-delete-followup")) {
                    CrmText(if (deleteFollowupBusy) "删除中…" else "确认删除", type = CrmType.Action, color = MaterialTheme.colorScheme.error)
                }
            },
            dismissButton = {
                TextButton(enabled = !deleteFollowupBusy, onClick = { deleteFollowupTarget = null }) {
                    CrmText("取消", type = CrmType.Action)
                }
            },
        )
    }
    order?.let { item ->
        AlertDialog(onDismissRequest = { order = null }, title = { CrmText("订单 ${item.string("order_number")}") },
            text = {
                Column(Modifier.heightIn(max = 480.dp).verticalScroll(rememberScrollState())) {
                    val fields = listOf("系统序号" to item.string("id"), "商品信息" to item.string("goods_info"),
                        "订单金额" to item.string("order_amount"), "实付金额" to item.string("paid_amount"),
                        "订单状态" to item.string("order_status"),
                        "支付状态" to item.string("payment_status"),
                        "下单时间" to crmTimeLabel(item.string("ordered_at")), "交易单号" to item.string("transaction_number"),
                        "收货人" to item.string("recipient_name"), "手机号" to item.string("recipient_phone"),
                        "收货地址" to item.string("shipping_address"), "快递公司" to item.string("courier_company"),
                        "快递单号" to item.string("tracking_number"))
                    fields.forEach { (title, value) -> CrmFact(title, value) }
                }
            }, confirmButton = {
                Row(horizontalArrangement = Arrangement.spacedBy(2.dp)) {
                    if (access.canEditRecord(item.obj("created_by")?.long("id"))) {
                        TextButton({ order = null; editOrder(item.long("id")) }, Modifier.testTag("crm-edit-order")) {
                            CrmText("编辑", type = CrmType.Action)
                        }
                        TextButton({ order = null; deleteOrderTarget = item; deleteOrderError = "" }, Modifier.testTag("crm-delete-order")) {
                            CrmText("删除", type = CrmType.Action, color = MaterialTheme.colorScheme.error)
                        }
                    }
                    TextButton({ order = null }) { CrmText("关闭", type = CrmType.Action) }
                }
            })
    }
    deleteOrderTarget?.let { target ->
        AlertDialog(
            onDismissRequest = { if (!deleteOrderBusy) deleteOrderTarget = null },
            title = { CrmText("删除线上订单？", type = CrmType.Section) },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    CrmText("将永久删除订单 ${target.string("order_number")}，此操作无法撤销。")
                    if (deleteOrderError.isNotBlank()) CrmProblem(deleteOrderError)
                    if (deleteOrderBusy) LinearProgressIndicator(Modifier.fillMaxWidth())
                }
            },
            confirmButton = {
                TextButton(enabled = !deleteOrderBusy, onClick = {
                    deleteOrderBusy = true
                    deleteOrderError = ""
                    orderActionScope.launch {
                        try {
                            repo.deleteOrder(target.long("id"))
                            orderRefresh++
                            deleteOrderTarget = null
                        } catch (e: Exception) {
                            deleteOrderError = e.crmMessage()
                        } finally {
                            deleteOrderBusy = false
                        }
                    }
                }, modifier = Modifier.testTag("crm-confirm-delete-order")) {
                    CrmText(if (deleteOrderBusy) "删除中…" else "确认删除", type = CrmType.Action, color = MaterialTheme.colorScheme.error)
                }
            },
            dismissButton = {
                TextButton(enabled = !deleteOrderBusy, onClick = { deleteOrderTarget = null }) {
                    CrmText("取消", type = CrmType.Action)
                }
            },
        )
    }
}

@Composable
private fun CustomerFollowUpEditor(
    repo: CrmRepository,
    customerId: Long,
    record: JsonObject?,
    close: () -> Unit,
    onSaved: () -> Unit,
) {
    var title by remember(record?.long("id")) { mutableStateOf(record?.string("title").orEmpty()) }
    var time by remember(record?.long("id")) { mutableStateOf(crmTimeLabel(record?.string("followed_up_at").orEmpty())) }
    var content by remember(record?.long("id")) { mutableStateOf(record?.string("content").orEmpty()) }
    var note by remember(record?.long("id")) { mutableStateOf(record?.string("association_note").orEmpty()) }
    var attempted by remember(record?.long("id")) { mutableStateOf(false) }
    var busy by remember(record?.long("id")) { mutableStateOf(false) }
    var error by remember(record?.long("id")) { mutableStateOf("") }
    val scope = rememberCoroutineScope()
    AlertDialog(
        onDismissRequest = { if (!busy) close() },
        title = { CrmText(if (record == null) "新建跟进记录" else "编辑跟进记录", type = CrmType.Section) },
        text = {
            Column(Modifier.heightIn(max = 480.dp).verticalScroll(rememberScrollState()),
                verticalArrangement = Arrangement.spacedBy(7.dp)) {
                CrmField("标题（必填）", title, { title = it.take(200) }, invalid = attempted && title.trim().isBlank())
                CrmDateField("跟进时间（北京时间）", time, { time = it }, invalid = attempted && time.isBlank())
                CrmField("正文（必填）", content, { content = it }, singleLine = false,
                    invalid = attempted && content.trim().isBlank())
                CrmField("关联说明（选填）", note, { note = it }, singleLine = false)
                if (record != null) CrmFact("跟进员工", record.obj("followed_by")?.string("display_name").orEmpty())
                if (error.isNotBlank()) CrmProblem(error)
                if (busy) LinearProgressIndicator(Modifier.fillMaxWidth())
            }
        },
        confirmButton = {
            TextButton(enabled = !busy, onClick = {
                attempted = true
                if (title.trim().isBlank() || content.trim().isBlank() || time.isBlank()) return@TextButton
                val body = try {
                    json {
                        addProperty("title", title.trim())
                        addProperty("followed_up_at", crmTime(time))
                        addProperty("content", content.trim())
                        addProperty("association_note", note.trim().ifBlank { null })
                    }
                } catch (e: IllegalArgumentException) {
                    error = e.message.orEmpty()
                    return@TextButton
                }
                busy = true
                error = ""
                scope.launch {
                    try {
                        if (record == null) repo.createFollowup(customerId, body)
                        else repo.saveFollowup(customerId, record.long("id"), body)
                        onSaved()
                    } catch (e: Exception) {
                        error = e.crmMessage()
                    } finally { busy = false }
                }
            }, modifier = Modifier.testTag("crm-save-followup")) {
                CrmText(if (busy) "保存中…" else "保存", type = CrmType.Action)
            }
        },
        dismissButton = { TextButton(enabled = !busy, onClick = close) { CrmText("取消", type = CrmType.Action) } },
    )
}

@Composable
private fun OrderFilters(current: Map<String, String>, close: () -> Unit, apply: (Map<String, String>) -> Unit) {
    var keyword by remember { mutableStateOf(current["keyword"].orEmpty()) }
    var status by remember { mutableStateOf(current["order_status"].orEmpty()) }
    var payment by remember { mutableStateOf(current["payment_status"].orEmpty()) }
    var min by remember { mutableStateOf(current["amount_min"].orEmpty()) }
    var max by remember { mutableStateOf(current["amount_max"].orEmpty()) }
    var from by remember { mutableStateOf(current["ordered_from"].orEmpty().take(10)) }
    var to by remember { mutableStateOf(current["ordered_to"].orEmpty().take(10)) }
    var error by remember { mutableStateOf("") }
    AlertDialog(onDismissRequest = close, title = { CrmText("订单筛选", type = CrmType.Section) }, text = {
        Column(Modifier.heightIn(max = 470.dp).verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            CrmField("订单编号、商品信息或交易单号", keyword, { keyword = it })
            CrmChoice("订单状态", status, mapOf("" to "全部") + orderStates) { status = it }
            CrmChoice("支付状态", payment, mapOf("" to "全部") + paymentStates) { payment = it }
            CrmField("最低金额", min, { min = it }, KeyboardType.Decimal)
            CrmField("最高金额", max, { max = it }, KeyboardType.Decimal)
            CrmDateField("起始日期", from, { from = it }, dateOnly = true)
            CrmDateField("截止日期", to, { to = it }, dateOnly = true)
            if (error.isNotBlank()) CrmProblem(error)
        }
    }, confirmButton = {
        TextButton({
            try {
                val lo = min.takeIf { it.isNotBlank() }?.let { crmAmount(it, "最低金额") }.orEmpty()
                val hi = max.takeIf { it.isNotBlank() }?.let { crmAmount(it, "最高金额") }.orEmpty()
                require(lo.isBlank() || hi.isBlank() || lo.toBigDecimal() <= hi.toBigDecimal()) { "最低金额不能高于最高金额。" }
                require(from.isBlank() || to.isBlank() || from <= to) { "起始日期不能晚于截止日期。" }
                apply(mapOf("keyword" to keyword.trim(), "order_status" to status, "payment_status" to payment,
                    "amount_min" to lo, "amount_max" to hi, "ordered_from" to from, "ordered_to" to to))
            } catch (e: IllegalArgumentException) { error = e.message.orEmpty() }
        }) { CrmText("应用", type = CrmType.Action) }
    }, dismissButton = { TextButton({ apply(emptyMap()) }) { CrmText("重置", type = CrmType.Action) }; TextButton(close) { CrmText("取消", type = CrmType.Action) } })
}

@Composable
internal fun BusinessProfile(repo: CrmRepository, id: Long, customerId: Long?, access: CrmAccess,
                              businessRefreshKey: Int,
                              back: () -> Unit, edit: () -> Unit, editLink: () -> Unit, onDeleted: () -> Unit) {
    CrmLayout("线下业务详情", back) {
        CrmLoad(repo, id, businessRefreshKey, load = { repo.getBusiness(id).let { it to it.offlineLinks() } }) { (row, links) ->
            val canEdit = row.bool("can_edit") && access.canEditRecord(row.obj("created_by")?.long("id"))
            val canDelete = row.bool("can_delete")
            val scope = when {
                !canEdit -> EditScope.NONE
                access.globalAccess && customerId != null && links.size > 1 -> EditScope.LINK
                else -> EditScope.WHOLE
            }
            val shown = if (customerId == null) links else links.filter { it.customerId == customerId }
            var ask by remember { mutableStateOf(false) }
            var busy by remember { mutableStateOf(false) }
            var error by remember { mutableStateOf("") }
            val coroutine = rememberCoroutineScope()
            Column(Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(CrmDesign.gutter),
                verticalArrangement = Arrangement.spacedBy(12.dp)) {
                CrmGroup {
                    CrmText(row.string("name"), type = CrmType.Section)
                    CrmText(businessSummary(row), Modifier.padding(top = CrmDesign.titleSubtitleSpacing), type = CrmType.Meta, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    CrmFact("录入入口", if (row.string("entry_source") == "customer_profile") "客户档案（关联客户固定）" else "业务列表（可维护关联客户）")
                    val owner = row.obj("primary_responsible")?.string("display_name").orEmpty()
                        .ifBlank { row.string("primary_responsible_name").ifBlank { row.string("primary_responsible_id") } }
                    CrmFact("主要负责人", owner)
                    val participants = row.array("participants").map { it.string("display_name").ifBlank { it.obj("user")?.string("display_name").orEmpty() } }
                    CrmFact("参与员工", participants.filter(String::isNotBlank).joinToString("、"))
                    CrmFact("业务说明", row.string("description"))
                }
                CrmText(if (customerId == null) "关联客户（${links.size}）" else "当前客户明细", type = CrmType.Section)
                shown.forEach {
                    CrmGroup {
                        CrmText(it.name, type = CrmType.Section)
                        CrmSeparator()
                        CrmFact("数量／人数", it.quantity)
                        CrmFact("交易金额", it.amount)
                        CrmFact("备注", it.note)
                    }
                }
                if (scope != EditScope.NONE && links.isNotEmpty()) {
                    FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        CrmOutline(if (scope == EditScope.LINK) "编辑本客户明细" else "编辑业务",
                            if (scope == EditScope.LINK) editLink else edit, enabled = !busy)
                        if (canDelete || (access.globalAccess && scope == EditScope.LINK)) TextButton({ ask = true }, Modifier.testTag("crm-delete-scope"), enabled = !busy) {
                            CrmText(if (scope == EditScope.LINK) "移除本客户关联" else "删除整条业务", type = CrmType.Action, color = MaterialTheme.colorScheme.error)
                        }
                    }
                }
                if (error.isNotBlank()) CrmProblem(error)
                if (busy) LinearProgressIndicator(Modifier.fillMaxWidth())
            }
            if (ask) AlertDialog(onDismissRequest = { ask = false },
                title = { CrmText(if (scope == EditScope.LINK) "移除当前客户关联？" else "删除整条业务？", type = CrmType.Section) },
                text = { CrmText(if (scope == EditScope.LINK) "仅移除当前客户的业务明细和关联，其他客户的记录会保留。"
                    else "将永久删除此业务和关联的 ${links.size} 位客户的业务明细，不会删除客户档案。") },
                confirmButton = { TextButton({ ask = false; busy = true; error = ""; coroutine.launch {
                    try {
                        if (scope == EditScope.LINK && customerId != null) repo.deleteLink(id, customerId)
                        else if (scope == EditScope.WHOLE) repo.deleteBusiness(id)
                        onDeleted()
                    } catch (e: Exception) { error = e.crmMessage() } finally { busy = false }
                } }, enabled = !busy) { CrmText("确认", type = CrmType.Action, color = MaterialTheme.colorScheme.error) } },
                dismissButton = { TextButton({ ask = false }) { CrmText("取消", type = CrmType.Action) } })
        }
    }
}
