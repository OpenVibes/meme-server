package com.openvibes.memeserver.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import com.openvibes.memeserver.BuildConfig
import com.openvibes.memeserver.Graph
import com.openvibes.memeserver.data.Api
import com.openvibes.memeserver.data.ApiError
import com.openvibes.memeserver.data.Home
import com.openvibes.memeserver.data.NewKey
import com.openvibes.memeserver.data.TrashItem
import com.openvibes.memeserver.logic.Words
import com.openvibes.memeserver.ui.studio.Hint

enum class Page(val title: String) {
    ACCOUNT("Account"), KEYS("Keys and agents"), MODELS("Models"), STICKERS("WhatsApp stickers"), TRASH("Trash"), ACTIVITY("Activity"), LICENCES("Licences")
}

@Composable
fun SettingsScreen(graph: Graph, bottom: Dp, open: (Page) -> Unit) {
    val session by graph.session.collectAsState()
    val catalogue by graph.catalogue.collectAsState()
    val stickers by graph.stickers.saved.collectAsState()
    var home by remember { mutableStateOf<Home?>(null) }
    LaunchedEffect(Unit) { graph.quietly { home = it.home() } }
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).statusBarsPadding().padding(horizontal = 20.dp).padding(top = 14.dp, bottom = bottom + 16.dp)) {
        Text("Settings", style = Type.huge, color = skin.text)
        Text(
            listOfNotNull(session?.server?.substringAfter("://"), home?.let { "${Words.count(it.memesCount, "meme")}, ${Words.size(it.storeBytes)}" }).joinToString("\n"),
            Modifier.padding(top = 6.dp, bottom = 18.dp), style = Type.small, color = skin.muted,
        )
        IndexRow(Icons.Person, "Account", session?.email, { open(Page.ACCOUNT) })
        Rule()
        IndexRow(Icons.Key, "Keys and agents", null, { open(Page.KEYS) })
        Rule()
        val ready = catalogue.models.count { it.ready }
        IndexRow(Icons.Models, "Models", if (catalogue.models.isEmpty()) null else "$ready of ${catalogue.models.size} ready", { open(Page.MODELS) })
        Rule()
        IndexRow(Icons.Sticker, "WhatsApp stickers", if (stickers.isEmpty()) null else "${stickers.size}", { open(Page.STICKERS) })
        Rule()
        IndexRow(Icons.Activity, "Activity", null, { open(Page.ACTIVITY) })
        Rule()
        IndexRow(Icons.Trash, "Trash", null, { open(Page.TRASH) })
        Rule()
        IndexRow(Icons.Quote, "Licences", "Meme Server ${BuildConfig.VERSION_NAME}", { open(Page.LICENCES) })
        TextLink("Sign out", { graph.signOut() }, Modifier.padding(top = 14.dp), color = skin.muted, icon = Icons.SignOut)
    }
}

@Composable
fun SettingsPage(graph: Graph, page: Page, back: () -> Unit, onMeme: (String) -> Unit) {
    if (page == Page.STICKERS) return StickersScreen(graph, back)
    Column(Modifier.fillMaxSize().background(skin.ground)) {
        TopBar(page.title, back, Modifier.statusBarsPadding())
        Column(
            Modifier.weight(1f).imePadding().verticalScroll(rememberScrollState()).padding(horizontal = 20.dp).navigationBarsPadding().padding(top = 4.dp, bottom = 24.dp),
            verticalArrangement = Arrangement.spacedBy(14.dp),
        ) {
            when (page) {
                Page.ACCOUNT -> AccountPage(graph)
                Page.KEYS -> KeysPage(graph)
                Page.MODELS -> ModelsPage(graph)
                Page.TRASH -> TrashPage(graph)
                Page.ACTIVITY -> ActivityPage(graph, onMeme)
                Page.LICENCES -> LicencesPage()
                Page.STICKERS -> Unit
            }
        }
    }
}

/** An answer from the server with its two other faces: still on its way, and not coming. */
@Composable
private fun <T : Any> Asked(graph: Graph, again: Int = 0, ask: suspend (Api) -> T, show: @Composable (T) -> Unit) {
    var got by remember { mutableStateOf<T?>(null) }
    var problem by remember { mutableStateOf<String?>(null) }
    var tries by remember { mutableIntStateOf(0) }
    LaunchedEffect(again, tries) { try { got = graph.ask(ask); problem = null } catch (e: ApiError) { problem = e.message } }
    problem?.let { Notice(it, action = "Try again", onAction = { tries++ }) }
    val now = got
    if (now != null) show(now) else if (problem == null) NoodleLine(null, Modifier.padding(top = 20.dp).width(64.dp).height(18.dp))
}

