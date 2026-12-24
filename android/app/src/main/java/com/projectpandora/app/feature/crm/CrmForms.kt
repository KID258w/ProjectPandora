package com.projectpandora.app.feature.crm

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.clickable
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
import com.projectpandora.app.core.network.json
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
internal fun OnlineOrderForm(repo: CrmRepository, customerId: Long, orderId: Long?, back: () -> Unit, onSaved: () -> Unit) {
    CrmLayout(if (orderId == null) "录入线上订单" else "编辑线上订单", back) {
        CrmLoad(repo, customerId, orderId, load = {
            OnlineOrderSeed(repo.getCustomer(customerId), orderId?.let { repo.getOrder(it) })
        }) { seed ->
            val c = seed.customer
            val row = seed.order
            var attempted by rememberSaveable(customerId, orderId) { mutableStateOf(false) }
            var number by rememberSaveable(customerId, orderId) { mutableStateOf(row?.string("order_number").orEmpty()) }
            var goods by rememberSaveable(customerId, orderId) { mutableStateOf(row?.string("goods_info").orEmpty()) }
            var amount by rememberSaveable(customerId, orderId) { mutableStateOf(row?.string("order_amount").orEmpty()) }
            var paid by rememberSaveable(customerId, orderId) { mutableStateOf(row?.string("paid_amount").orEmpty()) }
            var status by rememberSaveable(customerId, orderId) { mutableStateOf(row?.string("order_status").orEmpty()) }
            var payment by rememberSaveable(customerId, orderId) { mutableStateOf(row?.string("payment_status").orEmpty()) }
            var time by rememberSaveable(customerId, orderId) { mutableStateOf(crmTimeLabel(row?.string("ordered_at").orEmpty())) }
            var transaction by rememberSaveable(customerId, orderId) { mutableStateOf(row?.string("transaction_number").orEmpty()) }
            var name by rememberSaveable(customerId, orderId) { mutableStateOf(row?.string("recipient_name").orEmpty()) }
            var phone by rememberSaveable(customerId, orderId) { mutableStateOf(row?.string("recipient_phone").orEmpty()) }
            var address by rememberSaveable(customerId, orderId) { mutableStateOf(row?.string("shipping_address").orEmpty()) }
            var courier by rememberSaveable(customerId, orderId) { mutableStateOf(row?.string("courier_company").orEmpty()) }
            var tracking by rememberSaveable(customerId, orderId) { mutableStateOf(row?.string("tracking_number").orEmpty()) }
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
                    CrmField("订单状态（必填，商城原始状态）", status, { status = it.take(100) },
                        invalid = attempted && status.trim().isEmpty())
                    CrmField("支付状态（必填，商城原始状态）", payment, { payment = it.take(100) },
                        invalid = attempted && payment.trim().isEmpty())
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
                    val body = orderRequest(mapOf(
                        "order_number" to number, "goods_info" to goods, "order_amount" to amount, "paid_amount" to paid,
                        "ordered_at" to time, "transaction_number" to transaction, "recipient_name" to name,
                        "recipient_phone" to phone, "shipping_address" to address, "courier_company" to courier,
                        "tracking_number" to tracking), status, payment, includeEmptyOptionalFields = orderId != null)
                    if (orderId == null) repo.createOrder(customerId, body) else repo.saveOrder(orderId, body)
                    onSaved()
                }
            }
        }
    }
}

@Composable
internal fun CustomerProfileForm(
    repo: CrmRepository, customerId: Long?, back: () -> Unit, onSaved: (Long) -> Unit,
) {
    CrmLayout(if (customerId == null) "新建客户档案" else "编辑客户资料", back) {
        if (customerId == null) {
            CustomerProfileFields(repo, null, onSaved)
        } else {
            CrmLoad(repo, customerId, load = { repo.getCustomer(customerId) }) { customer ->
                CustomerProfileFields(repo, customer, onSaved)
            }
        }
    }
}

