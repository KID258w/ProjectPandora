package com.projectpandora.app.feature.crm

import android.app.DatePickerDialog
import android.app.TimePickerDialog
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.clickable
import androidx.compose.ui.draw.clip
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.saveable.rememberSaveableStateHolder
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import com.google.gson.JsonObject
import com.projectpandora.app.core.network.BusinessApi
import com.projectpandora.app.core.network.long
import com.projectpandora.app.core.network.string
import kotlinx.coroutines.delay
import java.util.Calendar
import java.util.Locale

@Composable
internal fun CrmScreen(api: BusinessApi, deleteApi: CrmDeleteApi, access: CrmAccess, onBack: () -> Unit) =
    CrmScreen(remember(api, deleteApi) { CrmRepository(api, deleteApi::deleteOrThrow) }, access, onBack)

@Composable
internal fun CrmScreen(api: BusinessApi, deleteApi: CrmDeleteApi, canWrite: Boolean, onBack: () -> Unit) =
    CrmScreen(
        remember(api, deleteApi) { CrmRepository(api, deleteApi::deleteOrThrow) },
        if (canWrite) CrmAccess.founder(null) else CrmAccess.none(null),
        onBack,
    )

@Composable
internal fun CrmScreen(repo: CrmRepository, access: CrmAccess, onBack: () -> Unit) {
    if (!access.hasAccess) {
        CrmLayout("无权访问客户与业务", onBack) {
            CrmProblem("当前账号没有有效的客户信息授权。", onBack)
        }
        return
    }
    var routes by rememberSaveable { mutableStateOf(arrayListOf("index")) }
    var orderRefreshKey by rememberSaveable { mutableIntStateOf(0) }
    var customerRefreshKey by rememberSaveable { mutableIntStateOf(0) }
    var businessRefreshKey by rememberSaveable { mutableIntStateOf(0) }
    val route = routes.last()
    val holder = rememberSaveableStateHolder()
    fun pop() {
        if (routes.size == 1) onBack() else {
            holder.removeState(route)
            routes = ArrayList(routes.dropLast(1))
        }
    }
    fun open(r: String) { if (route != r) routes = ArrayList(routes + r) }
    BackHandler { pop() }
    val args = route.split("/")
    val first = args.getOrNull(1)?.toLongOrNull()
    val second = args.getOrNull(2)?.toLongOrNull()
    holder.SaveableStateProvider(route) {
        when (args.first()) {
            "index" -> CrmIndex(repo, access, ::pop, { open("customer/$it") }, { open("business/$it") },
                { open("offline") }, { open("customer-new") }, customerRefreshKey, businessRefreshKey)
            "customer" -> if (first != null) CustomerProfile(repo, first, access, ::pop,
                { open("business/$it/$first") }, { open("order/$first") }, { open("offline/-1/$first") },
                { open("order/$first/$it") }, { open("customer-edit/$first") },
                { customerRefreshKey++; businessRefreshKey++; pop() }, orderRefreshKey, customerRefreshKey, businessRefreshKey)
            "customer-new" -> if (access.globalAccess) CustomerProfileForm(repo, null, ::pop) {
                customerRefreshKey++
                pop()
            }
            "customer-edit" -> if (access.globalAccess && first != null) CustomerProfileForm(repo, first, ::pop) {
                customerRefreshKey++
                pop()
            }
            "business" -> if (first != null) BusinessProfile(repo, first, second, access, businessRefreshKey, ::pop, {
                open("offline/$first/${second ?: -1}")
            }, { open("link/$first/$second") }, onDeleted = { businessRefreshKey++; pop() })
            "order" -> if (first != null && access.canViewCustomer(first)) OnlineOrderForm(repo, first, second, ::pop) {
                orderRefreshKey++
                pop()
            }
            "offline" -> if (access.hasAccess) OfflineForm(repo, first?.takeIf { it > 0 }, second?.takeIf { it > 0 },
                customerScoped = !access.globalAccess,
                back = ::pop, onSaved = { businessRefreshKey++; pop() })
            "link" -> if (access.globalAccess && first != null && second != null) LinkForm(repo, first, second, ::pop) {
                businessRefreshKey++
                pop()
            }
        }
    }
}

@Composable
internal fun CrmLayout(title: String, onBack: () -> Unit, actions: @Composable RowScope.() -> Unit = {}, content: @Composable ColumnScope.() -> Unit) {
    Surface(Modifier.fillMaxSize(), color = MaterialTheme.colorScheme.background) {
        Column {
            Row(Modifier.fillMaxWidth().padding(start = 6.dp, end = CrmDesign.gutter, top = 10.dp, bottom = 10.dp),
                verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                TextButton(onClick = onBack, contentPadding = PaddingValues(horizontal = 8.dp)) {
                    CrmText("返回", type = CrmType.Action, maxLines = 1)
                }
                CrmText(title, Modifier.weight(1f), type = CrmType.Page, maxLines = 2)
                actions()
            }
            CrmSeparator()
            content()
        }
    }
}

