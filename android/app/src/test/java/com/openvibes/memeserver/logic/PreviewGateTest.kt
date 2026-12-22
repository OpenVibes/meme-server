package com.openvibes.memeserver.logic

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class PreviewGateTest {
    @Test fun `asks at once, then every 120 ms at most`() {
        val gate = PreviewGate()
        assertEquals(0, gate.waitMs(0))
        gate.ask(1_000)
        assertEquals(120, gate.waitMs(1_000))
        assertEquals(20, gate.waitMs(1_100))
        assertEquals(0, gate.waitMs(1_500))
    }

    @Test fun `an answer older than the picture on screen is dropped`() {
        val gate = PreviewGate()
        val first = gate.ask(0)
        val second = gate.ask(120)
        val third = gate.ask(240)
        assertTrue(gate.accept(second))
        assertFalse("the first answer came late", gate.accept(first))
        assertFalse(gate.settled)
        assertTrue(gate.accept(third))
        assertTrue(gate.settled)
        assertFalse(gate.accept(third))
    }

    @Test fun `answers in order all show`() {
        val gate = PreviewGate()
        val tickets = (0..4).map { gate.ask(it * 120L) }
        assertTrue(tickets.all { gate.accept(it) })
    }

    @Test fun `nothing asked before a reset shows after it`() {
        val gate = PreviewGate()
        val old = gate.ask(0)
        gate.dropAll()
        assertFalse(gate.accept(old))
        assertTrue(gate.accept(gate.ask(120)))
    }
}
