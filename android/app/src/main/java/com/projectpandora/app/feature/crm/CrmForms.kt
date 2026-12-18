package com.projectpandora.app.feature.crm

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.listSaver
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import com.google.gson.JsonObject
import com.projectpandora.app.core.network.array
import com.projectpandora.app.core.network.long
import com.projectpandora.app.core.network.obj
import com.projectpandora.app.core.network.string
import kotlinx.coroutines.launch

@Composable
private fun CrmSave(tag: String, modifier: Modifier = Modifier, onAttempt: () -> Unit = {}, save: suspend () -> Unit) {
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf("") }
    val scope = rememberCoroutineScope()
    Column(modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(6.dp)) {
        if (error.isNotBlank()) CrmProblem(error)
        CrmPrimary(label = if (busy) "保存中…" else "保存", onClick = {
            onAttempt()
            busy = true; error = ""
            scope.launch {
                try { save() } catch (e: Exception) { error = e.crmMessage() } finally { busy = false }
            }
        }, modifier = Modifier.fillMaxWidth().testTag(tag), enabled = !busy)
    }
}

@Composable
internal fun OnlineOrderForm(repo: CrmRepository, customerId: Long, back: () -> Unit) {
    var attempted by rememberSaveable { mutableStateOf(false) }
    var number by rememberSaveable { mutableStateOf("") }
    var goods by rememberSaveable { mutableStateOf("") }
    var amount by rememberSaveable { mutableStateOf("") }
    var paid by rememberSaveable { mutableStateOf("") }
    var status by rememberSaveable { mutableStateOf("normal") }
    var payment by rememberSaveable { mutableStateOf("unpaid") }
    var time by rememberSaveable { mutableStateOf("") }
    var transaction by rememberSaveable { mutableStateOf("") }
    var name by rememberSaveable { mutableStateOf("") }
    var phone by rememberSaveable { mutableStateOf("") }
    var address by rememberSaveable { mutableStateOf("") }
    var courier by rememberSaveable { mutableStateOf("") }
    var tracking by rememberSaveable { mutableStateOf("") }
    CrmLayout("录入线上订单", back) {
        CrmLoad(repo, customerId, load = { repo.getCustomer(customerId) }) { c ->
            Column(Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(CrmDesign.gutter),
                verticalArrangement = Arrangement.spacedBy(9.dp)) {
                CrmGroup { CrmFact("关联客户", c.displayName) }
                CrmGroup {
                    CrmText("订单信息", type = CrmType.Section)
                    CrmField("订单编号（必填）", number, { number = it }, invalid = attempted && number.trim().length !in 1..128)
                    CrmField("商品信息（必填）", goods, { goods = it }, singleLine = false, invalid = attempted && goods.isBlank())
                    CrmField("订单金额（元）", amount, { amount = it }, KeyboardType.Decimal,
                        invalid = attempted && !validCrmAmount(amount))
                    CrmField("实付金额（元）", paid, { paid = it }, KeyboardType.Decimal,
                        invalid = attempted && !validCrmAmount(paid))
                    CrmChoice("订单状态", status, orderStates) { status = it }
                    CrmChoice("支付状态", payment, paymentStates) { payment = it }
                    CrmDateField("下单时间（北京时间）", time, { time = it }, invalid = attempted && time.isBlank())
                }
                CrmGroup {
                    CrmText("交易与配送（选填）", type = CrmType.Section)
                    CrmField("交易单号", transaction, { transaction = it })
                    CrmField("收货人", name, { name = it })
                    CrmField("手机号", phone, { phone = it }, KeyboardType.Phone)
                    CrmField("收货地址", address, { address = it })
                    CrmField("快递公司", courier, { courier = it })
                    CrmField("快递单号", tracking, { tracking = it })
                }
                CrmSave("crm-save-order", onAttempt = { attempted = true }) {
                    repo.createOrder(customerId, orderRequest(mapOf(
                        "order_number" to number, "goods_info" to goods, "order_amount" to amount, "paid_amount" to paid,
                        "ordered_at" to time, "transaction_number" to transaction, "recipient_name" to name,
                        "recipient_phone" to phone, "shipping_address" to address, "courier_company" to courier,
                        "tracking_number" to tracking), status, payment))
                    back()
                }
            }
        }
    }
}

private data class OfflineSeed(val row: JsonObject?, val links: List<OfflineLink>, val fixed: Customer?)

@Composable
internal fun OfflineForm(repo: CrmRepository, id: Long?, lockedId: Long?, back: () -> Unit) {
    CrmLayout(if (id == null) "录入线下业务" else "编辑线下业务", back) {
        CrmLoad(repo, id, lockedId, load = {
            val row = id?.let { repo.getBusiness(it) }
            OfflineSeed(row, row?.offlineLinks().orEmpty(), if (id == null) lockedId?.let { repo.getCustomer(it) } else null)
        }) { seed ->
            val links = seed.links
            when {
                seed.fixed?.eligible == false -> CrmProblem("该客户未实名或会员已过期，不能新增线下业务。")
                id != null && links.isEmpty() -> CrmProblem("服务器没有返回客户明细，不能安全编辑此业务。")
                lockedId != null && id != null && (links.size != 1 || links.none { it.customerId == lockedId }) ->
                    CrmProblem("此业务不再只关联当前客户。请返回档案，仅编辑该客户的明细。")
                else -> OfflineFields(repo, id, seed, links, back)
            }
        }
    }
}