@Composable
internal fun CrmProblem(message: String, action: (() -> Unit)? = null) {
    Surface(Modifier.fillMaxWidth().padding(horizontal = CrmDesign.gutter, vertical = 6.dp),
        shape = CrmDesign.field, color = MaterialTheme.colorScheme.errorContainer) {
        Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            CrmText(message, type = CrmType.Detail, color = MaterialTheme.colorScheme.error)
            if (action != null) CrmOutline("重试", action)
        }
    }
}

@Composable
internal fun <T> CrmLoad(vararg keys: Any?, load: suspend () -> T, body: @Composable (T) -> Unit) {
    var value by remember { mutableStateOf<T?>(null) }
    var error by remember { mutableStateOf("") }
    var retry by remember { mutableIntStateOf(0) }
    LaunchedEffect(*keys, retry) {
        value = null; error = ""
        try { value = load() } catch (e: Exception) { error = e.crmMessage() }
    }
    val current = value
    when {
        error.isNotBlank() -> CrmProblem(error) { retry++ }
        current != null -> body(current)
        else -> LinearProgressIndicator(Modifier.fillMaxWidth())
    }
}

@Composable
internal fun <T> CrmPages(
    queryKey: Any?, empty: String, padding: PaddingValues = PaddingValues(vertical = 8.dp),
    load: suspend (Int) -> Page<T>, row: @Composable (T) -> Unit,
) {
    var copies by remember(queryKey) { mutableStateOf(emptyList<T>()) }
    var requested by remember(queryKey) { mutableIntStateOf(1) }
    var more by remember(queryKey) { mutableStateOf(false) }
    var retry by remember(queryKey) { mutableIntStateOf(0) }
    var busy by remember(queryKey) { mutableStateOf(true) }
    var error by remember(queryKey) { mutableStateOf("") }
    LaunchedEffect(queryKey, requested, retry) {
        busy = true; error = ""
        try {
            if (requested == 1) delay(220)
            val p = load(requested)
            copies = if (requested == 1) p.items else copies + p.items
            more = p.hasNext
        } catch (e: Exception) { error = e.crmMessage() } finally { busy = false }
    }
    LazyColumn(Modifier.fillMaxWidth(), contentPadding = padding) {
        items(copies) { row(it) }
        item {
            when {
                busy -> LinearProgressIndicator(Modifier.fillMaxWidth())
                error.isNotBlank() -> CrmProblem(error) { retry++ }
                more -> TextButton(onClick = { busy = true; requested++ }, Modifier.padding(horizontal = 12.dp)) { CrmText("加载更多", type = CrmType.Action) }
                copies.isEmpty() -> CrmText(empty, Modifier.padding(18.dp), color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
        }
    }
}

@Composable
internal fun CrmRow(title: String, secondary: String = "", tag: String = "", open: (() -> Unit)? = null) {
    val click = if (open != null) Modifier.clickable(onClick = open) else Modifier
    Row(Modifier.fillMaxWidth().padding(horizontal = CrmDesign.gutter).clip(CrmDesign.group).then(click)
        .then(if (tag.isNotBlank()) Modifier.testTag(tag) else Modifier).heightIn(min = 58.dp)
        .padding(horizontal = 10.dp, vertical = 12.dp), verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.weight(1f)) {
            CrmText(title, type = CrmType.Section, maxLines = 2)
            if (secondary.isNotBlank()) CrmText(secondary, color = MaterialTheme.colorScheme.onSurfaceVariant,
                type = CrmType.Meta, modifier = Modifier.padding(top = CrmDesign.titleSubtitleSpacing), maxLines = 2)
        }
        if (open != null) CrmText("›", Modifier.padding(start = 8.dp), type = CrmType.Section,
            color = MaterialTheme.colorScheme.onSurfaceVariant)
    }
    CrmSeparator(Modifier.padding(horizontal = CrmDesign.gutter))
}

@Composable
internal fun CrmField(
    title: String, value: String, onValue: (String) -> Unit, type: KeyboardType = KeyboardType.Text,
    singleLine: Boolean = true, invalid: Boolean = false,
) {
    Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(4.dp)) {
        CrmText(title, type = CrmType.Detail, color = MaterialTheme.colorScheme.onSurfaceVariant)
        OutlinedTextField(value, onValue, modifier = Modifier.fillMaxWidth().heightIn(min = 48.dp).semantics {
            contentDescription = title
        }, shape = CrmDesign.field, textStyle = CrmInputStyle(),
            isError = invalid,
            colors = OutlinedTextFieldDefaults.colors(unfocusedBorderColor = CrmDesign.controlOutline,
                errorBorderColor = CrmDesign.invalidOutline, errorCursorColor = CrmDesign.invalidOutline),
            singleLine = singleLine, keyboardOptions = KeyboardOptions(keyboardType = type))
    }
}

