package com.openvibes.memeserver.stickers

import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.ImageDecoder
import android.net.Uri
import com.openvibes.memeserver.BuildConfig
import com.openvibes.memeserver.Graph
import com.openvibes.memeserver.data.MemeJson
import com.openvibes.memeserver.data.Meme
import com.openvibes.memeserver.data.Store
import com.openvibes.memeserver.data.Version
import com.openvibes.memeserver.logic.SavedSticker
import com.openvibes.memeserver.logic.StickerPack
import com.openvibes.memeserver.logic.StickerRules
import com.openvibes.memeserver.logic.WebpInfo
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import kotlinx.serialization.builtins.ListSerializer
import java.io.File
import java.io.FileOutputStream
import java.io.IOException

/** The `wa-sticker` versions kept on this phone, in the shape WhatsApp wants them. */
class StickerShelf(private val graph: Graph) {
    private val context: Context = graph.context
    private val dir = File(context.filesDir, "stickers").apply { mkdirs() }
    private val index = File(dir, "index.json")
    private val busy = Mutex()

    private val _saved = MutableStateFlow(
        Store.read(index)?.let { runCatching { MemeJson.decodeFromString(LIST, it) }.getOrNull() }.orEmpty().filter { File(dir, it.file).exists() },
    )
    val saved: StateFlow<List<SavedSticker>> = _saved

    /** Stickers that can't go into a pack, with WhatsApp's reason in plain words. */
    val refused = MutableStateFlow<Map<String, String>>(emptyMap())

    fun packs(): List<StickerPack> = StickerRules.packs(_saved.value)

    fun fileOf(sticker: SavedSticker) = File(dir, sticker.file)

    /** Finds every sticker made so far, downloads the new ones and drops those deleted on the server. */
    suspend fun sync() = busy.withLock {
        val found = mutableListOf<Pair<Meme, Version>>()
        graph.ask { api ->
            var cursor: String? = null
            do {
                val page = api.memes(limit = 100, cursor = cursor)
                for (meme in page.memes) {
                    if (meme.versionsCount == 0) continue
                    val versions = if (meme.versionsCount > meme.latestVersions.size) api.versions(meme.id) else meme.latestVersions
                    versions.filter { it.platform == PLATFORM && it.format == "webp" }.forEach { found += meme to it }
                }
                cursor = page.cursor
            } while (cursor != null)
        }
        val ids = found.map { it.second.id }.toSet()
        _saved.value.filterNot { it.versionId in ids }.forEach { fileOf(it).delete() }
        write(_saved.value.filter { it.versionId in ids })
        refused.value = refused.value.filterKeys { it in ids }
        // Oldest first: packs fill in the order the stickers were made.
        found.sortedBy { it.second.createdAt.orEmpty() }.forEach { (meme, version) -> keep(meme, version) }
    }

    /** Saves one sticker, or notes why WhatsApp wouldn't take it. */
    private suspend fun keep(meme: Meme, version: Version) {
        if (_saved.value.any { it.versionId == version.id }) return
        val file = File(dir, "${version.id}.webp")
        graph.ask { it.downloadVersion(version.id, file) }
        val info = withContext(Dispatchers.IO) { WebpInfo.read(file.inputStream().use { s -> ByteArray(30).also { s.read(it) } }) }
        val problem = StickerRules.problem(info, file.length())
        if (problem != null) {
            file.delete()
            refused.value += version.id to problem
            return
        }
        val label = StickerRules.label(meme.name, info!!.animated)
        write(_saved.value + SavedSticker(version.id, file.name, info.animated, file.length(), label, addedAt = System.currentTimeMillis() + _saved.value.size))
    }

    fun setEmojis(versionId: String, emojis: List<String>) =
        write(_saved.value.map { if (it.versionId == versionId) it.copy(emojis = emojis.take(StickerRules.MAX_EMOJIS).ifEmpty { listOf(StickerRules.DEFAULT_EMOJI) }) else it })

    fun leaveOut(versionId: String, out: Boolean) = write(_saved.value.map { if (it.versionId == versionId) it.copy(left = out) else it })

    private fun write(list: List<SavedSticker>) {
        if (list == _saved.value) return
        _saved.value = list
        Store.write(index, MemeJson.encodeToString(LIST, list))
        context.contentResolver.notifyChange(Uri.parse("content://$AUTHORITY/metadata"), null)
    }

    /** The small picture WhatsApp shows for the pack: the first sticker, 96×96 PNG. Made once per sticker. */
    fun tray(pack: StickerPack): File {
        val first = pack.stickers.first()
        val file = File(dir, "tray-${first.versionId}.png")
        if (!file.exists()) {
            val source = ImageDecoder.createSource(fileOf(first))
            val bitmap = ImageDecoder.decodeBitmap(source) { decoder, _, _ ->
                decoder.setTargetSize(StickerRules.TRAY_SIDE, StickerRules.TRAY_SIDE)
                decoder.allocator = ImageDecoder.ALLOCATOR_SOFTWARE
            }
            val part = File(dir, file.name + ".part")
            FileOutputStream(part).use { bitmap.compress(Bitmap.CompressFormat.PNG, 100, it) }
            if (!part.renameTo(file)) throw IOException("Couldn't save the tray picture.")
        }
        return file
    }

    companion object {
        const val PLATFORM = "wa-sticker"
        const val AUTHORITY = BuildConfig.APPLICATION_ID + ".stickers"
        private val LIST = ListSerializer(SavedSticker.serializer())

        fun whatsApps(context: Context): List<String> = listOf("com.whatsapp", "com.whatsapp.w4b").filter {
            runCatching { context.packageManager.getPackageInfo(it, 0) }.isSuccess
        }

        /** WhatsApp's own "add this pack" screen. Start it for a result: a refusal comes back as `validation_error`. */
        fun addIntent(pack: StickerPack, packageName: String?): Intent = Intent("com.whatsapp.intent.action.ENABLE_STICKER_PACK")
            .putExtra("sticker_pack_id", pack.id)
            .putExtra("sticker_pack_authority", AUTHORITY)
            .putExtra("sticker_pack_name", pack.name)
            .setPackage(packageName)

        /** Asks WhatsApp whether it already has this pack. */
        fun isAdded(context: Context, pack: StickerPack, packageName: String): Boolean = runCatching {
            val uri = Uri.parse("content://$packageName.provider.sticker_whitelist_check/is_whitelisted").buildUpon()
                .appendQueryParameter("authority", AUTHORITY).appendQueryParameter("identifier", pack.id).build()
            context.contentResolver.query(uri, null, null, null, null)?.use { c -> c.moveToFirst() && c.getInt(c.getColumnIndexOrThrow("result")) == 1 } == true
        }.getOrDefault(false)
    }
}
