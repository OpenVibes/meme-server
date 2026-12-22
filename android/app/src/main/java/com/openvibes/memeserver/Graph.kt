package com.openvibes.memeserver

import android.content.Context
import android.net.ConnectivityManager
import android.net.Network
import com.openvibes.memeserver.data.Api
import com.openvibes.memeserver.data.ApiError
import com.openvibes.memeserver.data.Catalogue
import com.openvibes.memeserver.data.Drafts
import com.openvibes.memeserver.data.Friend
import com.openvibes.memeserver.data.Jobs
import com.openvibes.memeserver.data.LiveEvent
import com.openvibes.memeserver.data.Memes
import com.openvibes.memeserver.data.Session
import com.openvibes.memeserver.data.Store
import com.openvibes.memeserver.data.Thumbs
import com.openvibes.memeserver.data.Uploads
import com.openvibes.memeserver.stickers.StickerShelf
import com.openvibes.memeserver.work.JobWorker
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job as Coroutine
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.launch
import kotlinx.coroutines.withTimeoutOrNull
import kotlinx.serialization.builtins.ListSerializer
import kotlinx.serialization.json.put

/** A line at the bottom of the screen, with at most one thing to tap. */
data class Message(val text: String, val action: String? = null, val onAction: () -> Unit = {})

/** Everything that outlives a screen. One per process, made on first use so the sticker provider can have it too. */
class Graph private constructor(val context: Context) {
    val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)
    val store = Store(context)
    val memes = Memes()
    val jobs = Jobs(this)
    val uploads by lazy { Uploads(this) }
    val stickers by lazy { StickerShelf(this) }
    val drafts = Drafts(context)
    val thumbs by lazy { Thumbs(this) }
    val messages = MutableSharedFlow<Message>(extraBufferCapacity = 8)

    private val _session = MutableStateFlow(store.session())
    val session: StateFlow<Session?> = _session

    var api: Api? = _session.value?.let { Api(it.server, it.token) }
        private set

    /** False after a request went unanswered, true again after the next answer. */
    val online = MutableStateFlow(true)

    private val _catalogue = MutableStateFlow(store.kept(CATALOGUE, Catalogue.serializer()) ?: Catalogue())
    val catalogue: StateFlow<Catalogue> = _catalogue

    private val _friends = MutableStateFlow(store.kept(FRIENDS, ListSerializer(Friend.serializer())).orEmpty())
    val friends: StateFlow<List<Friend>> = _friends

    var inFront = false
        private set
    private var live: Coroutine? = null

    // ---- account

    fun signIn(session: Session) {
        store.signIn(session)
        api = Api(session.server, session.token)
        _session.value = session
        online.value = true
        uploads.retry()
        if (inFront) goLive()
    }

    fun signOut(tellServer: Boolean = true) {
        val old = api
        if (tellServer && old != null) scope.launch { runCatching { old.logout() } }
        live?.cancel()
        store.signOut()
        uploads.clearFinished()
        jobs.clear()
        memes.clear()
        _friends.value = emptyList()
        api = null
        _session.value = null
    }

    // ---- while the app is on screen

    fun cameToFront() {
        inFront = true
        JobWorker.cancel(context)
        if (api == null) return
        goLive()
        jobs.resume()
        uploads.retry()
    }

    fun wentAway() {
        inFront = false
        live?.cancel()
        if (store.ownJobs().isNotEmpty()) JobWorker.waitForJobs(context)
    }

    private fun goLive() {
        live?.cancel()
        live = scope.launch {
            launch { refreshCatalogue() }
            launch { refreshFriends() }
            var pause = 2_000L
            var missed = false
            while (true) {
                val api = api ?: return@launch
                try {
                    api.events().collect { event ->
                        pause = 2_000L
                        online.value = true
                        when (event) {
                            LiveEvent.Connected -> if (missed) {
                                missed = false
                                memes.shelfChanged.tryEmit(Unit)
                                launch { refreshFriends() }
                                uploads.retry()
                            }
                            is LiveEvent.JobChanged -> jobs.seen(event.job)
                            is LiveEvent.MemeChanged -> if (event.change == "removed") memes.remove(event.id) else {
                                refreshMeme(event.id)
                                if (event.change == "added") memes.shelfChanged.tryEmit(Unit)
                            }
                        }
                    }
                } catch (e: ApiError) {
                    if (e.signedOut) return@launch signOut(tellServer = false)
                }
                missed = true
                waitForNetwork(pause)
                pause = (pause * 2).coerceAtMost(30_000)
            }
        }
    }

    /** Waits [ms], or less when the phone had no network and gets one back. */
    private suspend fun waitForNetwork(ms: Long) {
        val networks = context.getSystemService(ConnectivityManager::class.java)
        if (networks.activeNetwork != null) return delay(ms)
        val back = CompletableDeferred<Unit>()
        val callback = object : ConnectivityManager.NetworkCallback() {
            override fun onAvailable(network: Network) { back.complete(Unit) }
        }
        networks.registerDefaultNetworkCallback(callback)
        try { withTimeoutOrNull(ms) { back.await() } } finally { networks.unregisterNetworkCallback(callback) }
    }

    suspend fun refreshCatalogue() = quietly { api ->
        api.catalogue().let { _catalogue.value = it; store.keep(CATALOGUE, Catalogue.serializer(), it) }
    }

    suspend fun refreshFriends() = quietly { api ->
        api.friends().let { _friends.value = it; store.keep(FRIENDS, ListSerializer(Friend.serializer()), it) }
    }

    fun refreshMeme(id: String) { scope.launch { quietly { memes.put(it.meme(id)) } } }

    // ---- asking the server

    /** Runs one request and keeps [online] and the sign-in state honest. Errors go to the caller. */
    suspend fun <T> ask(f: suspend (Api) -> T): T {
        val api = api ?: throw ApiError(401, "Sign in first.")
        try {
            return f(api).also { online.value = true }
        } catch (e: ApiError) {
            if (e.offline) online.value = false else online.value = true
            if (e.signedOut && api === this.api) signOut(tellServer = false)
            throw e
        }
    }

    /** For things that may fail without anyone needing to know. */
    suspend fun quietly(f: suspend (Api) -> Unit) { try { ask(f) } catch (_: ApiError) { } }

    /** For buttons: runs in the app's scope, so leaving the screen doesn't stop it, and says what went wrong. */
    fun act(f: suspend (Api) -> Unit): Coroutine = scope.launch {
        try { ask(f) } catch (e: ApiError) { say(e.message.orEmpty()) }
    }

    fun say(text: String, action: String? = null, onAction: () -> Unit = {}) { messages.tryEmit(Message(text, action, onAction)) }

    companion object {
        private const val CATALOGUE = "catalogue"
        private const val FRIENDS = "friends"
        @Volatile private var instance: Graph? = null

        fun of(context: Context): Graph = instance ?: synchronized(this) {
            instance ?: Graph(context.applicationContext).also { instance = it }
        }
    }
}
