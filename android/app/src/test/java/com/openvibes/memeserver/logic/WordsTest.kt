package com.openvibes.memeserver.logic

import com.openvibes.memeserver.data.FriendRef
import com.openvibes.memeserver.data.Meme
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneOffset

class WordsTest {
    private val today = LocalDate.of(2026, 12, 24)

    @Test fun `who sent it, when and where`() {
        val meme = Meme("mem_1", friend = FriendRef("frd_1", "Maya"), source = "whatsapp", cameOn = "2026-12-22")
        assertEquals("Maya sent this on 22 December, WhatsApp", Words.came(meme, today))
        assertEquals("Maya sent this on 3 March 2025", Words.came(meme.copy(cameOn = "2025-03-03", source = "other"), today))
        assertEquals("Here since 1 December", Words.came(Meme("mem_1", addedAt = "2026-12-01T10:00:00Z"), today))
        assertEquals("Nobody knows where this came from", Words.came(Meme("mem_1"), today))
    }

    @Test fun `how long ago`() {
        val now = Instant.parse("2026-12-24T12:00:00Z")
        fun ago(at: String) = Words.ago(at, now, ZoneOffset.UTC)
        assertEquals("just now", ago("2026-12-24T11:59:40Z"))
        assertEquals("12 min ago", ago("2026-12-24T11:48:00Z"))
        assertEquals("today, 09:05", ago("2026-12-24T09:05:00Z"))
        assertEquals("yesterday, 23:30", ago("2026-12-23T23:30:00Z"))
        assertEquals("2 December", ago("2026-12-02T08:00:00Z"))
        assertEquals("", ago("soon"))
    }

    @Test fun `a day has no clock`() {
        assertEquals("today", Words.onDay("2026-12-24T00:00:00Z", today))
        assertEquals("yesterday", Words.onDay("2026-12-23", today))
        assertEquals("on 7 December", Words.onDay("2026-12-07T00:00:00Z", today))
        assertEquals("", Words.onDay(null, today))
    }

    @Test fun `sizes and counts`() {
        assertEquals("812 KB", Words.size(812_345))
        assertEquals("1.5 MB", Words.size(1_500_000))
        assertEquals("1.6 s", Words.seconds(1.6))
        assertEquals("2 s", Words.seconds(2.0))
        assertEquals("1 meme", Words.count(1, "meme"))
        assertEquals("0 memes", Words.count(0, "meme"))
    }

    @Test fun `a shared text gives up its link`() {
        assertEquals("https://example.com/a?b=1", linkIn("look (https://example.com/a?b=1), so good"))
        assertNull(linkIn("no link here"))
        assertNull(linkIn(null))
    }

    @Test fun `every platform knows its app`() {
        assertEquals("WhatsApp", shareTarget("wa-status")?.name)
        assertEquals("Instagram story", shareTarget("ig-story")?.name)
        assertEquals(true, shareTarget("ig-story")?.story)
        assertEquals("Instagram", shareTarget("ig-square")?.name)
        assertEquals("X", shareTarget("x-post")?.name)
        assertNull(shareTarget("original"))
        assertNull(shareTarget("something-new"))
        assertEquals("whatsapp", sourceOf("com.whatsapp.w4b"))
        assertEquals("", sourceOf("com.example"))
    }
}
