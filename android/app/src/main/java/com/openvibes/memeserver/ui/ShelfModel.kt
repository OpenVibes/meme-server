package com.openvibes.memeserver.ui

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.openvibes.memeserver.Graph
import com.openvibes.memeserver.data.ApiError
import com.openvibes.memeserver.data.Home
import com.openvibes.memeserver.data.Meme
import com.openvibes.memeserver.data.MemePage
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.drop
import kotlinx.coroutines.launch
import kotlinx.serialization.json.put

data class ShelfFilter(
    val q: String = "", val friend: String? = null, val kind: String? = null, val favourite: Boolean = false, val tag: String? = null, val sort: String = "new",
) {
    /** How many choices the filter sheet has switched on. */
    val extras get() = listOf(kind != null, favourite, tag != null, sort != "new").count { it }
}

/** A shelf of memes: everyone's, or one friend's when [friendId] is set. */
class ShelfModel(private val graph: Graph, private val friendId: String? = null) : ViewModel() {
    var filter by mutableStateOf(ShelfFilter(friend = friendId))
        private set
    private val ids = mutableStateListOf<String>()
    val memes: List<Meme> get() = ids.mapNotNull { graph.memes[it] }
    var total by mutableStateOf(0)
        private set
    var loading by mutableStateOf(false)
        private set
    var refreshing by mutableStateOf(false)
        private set

    /** Set when there is nothing to show and a reason for it. */
    var problem by mutableStateOf<String?>(null)
        private set

    /** The server has answered at least once, so an empty shelf really is empty. */
    var answered by mutableStateOf(false)
        private set
    var today by mutableStateOf<Meme?>(null)
        private set
    private var cursor: String? = null
    private var work: Job? = null
    private val name get() = if (friendId == null) "shelf" else "shelf-$friendId"
    private val plain get() = filter == ShelfFilter(friend = friendId)

    init {
        graph.store.kept(name, MemePage.serializer())?.let { show(it, fresh = false) }
        load()
        viewModelScope.launch { graph.memes.shelfChanged.collect { load(quiet = true) } }
        viewModelScope.launch { graph.session.drop(1).collect { startOver(signedIn = it != null) } }
    }

    /** Another session may be another account or another server: nothing of the old shelf counts any more. */
    private fun startOver(signedIn: Boolean) {
        work?.cancel()
        ids.clear()
        total = 0
        today = null
        cursor = null
        problem = null
        answered = false
        filter = ShelfFilter(friend = friendId)
        if (signedIn) load()
    }

    fun change(next: ShelfFilter) {
        if (next == filter) return
        val typed = next.q != filter.q
        filter = next
        load(wait = if (typed) 250 else 0)
    }

    fun refresh() {
        refreshing = true
        load(quiet = true)
        viewModelScope.launch { graph.refreshFriends() }
    }

    private fun load(quiet: Boolean = false, wait: Long = 0) {
        work?.cancel()
        work = viewModelScope.launch {
            delay(wait)
            if (!quiet) loading = true
            try {
                val page = ask(null)
                show(page, fresh = true)
                if (plain) graph.store.keep(name, MemePage.serializer(), page)
                problem = null
            } catch (e: ApiError) {
                problem = e.message
            } finally {
                loading = false
                refreshing = false
            }
            if (friendId == null && plain) graph.quietly { api -> home(api.home()) }
        }
    }

    fun more() {
        val from = cursor ?: return
        if (loading || work?.isActive == true) return
        work = viewModelScope.launch {
            try {
                val page = ask(from)
                graph.memes.put(page.memes)
                ids += page.memes.map { it.id }.filterNot { it in ids }
                cursor = page.cursor
            } catch (_: ApiError) {
                // The list keeps what it has; scrolling again asks again.
            }
        }
    }

    private suspend fun ask(from: String?): MemePage = with(filter) {
        graph.ask { it.memes(q.trim(), friend, tag, kind, favourite, sort, cursor = from) }
    }

    private fun show(page: MemePage, fresh: Boolean) {
        graph.memes.put(page.memes)
        ids.clear()
        ids += page.memes.map { it.id }
        cursor = page.cursor
        total = page.total
        if (fresh) answered = true
    }

    private fun home(home: Home) {
        today = home.today?.also { graph.memes.put(it) }
        home.running.forEach(graph.jobs::seen)
    }
}
