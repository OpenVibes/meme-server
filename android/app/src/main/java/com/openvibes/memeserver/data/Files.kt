package com.openvibes.memeserver.data

import android.content.ComponentName
import android.content.ContentValues
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Environment
import android.provider.MediaStore
import androidx.core.content.FileProvider
import com.openvibes.memeserver.BuildConfig
import com.openvibes.memeserver.Graph
import com.openvibes.memeserver.ShareActivity
import com.openvibes.memeserver.logic.ShareTarget
import java.io.File
import java.io.IOException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

/** Finished files: fetched once, then handed to other apps or the gallery. */
object Files {
    private fun shareDir(context: Context) = File(context.cacheDir, "share").apply { mkdirs() }

    /** A made-up name can't leave the folder. */
    private fun safe(name: String) = name.replace(Regex("[^\\w. -]"), "-").trim('.', ' ').ifEmpty { "meme" }

    suspend fun fetch(graph: Graph, version: Version): File {
        val file = File(shareDir(graph.context), "${version.id}/${safe(version.saveName)}")
        if (!file.exists()) graph.ask { it.downloadVersion(version.id, file) }
        return file
    }

    /** The meme's whole page as one file, for someone who can't reach the server. */
    suspend fun fetchPage(graph: Graph, meme: Meme): File {
        val file = File(shareDir(graph.context), "${meme.id}/${safe(meme.slug.ifEmpty { meme.id })}.html")
        file.delete()
        graph.ask { it.downloadPage(meme.id, file) }
        return file
    }

    fun uri(context: Context, file: File): Uri = FileProvider.getUriForFile(context, BuildConfig.APPLICATION_ID + ".files", file)

    /** Opens [target] with the file when it is installed, the system's own sheet otherwise. True = went straight to the app. */
    fun share(context: Context, files: List<File>, mime: String, target: ShareTarget? = null): Boolean {
        val uris = files.map { uri(context, it) }
        val send = Intent(if (uris.size == 1) Intent.ACTION_SEND else Intent.ACTION_SEND_MULTIPLE).setType(mime).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        if (uris.size == 1) send.putExtra(Intent.EXTRA_STREAM, uris[0]) else send.putParcelableArrayListExtra(Intent.EXTRA_STREAM, ArrayList(uris))
        send.clipData = android.content.ClipData.newUri(context.contentResolver, "meme", uris[0]).apply { uris.drop(1).forEach { addItem(android.content.ClipData.Item(it)) } }
        for (pkg in target?.packages.orEmpty()) {
            val intent = intentFor(context, send, target!!, pkg, uris[0], mime) ?: continue
            if (runCatching { context.startActivity(intent) }.isSuccess) return true
        }
        context.startActivity(chooser(context, send))
        return false
    }

    /**
     * Instagram offers feed, story and messages as separate doors for the same share. The story door is picked by name; without
     * one, its older "add to story" action is tried.
     */
    private fun intentFor(context: Context, send: Intent, target: ShareTarget, pkg: String, uri: Uri, mime: String): Intent? {
        val aimed = Intent(send).setPackage(pkg)
        val doors = context.packageManager.queryIntentActivities(aimed, 0).map { it.activityInfo }.filter { it.exported }
        if (target.story) {
            doors.firstOrNull { "story" in it.name.lowercase() }?.let { return aimed.setClassName(it.packageName, it.name) }
            val story = Intent("com.instagram.share.ADD_TO_STORY").setDataAndType(uri, mime).setPackage(pkg).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                .putExtra("source_application", context.packageName)
            if (context.packageManager.resolveActivity(story, 0) != null) return story
        }
        val feed = if (pkg == "com.instagram.android") doors.firstOrNull { it.name.endsWith(".ShareHandlerActivity") } else null
        return when {
            feed != null -> aimed.setClassName(feed.packageName, feed.name)
            doors.isNotEmpty() -> aimed
            else -> null
        }
    }

    fun installed(context: Context, target: ShareTarget?): Boolean =
        target?.packages.orEmpty().any { pkg -> runCatching { context.packageManager.getPackageInfo(pkg, 0) }.isSuccess }

    /** Puts a copy into Pictures/Meme Server or Movies/Meme Server. */
    suspend fun saveToGallery(context: Context, file: File, mime: String) = withContext(Dispatchers.IO) {
        val video = mime.startsWith("video/")
        val table = if (video) MediaStore.Video.Media.getContentUri(MediaStore.VOLUME_EXTERNAL_PRIMARY) else MediaStore.Images.Media.getContentUri(MediaStore.VOLUME_EXTERNAL_PRIMARY)
        val values = ContentValues().apply {
            put(MediaStore.MediaColumns.DISPLAY_NAME, file.name)
            put(MediaStore.MediaColumns.MIME_TYPE, mime)
            put(MediaStore.MediaColumns.RELATIVE_PATH, (if (video) Environment.DIRECTORY_MOVIES else Environment.DIRECTORY_PICTURES) + "/Meme Server")
            put(MediaStore.MediaColumns.IS_PENDING, 1)
        }
        val resolver = context.contentResolver
        val row = resolver.insert(table, values) ?: throw IOException("The gallery didn't take it.")
        try {
            (resolver.openOutputStream(row) ?: throw IOException("The gallery didn't take it.")).use { out -> file.inputStream().use { it.copyTo(out) } }
            resolver.update(row, ContentValues().apply { put(MediaStore.MediaColumns.IS_PENDING, 0) }, null, null)
        } catch (e: IOException) {
            resolver.delete(row, null, null)
            throw e
        }
        Unit
    }

    /** Keeps the folder from growing: files other apps have long finished reading. */
    /** The system's sheet, without this app in it: sending a meme to where it already is helps no one. */
    fun chooser(context: Context, send: Intent): Intent = Intent.createChooser(send, null)
        .putExtra(Intent.EXTRA_EXCLUDE_COMPONENTS, arrayOf(ComponentName(context, ShareActivity::class.java)))

    fun tidy(context: Context) {
        val old = System.currentTimeMillis() - 2 * 24 * 3600_000L
        shareDir(context).walkBottomUp().filter { it.isFile && it.lastModified() < old }.forEach { it.delete() }
    }
}
