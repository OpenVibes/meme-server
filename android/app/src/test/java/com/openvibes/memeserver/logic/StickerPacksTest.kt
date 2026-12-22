package com.openvibes.memeserver.logic

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class StickerPacksTest {
    private fun sticker(i: Int, animated: Boolean = false) = SavedSticker("ver_$i", "ver_$i.webp", animated, 40_000, "Meme $i", addedAt = i.toLong())

    @Test fun `still and moving stickers never share a pack`() {
        val packs = StickerRules.packs((1..3).map { sticker(it) } + (4..5).map { sticker(it, animated = true) })
        assertEquals(listOf(false, true), packs.map { it.animated })
        assertTrue(packs[0].ready)
        assertEquals(1, packs[1].missing)
        assertFalse(packs[1].ready)
        assertEquals(2, packs.map { it.id }.toSet().size)
    }

    @Test fun `a pack holds 30 and the oldest keep their place`() {
        val thirty = (1..30).map { sticker(it) }
        val before = StickerRules.packs(thirty)
        val after = StickerRules.packs(listOf(sticker(31)) + thirty.shuffled(java.util.Random(4)))
        assertEquals(listOf(30, 1), after.map { it.stickers.size })
        assertEquals(before[0], after[0])
        assertEquals("Meme Server 2", after[1].name)
    }

    @Test fun `the pack's version follows its content`() {
        val three = (1..3).map { sticker(it) }
        val version = StickerRules.packs(three)[0].dataVersion
        assertEquals(version, StickerRules.packs(three)[0].dataVersion)
        assertNotEquals(version, StickerRules.packs(three + sticker(4))[0].dataVersion)
        assertNotEquals(version, StickerRules.packs(three.map { it.copy(emojis = listOf("🔥")) })[0].dataVersion)
        assertEquals(2, StickerRules.packs(three.map { if (it.versionId == "ver_2") it.copy(left = true) else it })[0].stickers.size)
    }

    @Test fun `WhatsApp's limits`() {
        val still = WebpInfo(512, 512, false)
        assertNull(StickerRules.problem(still, 100 * 1024))
        assertEquals("Over WhatsApp's 100 KB for stickers.", StickerRules.problem(still, 100 * 1024 + 1))
        assertNull(StickerRules.problem(WebpInfo(512, 512, true), 500 * 1024))
        assertEquals("Over WhatsApp's 500 KB for moving stickers.", StickerRules.problem(WebpInfo(512, 512, true), 500 * 1024 + 1))
        assertEquals("It is 512×400; WhatsApp wants 512×512.", StickerRules.problem(WebpInfo(512, 400, false), 10))
        assertEquals("Not a WebP picture.", StickerRules.problem(null, 10))
        assertEquals(125, StickerRules.label("x".repeat(400), false).length)
    }

    private fun head(tag: String, vararg at: Pair<Int, Int>) = ByteArray(30).also { b ->
        "RIFF".forEachIndexed { i, c -> b[i] = c.code.toByte() }
        "WEBP$tag".forEachIndexed { i, c -> b[8 + i] = c.code.toByte() }
        at.forEach { (i, v) -> b[i] = v.toByte() }
    }

    @Test fun `size and movement come from the file's own header`() {
        assertEquals(WebpInfo(512, 512, true), WebpInfo.read(head("VP8X", 20 to 0x12, 24 to 0xFF, 25 to 1, 27 to 0xFF, 28 to 1)))
        assertEquals(WebpInfo(512, 512, false), WebpInfo.read(head("VP8X", 20 to 0x10, 24 to 0xFF, 25 to 1, 27 to 0xFF, 28 to 1)))
        assertEquals(WebpInfo(512, 300, false), WebpInfo.read(head("VP8 ", 27 to 2, 28 to 0x2C, 29 to 1)))
        val bits = 511 or (511 shl 14)
        assertEquals(WebpInfo(512, 512, false), WebpInfo.read(head("VP8L", 20 to 0x2F, 21 to (bits and 255), 22 to (bits shr 8 and 255), 23 to (bits shr 16 and 255), 24 to (bits shr 24 and 255))))
        assertNull(WebpInfo.read(ByteArray(30)))
        assertNull(WebpInfo.read(ByteArray(4)))
    }
}
