package com.openvibes.memeserver.stickers

import android.content.ContentProvider
import android.content.ContentValues
import android.content.UriMatcher
import android.content.res.AssetFileDescriptor
import android.database.Cursor
import android.database.MatrixCursor
import android.net.Uri
import android.os.ParcelFileDescriptor
import com.openvibes.memeserver.Graph
import com.openvibes.memeserver.logic.StickerPack
import java.io.File
import java.io.FileNotFoundException

/**
 * What WhatsApp reads, as published at github.com/WhatsApp/stickers. Paths and column names are fixed by WhatsApp:
 * `/metadata`, `/metadata/<pack>`, `/stickers/<pack>`, `/stickers_asset/<pack>/<file>`.
 */
class StickerProvider : ContentProvider() {
    private val shelf get() = Graph.of(context!!).stickers

    /** Only packs WhatsApp would accept are shown to it. */
    private fun packs(id: String? = null): List<StickerPack> = shelf.packs().filter { it.ready && (id == null || it.id == id) }

    override fun onCreate(): Boolean = true

    override fun query(uri: Uri, projection: Array<out String>?, selection: String?, selectionArgs: Array<out String>?, sortOrder: String?): Cursor {
        val cursor = when (PATHS.match(uri)) {
            ALL_PACKS -> metadata(packs())
            ONE_PACK -> metadata(packs(uri.lastPathSegment))
            STICKERS -> stickers(uri.lastPathSegment)
            else -> throw IllegalArgumentException("Unknown URI: $uri")
        }
        cursor.setNotificationUri(context!!.contentResolver, uri)
        return cursor
    }

    private fun metadata(packs: List<StickerPack>) = MatrixCursor(PACK_COLUMNS).apply {
        packs.forEach { p ->
            addRow(arrayOf<Any?>(p.id, p.name, "Meme Server", shelf.tray(p).name, "", "", "", "", "", "", p.dataVersion, 0, if (p.animated) 1 else 0))
        }
    }

    private fun stickers(packId: String?) = MatrixCursor(STICKER_COLUMNS).apply {
        packs(packId).firstOrNull()?.stickers?.forEach { addRow(arrayOf<Any?>(it.file, it.emojis.joinToString(","), it.label, null)) }
    }

    override fun openAssetFile(uri: Uri, mode: String): AssetFileDescriptor {
        val file = asset(uri) ?: throw FileNotFoundException("Not a sticker: $uri")
        return AssetFileDescriptor(ParcelFileDescriptor.open(file, ParcelFileDescriptor.MODE_READ_ONLY), 0, file.length())
    }

    /** Only files that belong to the named pack; nothing is looked up by path. */
    private fun asset(uri: Uri): File? {
        if (PATHS.match(uri) != ASSET) return null
        val (_, packId, name) = uri.pathSegments
        val pack = packs(packId).firstOrNull() ?: return null
        val tray = shelf.tray(pack)
        return if (tray.name == name) tray else pack.stickers.firstOrNull { it.file == name }?.let(shelf::fileOf)
    }

    override fun getType(uri: Uri): String = when (PATHS.match(uri)) {
        ALL_PACKS -> "vnd.android.cursor.dir/vnd.${StickerShelf.AUTHORITY}.metadata"
        ONE_PACK -> "vnd.android.cursor.item/vnd.${StickerShelf.AUTHORITY}.metadata"
        STICKERS -> "vnd.android.cursor.dir/vnd.${StickerShelf.AUTHORITY}.stickers"
        ASSET -> if (uri.lastPathSegment.orEmpty().endsWith(".png")) "image/png" else "image/webp"
        else -> throw IllegalArgumentException("Unknown URI: $uri")
    }

    override fun insert(uri: Uri, values: ContentValues?): Uri = throw UnsupportedOperationException()
    override fun update(uri: Uri, values: ContentValues?, selection: String?, selectionArgs: Array<out String>?): Int = throw UnsupportedOperationException()
    override fun delete(uri: Uri, selection: String?, selectionArgs: Array<out String>?): Int = throw UnsupportedOperationException()

    private companion object {
        const val ALL_PACKS = 1
        const val ONE_PACK = 2
        const val STICKERS = 3
        const val ASSET = 4

        val PATHS = UriMatcher(UriMatcher.NO_MATCH).apply {
            addURI(StickerShelf.AUTHORITY, "metadata", ALL_PACKS)
            addURI(StickerShelf.AUTHORITY, "metadata/*", ONE_PACK)
            addURI(StickerShelf.AUTHORITY, "stickers/*", STICKERS)
            addURI(StickerShelf.AUTHORITY, "stickers_asset/*/*", ASSET)
        }

        val PACK_COLUMNS = arrayOf(
            "sticker_pack_identifier", "sticker_pack_name", "sticker_pack_publisher", "sticker_pack_icon", "android_play_store_link",
            "ios_app_download_link", "sticker_pack_publisher_email", "sticker_pack_publisher_website", "sticker_pack_privacy_policy_website",
            "sticker_pack_license_agreement_website", "image_data_version", "whatsapp_will_not_cache_stickers", "animated_sticker_pack",
        )
        val STICKER_COLUMNS = arrayOf("sticker_file_name", "sticker_emoji", "sticker_accessibility_text", "sticker_sound_file_name")
    }
}
