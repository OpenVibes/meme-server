package com.openvibes.memeserver.data

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class ApiTest {
    private val asset = """{"id":"ast_1","meme_id":"mem_1","kind":"cutout","label":"Cutout","width":266,"height":288,"seconds":null,"transparent":true,"url":"/m/1.9.x/a.png","card_url":"/m/1.9.x/a.webp","made_with":"BiRefNet","created_at":"2026-12-22T10:00:00Z"}"""
    private val version = """{"id":"ver_1","meme_id":"mem_1","name":"Story, shaking","kind":"video","platform":"ig-story","format":"mp4","width":1080,"height":1920,"seconds":2.0,"bytes":812345,
        "over_limit":false,"recipe":null,"made_by":"you","via":"web","created_at":"2026-12-22T10:00:00Z","urls":{"file":"/m/1.9.x/v.mp4","card":"/m/1.9.x/v.webp","poster":"/m/1.9.x/p.webp"},"file_name":"noodle-blob-story.mp4"}"""
    private val meme = """{"id":"mem_1","slug":"noodle-blob","title":"Noodle blob","note":"Sent at 2 am. No context.",
        "friend":{"id":"frd_1","name":"Maya","color":"#F2A59D","emoji":"🍜"},"source":"whatsapp","came_on":"2026-12-22","added_at":"2026-12-22T10:00:00Z","updated_at":"2026-12-22T10:00:00Z",
        "kind":"image","width":266,"height":288,"seconds":null,"bytes":70664,"tags":["ramen","cute"],"favourite":false,"words":null,"about":"A round pink blob slurps ramen with chopsticks.","mood":"cozy",
        "theme":{"bg":"#3A1F1B","panel":"#4B2A25","ink":"#FFF1EC","accent":"#F2A59D","soft":"#C98A80","scheme":"dark"},
        "urls":{"original":"/m/1.9.x/o.png","card":"/m/1.9.x/c.webp","large":"/m/1.9.x/l.webp","poster":"/m/1.9.x/p.webp"},
        "cutout":$asset,"plate":${asset.replace("cutout", "plate").replace("ast_1", "ast_2")},"versions_count":3,"latest_versions":[$version],"reading":"done","link":null,"a_new_field":{"x":[1]}}"""

    @Test fun `a meme as the contract has it`() {
        val m = MemeJson.decodeFromString<Meme>(meme)
        assertEquals("Maya", m.friend?.name)
        assertEquals("ast_1", m.cutout?.id)
        assertEquals("the pop-out needs the scene without its subject", "ast_2", m.plate?.id)
        assertEquals(266f / 288, m.aspect, 1e-6f)
        val v = m.latestVersions.single()
        assertTrue(v.isVideo && v.moves)
        assertEquals("video/mp4", v.mime)
        assertEquals("noodle-blob-story.mp4", v.saveName)
        assertNull(MemeJson.decodeFromString<Meme>("""{"id":"mem_2","cutout":null,"plate":null,"friend":null,"theme":null,"title":null}""").plate)
    }

    @Test fun `numbers are fine as ids`() {
        assertEquals("7", MemeJson.decodeFromString<ApiKey>("""{"id":7,"name":"claude","scope":"full","last_used_at":null}""").id)
        assertEquals("41", MemeJson.decodeFromString<ActivityEntry>("""{"id":41,"summary":"Deleted Noodle blob","undoable":true}""").id)
    }

    @Test fun `the catalogue, with styles as objects or bare ids`() {
        val c = MemeJson.decodeFromString<Catalogue>(
            """{"platforms":[{"id":"wa-sticker","name":"Sticker","group":"WhatsApp","width":512,"height":512,"formats":["webp"],"animated":"webp","max_bytes":100000,"max_seconds":10,"min_seconds":null,"transparent":true,"safe":{"top":0.03,"bottom":0.03,"left":0.03,"right":0.03},"hint":"512"}],
            "effects":[{"id":"duotone","name":"Two tones","group":"Colour","amount":1,"colors":["#111111","#EEEEEE"]}],"motions":[{"id":"depth","name":"3D","needs_model":true,"targets":["picture"],"seconds":3}],
            "fonts":[{"id":"anton","name":"Anton","scripts":["latin"],"file":"/fonts/x.ttf"}],"text_styles":["classic",{"id":"bar","name":"Bar","defaults":{"font":"inter","stroke_width":0}}],
            "patterns":["dots"],"stickers":["😂"],"models":[{"id":"clip","name":"LTX","license":"Apache-2.0","ready":false,"loaded":false,"note":"away"}]}""",
        )
        assertEquals("classic", c.textStyles[0].name)
        assertEquals("inter", c.textStyles[1].defaults?.font)
        assertEquals(512, c.platform("wa-sticker")?.width)
        assertFalse(c.ready("clip"))
        assertTrue("a model nobody mentioned is not in the way", c.ready("cutout"))
    }

    @Test fun `errors speak the server's words`() {
        val e = Api.failure(409, """{"detail":"You already have this one.","meme_id":"mem_4"}""")
        assertEquals("You already have this one.", e.message)
        assertEquals("mem_4", e.memeId)
        assertEquals("The server answered 502.", Api.failure(502, "<html>").message)
        assertTrue(Api.failure(401, "").signedOut)
    }

    @Test fun `live events`() {
        val job = Api.parseEvent("job", """{"id":"job_1","kind":"serve","meme_id":"mem_1","state":"running","progress":0.4,"note":"2 of 3","error":null,"result":{"version_ids":[],"asset_ids":[]}}""")
        assertEquals(.4, (job as LiveEvent.JobChanged).job.progress, 0.0)
        assertEquals(LiveEvent.MemeChanged("mem_1", "removed"), Api.parseEvent("meme", """{"id":"mem_1","change":"removed"}"""))
        assertNull(Api.parseEvent("ping", "{}"))
        assertNull(Api.parseEvent("job", "{"))
    }

    @Test fun `the canvas header`() {
        assertEquals(1080 to 1350, Api.canvasSize("1080x1350"))
        assertEquals(1 to 1, Api.canvasSize(null))
        assertEquals(1 to 1, Api.canvasSize("0x5"))
    }

    @Test fun `what people type as an address`() {
        assertEquals("http://100.64.0.1:8740", Api.tidyAddress("100.64.0.1"))
        assertEquals("http://my-server:8740", Api.tidyAddress(" my-server:8740/app/ "))
        assertEquals("https://memes.example.com", Api.tidyAddress("https://memes.example.com/"))
        assertEquals("http://my-server:80".removeSuffix(":80"), Api.tidyAddress("http://my-server:80"))
        assertNull(Api.tidyAddress("not an address"))
        assertNull(Api.tidyAddress(""))
    }

    @Test fun `trash comes as two lists`() {
        val items = Api.listFrom<TrashItem>(MemeJson.parseToJsonElement("""{"memes":[$meme],"versions":[$version],"days":30}"""))
        assertEquals(listOf(false, true), items.map { it.isVersion })
        assertEquals(listOf("Noodle blob", "Story, shaking"), items.map { it.label })
    }
}
