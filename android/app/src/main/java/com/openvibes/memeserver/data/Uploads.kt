package com.openvibes.memeserver.data

import android.content.Context
import android.net.Uri
import android.provider.OpenableColumns
import android.webkit.MimeTypeMap
import com.openvibes.memeserver.Graph
import com.openvibes.memeserver.logic.QueueStore
import com.openvibes.memeserver.logic.UploadItem
import com.openvibes.memeserver.logic.UploadQueue
import com.openvibes.memeserver.work.UploadWorker
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.withContext
import java.io.File
import java.io.IOException
import java.util.UUID

/** A shared file, already copied to the phone's own storage. */
data class LocalFile(val file: File, val name: String, val mime: String)

/** The upload queue on disk plus the worker that empties it. */
class Uploads(private val graph: Graph) {
    private val context: Context = graph.context
    private val dir = File(context.filesDir, "uploads").apply { mkdirs() }
    private val queue = UploadQueue(object : QueueStore {
        private val file = File(dir, "queue.json")
        override fun load() = Store.read(file)
        override fun save(text: String) = Store.write(file, text)
    }).apply { recoverInterrupted() }

    private val _items = MutableStateFlow(queue.all())
    val items: StateFlow<List<UploadItem>> = _items

    /** Copies right away: the link into the other app dies with its window. */
    suspend fun copy(uri: Uri): LocalFile = withContext(Dispatchers.IO) {
        val resolver = context.contentResolver
        val mime = resolver.getType(uri) ?: MimeTypeMap.getSingleton().getMimeTypeFromExtension(uri.lastPathSegment.orEmpty().substringAfterLast('.', "").lowercase()) ?: "application/octet-stream"
        var name = runCatching {
            resolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use { c -> if (c.moveToFirst()) c.getString(0) else null }
        }.getOrNull() ?: uri.lastPathSegment?.substringAfterLast('/') ?: "meme"
        if ('.' !in name) MimeTypeMap.getSingleton().getExtensionFromMimeType(mime)?.let { name += ".$it" }
        val copy = File(dir, UUID.randomUUID().toString())
        try {
            (resolver.openInputStream(uri) ?: throw IOException("empty")).use { input -> copy.outputStream().use { input.copyTo(it) } }
        } catch (e: Exception) {
            copy.delete()
            if (e is CancellationException) throw e
            throw IOException("Couldn't read that file. Try sharing it again.")
        }
        LocalFile(copy, name, mime)
    }

    fun add(files: List<LocalFile>, link: String?, fields: AddFields) {
        val blank = UploadItem(
            id = "", friendName = fields.friendName, source = fields.source, note = fields.note, cameOn = fields.cameOn,
            title = if (files.size + (if (link != null) 1 else 0) == 1) fields.title else "",
        )
        files.forEach { queue.add(blank.copy(id = UUID.randomUUID().toString(), path = it.file.path, fileName = it.name, mime = it.mime)) }
        if (link != null) queue.add(blank.copy(id = UUID.randomUUID().toString(), link = link))
        if (fields.friendName.isNotBlank()) graph.store.lastFriend = fields.friendName
        changed()
        UploadWorker.now(context)
    }

    fun retry(id: String? = null) {
        queue.retryNow(id)
        changed()
        if (queue.nextWakeAt() != null) UploadWorker.now(context)
    }

    fun remove(id: String) {
        queue.all().firstOrNull { it.id == id }?.path?.let { File(it).delete() }
        queue.remove(id)
        changed()
    }

    fun clearFinished() {
        queue.clearFinished()
        changed()
    }

    /** Sends everything that is due. Returns when the next paused item is, or null when nothing waits. */
    suspend fun run(): Long? {
        while (true) {
            val api = graph.api ?: return null
            val item = queue.claimNext() ?: break
            changed()
            send(api, item)
            changed()
        }
        return queue.nextWakeAt()
    }

    private suspend fun send(api: Api, item: UploadItem) {
        val fields = AddFields(item.title, item.note, item.friendName, item.source, item.cameOn)
        try {
            val meme = if (item.link != null) api.addUrl(item.link, fields) else {
                val file = File(item.path!!)
                if (!file.exists()) return queue.failed(item.id, "The file is gone. Share it again.", retry = false)
                api.addFile(file, item.fileName, item.mime, fields)
            }
            queue.succeeded(item.id, meme.id)
            graph.memes.put(meme)
            graph.memes.shelfChanged.tryEmit(Unit)
            item.path?.let { File(it).delete() }
        } catch (e: ApiError) {
            if (e.status == 409 && e.memeId != null) {
                queue.succeeded(item.id, e.memeId, alreadyThere = true)
                item.path?.let { File(it).delete() }
            } else {
                queue.failed(item.id, e.message.orEmpty(), e.worthRetrying)
            }
        } catch (e: CancellationException) {
            queue.failed(item.id, Api.OFFLINE, retry = true)
            throw e
        }
    }

    private fun changed() { _items.value = queue.all() }
}
