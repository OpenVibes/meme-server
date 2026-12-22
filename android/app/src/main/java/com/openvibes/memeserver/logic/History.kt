package com.openvibes.memeserver.logic

/** Undo and redo over whole states. Small enough here: a recipe is a few hundred bytes. */
data class History<T>(val now: T, private val past: List<T> = emptyList(), private val future: List<T> = emptyList()) {
    val canUndo get() = past.isNotEmpty()
    val canRedo get() = future.isNotEmpty()

    fun push(next: T): History<T> = if (next == now) this else History(next, (past + now).takeLast(LIMIT))

    fun undo(): History<T> = if (past.isEmpty()) this else History(past.last(), past.dropLast(1), listOf(now) + future)

    fun redo(): History<T> = if (future.isEmpty()) this else History(future.first(), past + now, future.drop(1))

    /** Slips a state in underneath everything, so the last undo leads to it. */
    fun over(first: T): History<T> = if (first == (past.firstOrNull() ?: now)) this else copy(past = listOf(first) + past)

    private companion object { const val LIMIT = 80 }
}
