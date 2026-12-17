package com.projectpandora.app

import android.graphics.Bitmap
import androidx.activity.ComponentActivity
import androidx.compose.ui.graphics.asAndroidBitmap
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import com.google.gson.JsonObject
import com.google.gson.JsonParser
import com.projectpandora.app.core.network.BusinessApi
import com.projectpandora.app.feature.crm.CrmScreen
import com.projectpandora.app.feature.crm.CrmDeleteApi
import com.projectpandora.app.feature.views.ViewsScreen
import com.projectpandora.app.ui.theme.PandoraAppTheme
import okhttp3.ResponseBody.Companion.toResponseBody
import org.junit.Assert.assertFalse
import org.junit.Rule
import org.junit.Test
import retrofit2.Response

class CrmUiTest {
    @get:Rule val compose = createAndroidComposeRule<ComponentActivity>()

    @Test fun emptyOrderHighlightsRequiredFieldsAfterSave() {
        launch(true, Fixture())
        awaitTag("crm-customer-301")
        compose.onNodeWithTag("crm-customer-301").performClick()
        awaitTag("crm-add-record")
        compose.onNodeWithTag("crm-add-record").performClick()
        compose.onNodeWithTag("crm-add-order").performClick()
        awaitText("订单编号（必填）")
        compose.onNodeWithTag("crm-save-order").performScrollTo().performClick()
        compose.onAllNodes(SemanticsMatcher.keyIsDefined(SemanticsProperties.Error)).assertCountEquals(4)
    }

    @Test fun companyEntryNavigatesToCustomerAndBusiness() {
        val api = Fixture()
        compose.setContent {
            PandoraAppTheme {
                var open by remember { mutableStateOf(false) }
                if (open) CrmScreen(api, api.deleteApi, true, { open = false })
                else ViewsScreen(api, true, {}, {}, { _, _ -> }, memberName = "阿苏", onOpenCrm = { open = true })
            }
        }
        compose.onNodeWithTag("crm-entry").performClick()
        awaitTag("crm-customer-301")
        compose.onNodeWithText("客户与业务").assertExists()
        compose.onNodeWithText("返回").performClick()
        compose.onNodeWithTag("crm-entry").assertExists()
    }

    @Test fun founderCanOpenOnlineFormAndOnlySeeEligibleCustomersForOfflineForm() {
        launch(true, Fixture())
        awaitTag("crm-customer-301")
        compose.onNodeWithTag("crm-customer-301").performClick()
        awaitTag("crm-add-record")
        compose.onNodeWithTag("crm-add-record").performClick()
        compose.onNodeWithTag("crm-add-order").performClick()
        awaitText("订单编号（必填）")
        saveShot("crm-order-form")
        compose.onNodeWithText("关联客户").assertExists()
        compose.onNodeWithText("山茶空间").assertExists()
        compose.onNodeWithText("返回").performClick()
        compose.onNodeWithText("返回").performClick()
        compose.onNodeWithText("线下业务").performClick()
        compose.onNodeWithTag("crm-new-business").performClick()
        awaitTag("crm-pick-customers")
        compose.onNodeWithTag("crm-pick-customers").performScrollTo().performClick()
        awaitTag("crm-select-customer-301")
        compose.onNodeWithTag("crm-select-customer-302").assertDoesNotExist()
        compose.onNodeWithTag("crm-select-customer-301").performClick()
        compose.onNodeWithTag("crm-confirm-customer-selection").performClick()
        compose.onNodeWithText("山茶空间").performScrollTo().assertExists()
    }

    @Test fun readOnlyCanBrowseButCannotMutate() {
        launch(false, Fixture())
        awaitTag("crm-customer-301")
        compose.onNodeWithTag("crm-customer-301").performClick()
        awaitText("客户档案")
        awaitText("山茶空间")
        compose.onNodeWithTag("crm-add-record").assertDoesNotExist()
        compose.onNodeWithText("返回").performClick()
        compose.onNodeWithText("线下业务").performClick()
        awaitText("冬日小型沙龙")
        compose.onNodeWithTag("crm-new-business").assertDoesNotExist()
        compose.onNodeWithText("冬日小型沙龙").performClick()
        awaitText("线下业务详情")
        compose.onNodeWithTag("crm-delete-scope").assertDoesNotExist()
    }

    @Test fun expiredMemberCannotCreateOfflineRecord() {
        launch(true, Fixture())
        awaitTag("crm-customer-302")
        compose.onNodeWithTag("crm-customer-302").performClick()
        awaitTag("crm-add-record")
        compose.onNodeWithTag("crm-add-record").performClick()
        awaitTag("crm-add-single-offline")
        compose.onNodeWithTag("crm-add-single-offline").assertIsNotEnabled()
        compose.onNodeWithTag("crm-add-order").assertIsEnabled()
    }

