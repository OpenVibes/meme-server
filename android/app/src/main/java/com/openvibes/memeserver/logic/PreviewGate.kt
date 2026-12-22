package com.openvibes.memeserver.logic

/**
 * Decides when to ask the server for a preview and which answers may be shown. At most one question every [gapMs];
 * answers can come back in any order, and one that is older than what is already on screen is dropped.
 * Not thread safe: use it from the main thread.
 */
class PreviewGate(private val gapMs: Long = 120) {
    private var lastAskedAt = Long.MIN_VALUE / 2
    private var lastTicket = 0L
    private var shown = 0L

    /** How long to wait before asking again; 0 = now. */
    fun waitMs(now: Long): Long = (lastAskedAt + gapMs - now).coerceAtLeast(0)

    /** Call right before sending; the ticket goes with the request. */
    fun ask(now: Long): Long {
        lastAskedAt = now
        return ++lastTicket
    }

    /** True if this answer is newer than the picture on screen, which it then replaces. */
    fun accept(ticket: Long): Boolean {
        if (ticket <= shown) return false
        shown = ticket
        return true
    }

    /** Answers to anything asked so far no longer count, for example after leaving the animated preview. */
    fun dropAll() { shown = lastTicket }

    /** Whether the newest question has been answered. */
    val settled: Boolean get() = shown == lastTicket
}
