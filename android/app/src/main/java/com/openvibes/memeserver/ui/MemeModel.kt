package com.openvibes.memeserver.ui

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.runtime.snapshotFlow
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.openvibes.memeserver.Graph
import com.openvibes.memeserver.data.ApiError
import com.openvibes.memeserver.data.Meme
import com.openvibes.memeserver.data.Version
import kotlinx.coroutines.launch
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonObjectBuilder
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put

class MemeModel(private val graph: Graph, val id: String) : ViewModel() {
    val meme: Meme? get() = graph.memes[id]
    var versions by mutableStateOf(meme?.latestVersions.orEmpty())
        private set
    var more by mutableStateOf<List<String>>(emptyList())
        private set
    var problem by mutableStateOf<String?>(null)
        private set
    var busy by mutableStateOf<String?>(null)
        private set

    init {
        load()
        // A finished job shows up as a changed meme; its versions are then one step behind.
        viewModelScope.launch { androidx.compose.runtime.snapshotFlow { meme?.versionsCount to meme?.updatedAt }.collect { loadVersions() } }
    }

    fun load() = viewModelScope.launch {
        try {
            val fresh = graph.ask { it.meme(id) }
            graph.memes.put(fresh)
            problem = null
            loadVersions()
            val friend = fresh.friend ?: return@launch
            graph.quietly { api ->
                val page = api.memes(friend = friend.id, limit = 13)
                graph.memes.put(page.memes)
                more = page.memes.map { it.id }.filter { it != id }.take(12)
            }
        } catch (e: ApiError) {
            problem = e.message
        }
    }

    private suspend fun loadVersions() = graph.quietly { versions = it.versions(id) }

    fun toggleFavourite() {
        val now = meme ?: return
        graph.memes.put(now.copy(favourite = !now.favourite))
        graph.act { api ->
            try { graph.memes.put(api.updateMeme(id, buildJsonObject { put("favourite", !now.favourite) })) } catch (e: ApiError) { graph.memes.put(now); throw e }
        }
    }

    fun edit(body: JsonObjectBuilder.() -> Unit, done: () -> Unit) = save(buildJsonObject(body), done)

    private fun save(body: JsonObject, done: () -> Unit) = viewModelScope.launch {
        busy = "edit"
        try {
            graph.memes.put(graph.ask { it.updateMeme(id, body) })
            graph.refreshFriends()
            done()
        } catch (e: ApiError) {
            graph.say(e.message.orEmpty())
        } finally {
            busy = null
        }
    }

    fun readAgain() = graph.act { api ->
        graph.jobs.track(api.readAgain(id), "description", id)
    }

    /** The share link, made when there is none yet. */
    fun link(use: (String) -> Unit) = viewModelScope.launch {
        busy = "link"
        try {
            val url = meme?.link?.url ?: graph.ask { it.makeLink(id) }.url.also { graph.refreshMeme(id) }
            use(url)
        } catch (e: ApiError) {
            graph.say(e.message.orEmpty())
        } finally {
            busy = null
        }
    }

    fun unlink() = graph.act { api ->
        api.removeLink(id)
        meme?.let { graph.memes.put(it.copy(link = null)) }
        graph.say("The link no longer works.")
    }

    /** Runs something that fetches a file first, and says so when it can't. */
    fun fetching(name: String, f: suspend () -> Unit) = viewModelScope.launch {
        busy = name
        try { f() } catch (e: java.io.IOException) { graph.say(e.message ?: "That didn't work.") } finally { busy = null }
    }

    fun delete() {
        val gone = meme ?: return
        graph.act { api ->
            api.deleteMeme(id)
            graph.memes.remove(id)
            graph.say("${gone.name} is in the trash.", "Undo") {
                graph.act { it.restoreMeme(id); graph.memes.put(it.meme(id)); graph.memes.shelfChanged.tryEmit(Unit) }
            }
        }
    }

    fun deleteVersion(version: Version) = graph.act { api ->
        api.deleteVersion(version.id)
        versions = versions.filterNot { it.id == version.id }
        graph.refreshMeme(id)
        graph.say("That version is in the trash.", "Undo") { graph.act { it.restoreVersion(version.id); graph.refreshMeme(id); versions = it.versions(id) } }
    }

    fun renameVersion(version: Version, name: String) = graph.act { api ->
        val named = api.renameVersion(version.id, name)
        versions = versions.map { if (it.id == named.id) named else it }
    }
}
