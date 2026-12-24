package com.projectpandora.app.feature.ai

import okio.Buffer
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class AiSseParserTest {
    @Test fun parsesStartedDeltasAndCompletionFromServerSentEvents() {
        val events = mutableListOf<AiStreamEvent>()
        val response = """
            event: message_started
            data: {"user_message_id":12,"assistant_message_id":13}

            event: assistant_delta
            data: {"delta":"Hello "}

            event: assistant_delta
            data: {"delta":"there"}

            event: message_completed
            data: {"assistant_message_id":13,"status":"completed","conversation":{"id":4,"title":"Hello","title_is_edited":false}}

        """.trimIndent()

        val completed = AiSseParser.read(Buffer().writeUtf8(response)) { events += it }

        assertTrue(completed)
        assertEquals(AiStreamEvent.Started(12, 13), events[0])
        assertEquals(AiStreamEvent.Delta("Hello "), events[1])
        assertEquals(AiStreamEvent.Delta("there"), events[2])
        assertEquals(AiStreamEvent.Completed(13, "Hello", false), events[3])
    }

    @Test fun reportsServerErrorWithoutMarkingResponseComplete() {
        val events = mutableListOf<AiStreamEvent>()
        val response = "event: error\ndata: {\"code\":502,\"message\":\"模型暂不可用\"}\n\n"

        val completed = AiSseParser.read(Buffer().writeUtf8(response)) { events += it }

        assertFalse(completed)
        assertEquals(listOf(AiStreamEvent.Failed("模型暂不可用")), events)
    }
}
