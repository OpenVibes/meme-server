package com.openvibes.memeserver.logic

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class UploadQueueTest {
    private class Memory : QueueStore {
        var text: String? = null
        override fun load() = text
        override fun save(text: String) { this.text = text }
    }

    private var clock = 1_000L
    private val store = Memory()
    private fun queue() = UploadQueue(store) { clock }

    @Test fun `files go in the order they came, one runner each`() {
        val q = queue()
        q.add(UploadItem("a", path = "/a"))
        clock++
        q.add(UploadItem("b", path = "/b"))
        assertEquals("a", q.claimNext()?.id)
        assertEquals("b", q.claimNext()?.id)
        assertNull(q.claimNext())
    }

    @Test fun `offline waits longer each time and then goes through`() {
        val q = queue()
        q.add(UploadItem("a"))
        listOf(5_000L, 15_000L, 45_000L).forEach { pause ->
            val item = q.claimNext()!!
            q.failed(item.id, "Can't reach the server.", retry = true)
            assertNull(q.claimNext())
            assertEquals(clock + pause, q.nextWakeAt())
            clock += pause
        }
        q.succeeded(q.claimNext()!!.id, "mem_1")
        assertEquals(UploadItem.State.DONE, q.all().single().state)
        assertNull(q.nextWakeAt())
        assertEquals(15 * 60_000L, UploadQueue.backoffMs(40))
    }

    @Test fun `a refused file stops until the person says so`() {
        val q = queue()
        q.add(UploadItem("a"))
        q.failed(q.claimNext()!!.id, "That file is larger than the server accepts.", retry = false)
        q.retryNow()
        assertEquals("trying everything again leaves refused files alone", UploadItem.State.FAILED, q.all().single().state)
        q.retryNow("a")
        assertEquals("a", q.claimNext()?.id)
    }

    @Test fun `the queue outlives the app, also in the middle of an upload`() {
        queue().apply { add(UploadItem("a", path = "/a", friendName = "Maya", note = "2 am")); claimNext() }
        val next = queue()
        assertNull(next.claimNext())
        next.recoverInterrupted()
        val item = next.claimNext()!!
        assertEquals("Maya", item.friendName)
        assertEquals("2 am", item.note)
    }

    @Test fun `the same meme twice is not a failure`() {
        val q = queue()
        q.add(UploadItem("a"))
        q.succeeded(q.claimNext()!!.id, "mem_9", alreadyThere = true)
        assertEquals(UploadItem.State.ALREADY_THERE, q.all().single().state)
        assertEquals("mem_9", q.all().single().memeId)
        q.clearFinished()
        assertTrue(q.all().isEmpty())
    }

    @Test fun `what is worth trying again`() {
        listOf(0, 401, 429, 500, 503).forEach { assertTrue("$it", UploadQueue.worthRetrying(it)) }
        listOf(400, 403, 409, 413, 415, 422).forEach { assertFalse("$it", UploadQueue.worthRetrying(it)) }
    }

    @Test fun `a damaged file on disk starts an empty queue`() {
        store.text = "[{\"id\":"
        assertTrue(queue().all().isEmpty())
    }
}
