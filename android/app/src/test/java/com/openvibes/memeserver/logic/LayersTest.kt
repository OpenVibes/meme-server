package com.openvibes.memeserver.logic

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class LayersTest {
    private val recipe = Recipe(layers = listOf(Layer.picture("pic", "original"), Layer.text("t1", "hi", "classic", null, .1), Layer.sticker("s1", "x")))
    private val boxes = parseLayerBoxes("""[{"id":"pic","x":0.5,"y":0.5,"w":1,"h":1,"rotate":0},{"id":"t1","x":0.5,"y":0.1,"w":0.6,"h":0.1,"rotate":0},{"id":"s1","x":0.55,"y":0.12,"w":0.1,"h":0.1,"rotate":0}]""")

    @Test fun `the finger gets the front layer, and the picture last`() {
        assertEquals("s1", hit(boxes, recipe, .55, .12, 1.0))
        assertEquals("t1", hit(boxes, recipe, .3, .1, 1.0))
        assertEquals("pic", hit(boxes, recipe, .5, .8, 1.0))
        assertNull(hit(boxes, recipe, 1.4, .8, 1.0))
        val pictureInFront = recipe.reorder("pic", 2)
        assertEquals("t1", hit(boxes, pictureInFront, .3, .1, 1.0))
    }

    @Test fun `a turned box is hit where it is drawn`() {
        val upright = LayerBox("a", .5, .5, .6, .1, 90.0)
        assertTrue(upright.contains(.5, .75, 1.0))
        assertFalse(upright.contains(.75, .5, 1.0))
        // On a canvas twice as wide as high, .3 of the width is .6 of the height.
        assertTrue(LayerBox("a", .5, .5, .3, .1, 90.0).contains(.5, .78, 2.0))
    }

    @Test fun `near the middle it sticks, further away it lets go`() {
        val near = snapToCentre(.51, .3)
        assertTrue(near.x)
        assertFalse(near.y)
        assertEquals(.5, .51 + near.dx, 1e-9)
        assertEquals(Snap(0.0, 0.0, false, false), snapToCentre(.52, .3))
    }

    @Test fun `quarter turns are exact`() {
        assertEquals(0.0, snapAngle(2.4), 0.0)
        assertEquals(90.0, snapAngle(88.0), 0.0)
        assertEquals(180.0, snapAngle(-178.5), 0.0)
        assertEquals(12.0, snapAngle(12.0), 0.0)
    }

    @Test fun `a broken header means no handles, not a crash`() {
        assertTrue(parseLayerBoxes("[{").isEmpty())
        assertTrue(parseLayerBoxes(null).isEmpty())
    }
}