@Composable
internal fun CrmChoice(label: String, value: String, choices: Map<String, String>, invalid: Boolean = false, onSelect: (String) -> Unit) {
    var open by remember { mutableStateOf(false) }
    Box {
        CrmOutline("$label：${choices[value] ?: "请选择"}  ▾", { open = true }, invalid = invalid)
        DropdownMenu(expanded = open, onDismissRequest = { open = false }) {
            choices.forEach { (key, title) ->
                DropdownMenuItem(text = { CrmText(title) }, onClick = { open = false; onSelect(key) })
            }
        }
    }
}

@Composable
internal fun CrmDateField(label: String, value: String, onValue: (String) -> Unit, dateOnly: Boolean = false, invalid: Boolean = false) {
    val context = LocalContext.current
    CrmOutline("$label：${value.ifBlank { "请选择" }}", {
        val c = Calendar.getInstance(businessTimeZone)
        val normalized = value.replace("-", "").replace(":", "").replace(" ", "")
        val y = normalized.take(4).toIntOrNull() ?: c.get(Calendar.YEAR)
        val m = normalized.drop(4).take(2).toIntOrNull()?.minus(1) ?: c.get(Calendar.MONTH)
        val d = normalized.drop(6).take(2).toIntOrNull() ?: c.get(Calendar.DAY_OF_MONTH)
        DatePickerDialog(context, { _, year, month, day ->
            val date = String.format(Locale.ROOT, "%04d-%02d-%02d", year, month + 1, day)
            if (dateOnly) onValue(date) else TimePickerDialog(context, { _, h, min ->
                onValue(String.format(Locale.ROOT, "%s %02d:%02d", date, h, min))
            }, normalized.drop(8).take(2).toIntOrNull() ?: c.get(Calendar.HOUR_OF_DAY),
                normalized.drop(10).take(2).toIntOrNull() ?: c.get(Calendar.MINUTE), true).show()
        }, y, m, d).show()
    }, invalid = invalid)
}

private val memberships = linkedMapOf("" to "全部", "member" to "会员", "non_member" to "非会员")
private val realNames = linkedMapOf("" to "全部", "verified" to "已实名/已登记姓名", "unverified" to "未实名")

@Composable
private fun CrmIndex(repo: CrmRepository, access: CrmAccess, back: () -> Unit,
                     customer: (Long) -> Unit, business: (Long) -> Unit, create: () -> Unit,
                     createCustomer: () -> Unit, customerRefreshKey: Int, businessRefreshKey: Int) {
    var tab by rememberSaveable { mutableIntStateOf(0) }
    var search by rememberSaveable { mutableStateOf("") }
    var membership by rememberSaveable { mutableStateOf("") }
    var realName by rememberSaveable { mutableStateOf("") }
    CrmLayout("客户与业务", back, actions = {
        if (access.globalAccess && tab == 0) CrmPrimary("新建客户", createCustomer, Modifier.testTag("crm-new-customer"))
        if (access.globalAccess && tab == 1) CrmPrimary("＋ 录入业务", create, Modifier.testTag("crm-new-business"))
    }) {
        SecondaryTabRow(selectedTabIndex = tab) {
            Tab(selected = tab == 0, onClick = { tab = 0 }, text = { CrmText("客户", type = CrmType.Action) })
            Tab(selected = tab == 1, onClick = { tab = 1 }, text = { CrmText("线下业务", type = CrmType.Action) })
        }
        if (tab == 0) {
            CrmGroup(Modifier.padding(horizontal = CrmDesign.gutter, vertical = 10.dp)) {
                CrmField("搜索客户姓名、手机号或商城账号", search, { search = it })
                FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    CrmChoice("会员", membership, memberships) { membership = it }
                    CrmChoice("姓名", realName, realNames) { realName = it }
                }
            }
            val filters = mapOf("keyword" to search.trim(), "membership" to membership, "real_name" to realName)
            CrmPages(
                queryKey = filters to customerRefreshKey,
                empty = if (filters.values.any(String::isNotBlank)) "没有符合条件的客户" else "暂无客户档案。",
                load = { repo.customers(it, filters) },
                row = { item ->
                    CrmRow(item.displayName, listOf(item.username.takeUnless { n -> n == item.displayName }.orEmpty(), item.membershipLabel)
                        .filter(String::isNotBlank).joinToString(" · "), "crm-customer-${item.id}") { customer(item.id) }
                },
            )
        } else {
            CrmPages(
                queryKey = "all-businesses" to businessRefreshKey,
                empty = "暂无线下业务",
                load = { repo.businesses(it) },
                row = { row -> CrmRow(row.string("name"), businessSummary(row)) { business(row.long("id")) } },
            )
        }
    }
}

internal fun businessSummary(row: JsonObject): String = listOf(
    businessTypes[row.string("business_type")] ?: row.string("business_type"), crmTimeLabel(row.string("occurred_at")),
).filter(String::isNotBlank).joinToString(" · ")