@Composable
private fun CustomerProfileFields(repo: CrmRepository, customer: Customer?, onSaved: (Long) -> Unit) {
    val isManual = customer == null || customer.isManual
    var attempted by rememberSaveable(customer?.id, customer?.source) { mutableStateOf(false) }
    var name by rememberSaveable(customer?.id, customer?.source) { mutableStateOf(customer?.manualName.orEmpty()) }
    var phone by rememberSaveable(customer?.id, customer?.source) { mutableStateOf(customer?.phone.orEmpty()) }
    var note by rememberSaveable(customer?.id, customer?.source) { mutableStateOf(customer?.note.orEmpty()) }
    var realName by rememberSaveable(customer?.id, customer?.source) { mutableStateOf(customer?.realName.orEmpty()) }
    var expires by rememberSaveable(customer?.id, customer?.source) { mutableStateOf(customer?.expires.orEmpty()) }
    var saved by rememberSaveable(customer?.id, customer?.source) { mutableStateOf(customer?.saved.orEmpty()) }
    var activity by rememberSaveable(customer?.id, customer?.source) { mutableStateOf(customer?.activityCount.orEmpty()) }
    var unwon by rememberSaveable(customer?.id, customer?.source) { mutableStateOf(customer?.unwon.orEmpty()) }

    Column(Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(CrmDesign.gutter),
        verticalArrangement = Arrangement.spacedBy(9.dp)) {
        if (isManual) {
            CrmGroup {
                CrmText("客户基本资料", type = CrmType.Section)
                CrmField("客户姓名／称呼（必填）", name, { name = it.take(100) },
                    invalid = attempted && name.trim().isBlank())
                CrmField("手机号（选填）", phone, { phone = it.take(50) }, KeyboardType.Phone)
                CrmField("备注（选填）", note, { note = it }, singleLine = false)
            }
        } else {
            CrmGroup {
                CrmText("商城账号不可修改", type = CrmType.Section)
                CrmFact("商城用户名", customer?.username.orEmpty())
                CrmField("真实姓名（会员备注）", realName, { realName = it.take(100) })
                CrmDateField("会员到期日", expires, { expires = it }, dateOnly = true)
                CrmField("会员权益已省金额", saved, { saved = it }, KeyboardType.Decimal,
                    invalid = attempted && saved.isNotBlank() && !validCrmAmount(saved))
                CrmField("活动参与次数", activity, { activity = it }, KeyboardType.Number,
                    invalid = attempted && activity.isNotBlank() && activity.trim().toIntOrNull()?.let { n -> n >= 0 } != true)
                CrmField("未中奖次数", unwon, { unwon = it }, KeyboardType.Number,
                    invalid = attempted && unwon.isNotBlank() && unwon.trim().toIntOrNull()?.let { n -> n >= 0 } != true)
            }
        }
        CrmSave("crm-save-customer-profile", onAttempt = { attempted = true }) {
            val body = if (isManual) {
                require(name.trim().isNotBlank()) { "请输入客户姓名／称呼。" }
                json {
                    addProperty("manual_display_name", name.trim())
                    addProperty("contact_phone", phone.trim().ifBlank { null })
                    addProperty("profile_note", note.trim().ifBlank { null })
                }
            } else {
                require(saved.isBlank() || validCrmAmount(saved)) { "会员权益已省金额须为非负数，最多两位小数。" }
                require(activity.isBlank() || activity.trim().toIntOrNull()?.let { it >= 0 } == true) { "活动参与次数须为非负整数。" }
                require(unwon.isBlank() || unwon.trim().toIntOrNull()?.let { it >= 0 } == true) { "未中奖次数须为非负整数。" }
                json {
                    addProperty("real_name", realName.trim().ifBlank { null })
                    addProperty("member_expires_on", expires.trim().ifBlank { null })
                    addProperty("member_saved_amount", saved.trim().ifBlank { null })
                    addProperty("member_activity_count", activity.trim().ifBlank { null })
                    addProperty("member_unwon_count", unwon.trim().ifBlank { null })
                }
            }
            val result = if (customer == null) repo.createCustomer(body) else repo.saveCustomer(customer.id, body)
            onSaved(result.id)
        }
    }
}

private data class OnlineOrderSeed(val customer: Customer, val order: JsonObject?)

private data class OfflineSeed(val row: JsonObject?, val links: List<OfflineLink>, val fixed: Customer?)

