package com.projectpandora.app.feature.crm

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import com.google.gson.JsonObject
import com.projectpandora.app.core.network.array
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
internal fun CustomerProfile(repo: CrmRepository, id: Long, canWrite: Boolean, back: () -> Unit,
                             openBusiness: (Long) -> Unit, online: () -> Unit, offline: () -> Unit) {
    var tab by rememberSaveable { mutableIntStateOf(0) }
    var showRecord by remember { mutableStateOf(false) }
    var profileExpanded by rememberSaveable { mutableStateOf(true) }
    var filterDialog by remember { mutableStateOf(false) }
    var filter by remember { mutableStateOf(emptyMap<String, String>()) }
    var order by remember { mutableStateOf<JsonObject?>(null) }
    CrmLayout("客户档案", back, actions = {
        if (canWrite) CrmPrimary("录入新业务", { showRecord = true }, Modifier.testTag("crm-add-record"))
    }) {
        CrmLoad(repo, id, load = { repo.getCustomer(id) }) { c ->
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
                        CrmFact("商城用户名", c.username)
                        CrmFact("会员备注（实名）", c.realName)
                        CrmFact("会员到期日", c.expires)
                        CrmFact("会员权益已省", c.saved)
                        CrmFact("活动参与次数", c.activityCount)
                        CrmFact("未中奖次数", c.unwon)
                    }
                }
            }
            SecondaryTabRow(selectedTabIndex = tab) {
                Tab(tab == 0, { tab = 0 }, text = { CrmText("线上订单", type = CrmType.Action) })
                Tab(tab == 1, { tab = 1 }, text = { CrmText("线下业务与活动", type = CrmType.Action) })
            }
            if (tab == 0) {
                CrmOutline(if (filter.values.any(String::isNotBlank)) "订单筛选（已启用）" else "搜索与筛选订单",
                    { filterDialog = true }, Modifier.padding(horizontal = CrmDesign.gutter, vertical = 8.dp))
                CrmPages(filter, "没有找到订单", load = { repo.orders(id, it, filter) }) { row ->
                    CrmRow(row.string("order_number"), listOf(row.string("goods_info"), row.string("order_amount").takeIf(String::isNotBlank)?.let { "¥$it" }.orEmpty())
                        .filter(String::isNotBlank).joinToString(" · ")) { order = row }
                }
            } else {
                CrmPages(id, "没有线下业务记录", load = { repo.businesses(it, id) }) { row ->
                    val link = row.obj("customer_detail") ?: row.array("customer_details").firstOrNull { it.long("customer_id") == id }
                    val shared = row.obj("business") ?: row
                    val subtitle = listOf(businessSummary(shared), link?.string("amount").orEmpty().takeIf(String::isNotBlank)?.let { "本客户 ¥$it" }.orEmpty())
                        .filter(String::isNotBlank).joinToString(" · ")
                    CrmRow(shared.string("name"), subtitle) { openBusiness(shared.long("id", row.long("business_id"))) }
                }
            }
            if (showRecord && canWrite) AlertDialog(
                onDismissRequest = { showRecord = false }, title = { CrmText("为 ${c.displayName} 录入", type = CrmType.Section) },
                text = {
                    Column {
                        CrmText("客户从当前档案关联。")
                        TextButton({ showRecord = false; online() }, Modifier.testTag("crm-add-order")) { CrmText("线上订单") }
                        TextButton({ showRecord = false; offline() }, Modifier.testTag("crm-add-single-offline"), enabled = c.eligible) { CrmText("线下业务与活动") }
                        if (!c.eligible) CrmText("新增线下业务需已实名且会员有效。", color = MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                }, confirmButton = { TextButton({ showRecord = false }) { CrmText("取消", type = CrmType.Action) } },
            )
        }
    }
    if (filterDialog) OrderFilters(filter, { filterDialog = false }) { filter = it; filterDialog = false }
    order?.let { item ->
        AlertDialog(onDismissRequest = { order = null }, title = { CrmText("订单 ${item.string("order_number")}") },
            text = {
                Column(Modifier.heightIn(max = 480.dp).verticalScroll(rememberScrollState())) {
                    val fields = listOf("系统序号" to item.string("id"), "商品信息" to item.string("goods_info"),
                        "订单金额" to item.string("order_amount"), "实付金额" to item.string("paid_amount"),
                        "订单状态" to orderStates[item.string("order_status")].orEmpty(),
                        "支付状态" to paymentStates[item.string("payment_status")].orEmpty(),
                        "下单时间" to crmTimeLabel(item.string("ordered_at")), "交易单号" to item.string("transaction_number"),
                        "收货人" to item.string("recipient_name"), "手机号" to item.string("recipient_phone"),
                        "收货地址" to item.string("shipping_address"), "快递公司" to item.string("courier_company"),
                        "快递单号" to item.string("tracking_number"))
                    fields.forEach { (title, value) -> CrmFact(title, value) }
                }
            }, confirmButton = { TextButton({ order = null }) { CrmText("关闭", type = CrmType.Action) } })
    }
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
internal fun BusinessProfile(repo: CrmRepository, id: Long, customerId: Long?, canWrite: Boolean,
                              back: () -> Unit, edit: () -> Unit, editLink: () -> Unit) {
    CrmLayout("线下业务详情", back) {
        CrmLoad(repo, id, load = { repo.getBusiness(id).let { it to it.offlineLinks() } }) { (row, links) ->
            val scope = editScope(canWrite, customerId, links.map { it.customerId })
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
                        TextButton({ ask = true }, Modifier.testTag("crm-delete-scope"), enabled = !busy) {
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
                        back()
                    } catch (e: Exception) { error = e.crmMessage() } finally { busy = false }
                } }, enabled = !busy) { CrmText("确认", type = CrmType.Action, color = MaterialTheme.colorScheme.error) } },
                dismissButton = { TextButton({ ask = false }) { CrmText("取消", type = CrmType.Action) } })
        }
    }
}