@Composable
private fun AccountPage(graph: Graph) = Asked(graph, ask = { it.me() }) { user ->
    var name by rememberSaveable { mutableStateOf(user.name.orEmpty()) }
    var saved by rememberSaveable { mutableStateOf(user.name.orEmpty()) }
    var current by remember { mutableStateOf("") }
    var next by remember { mutableStateOf("") }
    var changing by rememberSaveable { mutableStateOf(false) }
    val session by graph.session.collectAsState()
    Column {
        Text(user.email, style = Type.title, color = skin.text)
        Text("on " + session?.server?.substringAfter("://").orEmpty(), style = Type.small, color = skin.muted)
    }
    Field(name, { name = it }, label = "Name", trailing = {
        if (name.isNotBlank() && name.trim() != saved) QuietIcon(Icons.Check, "Save the name", { graph.act { saved = it.rename(name.trim()).name.orEmpty(); graph.say("Saved.") } }, tint = skin.accent)
    })
    if (!changing) PlainButton("Change the password", { changing = true }, icon = Icons.Key)
    Appear(changing) {
        Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Field(current, { current = it }, label = "Current password", password = true)
            Field(next, { next = it }, label = "New password", hint = PASSWORD_RULE, password = true)
            Appear(next.length in 1..9) { Hint(PASSWORD_RULE) }
            MainButton("Change it", {
                graph.act { it.changePassword(current, next); current = ""; next = ""; changing = false; graph.say("Changed. Other devices are signed out.") }
            }, enabled = current.isNotEmpty() && next.length >= 10)
        }
    }
    Rule(Modifier.padding(top = 8.dp))
    Hint("Signing out everywhere ends every session, this phone's too, and share links to files stop working.")
    TextLink("Sign out everywhere", { graph.act { it.logoutAll(); graph.signOut(tellServer = false) } }, icon = Icons.SignOut)
}

@Composable
private fun KeysPage(graph: Graph) {
    val context = LocalContext.current
    val session by graph.session.collectAsState()
    var again by remember { mutableIntStateOf(0) }
    var name by rememberSaveable { mutableStateOf("") }
    var scope by rememberSaveable { mutableStateOf("full") }
    var fresh by remember { mutableStateOf<NewKey?>(null) }
    val made = fresh
    Hint("A key lets an agent or a script use this server: look things up, add memes, make versions.")
    if (made == null) {
        Field(name, { name = it }, hint = "What is it for? claude, laptop")
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp), verticalAlignment = Alignment.CenterVertically) {
            Choices(listOf("full" to "Everything", "read" to "Only look"), scope, { scope = it }, Modifier.weight(1f))
            MainButton("Make", { graph.act { fresh = it.createKey(name.trim(), scope); name = ""; again++ } }, enabled = name.isNotBlank())
        }
    } else Column(Modifier.fillMaxWidth().background(skin.panel, RoundShape).border(2.dp, skin.accent, RoundShape).padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Text("${made.key.name} is ready", style = Type.head, color = skin.text)
        Hint("The key shows only this once. Copy it now.")
        Text(made.token, style = Type.small.copy(fontFamily = FontFamily.Monospace), color = skin.text)
        val command = "claude mcp add --transport http memeserver ${session?.server}/mcp --header \"Authorization: Bearer ${made.token}\""
        PlainButton("Copy the key", { copy(context, made.token) }, Modifier.fillMaxWidth(), Icons.Copy)
        PlainButton("Copy the command for Claude Code", { copy(context, command) }, Modifier.fillMaxWidth(), Icons.Copy)
        TextLink("Done", { fresh = null })
    }
    Asked(graph, again, { it.keys() }) { keys ->
        if (keys.isNotEmpty()) Column {
            keys.forEach { key ->
                Row(Modifier.fillMaxWidth().padding(vertical = 10.dp), verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f)) {
                        Text(key.name, style = Type.label, color = skin.text)
                        Hint(listOfNotNull(key.prefix?.let { "$it…" }, if (key.scope == "read") "only looks" else null, key.lastUsedAt?.let { "used " + Words.ago(it) } ?: "never used").joinToString(", "))
                    }
                    QuietIcon(Icons.Trash, "Delete the key ${key.name}", { graph.act { it.deleteKey(key.id); again++; graph.say("${key.name} no longer works.") } })
                }
                Rule()
            }
        }
    }
}

