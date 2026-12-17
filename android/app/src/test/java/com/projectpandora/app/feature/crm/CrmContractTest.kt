package com.projectpandora.app.feature.crm

import com.google.gson.JsonObject
import com.google.gson.JsonParser
import com.projectpandora.app.core.network.BusinessApi
import com.projectpandora.app.core.network.string
import kotlinx.coroutines.runBlocking
import com.sun.net.httpserver.HttpServer
import java.net.InetSocketAddress
import java.nio.charset.StandardCharsets
import java.util.concurrent.CopyOnWriteArrayList
import retrofit2.Retrofit
import retrofit2.converter.gson.GsonConverterFactory
import org.junit.Assert.*
import org.junit.Test
import okhttp3.ResponseBody.Companion.toResponseBody
import retrofit2.HttpException
import retrofit2.Response

class CrmContractTest {
    @Test fun onlyFounderAndCorrectContextCanEdit() {
        assertEquals(EditScope.NONE, editScope(false, null, listOf(3L, 4L)))
        assertEquals(EditScope.NONE, editScope(true, 2, listOf(3L, 4L)))
        assertEquals(EditScope.LINK, editScope(true, 3, listOf(3L, 4L)))
        assertEquals(EditScope.WHOLE, editScope(true, 3, listOf(3L)))
        assertEquals(EditScope.WHOLE, editScope(true, null, listOf(3L, 4L)))
    }
    @Test fun customerEligibilityRequiresRealNameAndServerActiveStatus() {
        fun c(name: String, status: String) = decodeCustomer(JsonParser.parseString(
            """{"id":3,"mall_username":"a3","real_name":"$name","membership_status":"$status","member_expires_on":"2026-12-19"}"""
        ).asJsonObject)
        assertTrue(c("周一", "active").eligible)
        assertFalse(c("周一", "expired").eligible)
        assertFalse(c("", "active").eligible)
        assertEquals("a3", c("", "none").displayName)
    }
    @Test fun amountsRejectNegativeAndExcessPrecisionButAllowZero() {
        assertEquals("0.00", crmAmount("0", "实付"))
        assertEquals("12.30", crmAmount("12.3", "实付"))
        for (bad in listOf("-1", "3.444", "", "1e2", "99999999999")) {
            assertThrows(IllegalArgumentException::class.java) { crmAmount(bad, "实付") }
        }
    }
    @Test fun timestampsUseBusinessZoneAndRejectImpossibleDates() {
        assertEquals("2026-12-16T14:00:00+08:00", crmTime("2026-12-16 14:00"))
        assertEquals("2026-12-16 14:00", crmTimeLabel("2026-12-16T06:00:00.000Z"))
        assertThrows(IllegalArgumentException::class.java) { crmTime("2026-02-29 14:00") }
    }
    @Test fun orderPayloadOmitsCustomerAndSystemId() {
        val data = orderRequest(mapOf(
            "order_number" to " ORD-42 ", "order_amount" to "12", "paid_amount" to "0",
            "goods_info" to "示例票", "ordered_at" to "2026-12-16 11:00",
            "customer_id" to "99", "id" to "100", "tracking_number" to "W-4",
        ), "normal", "unpaid")
        assertFalse(data.has("customer_id"))
        assertFalse(data.has("id"))
        assertEquals("ORD-42", data.string("order_number"))
        assertEquals("W-4", data.string("tracking_number"))
        assertEquals("0.00", data.string("paid_amount"))
    }
    @Test fun offlineRequestsKeepSharedFieldsAndPerCustomerDetailsSeparate() {
        val first = OfflineLink(3, "周一", "1", "0", "免票")
        val second = OfflineLink(4, "周二", "2", "50.5", "两人")
        val draft = OfflineDraft("salon", "小型沙龙", "2025-12-16 11:00", 5, setOf(5, 7), "", listOf(first, second))
        val data = draft.request(includeLinks = true)
        val rows = data.getAsJsonArray("customer_details")
        assertEquals(2, rows.size())
        assertEquals("0.00", rows[0].asJsonObject.string("amount"))
        assertEquals("50.50", rows[1].asJsonObject.string("amount"))
        assertFalse(first.fields().has("customer_id"))
        assertFalse(first.fields().has("name"))
        assertFalse(draft.request(includeLinks = false).has("customer_details"))
        assertThrows(IllegalArgumentException::class.java) { draft.copy(links = listOf(first, first)).request(true) }
        assertThrows(IllegalArgumentException::class.java) { first.copy(quantity = "0").request() }
    }
    @Test fun repositoryEncodesDistinctScopedMutationPaths() = runBlocking {
        val api = RecordingApi()
        val repo = CrmRepository(api) { api.delete(it) }
        val link = OfflineLink(4, "周二", "1", "0", "")
        repo.createOrder(4, JsonObject())
        repo.saveBusiness(null, JsonObject())
        repo.saveBusiness(21, JsonObject())
        repo.saveLink(21, link)
        repo.deleteLink(21, 4)
        repo.deleteBusiness(21)
        assertEquals(listOf(
            "POST api/v1/app/crm/customers/4/orders/", "POST api/v1/app/crm/offline-businesses/",
            "PATCH api/v1/app/crm/offline-businesses/21/", "PATCH api/v1/app/crm/offline-businesses/21/customers/4/",
            "DELETE api/v1/app/crm/offline-businesses/21/customers/4/", "DELETE api/v1/app/crm/offline-businesses/21/",
        ), api.paths)
        assertFalse(api.bodies.last().has("customer_id"))
    }
    @Test fun serverPermissionConflictAndPagedEligibilityUseDocumentedContract() = runBlocking {
        val api = RecordingApi()
        val repo = CrmRepository(api) { api.delete(it) }
        val page = repo.customers(2, mapOf("keyword" to "周"), eligible = true)
        assertEquals(listOf(3L), page.items.map { it.id })
        assertTrue(page.hasNext)
        assertEquals(listOf("GET api/v1/app/crm/eligible-customers/"), api.paths)
        assertEquals(mapOf("keyword" to "周", "page" to "2", "page_size" to "30"), api.query)
        fun http(code: Int) = HttpException(Response.error<JsonObject>(code, "{}".toResponseBody()))
        assertTrue(http(403).crmMessage().contains("没有 CRM 写入权限"))
        assertTrue(http(409).crmMessage().contains("订单编号"))
    }