@Composable
private fun OfflineFields(repo: CrmRepository, id: Long?, seed: OfflineSeed, original: List<OfflineLink>, back: () -> Unit) {
    var attempted by rememberSaveable { mutableStateOf(false) }
    val row = seed.row
    var type by rememberSaveable { mutableStateOf(row?.string("business_type").orEmpty()) }
    var name by rememberSaveable { mutableStateOf(row?.string("name").orEmpty()) }
    var time by rememberSaveable { mutableStateOf(crmTimeLabel(row?.string("occurred_at").orEmpty())) }
    var owner by rememberSaveable { mutableStateOf(row?.long("primary_responsible_id", row.obj("primary_responsible")?.long("id") ?: 0)?.takeIf { it > 0 }) }
    var participants by rememberSaveable {
        val ids = row?.get("participant_ids")?.takeIf { it.isJsonArray }?.asJsonArray?.mapNotNull { it.runCatching { asLong }.getOrNull() }
            ?: row?.array("participants")?.map { it.long("user_id", it.obj("user")?.long("id") ?: it.long("id")) }.orEmpty()
        mutableStateOf(ArrayList(ids.filter { it > 0 }.distinct()))
    }
    var description by rememberSaveable { mutableStateOf(row?.string("description").orEmpty()) }
    var links by rememberSaveable(stateSaver = offlineLinksSaver) {
        mutableStateOf(if (seed.fixed != null) listOf(seed.fixed.newLink()) else original)
    }
    var pickCustomers by remember { mutableStateOf(false) }
    var pickPeople by remember { mutableStateOf<String?>(null) }
    val peopleLabels = remember { mutableStateMapOf<Long, String>() }
    Column(Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(CrmDesign.gutter),
        verticalArrangement = Arrangement.spacedBy(8.dp)) {
        CrmGroup {
            CrmText("活动信息", type = CrmType.Section)
            CrmChoice("业务类型", type, businessTypes, invalid = attempted && type !in businessTypes) { type = it }
            CrmField("业务／活动名称", name, { name = it }, invalid = attempted && name.trim().length !in 1..200)
            CrmDateField("发生时间（北京时间）", time, { time = it }, invalid = attempted && time.isBlank())
            val label = owner?.let { peopleLabels[it] ?: row?.takeIf { r -> r.long("primary_responsible_id") == it }
                    ?.obj("primary_responsible")?.string("display_name")?.takeIf(String::isNotBlank) ?: "员工 #$it" } ?: "请选择"
            CrmOutline("主要负责人：$label", { pickPeople = "owner" }, invalid = attempted && owner == null)
            CrmOutline("参与员工：已选 ${participants.size} 人", { pickPeople = "participants" })
            CrmField("业务说明", description, { description = it }, singleLine = false)
        }
        CrmText("客户明细", type = CrmType.Section, modifier = Modifier.padding(top = 4.dp))
        if (id == null && seed.fixed == null) CrmOutline("搜索并选择客户（${links.size}）",
            { pickCustomers = true }, Modifier.testTag("crm-pick-customers"))
        if (links.isEmpty()) CrmText("请选择至少一位已实名且会员有效的客户。")
        links.forEach { link ->
            key(link.customerId) {
                LinkFields(link, attempted) { new -> links = links.map { if (it.customerId == new.customerId) new else it } }
            }
        }
        CrmSave("crm-save-offline", onAttempt = { attempted = true }) {
            repo.saveBusiness(id, OfflineDraft(type, name, time, owner, participants.toSet(), description, links)
                .request(includeLinks = true))
            back()
        }
    }
    if (pickCustomers) EligiblePicker(repo, links, { pickCustomers = false }) { selected ->
        val existing = links.associateBy { it.customerId }
        links = selected.map { existing[it.customerId] ?: it }
        pickCustomers = false
    }
    val peopleMode = pickPeople
    if (peopleMode != null) PeoplePicker(repo, peopleMode == "owner",
        if (peopleMode == "owner") listOfNotNull(owner) else participants, { pickPeople = null }) { values, labels ->
        peopleLabels.putAll(labels)
        if (peopleMode == "owner") owner = values.singleOrNull() else participants = ArrayList(values)
        pickPeople = null
    }
}

private val offlineLinksSaver = listSaver<List<OfflineLink>, String>(
    save = { links -> links.flatMap { listOf(it.customerId.toString(), it.name, it.quantity, it.amount, it.note) } },
    restore = { raw -> raw.chunked(5).map { OfflineLink(it[0].toLong(), it[1], it[2], it[3], it[4]) } },
)