@Composable
private fun ModelsPage(graph: Graph) = Asked(graph, ask = { it.models() }) { models ->
    Hint(
        when {
            models.models.isEmpty() -> "This server has no models. Everything that needs none still works."
            models.gpu == false -> "The models service is up, but without a GPU."
            else -> "They run on your own server and load when something needs them."
        },
    )
    Column {
        models.models.forEach { m ->
            Row(Modifier.fillMaxWidth().padding(vertical = 12.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(14.dp)) {
                Icon(if (m.ready) Icons.Check else Icons.Clock, if (m.ready) "Ready" else "Not ready", Modifier.size(20.dp), tint = if (m.ready) Scallion else skin.muted)
                Column(Modifier.weight(1f)) {
                    Text(jobOf(m.id), style = Type.label, color = skin.text)
                    Hint(listOfNotNull(m.name.ifBlank { null }, m.license, if (m.loaded) "in memory" else null).joinToString(", "))
                    if (!m.note.isNullOrBlank()) Hint(m.note)
                }
            }
            Rule()
        }
    }
}

private fun jobOf(model: String) = when (model) {
    "cutout" -> "Cut out"
    "depth" -> "Depth, for the 3D sway"
    "upscale" -> "Bigger"
    "erase" -> "Erase words"
    "words" -> "Find words"
    "clip" -> "Animate with words"
    "background" -> "Paint a background"
    "caption", "captions" -> "Caption ideas"
    "read", "vision" -> "Read the meme"
    else -> model.replaceFirstChar(Char::uppercase)
}

@Composable
private fun TrashPage(graph: Graph) {
    var again by remember { mutableIntStateOf(0) }
    var sure by remember { mutableStateOf<TrashItem?>(null) }
    Asked(graph, again, { it.trash() }) { items ->
        if (items.isEmpty()) EmptyBowl("Empty", "Deleted memes and versions wait here for 30 days.", Modifier.padding(top = 40.dp))
        else {
            Hint("Gone for good after 30 days.")
            Column {
                items.forEach { item ->
                    Row(Modifier.fillMaxWidth().padding(vertical = 10.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                        Picture(item.urls.card ?: item.urls.poster, Modifier.size(56.dp).clip(RoundShape).background(skin.panel))
                        Column(Modifier.weight(1f)) {
                            Text(item.label, style = Type.label, color = skin.text, maxLines = 1, overflow = TextOverflow.Ellipsis)
                            Hint((if (item.isVersion) "A version" else "A meme") + (item.since?.let { ", deleted " + Words.ago(it) } ?: ""))
                        }
                        QuietIcon(Icons.Undo, "Put ${item.label} back", {
                            graph.act { api ->
                                if (item.isVersion) api.restoreVersion(item.id) else { api.restoreMeme(item.id); graph.memes.shelfChanged.tryEmit(Unit) }
                                again++
                                graph.say("${item.label} is back.")
                            }
                        }, tint = skin.text)
                        QuietIcon(Icons.Trash, "Delete ${item.label} for good", { sure = item })
                    }
                    Rule()
                }
            }
        }
    }
    sure?.let { item ->
        Sheet({ sure = null }, "Delete it for good?") {
            Text(if (item.isVersion) "${item.label} can't come back after this." else "${item.label} and everything made from it can't come back after this.", style = Type.body, color = skin.muted)
            Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                PlainButton("Keep it", { sure = null }, Modifier.weight(1f))
                MainButton("Delete", { sure = null; graph.act { it.deleteForGood(item.id); again++ } }, Modifier.weight(1f), Icons.Trash)
            }
        }
    }
}

@Composable
private fun ActivityPage(graph: Graph, onMeme: (String) -> Unit) {
    var again by remember { mutableIntStateOf(0) }
    Asked(graph, again, { it.activity() }) { entries ->
        if (entries.isEmpty()) EmptyBowl("Nothing yet", modifier = Modifier.padding(top = 40.dp))
        Column {
            entries.forEach { e ->
                Row(
                    Modifier.fillMaxWidth().clickable(remember { MutableInteractionSource() }, null, enabled = e.memeId != null) { e.memeId?.let(onMeme) }.padding(vertical = 12.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Column(Modifier.weight(1f)) {
                        Text(e.summary, style = Type.label, color = skin.text)
                        Hint(listOfNotNull(e.who?.takeIf { it.isNotBlank() }, e.at?.let(Words::ago)).joinToString(", "))
                    }
                    if (e.undoable) TextLink("Undo", { graph.act { it.undo(e.id); again++; graph.memes.shelfChanged.tryEmit(Unit); graph.refreshFriends() } })
                }
                Rule()
            }
        }
    }
}

@Composable
private fun LicencesPage() {
    val context = LocalContext.current
    Hint("Fredoka and Inter are under the SIL Open Font License, the icons are Lucide's (ISC), and the libraries are Apache 2.0 or MIT.")
    var open by rememberSaveable { mutableStateOf<String?>(null) }
    val files = remember { context.assets.list("licenses").orEmpty().sorted() }
    files.forEach { f ->
        TextLink(f.removeSuffix(".txt").replace('-', ' '), { open = if (open == f) null else f }, icon = Icons.File)
        if (open == f) Text(remember(f) { context.assets.open("licenses/$f").bufferedReader().readText() }, style = Type.small, color = skin.muted)
    }
}
