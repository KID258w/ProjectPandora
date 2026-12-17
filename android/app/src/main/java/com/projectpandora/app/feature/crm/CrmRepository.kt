package com.projectpandora.app.feature.crm

import com.google.gson.JsonArray
import com.google.gson.JsonObject
import com.projectpandora.app.core.network.BusinessApi
import com.projectpandora.app.core.network.all
import com.projectpandora.app.core.network.array
import com.projectpandora.app.core.network.businessMessage
import com.projectpandora.app.core.network.data
import com.projectpandora.app.core.network.ids
import com.projectpandora.app.core.network.json
import com.projectpandora.app.core.network.long
import com.projectpandora.app.core.network.obj
import com.projectpandora.app.core.network.string
import retrofit2.HttpException
import retrofit2.Response
import retrofit2.http.DELETE
import retrofit2.http.Url
import java.text.SimpleDateFormat
import java.util.Locale
import java.util.TimeZone

internal data class Customer(
    val id: Long, val username: String, val realName: String, val expires: String,
    val membership: String, val saved: String, val activityCount: String, val unwon: String,
) {
    val displayName get() = realName.ifBlank { username }
    val eligible get() = realName.isNotBlank() && membership == "active"
    val membershipLabel get() = when (membership) {
        "active" -> "有效会员"
        "expired" -> "会员已过期"
        "none" -> "非会员"
        else -> "会员状态未知"
    }
}

internal data class Page<T>(val items: List<T>, val hasNext: Boolean)
internal enum class EditScope { WHOLE, LINK, NONE }
internal fun editScope(canWrite: Boolean, profileId: Long?, customerIds: List<Long>): EditScope = when {
    !canWrite -> EditScope.NONE
    profileId == null -> EditScope.WHOLE
    profileId !in customerIds -> EditScope.NONE
    customerIds.size == 1 -> EditScope.WHOLE
    else -> EditScope.LINK
}

internal data class OfflineLink(val customerId: Long, val name: String, val quantity: String, val amount: String, val note: String) {
    fun fields() = json {
        val q = quantity.trim().toIntOrNull()?.takeIf { it > 0 }
            ?: throw IllegalArgumentException("${name}：数量／人数须为正整数")
        addProperty("quantity", q)
        addProperty("amount", crmAmount(amount, "${name}的交易金额"))
        addProperty("note", note.trim())
    }
    fun request() = fields().apply { require(customerId > 0) { "请先选择客户" }; addProperty("customer_id", customerId) }
}

internal fun crmAmount(input: String, label: String): String {
    val cleaned = input.trim()
    require(cleaned.matches(Regex("[0-9]{1,10}(\\.[0-9]{1,2})?"))) { "${label}须为非负金额，最多两位小数" }
    return cleaned.toBigDecimal().setScale(2).toPlainString()
}

internal val businessTypes = linkedMapOf(
    "performance_ticket" to "演出／购票", "private_banquet" to "私宴",
    "enterprise_visit" to "企业参访", "salon" to "沙龙", "other" to "其他线下业务",
)
internal val businessTimeZone = TimeZone.getTimeZone("Asia/Shanghai")
private fun crmFormat(pattern: String) =
    SimpleDateFormat(pattern, Locale.ROOT).apply { timeZone = businessTimeZone; isLenient = false }

internal fun crmTime(input: String): String {
    val value = input.trim()
    require(value.matches(Regex("[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}"))) { "请填写日期和时间" }
    val date = runCatching { crmFormat("yyyy-MM-dd HH:mm").parse(value) }.getOrNull()
        ?: throw IllegalArgumentException("日期或时间无效")
    return crmFormat("yyyy-MM-dd'T'HH:mm:ssXXX").format(date)
}

internal fun crmTimeLabel(iso: String): String {
    if (iso.isBlank()) return ""
    val cleaned = iso.replace(Regex("(?<=:[0-9]{2})\\.[0-9]+"), "")
    return runCatching {
        crmFormat("yyyy-MM-dd'T'HH:mm:ssXXX").parse(cleaned)?.let { crmFormat("yyyy-MM-dd HH:mm").format(it) }
    }.getOrNull() ?: iso
}

internal data class OfflineDraft(
    val type: String, val name: String, val whenText: String, val owner: Long?,
    val participants: Set<Long>, val description: String, val links: List<OfflineLink>,
) {
    fun request(includeLinks: Boolean): JsonObject = json {
        require(type in businessTypes) { "请选择业务类型" }
        require(name.trim().length in 1..200) { "请输入业务名称（不超过 200 字）" }
        require(owner != null && owner > 0) { "请选择主要负责人" }
        val timestamp = crmTime(whenText)
        val occurred = crmFormat("yyyy-MM-dd'T'HH:mm:ssXXX").parse(timestamp)
        require(occurred != null && occurred.time <= System.currentTimeMillis()) { "只能登记已发生的业务" }
        addProperty("business_type", type)
        addProperty("name", name.trim())
        addProperty("occurred_at", timestamp)
        addProperty("primary_responsible_id", owner)
        add("participant_ids", ids(participants.toList()))
        addProperty("description", description.trim())
        if (includeLinks) {
            require(links.isNotEmpty() && links.distinctBy { it.customerId }.size == links.size) { "请选择客户，且每位客户只能关联一次" }
            add("customer_details", JsonArray().apply { links.forEach { add(it.request()) } })
        }
    }
}

