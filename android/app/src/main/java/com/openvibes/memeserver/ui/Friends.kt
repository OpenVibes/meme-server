package com.openvibes.memeserver.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.asPaddingValues
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.navigationBars
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.GridItemSpan
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.staggeredgrid.StaggeredGridItemSpan
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.openvibes.memeserver.Graph
import com.openvibes.memeserver.data.Friend
import com.openvibes.memeserver.data.FriendRef
import com.openvibes.memeserver.logic.Words

@Composable
fun FriendsScreen(graph: Graph, bottom: Dp, onFriend: (id: String, name: String) -> Unit) {
    val friends by graph.friends.collectAsState()
    val online by graph.online.collectAsState()
    var adding by rememberSaveable { mutableStateOf(false) }
    LaunchedEffect(Unit) { graph.refreshFriends() }
    LazyVerticalGrid(
        GridCells.Adaptive(104.dp), Modifier.fillMaxSize(), contentPadding = PaddingValues(start = 18.dp, end = 18.dp, bottom = bottom + 16.dp),
        horizontalArrangement = Arrangement.spacedBy(14.dp), verticalArrangement = Arrangement.spacedBy(20.dp),
    ) {
        item(span = { GridItemSpan(maxLineSpan) }) {
            Row(Modifier.statusBarsPadding().padding(top = 14.dp), verticalAlignment = Alignment.CenterVertically) {
                Text("Friends", Modifier.weight(1f), style = Type.huge, color = skin.text)
                IconKey(Icons.Add, "Add a friend", { adding = true })
            }
        }
        if (friends.isEmpty()) item(span = { GridItemSpan(maxLineSpan) }) {
            EmptyBowl("Nobody yet", if (online) "A friend shows up here with the first meme you save from them." else "Can't reach the server.", Modifier.padding(top = 40.dp))
        }
        items(friends, key = { it.id }) { f ->
            Column(horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(7.dp)) {
                Chunky({ onFriend(f.id, f.name) }, Modifier.size(96.dp, 101.dp), face = hex(f.color, Cocoa.accent), depth = 5.dp, corner = 48.dp, description = f.name) {
                    Text(f.emoji?.takeIf { it.isNotBlank() } ?: f.name.take(1).uppercase(), style = Type.huge.copy(fontSize = 40.sp, lineHeight = 48.sp), color = Cocoa.onAccent)
                }
                Column(horizontalAlignment = Alignment.CenterHorizontally) {
                    Text(f.name, style = Type.head, color = skin.text, maxLines = 1, overflow = TextOverflow.Ellipsis)
                    Text(Words.count(f.memesCount, "meme"), style = Type.small, color = skin.muted)
                }
            }
        }
    }
    if (adding) FriendSheet(graph, null) { adding = false }
}

/** One friend's shelf. */
@Composable
fun FriendScreen(graph: Graph, model: ShelfModel, id: String, name: String, back: () -> Unit, onMeme: (id: String, from: String) -> Unit) {
    val friends by graph.friends.collectAsState()
    val friend = friends.firstOrNull { it.id == id }
    var editing by rememberSaveable { mutableStateOf(false) }
    Column(Modifier.fillMaxSize().background(skin.ground)) {
        TopBar(friend?.name ?: name, back, Modifier.statusBarsPadding()) { if (friend != null) QuietIcon(Icons.Edit, "Edit", { editing = true }, tint = skin.text) }
        val bottom = WindowInsets.navigationBars.asPaddingValues().calculateBottomPadding()
        MemeGrid(model, "friend-$id", bottom, onMeme) {
            if (friend != null) item(span = StaggeredGridItemSpan.FullLine) {
                Row(Modifier.padding(horizontal = 6.dp, vertical = 6.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(14.dp)) {
                    FriendFace(friend.ref, 58.dp)
                    Text(
                        listOfNotNull("Sent you " + Words.count(friend.memesCount, "meme"), friend.lastMemeAt?.let { "the last one " + Words.onDay(it) }).joinToString(", ") + ".",
                        style = Type.body, color = skin.muted,
                    )
                }
            }
            if (model.memes.isEmpty() && model.answered) item(span = StaggeredGridItemSpan.FullLine) { EmptyBowl("Nothing from ${friend?.name ?: name} yet", modifier = Modifier.padding(top = 40.dp)) }
        }
    }
    if (editing && friend != null) FriendSheet(graph, friend, onDeleted = back) { editing = false }
}

private val FACES = listOf("🍜", "🐸", "🦆", "🌵", "🥔", "👻", "🐙", "🦊", "🐢", "🍞", "🌶️", "🛸", "🎩", "🧦", "🐝", "🍄", "🦥", "🎈", "🪴", "🐌", "🥑")

@Composable
private fun FriendSheet(graph: Graph, friend: Friend?, onDeleted: () -> Unit = {}, onClose: () -> Unit) = Sheet(onClose, if (friend == null) "New friend" else "Edit") {
    var name by rememberSaveable { mutableStateOf(friend?.name.orEmpty()) }
    var emoji by rememberSaveable { mutableStateOf(friend?.emoji) }
    var color by rememberSaveable { mutableStateOf(friend?.color ?: "#F2A59D") }
    var busy by remember { mutableStateOf(false) }
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(14.dp)) {
        FriendFace(FriendRef("", name.ifBlank { "?" }, color, emoji), 64.dp)
        Field(name, { name = it }, Modifier.weight(1f), hint = "Name", keyboard = KeyboardOptions(capitalization = KeyboardCapitalization.Words))
    }
    LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        items(FACES) { f ->
            val on = f == emoji
            Chunky({ emoji = if (on) null else f }, Modifier.size(48.dp, 51.dp), face = if (on) skin.accent else skin.raised, edge = if (on) skin.accentEdge else skin.ink, depth = 3.dp, held = on, description = f) { Text(f, style = Type.title) }
        }
    }
    Swatches(color, { color = it })
    MainButton("Save", {
        busy = true
        graph.act { api ->
            try {
                if (friend == null) api.createFriend(name.trim(), emoji, color) else api.updateFriend(friend.id, name.trim(), emoji.orEmpty(), color)
                graph.refreshFriends()
                graph.memes.shelfChanged.tryEmit(Unit)
                onClose()
            } finally { busy = false }
        }
    }, Modifier.fillMaxWidth(), Icons.Check, enabled = name.isNotBlank(), busy = busy)
    if (friend != null) TextLink("Remove ${friend.name}", {
        graph.act { api -> api.deleteFriend(friend.id); graph.refreshFriends(); graph.memes.shelfChanged.tryEmit(Unit); graph.say("${friend.name} is gone. The memes stay.") }
        onClose()
        onDeleted()
    }, color = skin.muted, icon = Icons.Trash)
}
