package com.projectpandora.app.feature.crm

import android.app.DatePickerDialog
import android.app.TimePickerDialog
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.clickable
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
import androidx.compose.ui.text.font.FontWeight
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
fun CrmScreen(api: BusinessApi, deleteApi: CrmDeleteApi, canWrite: Boolean, onBack: () -> Unit) =
    CrmScreen(remember(api, deleteApi) { CrmRepository(api, deleteApi::deleteOrThrow) }, canWrite, onBack)

@Composable
internal fun CrmScreen(repo: CrmRepository, canWrite: Boolean, onBack: () -> Unit) {
    var routes by rememberSaveable { mutableStateOf(arrayListOf("index")) }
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
            "index" -> CrmIndex(repo, canWrite, ::pop, { open("customer/$it") }, { open("business/$it") }, { open("offline") })
            "customer" -> if (first != null) CustomerProfile(repo, first, canWrite, ::pop,
                { open("business/$it/$first") }, { open("order/$first") }, { open("offline/-1/$first") })
            "business" -> if (first != null) BusinessProfile(repo, first, second, canWrite, ::pop, {
                open("offline/$first/${second ?: -1}")
            }, { open("link/$first/$second") })
            "order" -> if (canWrite && first != null) OnlineOrderForm(repo, first, ::pop)
            "offline" -> if (canWrite) OfflineForm(repo, first?.takeIf { it > 0 }, second?.takeIf { it > 0 }, ::pop)
            "link" -> if (canWrite && first != null && second != null) LinkForm(repo, first, second, ::pop)
        }
        if (!canWrite && args.first() in setOf("order", "offline", "link")) {
            CrmLayout("只读权限", ::pop) { Text("仅启用的创始人账号可以维护 CRM。", Modifier.padding(18.dp)) }
        }
    }
}

@Composable
internal fun CrmLayout(title: String, onBack: () -> Unit, actions: @Composable RowScope.() -> Unit = {}, content: @Composable ColumnScope.() -> Unit) {
    Surface(Modifier.fillMaxSize(), color = MaterialTheme.colorScheme.background) {
        Column {
            Row(Modifier.fillMaxWidth().padding(horizontal = 8.dp, vertical = 4.dp),
                verticalAlignment = Alignment.CenterVertically) {
                TextButton(onClick = onBack) { Text("返回") }
                Text(title, Modifier.weight(1f).padding(horizontal = 4.dp), style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.SemiBold)
                actions()
            }
            HorizontalDivider()
            content()
        }
    }
}

@Composable
internal fun CrmProblem(message: String, action: (() -> Unit)? = null) {
    Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
        Text(message, color = MaterialTheme.colorScheme.error)
        if (action != null) OutlinedButton(onClick = action) { Text("重试") }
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
                more -> TextButton(onClick = { busy = true; requested++ }, Modifier.padding(horizontal = 12.dp)) { Text("加载更多") }
                copies.isEmpty() -> Text(empty, Modifier.padding(18.dp), color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
        }
    }
}

@Composable
internal fun CrmRow(title: String, secondary: String = "", tag: String = "", open: (() -> Unit)? = null) {
    val click = if (open != null) Modifier.clickable(onClick = open) else Modifier
    Column(Modifier.fillMaxWidth().then(click).then(if (tag.isNotBlank()) Modifier.testTag(tag) else Modifier)
        .padding(horizontal = 18.dp, vertical = 13.dp)) {
        Text(title, fontWeight = FontWeight.Medium)
        if (secondary.isNotBlank()) Text(secondary, color = MaterialTheme.colorScheme.onSurfaceVariant,
            style = MaterialTheme.typography.bodySmall, modifier = Modifier.padding(top = 4.dp))
    }
    HorizontalDivider(Modifier.padding(horizontal = 16.dp))
}

@Composable
internal fun CrmField(
    title: String, value: String, onValue: (String) -> Unit, type: KeyboardType = KeyboardType.Text,
    singleLine: Boolean = true,
) {
    OutlinedTextField(value, onValue, modifier = Modifier.fillMaxWidth(), label = { Text(title) },
        singleLine = singleLine, keyboardOptions = KeyboardOptions(keyboardType = type))
}

@Composable
internal fun CrmChoice(label: String, value: String, choices: Map<String, String>, onSelect: (String) -> Unit) {
    var open by remember { mutableStateOf(false) }
    Box {
        OutlinedButton(onClick = { open = true }) { Text("$label：${choices[value] ?: "请选择"}") }
        DropdownMenu(expanded = open, onDismissRequest = { open = false }) {
            choices.forEach { (key, title) ->
                DropdownMenuItem(text = { Text(title) }, onClick = { open = false; onSelect(key) })
            }
        }
    }
}

@Composable
internal fun CrmDateField(label: String, value: String, onValue: (String) -> Unit, dateOnly: Boolean = false) {
    val context = LocalContext.current
    OutlinedButton({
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
    }) { Text("$label：${value.ifBlank { "请选择" }}") }
}

private val memberships = linkedMapOf("" to "全部", "member" to "会员", "non_member" to "非会员")
private val realNames = linkedMapOf("" to "全部", "verified" to "已实名", "unverified" to "未实名")

@Composable
private fun CrmIndex(repo: CrmRepository, canWrite: Boolean, back: () -> Unit,
                     customer: (Long) -> Unit, business: (Long) -> Unit, create: () -> Unit) {
    var tab by rememberSaveable { mutableIntStateOf(0) }
    var search by rememberSaveable { mutableStateOf("") }
    var membership by rememberSaveable { mutableStateOf("") }
    var realName by rememberSaveable { mutableStateOf("") }
    CrmLayout("客户与业务", back, actions = {
        if (canWrite && tab == 1) TextButton(onClick = create, Modifier.testTag("crm-new-business")) { Text("＋ 录入业务") }
    }) {
        SecondaryTabRow(selectedTabIndex = tab) {
            Tab(selected = tab == 0, onClick = { tab = 0 }, text = { Text("客户") })
            Tab(selected = tab == 1, onClick = { tab = 1 }, text = { Text("线下业务") })
        }
        if (tab == 0) {
            Column(Modifier.padding(12.dp)) {
                CrmField("搜索实名、商城用户名或收货手机号", search, { search = it })
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    CrmChoice("会员", membership, memberships) { membership = it }
                    CrmChoice("实名", realName, realNames) { realName = it }
                }
            }
            val filters = mapOf("keyword" to search.trim(), "membership" to membership, "real_name" to realName)
            CrmPages(filters, if (filters.values.any(String::isNotBlank)) "没有符合条件的客户" else "暂无客户，请先通过 Web 导入商城数据。",
                load = { repo.customers(it, filters) }) {
                CrmRow(it.displayName, listOf(it.username.takeUnless { n -> n == it.displayName }.orEmpty(), it.membershipLabel)
                    .filter(String::isNotBlank).joinToString(" · "), "crm-customer-${it.id}") { customer(it.id) }
            }
        } else {
            CrmPages("all-businesses", "暂无线下业务", load = { repo.businesses(it) }) { row ->
                CrmRow(row.string("name"), businessSummary(row)) { business(row.long("id")) }
            }
        }
    }
}

internal fun businessSummary(row: JsonObject): String = listOf(
    businessTypes[row.string("business_type")] ?: row.string("business_type"), crmTimeLabel(row.string("occurred_at")),
).filter(String::isNotBlank).joinToString(" · ")