    @Test fun founderPreviewAndServer403ForScopedRemove() {
        val fixture = Fixture()
        launch(true, fixture)
        awaitTag("crm-customer-301")
        saveShot("crm-index")
        compose.onNodeWithTag("crm-customer-301").performClick()
        awaitText("FW-2026-001")
        saveShot("crm-profile")
        compose.onNodeWithText("线下业务与活动").performClick()
        awaitText("冬日小型沙龙")
        compose.onNodeWithText("冬日小型沙龙").performClick()
        awaitTag("crm-delete-scope")
        saveShot("crm-business")
        compose.onNodeWithTag("crm-delete-scope").performScrollTo().performClick()
        compose.onNodeWithText("移除当前客户关联？").assertExists()
        compose.onNodeWithText("确认").performClick()
        compose.waitUntil(10000) { fixture.deleted != null }
        awaitText("当前账号没有 CRM 写入权限，请确认创始人权限后重试。")
        assertFalse(fixture.deleted?.endsWith("offline-businesses/7/") ?: true)
    }

    private fun launch(canWrite: Boolean, fixture: Fixture) {
        compose.setContent { PandoraAppTheme { CrmScreen(fixture, fixture.deleteApi, canWrite, {}) } }
    }
    private fun awaitTag(tag: String) = compose.waitUntil(12000) { compose.onAllNodesWithTag(tag).fetchSemanticsNodes().isNotEmpty() }
    private fun awaitText(text: String) = compose.waitUntil(12000) { compose.onAllNodesWithText(text).fetchSemanticsNodes().isNotEmpty() }
    private fun saveShot(name: String) {
        val bitmap = compose.onRoot().captureToImage().asAndroidBitmap()
        compose.activity.openFileOutput("$name.png", 0).use { bitmap.compress(Bitmap.CompressFormat.PNG, 100, it) }
    }
    private class Fixture : BusinessApi {
        @Volatile var deleted: String? = null
        private val active = """{"id":301,"mall_username":"camellia_301","real_name":"山茶空间","member_expires_on":"2027-12-30","member_saved_amount":"158.00","member_activity_count":3,"member_unwon_count":1,"membership_status":"active"}"""
        private val expired = """{"id":302,"mall_username":"fern_302","real_name":"蕨语书房","member_expires_on":"2025-11-30","membership_status":"expired"}"""
        private val other = """{"id":303,"mall_username":"morning-paper","real_name":"","membership_status":"none"}"""
        private val order = """{"id":18,"order_number":"FW-2026-001","goods_info":"冬日晚场双人票","order_amount":"280.00","payment_status":"paid","order_status":"normal","paid_amount":"280.00","ordered_at":"2026-12-01T10:00:00+08:00"}"""
        private val business = """{"id":7,"name":"冬日小型沙龙","business_type":"salon","occurred_at":"2026-12-01T15:00:00+08:00","primary_responsible":{"id":11,"display_name":"赵岚"},"participants":[{"id":12,"display_name":"陈照"}],"description":"冬日阅读与交流","customer_details":[{"customer_id":301,"customer_name":"山茶空间","quantity":2,"amount":"0.00","note":"邀请席"},{"customer_id":304,"customer_name":"石阶画室","quantity":1,"amount":"80.00","note":""}]}"""
        private fun envelope(body: String) = JsonParser.parseString("""{"success":true,"data":$body}""").asJsonObject
        private fun page(body: String) = envelope("""{"results":[$body],"next":null}""")
        override suspend fun get(path: String, query: Map<String, String>): JsonObject = when (path) {
            "api/v1/app/work-views/month/" -> envelope("{}")
            "api/v1/app/crm/eligible-customers/" -> page("$active,$expired")
            "api/v1/app/crm/customers/" -> page("$active,$expired,$other")
            "api/v1/app/crm/customers/301/" -> envelope(active)
            "api/v1/app/crm/customers/302/" -> envelope(expired)
            "api/v1/app/crm/customers/301/orders/" -> page(order)
            "api/v1/app/crm/customers/302/orders/" -> page("")
            "api/v1/app/crm/customers/301/offline-businesses/" -> page(business)
            "api/v1/app/crm/offline-businesses/" -> page(business)
            "api/v1/app/crm/offline-businesses/7/" -> envelope(business)
            else -> error("Unexpected GET $path")
        }
        val deleteApi = object : CrmDeleteApi {
            override suspend fun delete(path: String): Response<Unit> {
                deleted = path
                return Response.error(403, "{}".toResponseBody())
            }
        }
        override suspend fun delete(path: String) = error("unexpected untyped DELETE")
        override suspend fun post(path: String, body: JsonObject) = error("unexpected request")
        override suspend fun patch(path: String, body: JsonObject) = error("unexpected request")
        override suspend fun postEmpty(path: String) = error("unexpected request")
        override suspend fun getBody(path: String) = error("unexpected request")
        override suspend fun put(path: String, body: JsonObject) = error("unexpected request")
    }
}
