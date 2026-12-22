package com.openvibes.memeserver.ui

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.openvibes.memeserver.Graph
import com.openvibes.memeserver.data.ApiError
import com.openvibes.memeserver.data.Job
import com.openvibes.memeserver.data.Meme
import com.openvibes.memeserver.data.Version
import com.openvibes.memeserver.logic.Recipe
import java.io.IOException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.put

/** What gets served: the meme as it came, the unfinished recipe on this phone, or a finished version. */
sealed interface Source {
    val key: String

    data object AsItCame : Source { override val key = "original" }
    data class Draft(val recipe: Recipe) : Source { override val key = "draft" }
    data class Made(val version: Version) : Source { override val key = version.id }
}

class ServeModel(val graph: Graph, val memeId: String, versionId: String?, fromStudio: Boolean) : ViewModel() {
    val meme: Meme? get() = graph.memes[memeId]
    var sources by mutableStateOf<List<Source>>(listOf(Source.AsItCame))
        private set
    var source by mutableStateOf<Source>(Source.AsItCame)
        private set
    var ticked by mutableStateOf(graph.store.lastPlatforms)
        private set
    var job by mutableStateOf<Job?>(null)
        private set
    var served by mutableStateOf<List<Version>>(emptyList())
        private set
    var problem by mutableStateOf<String?>(null)
        private set
    var busy by mutableStateOf<String?>(null)
        private set

    init {
        viewModelScope.launch {
            val draft = withContext(Dispatchers.IO) { graph.drafts.load(memeId) }?.let { Source.Draft(it) }
            sources = listOfNotNull(Source.AsItCame, draft)
            if (fromStudio && draft != null) source = draft
            if (meme == null) graph.quietly { graph.memes.put(it.meme(memeId)) }
            graph.quietly { api ->
                // A version made for one app is a poor start for the others, so those with a recipe of their own come first.
                val made = api.versions(memeId).map { Source.Made(it) }
                sources = listOfNotNull(Source.AsItCame, draft) + made
                if (versionId != null) made.firstOrNull { it.version.id == versionId }?.let { source = it }
            }
            if (graph.catalogue.value.platforms.isEmpty()) graph.refreshCatalogue()
        }
    }

    /** The recipe the small previews are drawn from; null for a version whose recipe is gone. */
    val recipe: Recipe? get() = when (val s = source) {
        Source.AsItCame -> PLAIN
        is Source.Draft -> s.recipe
        is Source.Made -> s.version.recipe
    }

    /** Width over height of what is being served, for the platforms that leave the shape alone. */
    val aspect: Float get() {
        val size = recipe?.size
        val platform = graph.catalogue.value.platform(size?.platform)
        return when {
            size?.width != null && size.height != null -> size.width.toFloat() / size.height
            platform?.width != null && platform.height != null -> platform.width.toFloat() / platform.height
            else -> (source as? Source.Made)?.version?.aspect ?: meme?.aspect ?: 1f
        }
    }

    fun use(s: Source) { source = s }

    fun toggle(id: String) { ticked = if (id in ticked) ticked - id else ticked + id }

    /** Only what this server knows: a platform may be gone since last time. */
    val picked: List<String> get() = graph.catalogue.value.platforms.map { it.id }.filter { it in ticked }

    fun serve() {
        if (job != null || picked.isEmpty()) return
        val platforms = picked
        graph.store.lastPlatforms = platforms.toSet()
        problem = null
        viewModelScope.launch {
            try {
                val s = source
                val large = largeFor(platforms)
                val started = graph.ask { api ->
                    when {
                        large != null -> api.serve(memeId, large, null, platforms)
                        s is Source.Draft -> api.serve(memeId, s.recipe, null, platforms)
                        s is Source.Made -> api.serve(memeId, null, s.version.id, platforms)
                        else -> api.serve(memeId, PLAIN, null, platforms)
                    }
                }
                job = started
                graph.jobs.track(started, "meme", memeId)
                val done = graph.jobs.await(started.id) { job = it }
                val made = graph.ask { it.versions(memeId) }
                served = done.result.versionIds.mapNotNull { id -> made.firstOrNull { it.id == id } }.sortedBy { platforms.indexOf(it.platform) }
                graph.jobs.dismiss(started.id)
                if (served.isEmpty()) problem = "The server finished without a file."
            } catch (e: ApiError) {
                problem = e.message
            } finally {
                job = null
            }
        }
    }

    /** The recipe on a larger canvas, when it was made for a small place and also goes to one without a size of its own. */
    private fun largeFor(platforms: List<String>): Recipe? {
        val catalogue = graph.catalogue.value
        val made = recipe ?: return null
        val own = catalogue.platform(made.size.platform) ?: return null
        if (own.width == null || own.height == null || platforms.all { catalogue.platform(it)?.width != null }) return null
        return made.enlarged(own.width, own.height).takeIf { it != made }
    }

    fun again() { served = emptyList() }

    fun fetching(name: String, f: suspend () -> Unit) {
        if (busy != null) return
        viewModelScope.launch {
            busy = name
            try { f() } catch (e: IOException) { graph.say(e.message ?: "That didn't work.") } finally { busy = null }
        }
    }

    private companion object { val PLAIN = Recipe.plain() }
}
