package com.openvibes.memeserver.logic

import com.openvibes.memeserver.data.MemeJson
import kotlinx.serialization.Serializable
import kotlinx.serialization.builtins.ListSerializer

/** One shared file (or link) on its way to the server. A file is the phone's own copy, so the app it came from can go. */
@Serializable
data class UploadItem(
    val id: String,
    val path: String? = null,
    val link: String? = null,
    val fileName: String = "",
    val mime: String = "",
    val friendName: String = "",
    val source: String = "",
    val note: String = "",
    val title: String = "",
    val cameOn: String = "",
    val state: State = State.WAITING,
    val attempts: Int = 0,
    val nextAt: Long = 0,
    val error: String? = null,
    val memeId: String? = null,
    val createdAt: Long = 0,
) {
    enum class State { WAITING, UPLOADING, DONE, ALREADY_THERE, FAILED }

    val open get() = state == State.WAITING || state == State.UPLOADING
}

/** Where the queue keeps its text between runs. */
interface QueueStore {
    fun load(): String?
    fun save(text: String)
}

/**
 * Upload queue. A failure worth repeating waits a little longer each time (5 s, 15 s, 45 s … 15 min); one that
 * isn't (wrong kind of file, too big, file gone) stops as FAILED until the person retries or removes it.
 */
class UploadQueue(private val store: QueueStore, private val now: () -> Long = System::currentTimeMillis) {
    private var items: List<UploadItem> = parse(store.load())

    @Synchronized fun all(): List<UploadItem> = items

    @Synchronized
    fun add(item: UploadItem): UploadItem {
        val fresh = item.copy(state = UploadItem.State.WAITING, attempts = 0, nextAt = now(), createdAt = now(), error = null)
        update { it + fresh }
        return fresh
    }

    /** Takes the oldest item that is due and marks it in flight, so two runners never send the same file. */
    @Synchronized
    fun claimNext(): UploadItem? {
        val item = items.filter { it.state == UploadItem.State.WAITING && it.nextAt <= now() }.minByOrNull { it.createdAt } ?: return null
        change(item.id) { it.copy(state = UploadItem.State.UPLOADING) }
        return items.first { it.id == item.id }
    }

    /** When the next paused item is due, or null when nothing waits. */
    @Synchronized fun nextWakeAt(): Long? = items.filter { it.state == UploadItem.State.WAITING }.minOfOrNull { it.nextAt }

    @Synchronized
    fun succeeded(id: String, memeId: String, alreadyThere: Boolean = false) {
        change(id) { it.copy(state = if (alreadyThere) UploadItem.State.ALREADY_THERE else UploadItem.State.DONE, memeId = memeId, error = null) }
        val finished = items.filter { it.state == UploadItem.State.DONE || it.state == UploadItem.State.ALREADY_THERE }.sortedByDescending { it.createdAt }
        if (finished.size > KEEP_FINISHED) update { list -> list - finished.drop(KEEP_FINISHED).toSet() }
    }

    @Synchronized
    fun failed(id: String, message: String, retry: Boolean) = change(id) {
        val tries = it.attempts + 1
        if (retry) it.copy(state = UploadItem.State.WAITING, attempts = tries, error = message, nextAt = now() + backoffMs(tries))
        else it.copy(state = UploadItem.State.FAILED, attempts = tries, error = message)
    }

    /** "Try now", and also what happens when the network or the sign-in comes back. */
    @Synchronized
    fun retryNow(id: String? = null) = update { list ->
        list.map {
            val wanted = if (id == null) it.state == UploadItem.State.WAITING else it.id == id && it.state != UploadItem.State.UPLOADING
            if (wanted) it.copy(state = UploadItem.State.WAITING, nextAt = now(), error = null) else it
        }
    }

    @Synchronized fun remove(id: String) = update { list -> list.filterNot { it.id == id } }

    @Synchronized fun clearFinished() = update { list -> list.filter { it.open || it.state == UploadItem.State.FAILED } }

    /** The app was killed in the middle of an upload: put it back in line. */
    @Synchronized
    fun recoverInterrupted() {
        if (items.any { it.state == UploadItem.State.UPLOADING }) update { list ->
            list.map { if (it.state == UploadItem.State.UPLOADING) it.copy(state = UploadItem.State.WAITING, nextAt = now()) else it }
        }
    }

    private fun change(id: String, f: (UploadItem) -> UploadItem) = update { list -> list.map { if (it.id == id) f(it) else it } }

    private fun update(f: (List<UploadItem>) -> List<UploadItem>) {
        val next = f(items)
        if (next == items) return
        items = next
        store.save(MemeJson.encodeToString(SERIALIZER, items))
    }

    companion object {
        const val KEEP_FINISHED = 20
        private const val FIRST_PAUSE_MS = 5_000L
        private const val MAX_PAUSE_MS = 15 * 60_000L
        private val SERIALIZER = ListSerializer(UploadItem.serializer())

        fun backoffMs(attempts: Int): Long {
            var pause = FIRST_PAUSE_MS
            repeat((attempts - 1).coerceAtLeast(0)) { pause = minOf(pause * 3, MAX_PAUSE_MS) }
            return pause
        }

        /** No answer, signed out, asked too often and server trouble pass by themselves; the rest doesn't. */
        fun worthRetrying(status: Int): Boolean = status == 0 || status == 401 || status == 408 || status == 429 || status >= 500

        private fun parse(text: String?): List<UploadItem> =
            if (text.isNullOrBlank()) emptyList() else runCatching { MemeJson.decodeFromString(SERIALIZER, text) }.getOrDefault(emptyList())
    }
}
