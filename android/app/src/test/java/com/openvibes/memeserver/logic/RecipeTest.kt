package com.openvibes.memeserver.logic

import com.openvibes.memeserver.data.MemeJson
import com.openvibes.memeserver.data.StyleDefaults
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class RecipeTest {
    /** The example from CONTRACT.md §5, one choice made wherever it lists several. */
    private val sample = """{"v":1,
     "size":{"platform":"ig-post"},
     "background":{"kind":"pattern","color":"#F2A59D","color2":"#FFE08A","angle":90,"pattern":"dots","asset":"ast_1","amount":0.6},
     "layers":[
      {"id":"pic","type":"picture","asset":"cutout","x":0.5,"y":0.5,"w":1.0,"rotate":0,"flip":false,"opacity":1,
       "crop":{"x":0,"y":0,"w":1,"h":1},"radius":0,"outline":{"color":"#FFFFFF","width":0.012},"shadow":false,
       "effects":[{"id":"comic","amount":0.5}]},
      {"id":"t1","type":"text","text":"WHEN THE RAMEN\nIS SELF-HOSTED","style":"classic","font":"anton","x":0.5,"y":0.09,"w":0.92,
       "size":0.09,"color":"#FFFFFF","stroke":"#000000","stroke_width":0.08,"box":"#FFFFFF","align":"center",
       "upper":true,"rotate":0,"tail":"left","opacity":1},
      {"id":"s1","type":"sticker","sticker":"😂","x":0.8,"y":0.8,"w":0.18,"rotate":-12,"opacity":1}],
     "effects":[{"id":"deepfry","amount":0.6}],
     "motion":{"id":"shake","amount":0.5,"target":"all","seconds":1.6,"fps":15,"loop":"loop"}}""".replace("\n     ", " ").replace("\n      ", " ").replace("\n       ", " ")

    private fun read(text: String) = MemeJson.decodeFromString(Recipe.serializer(), text)

    @Test fun `the contract's example is read whole`() {
        val r = read(sample)
        assertEquals("ig-post", r.size.platform)
        assertEquals(listOf("pic", "t1", "s1"), r.layers.map { it.id })
        assertEquals("WHEN THE RAMEN\nIS SELF-HOSTED", r.layer("t1")?.text)
        assertEquals(.08, r.layer("t1")?.strokeWidth!!, 0.0)
        assertEquals(-12.0, r.layer("s1")?.rotate!!, 0.0)
        assertEquals("comic", r.picture?.effects?.single()?.id)
        assertEquals("deepfry", r.effects.single().id)
        assertTrue(r.moves)
        assertEquals(r, read(r.toJson().toString()))
    }

    @Test fun `a layer sends only what belongs to it`() {
        val text = Layer.text("t1", "hi", "classic", null, .1)
        val sent = Recipe(layers = listOf(text)).toJson().jsonObject["layers"]!!.jsonArray[0].jsonObject
        assertEquals(setOf("id", "type", "x", "y", "w", "text", "style", "size", "align"), sent.keys)
    }

    @Test fun `fields from a newer version survive an edit`() {
        val r = read("""{"v":1,"size":{"platform":"original"},"layers":[{"id":"a","type":"picture","asset":"original","wiggle":3}],"soundtrack":{"id":"x"}}""")
        val after = r.change("a") { it.copy(x = .3) }.toJson().jsonObject
        assertEquals("""{"id":"x"}""", after["soundtrack"].toString())
        assertEquals("3", after["layers"]!!.jsonArray[0].jsonObject["wiggle"].toString())
        assertFalse("extra" in after)
        assertFalse("extra" in after["layers"]!!.jsonArray[0].jsonObject)
    }

    @Test fun `caption bars leave everything where it was on the picture`() {
        val r = Recipe.plain().plus(Layer.text("t1", "hi", "bar", null, .5).copy(size = .1))
        val barred = r.withBars(.25, 0.0, "#FFFFFF")
        // Canvas is 1.25 pictures high, so the picture's middle sits at .75 / 1.25.
        assertEquals(.6, barred.picture!!.y, 1e-9)
        assertEquals(.08, barred.layer("t1")!!.size!!, 1e-9)
        val back = barred.withBars(0.0, 0.0, "#FFFFFF")
        assertNull(back.size.bars)
        assertEquals(.5, back.picture!!.y, 1e-9)
        assertEquals(.1, back.layer("t1")!!.size!!, 1e-9)
    }

    @Test fun `another shape keeps the composition whole`() {
        val r = Recipe.plain().plus(Layer.sticker("s1", "x").copy(x = 1.0, y = 0.0))
        val story = r.onCanvas(Size("ig-story"), from = 1.0, to = 9.0 / 16)
        assertEquals(1.0, story.picture!!.w!!, 1e-9)
        assertEquals("blur", story.background?.kind)
        assertEquals(.5 - .5 * 9 / 16, story.layer("s1")!!.y, 1e-9)
        val wide = r.onCanvas(Size("yt-thumb"), from = 1.0, to = 16.0 / 9)
        assertEquals(9.0 / 16, wide.picture!!.w!!, 1e-9)
        assertEquals("transparent", r.onCanvas(Size("wa-sticker"), from = 1.5, to = 1.0, transparent = true).background?.kind)
        assertNull(r.onCanvas(Size("ig-square"), from = 1.0, to = 1.0).background)
        val chosen = r.copy(background = Backdrop("color", color = "#000000"))
        assertEquals("color", chosen.onCanvas(Size("ig-story"), 1.0, 9.0 / 16).background?.kind)
    }

    @Test fun `an emoji grows for places without a size of their own`() {
        val emoji = Recipe.plain().copy(size = Size("discord-emoji"))
        assertEquals(emoji.copy(size = Size(width = 1080, height = 1080)), emoji.enlarged(128, 128))
        assertEquals(Size(width = 607, height = 1080), emoji.enlarged(360, 640).size)
        val story = Recipe.plain().copy(size = Size("ig-story"))
        assertEquals(story, story.enlarged(1080, 1920))
    }

    @Test fun `ids are never used twice`() {
        val r = Recipe.plain().plus(Layer.sticker("s1", "x")).plus(Layer.sticker("s3", "x"))
        assertEquals("s2", r.freeId("s"))
        assertEquals("t1", r.freeId("t"))
    }

    @Test fun `order changes one step at a time and stops at the ends`() {
        val r = Recipe(layers = listOf("a", "b", "c").map { Layer.sticker(it, "x") })
        assertEquals("b,a,c", r.reorder("a", 1).layers.joinToString(",") { it.id })
        assertEquals("a,b,c", r.reorder("a", -1).layers.joinToString(",") { it.id })
        assertEquals("a,b,c", r.reorder("c", 1).layers.joinToString(",") { it.id })
    }

    @Test fun `a longer motion gets fewer frames a second`() {
        assertEquals(15, Motion("shake").withSeconds(1.6).fps)
        val long = Motion("shake", fps = 24).withSeconds(8.0)
        assertTrue(long.seconds!! * long.fps!! <= Recipe.MAX_FRAMES)
        assertEquals(.4, Motion("shake").withSeconds(0.0).seconds!!, 0.0)
    }

    @Test fun `a style brings its looks and leaves the words alone`() {
        val before = Layer.text("t1", "hello", "classic", StyleDefaults(font = "anton", color = "#FFFFFF", stroke = "#000000", strokeWidth = .08, upper = true), .1).copy(size = .2)
        val after = before.styled("bubble", StyleDefaults(font = "comic", color = "#000000", box = "#FFFFFF", upper = false, size = .06))
        assertEquals("hello", after.text)
        assertEquals("comic", after.font)
        assertEquals(.2, after.size!!, 0.0)
        assertEquals(false, after.upper)
        assertEquals("left", after.tail)
        assertNull(after.styled("plain", null).tail)
    }

    @Test fun `a size nobody touched follows the new style`() {
        val classic = StyleDefaults(size = .09, w = .92)
        val bar = StyleDefaults(size = .055, w = 1.0)
        val text = Layer.text("t1", "hello", "classic", classic, .1)
        assertEquals(.055, text.styled("bar", bar, before = classic).size!!, 1e-9)
        assertEquals(1.0, text.styled("bar", bar, before = classic).w!!, 1e-9)
        assertEquals(.2, text.copy(size = .2).styled("bar", bar, before = classic).size!!, 1e-9)
    }

    @Test fun `scaling stays inside what the server draws`() {
        val picture = Layer.picture("p", "original")
        assertEquals(4.0, picture.transformed(zoom = 100.0).w!!, 0.0)
        assertEquals(.03, picture.transformed(zoom = 0.0001).w!!, 0.0)
        assertEquals(1.0, picture.transformed(dx = 9.0).x, 0.0)
        assertEquals(-170.0, picture.copy(rotate = 100.0).transformed(turn = 90.0).rotate, 0.0)
    }

    @Test fun `a crop frame follows the finger and never closes`() {
        val left = booleanArrayOf(true, false, false, false)
        assertEquals(Crop(.25, 0.0, .75, 1.0), Crop().pulled(left, .25, .4))
        assertEquals(.08, Crop().pulled(left, 5.0, 0.0).w, 1e-9)
        val corner = booleanArrayOf(false, false, true, true)
        assertEquals(Crop(0.0, 0.0, .5, .6), Crop().pulled(corner, -.5, -.4))
        assertEquals(Crop(.5, .5, .5, .5), Crop(.2, .2, .5, .5).pulled(BooleanArray(4), 3.0, 3.0))
    }

    @Test fun `the saved recipe sits under a draft as one more undo`() {
        val h = History("draft").over("saved")
        assertEquals("draft", h.now)
        assertEquals("saved", h.undo().now)
        assertFalse(History("same").over("same").canUndo)
        assertEquals("saved", History("draft").push("edit").over("saved").undo().undo().now)
    }

    @Test fun `undo and redo walk the same steps`() {
        var h = History(1).push(2).push(3)
        h = h.undo().undo()
        assertEquals(1, h.now)
        assertFalse(h.canUndo)
        assertEquals(2, h.redo().now)
        assertFalse(h.push(9).canRedo)
        assertEquals(h, h.push(1))
    }
}
