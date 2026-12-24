package com.projectpandora.app.feature.ai

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class AiAttachmentRulesTest {
    @Test fun acceptsSupportedDocumentsAndImages() {
        assertNull(AiAttachmentRules.validate("brief.pdf", "application/pdf", 1024))
        assertNull(AiAttachmentRules.validate("plan.docx", "application/octet-stream", 1024))
        assertNull(AiAttachmentRules.validate("photo.jpg", "image/jpeg", 2048))
    }

    @Test fun rejectsUnsupportedTypeAndFilesAboveTwentyMegabytes() {
        assertEquals("暂不支持此文件类型：archive.zip", AiAttachmentRules.validate("archive.zip", "application/zip", 100))
        assertEquals("暂不支持此文件类型：graphic.bmp", AiAttachmentRules.validate("graphic.bmp", "image/bmp", 100))
        assertEquals("big.pdf 超过 20 MB 限制", AiAttachmentRules.validate("big.pdf", "application/pdf", AiAttachmentRules.MAX_SIZE_BYTES + 1))
    }

    @Test fun limitsEachMessageToFiveAttachments() {
        assertNull(AiAttachmentRules.validateCount(2, 3))
        assertEquals("每条消息最多添加 5 个附件", AiAttachmentRules.validateCount(4, 2))
    }
}