private fun Customer.newLink() = OfflineLink(id, displayName, "1", "", "")

@Composable
private fun LinkFields(link: OfflineLink, attempted: Boolean = false, change: (OfflineLink) -> Unit) {
    CrmGroup {
        CrmText(link.name, type = CrmType.Section)
        CrmSeparator()
        CrmField("数量／人数", link.quantity, { change(link.copy(quantity = it)) }, KeyboardType.Number,
            invalid = attempted && (link.quantity.trim().toIntOrNull() ?: 0) <= 0)
        CrmField("交易金额（元，可为 0）", link.amount, { change(link.copy(amount = it)) }, KeyboardType.Decimal,
            invalid = attempted && !validCrmAmount(link.amount))
        CrmField("客户备注", link.note, { change(link.copy(note = it)) }, singleLine = false)
    }
}

@Composable
internal fun LinkForm(repo: CrmRepository, id: Long, customerId: Long, back: () -> Unit) {
    CrmLayout("编辑本客户明细", back) {
        CrmLoad(repo, id, customerId, load = { repo.getBusiness(id).offlineLinks() }) { links ->
            val current = links.firstOrNull { it.customerId == customerId }
            if (current == null) CrmProblem("当前业务已不再关联这位客户。")
            else {
                var draft by remember(current) { mutableStateOf(current) }
                var attempted by rememberSaveable { mutableStateOf(false) }
                Column(Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(CrmDesign.gutter)) {
                    LinkFields(draft, attempted) { draft = it }
                    CrmSave("crm-save-link", onAttempt = { attempted = true }) { repo.saveLink(id, draft); back() }
                }
            }
        }
    }
}

private fun validCrmAmount(value: String) = runCatching { crmAmount(value, "金额") }.isSuccess

@Composable
private fun EligiblePicker(repo: CrmRepository, selected: List<OfflineLink>, close: () -> Unit,
                           apply: (List<OfflineLink>) -> Unit) {
    var query by remember { mutableStateOf("") }
    val checked = remember { mutableStateMapOf<Long, OfflineLink>().apply { selected.forEach { put(it.customerId, it) } } }
    AlertDialog(onDismissRequest = close, title = { CrmText("选择线下业务客户", type = CrmType.Section) }, text = {
        Column(Modifier.heightIn(max = 400.dp)) {
            CrmField("搜索客户", query, { query = it })
            CrmText("已选 ${checked.size} 位 · 仅限实名且会员有效", Modifier.padding(vertical = 5.dp), type = CrmType.Meta)
            CrmPages(query.trim(), "无符合条件的客户", load = { repo.customers(it, mapOf("keyword" to query.trim()), eligible = true) }) { c ->
                val yes = checked.containsKey(c.id)
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Checkbox(yes, { value -> if (value) checked[c.id] = c.newLink() else checked.remove(c.id) }, Modifier.testTag("crm-select-customer-${c.id}"))
                    Column {
                        CrmText(c.displayName)
                        CrmText(c.username, type = CrmType.Meta)
                    }
                }
            }
        }
    }, confirmButton = { TextButton({ apply(checked.values.sortedBy { it.name }) }, Modifier.testTag("crm-confirm-customer-selection")) { CrmText("确定", type = CrmType.Action) } },
        dismissButton = { TextButton(close) { CrmText("取消", type = CrmType.Action) } })
}

@Composable
private fun PeoplePicker(repo: CrmRepository, single: Boolean, initial: List<Long>, close: () -> Unit,
                         apply: (List<Long>, Map<Long, String>) -> Unit) {
    var search by remember { mutableStateOf("") }
    var picked by remember { mutableStateOf(initial.toSet()) }
    var names by remember { mutableStateOf(emptyMap<Long, String>()) }
    AlertDialog(onDismissRequest = close, title = { CrmText(if (single) "选择主要负责人" else "选择参与员工", type = CrmType.Section) },
        text = {
            Column(Modifier.heightIn(max = 400.dp)) {
                CrmField("搜索员工姓名", search, { search = it })
                CrmLoad(repo, load = { repo.people().filter { it.long("id") > 0 }.associate { it.long("id") to it.string("display_name") } }) { users ->
                    LaunchedEffect(users) { names = users }
                    Column(Modifier.verticalScroll(rememberScrollState())) {
                        val visible = users.filterValues { it.contains(search.trim(), ignoreCase = true) }
                        if (visible.isEmpty()) CrmText("没有找到员工", Modifier.padding(10.dp))
                        visible.forEach { (id, label) ->
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                if (single) RadioButton(id in picked, { picked = setOf(id) }) else Checkbox(id in picked, { add ->
                                    picked = if (add) picked + id else picked - id
                                })
                                CrmText(label.ifBlank { "员工 #$id" })
                            }
                        }
                    }
                }
            }
        }, confirmButton = { TextButton({ apply(picked.toList(), names) }, enabled = !single || picked.size == 1) { CrmText("确定", type = CrmType.Action) } },
        dismissButton = { TextButton(close) { CrmText("取消", type = CrmType.Action) } })
}