internal val orderStates = linkedMapOf("normal" to "正常", "abnormal" to "异常")
internal val paymentStates = linkedMapOf("paid" to "已支付", "unpaid" to "未支付")
internal fun orderRequest(fields: Map<String, String>, status: String, payment: String): JsonObject = json {
    fun value(key: String) = fields[key].orEmpty().trim()
    require(value("order_number").length in 1..128) { "请输入订单编号（不超过 128 字）" }
    require(value("goods_info").isNotBlank()) { "请输入商品信息" }
    require(status in orderStates && payment in paymentStates) { "请选择订单和支付状态" }
    addProperty("order_number", value("order_number"))
    addProperty("goods_info", value("goods_info"))
    addProperty("order_amount", crmAmount(value("order_amount"), "订单金额"))
    addProperty("paid_amount", crmAmount(value("paid_amount"), "实付金额"))
    addProperty("order_status", status)
    addProperty("payment_status", payment)
    addProperty("ordered_at", crmTime(value("ordered_at")))
    for (key in listOf("recipient_name", "recipient_phone", "shipping_address", "transaction_number", "courier_company", "tracking_number")) {
        if (value(key).isNotEmpty()) addProperty(key, value(key))
    }
}

internal fun Throwable.crmMessage(): String = when ((this as? HttpException)?.code()) {
    403 -> "当前账号没有 CRM 写入权限，请确认创始人权限后重试。"
    404 -> "记录不存在，或服务器尚未上线此 CRM 接口。"
    409 -> "记录冲突。如果是订单录入，请检查该订单编号是否已存在。"
    else -> businessMessage()
}

internal fun decodeCustomer(row: JsonObject) = Customer(
    row.long("id").takeIf { it > 0 } ?: error("服务器未提供客户 ID"),
    row.string("mall_username"), row.string("real_name"), row.string("member_expires_on"),
    row.string("membership_status"), row.string("member_saved_amount"),
    row.string("member_activity_count"), row.string("member_unwon_count"),
)

internal fun JsonObject.offlineLinks() = array("customer_details").map { row ->
    val customer = row.obj("customer")
    val id = row.long("customer_id", customer?.long("id") ?: 0).takeIf { it > 0 }
        ?: error("服务器未提供业务关联客户 ID")
    OfflineLink(id, customer?.string("real_name").orEmpty().ifBlank {
        customer?.string("mall_username").orEmpty().ifBlank { row.string("customer_name", "客户 #$id") }
    }, row.string("quantity"), row.string("amount"), row.string("note"))
}

/** CRM deletes may return an empty 204 response. Keep the status so 403 and 404 cannot look like success. */
interface CrmDeleteApi {
    @DELETE suspend fun delete(@Url path: String): Response<Unit>
}
internal suspend fun CrmDeleteApi.deleteOrThrow(path: String) {
    val result = delete(path)
    if (!result.isSuccessful) throw HttpException(result)
}

internal class CrmRepository(
    private val api: BusinessApi,
    private val deleteRequest: suspend (String) -> Unit,
) {
    private val root = "api/v1/app/crm/"
    private fun customer(id: Long) = "customers/$id/"
    private fun business(id: Long) = "offline-businesses/$id/"
    private suspend fun page(path: String, n: Int, filters: Map<String, String> = emptyMap()): Page<JsonObject> {
        val data = api.get(root + path, filters.filterValues(String::isNotBlank) +
            mapOf("page" to n.toString(), "page_size" to "30")).data()
        check(data.get("results")?.isJsonArray == true) { "CRM 列表响应缺少 results" }
        return Page(data.array("results"), data.string("next").isNotBlank())
    }
    suspend fun customers(n: Int, filters: Map<String, String>, eligible: Boolean = false): Page<Customer> {
        val p = page(if (eligible) "eligible-customers/" else "customers/", n, filters)
        val decoded = p.items.map(::decodeCustomer)
        return Page(if (eligible) decoded.filter(Customer::eligible) else decoded, p.hasNext)
    }
    suspend fun getCustomer(id: Long) = decodeCustomer(api.get(root + customer(id)).data())
    suspend fun orders(id: Long, n: Int, filters: Map<String, String>) = page(customer(id) + "orders/", n, filters)
    suspend fun businesses(n: Int, customerId: Long? = null) =
        page((customerId?.let(::customer) ?: "") + "offline-businesses/", n)
    suspend fun getBusiness(id: Long) = api.get(root + business(id)).data()
    suspend fun people() = api.all("api/v1/app/organization/assignable-users/")
    suspend fun createOrder(id: Long, body: JsonObject) { api.post(root + customer(id) + "orders/", body) }
    suspend fun saveBusiness(id: Long?, body: JsonObject) {
        if (id == null) api.post(root + "offline-businesses/", body)
        else api.patch(root + business(id), body)
    }
    suspend fun deleteBusiness(id: Long) { deleteRequest(root + business(id)) }
    suspend fun saveLink(id: Long, link: OfflineLink) { api.patch(root + business(id) + "customers/${link.customerId}/", link.fields()) }
    suspend fun deleteLink(id: Long, customerId: Long) { deleteRequest(root + business(id) + "customers/$customerId/") }
}
