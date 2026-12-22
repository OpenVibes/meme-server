package com.openvibes.memeserver.data

import androidx.compose.runtime.mutableStateMapOf
import kotlinx.coroutines.flow.MutableSharedFlow

/** Every meme the app has seen, by id. Screens read from here, so a change on one shows on all of them. */
class Memes {
    private val byId = mutableStateMapOf<String, Meme>()

    /** Ids that came or went, for lists that need to be asked for again. */
    val shelfChanged = MutableSharedFlow<Unit>(extraBufferCapacity = 1)

    operator fun get(id: String): Meme? = byId[id]

    fun put(meme: Meme) { byId[meme.id] = meme }

    fun put(memes: List<Meme>) { byId.putAll(memes.associateBy { it.id }) }

    fun remove(id: String) {
        byId.remove(id)
        shelfChanged.tryEmit(Unit)
    }

    fun clear() = byId.clear()
}
