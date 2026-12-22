package com.openvibes.memeserver.data

import com.openvibes.memeserver.Graph
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

/** A job as the tray shows it. [what] names the result ("GIF"); [mine] = started on this phone. */
data class TrayJob(val job: Job, val what: String, val mine: Boolean)

/** Follows the server's jobs: the ones started here for certain (long poll), the others through the event stream. */
class Jobs(private val graph: Graph) {
    private val _all = MutableStateFlow<Map<String, TrayJob>>(emptyMap())
    val all: StateFlow<Map<String, TrayJob>> = _all

    /** Starts following a job this phone asked for. */
    fun track(job: Job, what: String, memeId: String): Job {
        _all.update { it + (job.id to TrayJob(job, what, mine = true)) }
        graph.store.rememberJob(OwnJob(job.id, memeId, what))
        follow(job.id)
        return job
    }

    /** Picks up jobs from before the app was killed. */
    fun resume() = graph.store.ownJobs().forEach { own ->
        if (own.id !in _all.value) {
            _all.update { it + (own.id to TrayJob(Job(own.id, memeId = own.memeId, state = "running"), own.what, mine = true)) }
            follow(own.id)
        }
    }

    private fun follow(id: String) = graph.scope.launch {
        var pause = 1_000L
        while (_all.value[id]?.job?.finished == false) {
            val api = graph.api ?: return@launch
            try {
                seen(api.job(id, wait = 25))
                pause = 1_000L
                delay(250)
            } catch (e: ApiError) {
                if (e.status == 404) return@launch dismiss(id)
                delay(pause)
                pause = (pause * 2).coerceAtMost(15_000)
            }
        }
    }

    /** News about a job from anywhere. Finished jobs of others leave by themselves. */
    fun seen(job: Job) {
        val known = _all.value[job.id]
        if (known?.job?.finished == true) return
        if (known == null && job.finished) return
        _all.update { it + (job.id to TrayJob(job, known?.what ?: whatOf(job.kind), known?.mine == true)) }
        if (!job.finished) return
        if (graph.inFront || known?.mine != true) graph.store.forgetJob(job.id)
        job.memeId?.let { graph.refreshMeme(it) }
        graph.scope.launch {
            delay(if (job.state == "failed") 20_000 else 6_000)
            _all.update { it - job.id }     // not forgotten: if nobody was looking, the worker still has to say so
        }
    }

    fun dismiss(id: String) {
        graph.store.forgetJob(id)
        _all.update { it - id }
    }

    fun cancel(id: String) = graph.act { api ->
        api.cancelJob(id)
        dismiss(id)
    }

    /** Waits until the job is over; throws with the server's reason when it failed. */
    suspend fun await(id: String, onProgress: (Job) -> Unit = {}): Job {
        var last: Job? = null
        _all.first { map ->
            map[id]?.job?.let { if (it != last) { last = it; onProgress(it) } }
            map[id] == null || map[id]!!.job.finished
        }
        val job = last ?: throw ApiError(-1, "The job is gone.")
        if (job.state == "failed") throw ApiError(-1, job.error ?: "That didn't work.")
        if (job.state != "done") throw ApiError(-1, "Stopped.")
        return job
    }

    fun clear() { _all.value = emptyMap() }

    companion object {
        fun whatOf(kind: String) = when (kind) {
            "read" -> "description"
            "render", "serve" -> "meme"
            "cutout" -> "cutout"
            "upscale" -> "bigger picture"
            "erase" -> "clean picture"
            "clip" -> "clip"
            "background" -> "background"
            "captions" -> "ideas"
            "words" -> "list of words"
            else -> "job"
        }
    }
}