    @Test fun retrofitHandlesRealHttp204DeleteAnd403WithoutLosingScope() {
        val requests = CopyOnWriteArrayList<String>()
        val server = HttpServer.create(InetSocketAddress("127.0.0.1", 0), 0)
        server.createContext("/api/v1/app/crm/offline-businesses/") { exchange ->
            try {
                val path = exchange.requestURI.path
                requests.add("${exchange.requestMethod} $path")
                if (path.endsWith("/customers/4/")) exchange.sendResponseHeaders(204, -1)
                else {
                    val payload = """{"message":"只有创始人可以删除"}""".toByteArray(StandardCharsets.UTF_8)
                    exchange.responseHeaders.add("Content-Type", "application/json")
                    exchange.sendResponseHeaders(403, payload.size.toLong())
                    exchange.responseBody.write(payload)
                }
            } finally { exchange.close() }
        }
        server.start()
        try {
            val retrofit = Retrofit.Builder().baseUrl("http://127.0.0.1:${server.address.port}/")
                .addConverterFactory(GsonConverterFactory.create()).build()
            val api = retrofit.create(BusinessApi::class.java)
            val remove = retrofit.create(CrmDeleteApi::class.java)
            val repo = CrmRepository(api, remove::deleteOrThrow)
            runBlocking { repo.deleteLink(21, 4) }
            val fail = assertThrows(HttpException::class.java) { runBlocking { repo.deleteBusiness(21) } }
            assertEquals(403, fail.code())
            assertEquals(listOf(
                "DELETE /api/v1/app/crm/offline-businesses/21/customers/4/",
                "DELETE /api/v1/app/crm/offline-businesses/21/",
            ), requests.toList())
        } finally { server.stop(0) }
    }

    private class RecordingApi : BusinessApi {
        val paths = mutableListOf<String>()
        val bodies = mutableListOf<JsonObject>()
        var query: Map<String, String> = emptyMap()
        override suspend fun get(path: String, query: Map<String, String>): JsonObject {
            this.query = query; paths += "GET $path"
            return JsonParser.parseString("""{"data":{"results":[{"id":3,"membership_status":"active","real_name":"周一"}],"next":"?page=3"}}""").asJsonObject
        }
        override suspend fun post(path: String, body: JsonObject) = record("POST", path, body)
        override suspend fun patch(path: String, body: JsonObject) = record("PATCH", path, body)
        override suspend fun delete(path: String) = record("DELETE", path)
        override suspend fun postEmpty(path: String) = error("unexpected request")
        override suspend fun getBody(path: String) = error("unexpected request")
        override suspend fun put(path: String, body: JsonObject) = error("unexpected request")
        private fun record(method: String, path: String, body: JsonObject? = null): JsonObject {
            paths += "$method $path"; body?.let(bodies::add); return JsonObject()
        }
    }
}