@Composable
internal fun OfflineForm(
    repo: CrmRepository, id: Long?, lockedId: Long?, customerScoped: Boolean = false,
    back: () -> Unit, onSaved: () -> Unit,
) {
    CrmLayout(if (id == null) "录入线下业务" else "编辑线下业务", back) {
        CrmLoad(repo, id, lockedId, load = {
            val row = id?.let { repo.getBusiness(it) }
            OfflineSeed(row, row?.offlineLinks().orEmpty(), if (id == null) lockedId?.let { repo.getCustomer(it) } else null)
        }) { seed ->
            val links = seed.links
            when {
                id != null && links.isEmpty() -> CrmProblem("服务器没有返回客户明细，不能安全编辑此业务。")
                lockedId != null && id != null && seed.row?.string("entry_source") == "customer_profile"
                    && (links.size != 1 || links.none { it.customerId == lockedId }) ->
                    CrmProblem("此业务不再只关联当前客户。请返回档案，仅编辑该客户的明细。")
                else -> OfflineFields(repo, id, lockedId, customerScoped, seed, links, back, onSaved)
            }
        }
    }
}

@Composable
private fun OfflineFields(
    repo: CrmRepository, id: Long?, lockedId: Long?, customerScoped: Boolean,
    seed: OfflineSeed, original: List<OfflineLink>,
    back: () -> Unit, onSaved: () -> Unit,
) {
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
    val profileOrigin = row?.string("entry_source") == "customer_profile" || (row == null && seed.fixed != null)
    val lockCustomerSelection = profileOrigin || (customerScoped && id != null)
    val initialLinks = if (customerScoped && lockedId != null && id != null) {
        original.filter { it.customerId == lockedId }
    } else original
    var links by rememberSaveable(stateSaver = offlineLinksSaver) {
        mutableStateOf(if (seed.fixed != null) listOf(seed.fixed.newLink()) else initialLinks)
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
            val label = owner?.let { peopleLabels[it] ?: row?.obj("primary_responsible")
                    ?.takeIf { person -> person.long("id") == it }?.let(::crmStaffLabel) ?: "员工 #$it" } ?: "请选择"
            CrmOutline("主要负责人：$label", { pickPeople = "owner" }, invalid = attempted && owner == null)
            CrmOutline("参与员工：已选 ${participants.size} 人", { pickPeople = "participants" })
            CrmField("业务说明", description, { description = it }, singleLine = false)
        }
        CrmText("客户明细", type = CrmType.Section, modifier = Modifier.padding(top = 4.dp))
        if (lockCustomerSelection) {
            CrmText(if (profileOrigin) "此业务从客户档案录入，关联客户固定：${links.joinToString("、") { it.name }}"
                else "单客户权限下只能维护已授权客户明细：${links.joinToString("、") { it.name }}",
                type = CrmType.Meta, color = MaterialTheme.colorScheme.onSurfaceVariant)
        } else {
            CrmOutline("搜索并选择客户（${links.size}）",
                { pickCustomers = true }, Modifier.testTag("crm-pick-customers"))
        }
        if (links.isEmpty()) CrmText("请选择至少一位已有客户档案的客户。")
        links.forEach { link ->
            key(link.customerId) {
                LinkFields(link, attempted) { new -> links = links.map { if (it.customerId == new.customerId) new else it } }
            }
        }
        CrmSave("crm-save-offline", onAttempt = { attempted = true }) {
            repo.saveBusiness(id, OfflineDraft(type, name, time, owner, participants.toSet(), description, links)
                .request(includeLinks = true), profileCustomerId = if (id == null && profileOrigin) seed.fixed?.id else null)
            onSaved()
        }
    }
    if (pickCustomers) EligiblePicker(repo, links, { pickCustomers = false }) { selected ->
        val existing = links.associateBy { it.customerId }
        links = selected.map { existing[it.customerId] ?: it }
        pickCustomers = false
    }
    val peopleMode = pickPeople
    if (peopleMode != null) CrmPeoplePicker(
        repo = repo,
        single = peopleMode == "owner",
        initial = if (peopleMode == "owner") listOfNotNull(owner) else participants,
        close = { pickPeople = null },
    ) { values, labels ->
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
internal fun LinkForm(repo: CrmRepository, id: Long, customerId: Long, back: () -> Unit, onSaved: () -> Unit) {
    CrmLayout("编辑本客户明细", back) {
        CrmLoad(repo, id, customerId, load = { repo.getBusiness(id).offlineLinks() }) { links ->
            val current = links.firstOrNull { it.customerId == customerId }
            if (current == null) CrmProblem("当前业务已不再关联这位客户。")
            else {
                var draft by remember(current) { mutableStateOf(current) }
                var attempted by rememberSaveable { mutableStateOf(false) }
                Column(Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(CrmDesign.gutter)) {
                    LinkFields(draft, attempted) { draft = it }
                    CrmSave("crm-save-link", onAttempt = { attempted = true }) { repo.saveLink(id, draft); onSaved() }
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
            CrmText("已选 ${checked.size} 位 · 商城和 App 手工客户均可选择", Modifier.padding(vertical = 5.dp), type = CrmType.Meta)
            CrmPages(
                queryKey = query.trim(),
                empty = "没有匹配的客户",
                load = { repo.customers(it, mapOf("keyword" to query.trim()), candidates = true) },
                row = { c ->
                    val yes = checked.containsKey(c.id)
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Checkbox(yes, { value -> if (value) checked[c.id] = c.newLink() else checked.remove(c.id) }, Modifier.testTag("crm-select-customer-${c.id}"))
                        Column {
                            CrmText(c.displayName)
                            CrmText(
                                if (c.isManual) listOf("App 手工档案", c.phone).filter(String::isNotBlank).joinToString(" · ") else c.username,
                                type = CrmType.Meta,
                            )
                        }
                    }
                }
            )
        }
    }, confirmButton = { TextButton({ apply(checked.values.sortedBy { it.name }) }, Modifier.testTag("crm-confirm-customer-selection")) { CrmText("确定", type = CrmType.Action) } },
        dismissButton = { TextButton(close) { CrmText("取消", type = CrmType.Action) } })
}

@Composable
internal fun CrmPeoplePicker(
    repo: CrmRepository,
    single: Boolean,
    initial: List<Long>,
    title: String = if (single) "选择主要负责人" else "选择参与员工",
    excludeFounder: Boolean = false,
    close: () -> Unit,
    apply: (List<Long>, Map<Long, String>) -> Unit,
) {
    var search by remember { mutableStateOf("") }
    var picked by remember { mutableStateOf(initial.toSet()) }
    var expanded by remember(single) { mutableStateOf(emptySet<String>()) }
    var labels by remember { mutableStateOf(emptyMap<Long, String>()) }
    AlertDialog(onDismissRequest = close, title = { CrmText(title, type = CrmType.Section) },
        text = {
            Column(Modifier.heightIn(max = 400.dp)) {
                CrmField("搜索员工姓名、职位或部门/团队", search, { search = it })
                CrmLoad(repo, load = {
                    val users = repo.people().filter {
                        it.long("id") > 0 && (!excludeFounder || it.string("business_role") != "founder")
                    }
                    val tree = runCatching { repo.organizationTree() }.getOrNull()
                    users to tree
                }) { (users, tree) ->
                    LaunchedEffect(users) { labels = users.associate { it.long("id") to crmStaffLabel(it) } }
                    val byId = users.associateBy { it.long("id") }
                    val eligibleIds = byId.keys
                    Column(Modifier.heightIn(max = 350.dp).verticalScroll(rememberScrollState())) {
                        if (search.isNotBlank()) {
                            val keyword = search.trim()
                            val matches = users.filter { person ->
                                listOf(person.string("display_name"), crmStaffPosition(person), person.string("department_name"), person.string("team_name"))
                                    .any { it.contains(keyword, ignoreCase = true) }
                            }
                            if (matches.isEmpty()) CrmText("没有找到员工", Modifier.padding(10.dp))
                            matches.forEach { person ->
                                val id = person.long("id")
                                CrmStaffChoiceRow(person, single, id in picked) { picked = toggleStaff(picked, id, single) }
                            }
                        } else {
                            val roots = tree?.array("roots").orEmpty()
                            if (roots.isNotEmpty()) {
                                roots.forEach { node ->
                                    CrmStaffTreeNode(node, 0, eligibleIds, byId, single, picked, expanded,
                                        onToggleNode = { key -> expanded = if (key in expanded) expanded - key else expanded + key },
                                        onTogglePerson = { id -> picked = toggleStaff(picked, id, single) })
                                }
                            } else {
                                users.forEach { person ->
                                    val id = person.long("id")
                                    CrmStaffChoiceRow(person, single, id in picked) { picked = toggleStaff(picked, id, single) }
                                }
                            }
                        }
                    }
                }
            }
        }, confirmButton = {
            TextButton({ apply(picked.toList(), labels) }, enabled = !single || picked.size == 1) {
                CrmText("确定", type = CrmType.Action)
            }
        },
        dismissButton = { TextButton(close) { CrmText("取消", type = CrmType.Action) } })
}

private fun toggleStaff(current: Set<Long>, id: Long, single: Boolean): Set<Long> =
    if (single) setOf(id) else if (id in current) current - id else current + id

private fun crmStaffRole(role: String): String = when (role) {
    "founder" -> "创始人"
    "department_manager" -> "部门经理"
    "team_leader" -> "团队长"
    "employee" -> "员工"
    else -> role.ifBlank { "职位未知" }
}

private fun crmStaffPosition(person: JsonObject): String {
    val role = person.string("business_role")
    val unit = when (role) {
        "department_manager" -> person.string("department_name")
        "team_leader", "employee" -> person.string("team_name").ifBlank { person.string("department_name") }
        else -> ""
    }
    return listOf(crmStaffRole(role), unit).filter(String::isNotBlank).joinToString(" · ")
}

private fun crmStaffLabel(person: JsonObject): String {
    val name = person.string("display_name").ifBlank { "员工 #${person.long("id")}" }
    return "$name（${crmStaffPosition(person)}）"
}

@Composable
private fun CrmStaffChoiceRow(person: JsonObject, single: Boolean, selected: Boolean, onClick: () -> Unit) {
    Row(
        Modifier.fillMaxWidth().clickable(onClick = onClick).padding(horizontal = 4.dp, vertical = 5.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        if (single) RadioButton(selected, onClick = null) else Checkbox(selected, onCheckedChange = null)
        Column(Modifier.weight(1f)) {
            CrmText(person.string("display_name").ifBlank { "员工 #${person.long("id")}" })
            CrmText(crmStaffPosition(person), type = CrmType.Meta, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
        if (selected) CrmText("已选", type = CrmType.Meta, color = MaterialTheme.colorScheme.primary)
    }
    CrmSeparator()
}

@Composable
private fun CrmStaffTreeNode(
    node: JsonObject,
    depth: Int,
    eligibleIds: Set<Long>,
    byId: Map<Long, JsonObject>,
    single: Boolean,
    selectedIds: Set<Long>,
    expanded: Set<String>,
    onToggleNode: (String) -> Unit,
    onTogglePerson: (Long) -> Unit,
) {
    val type = node.string("node_type")
    val id = node.long("id")
    if (type == "person") {
        val person = byId[id] ?: node
        if (id in eligibleIds) CrmStaffChoiceRow(person, single, id in selectedIds) { onTogglePerson(id) }
        return
    }
    fun hasSelectablePerson(item: JsonObject): Boolean =
        (item.string("node_type") == "person" && item.long("id") in eligibleIds) ||
            item.array("children").any(::hasSelectablePerson)
    val children = node.array("children").filter(::hasSelectablePerson)
    if (children.isEmpty()) return
    val key = "${type}_${id}_${node.string("name")}"
    val isExpanded = key in expanded
    Row(
        Modifier.fillMaxWidth().padding(start = (depth * 14).dp, top = 3.dp, bottom = 3.dp)
            .clickable { onToggleNode(key) }.padding(horizontal = 10.dp, vertical = 9.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        CrmText(if (isExpanded) "⌄" else "›", Modifier.padding(end = 8.dp), color = MaterialTheme.colorScheme.primary)
        CrmText(node.string("name"), Modifier.weight(1f), type = CrmType.Section)
        CrmText(if (type == "department") "部门" else "团队", type = CrmType.Meta, color = MaterialTheme.colorScheme.onSurfaceVariant)
    }
    if (isExpanded) children.forEach { child ->
        CrmStaffTreeNode(child, depth + 1, eligibleIds, byId, single, selectedIds, expanded, onToggleNode, onTogglePerson)
    }
}
