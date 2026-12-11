package com.projectpandora.app

import androidx.activity.ComponentActivity
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performTextInput
import androidx.compose.ui.test.performTextClearance
import com.projectpandora.app.feature.ai.AiAssistantRepository
import com.projectpandora.app.feature.ai.AiAttachment
import com.projectpandora.app.feature.ai.AiAttachmentSelection
import com.projectpandora.app.feature.ai.AiConsent
import com.projectpandora.app.feature.ai.AiConversation
import com.projectpandora.app.feature.ai.AiMapScreen
import com.projectpandora.app.feature.ai.AiMessage
import com.projectpandora.app.feature.ai.AiStreamEvent
import com.projectpandora.app.ui.theme.PandoraAppTheme
import org.junit.Assert.assertEquals
import org.junit.Rule
import org.junit.Test

class AiAssistantUiTest {
    @get:Rule val compose = createAndroidComposeRule<ComponentActivity>()

    @Test fun asksForConsentBeforeSendingAndShowsStreamedAnswer() {
        val repository = FakeAiAssistantRepository()
        compose.setContent { PandoraAppTheme { AiMapScreen(repository) } }

        compose.waitUntil(10_000) { compose.onAllNodesWithText("开始一段新对话").fetchSemanticsNodes().isNotEmpty() }
        compose.onNodeWithText("＋ 新对话").performClick()
        compose.waitUntil(10_000) { compose.onAllNodesWithText("你想聊些什么？").fetchSemanticsNodes().isNotEmpty() }
        compose.onNodeWithTag("ai-message-input").performTextInput("你好")
        compose.onNodeWithText("发送").performClick()

        compose.onNodeWithText("使用 AI 助手前请确认").assertIsDisplayed()
        assertEquals(0, repository.sendCount)
        compose.onNodeWithText("同意并继续").performClick()
        compose.waitUntil(10_000) { repository.sendCount == 1 }
        compose.waitUntil(10_000) { compose.onAllNodesWithText("你好！这是流式回答。", substring = true).fetchSemanticsNodes().isNotEmpty() }
        assertEquals("你好", repository.lastSentContent)
        assertEquals(true, repository.consentAccepted)
    }

    @Test fun canRenameAndDeleteAConversation() {
        val repository = FakeAiAssistantRepository(seedConversation = true)
        compose.setContent { PandoraAppTheme { AiMapScreen(repository) } }
        compose.waitUntil(10_000) { compose.onAllNodesWithText("旧会话").fetchSemanticsNodes().isNotEmpty() }
        compose.onNodeWithText("⋯").performClick()
        compose.onNodeWithText("修改名称").performClick()
        compose.onNodeWithTag("ai-rename-input").performTextClearance()
        compose.onNodeWithTag("ai-rename-input").performTextInput("项目讨论")
        compose.onNodeWithText("保存").performClick()
        compose.waitUntil(10_000) { compose.onAllNodesWithText("项目讨论").fetchSemanticsNodes().isNotEmpty() }

        compose.onNodeWithText("⋯").performClick()
        compose.onNodeWithText("删除对话").performClick()
        compose.onNodeWithText("删除这条对话？").assertIsDisplayed()
        compose.onNodeWithText("删除").performClick()
        compose.waitUntil(10_000) { compose.onAllNodesWithText("开始一段新对话").fetchSemanticsNodes().isNotEmpty() }
        assertEquals(0, repository.conversations.size)
    }
}

private class FakeAiAssistantRepository(seedConversation: Boolean = false) : AiAssistantRepository {
    val conversations = mutableListOf<AiConversation>()
    private val messages = mutableMapOf<Long, MutableList<AiMessage>>()
    var sendCount = 0
    var lastSentContent = ""
    private var nextConversationId = 100L
    private var nextMessageId = 200L
    var consentAccepted = false

    init {
        if (seedConversation) conversations += AiConversation(1, "旧会话", "上一条消息", "", false)
    }

    override suspend fun getConsent() = AiConsent(consentAccepted, "1.0")
    override suspend fun acceptConsent(policyVersion: String): AiConsent { consentAccepted = true; return AiConsent(true, policyVersion) }
    override suspend fun listConversations() = conversations.toList()
    override suspend fun createConversation(): AiConversation {
        val conversation = AiConversation(nextConversationId++, "新对话", "", "", false)
        conversations.add(0, conversation)
        return conversation
    }
    override suspend fun renameConversation(id: Long, title: String): AiConversation {
        val updated = conversations.first { it.id == id }.copy(title = title, titleIsEdited = true)
        conversations[conversations.indexOfFirst { it.id == id }] = updated
        return updated
    }
    override suspend fun deleteConversation(id: Long) { conversations.removeAll { it.id == id }; messages.remove(id) }
    override suspend fun listMessages(conversationId: Long) = messages[conversationId]?.toList().orEmpty()
    override suspend fun uploadAttachment(conversationId: Long, attachment: AiAttachmentSelection, onProgress: (Long, Long) -> Unit): AiAttachment =
        error("No attachment expected in this test")

    override suspend fun sendMessage(conversationId: Long, content: String, attachmentIds: List<Long>, onEvent: (AiStreamEvent) -> Unit): Boolean {
        sendCount += 1
        lastSentContent = content
        val userId = nextMessageId++
        val assistantId = nextMessageId++
        onEvent(AiStreamEvent.Started(userId, assistantId))
        val answer = "你好！这是流式回答。"
        onEvent(AiStreamEvent.Delta(answer))
        onEvent(AiStreamEvent.Completed(assistantId, "你好", false))
        val rows = messages.getOrPut(conversationId) { mutableListOf() }
        rows += AiMessage(userId, "user", content, "completed", emptyList(), "")
        rows += AiMessage(assistantId, "assistant", answer, "completed", emptyList(), "")
        val conversationIndex = conversations.indexOfFirst { it.id == conversationId }
        if (conversationIndex >= 0) conversations[conversationIndex] = conversations[conversationIndex].copy(title = "你好", preview = answer)
        return true
    }

    override suspend fun regenerate(conversationId: Long, userMessageId: Long, onEvent: (AiStreamEvent) -> Unit): Boolean = false
}
