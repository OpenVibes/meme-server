package com.openvibes.memeserver.logic

import kotlinx.serialization.Serializable

/** A `wa-sticker` version saved on the phone. */
@Serializable
data class SavedSticker(
    val versionId: String,
    val file: String,
    val animated: Boolean,
    val bytes: Long,
    val label: String = "",
    val emojis: List<String> = listOf(StickerRules.DEFAULT_EMOJI),
    val left: Boolean = false,
    val addedAt: Long = 0,
)

/** One pack as WhatsApp will see it. */
data class StickerPack(val id: String, val name: String, val animated: Boolean, val stickers: List<SavedSticker>) {
    val missing: Int get() = (StickerRules.MIN - stickers.size).coerceAtLeast(0)
    val ready: Boolean get() = missing == 0

    /** Changes whenever the pack's content does, which is how WhatsApp knows to read it again. */
    val dataVersion: String get() = Integer.toHexString(stickers.map { listOf(it.versionId, it.emojis, it.bytes) }.hashCode())
}

/** WhatsApp's published limits (github.com/WhatsApp/stickers): one wrong sticker and it refuses the whole pack. */
object StickerRules {
    const val MIN = 3
    const val MAX = 30
    const val SIDE = 512
    const val MAX_STILL_BYTES = 100 * 1024L
    const val MAX_MOVING_BYTES = 500 * 1024L
    const val TRAY_SIDE = 96
    const val MAX_TRAY_BYTES = 50 * 1024
    const val MAX_EMOJIS = 3
    const val MAX_STILL_LABEL = 125
    const val MAX_MOVING_LABEL = 255
    const val DEFAULT_EMOJI = "😂"

    /** Why WhatsApp would refuse this file, in words for the person, or null when it is fine. */
    fun problem(info: WebpInfo?, bytes: Long): String? = when {
        info == null -> "Not a WebP picture."
        info.width != SIDE || info.height != SIDE -> "It is ${info.width}×${info.height}; WhatsApp wants 512×512."
        info.animated && bytes > MAX_MOVING_BYTES -> "Over WhatsApp's 500 KB for moving stickers."
        !info.animated && bytes > MAX_STILL_BYTES -> "Over WhatsApp's 100 KB for stickers."
        else -> null
    }

    /**
     * Still and moving stickers can't share a pack, and a pack holds at most 30. Oldest first, so packs already in
     * WhatsApp keep their stickers and only the newest pack grows.
     */
    fun packs(saved: List<SavedSticker>): List<StickerPack> = listOf(false, true).flatMap { moving ->
        val kind = if (moving) "moving" else "still"
        saved.filter { it.animated == moving && !it.left }.sortedBy { it.addedAt }.chunked(MAX).mapIndexed { i, stickers ->
            val number = if (i == 0) "" else " ${i + 1}"
            StickerPack("meme-server-$kind-${i + 1}", (if (moving) "Meme Server, moving" else "Meme Server") + number, moving, stickers)
        }
    }

    fun label(text: String, animated: Boolean): String = text.take(if (animated) MAX_MOVING_LABEL else MAX_STILL_LABEL)
}

/** What the file header says; read without decoding. */
data class WebpInfo(val width: Int, val height: Int, val animated: Boolean) {
    companion object {
        fun read(head: ByteArray): WebpInfo? {
            if (head.size < 30 || tag(head, 0) != "RIFF" || tag(head, 8) != "WEBP") return null
            fun u8(i: Int) = head[i].toInt() and 0xFF
            return when (tag(head, 12)) {
                "VP8X" -> WebpInfo(
                    width = 1 + (u8(24) or (u8(25) shl 8) or (u8(26) shl 16)),
                    height = 1 + (u8(27) or (u8(28) shl 8) or (u8(29) shl 16)),
                    animated = u8(20) and 0x02 != 0,
                )
                "VP8 " -> WebpInfo((u8(26) or (u8(27) shl 8)) and 0x3FFF, (u8(28) or (u8(29) shl 8)) and 0x3FFF, false)
                "VP8L" -> {
                    val bits = u8(21) or (u8(22) shl 8) or (u8(23) shl 16) or (u8(24) shl 24)
                    WebpInfo((bits and 0x3FFF) + 1, ((bits shr 14) and 0x3FFF) + 1, false)
                }
                else -> null
            }
        }

        private fun tag(b: ByteArray, at: Int) = String(b, at, 4, Charsets.US_ASCII)
    }
}
