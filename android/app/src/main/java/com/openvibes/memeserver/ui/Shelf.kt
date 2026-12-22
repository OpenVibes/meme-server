package com.openvibes.memeserver.ui

import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.spring
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.collectIsPressedAsState
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.staggeredgrid.LazyStaggeredGridItemScope
import androidx.compose.foundation.lazy.staggeredgrid.LazyVerticalStaggeredGrid
import androidx.compose.foundation.lazy.staggeredgrid.StaggeredGridCells
import androidx.compose.foundation.lazy.staggeredgrid.StaggeredGridItemSpan
import androidx.compose.foundation.lazy.staggeredgrid.items
import androidx.compose.foundation.lazy.staggeredgrid.rememberLazyStaggeredGridState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.derivedStateOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.openvibes.memeserver.Graph
import com.openvibes.memeserver.data.Friend
import com.openvibes.memeserver.data.FriendRef
import com.openvibes.memeserver.data.Meme
import com.openvibes.memeserver.data.TagCount
import com.openvibes.memeserver.logic.UploadItem
import com.openvibes.memeserver.logic.Words

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ShelfScreen(graph: Graph, model: ShelfModel, bottom: Dp, onMeme: (id: String, from: String) -> Unit, onAdd: () -> Unit) {
    val online by graph.online.collectAsState()
    val friends by graph.friends.collectAsState()
    val uploads by graph.uploads.items.collectAsState()
    var filtering by rememberSaveable { mutableStateOf(false) }
    PullToRefreshBox(model.refreshing, model::refresh, Modifier.fillMaxSize()) {
        MemeGrid(model, "shelf", bottom, onMeme) {
            item(span = StaggeredGridItemSpan.FullLine) {
                Row(Modifier.statusBarsPadding().padding(top = 10.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    Field(
                        model.filter.q, { model.change(model.filter.copy(q = it)) }, Modifier.weight(1f), hint = if (model.total > 0) "Search ${Words.count(model.total, "meme")}" else "Search",
                        icon = Icons.Search, trailing = { if (model.filter.q.isNotEmpty()) QuietIcon(Icons.Close, "Clear the search", { model.change(model.filter.copy(q = "")) }) },
                    )
                    Box {
                        IconKey(Icons.Filter, "Filter and sort", { filtering = true }, side = 50.dp, on = model.filter.extras > 0)
                    }
                }
            }
            if (friends.isNotEmpty()) item(span = StaggeredGridItemSpan.FullLine) {
                FriendChips(friends, model.filter.friend) { model.change(model.filter.copy(friend = it)) }
            }
            if (!online) item(span = StaggeredGridItemSpan.FullLine) {
                Notice(if (model.memes.isEmpty()) "Can't reach the server." else "Can't reach the server. This is the shelf from last time.", icon = Icons.Offline, action = "Try again", onAction = model::refresh)
            }
            if (uploads.any { it.state != UploadItem.State.DONE }) item(span = StaggeredGridItemSpan.FullLine) { UploadLines(graph, online, onMeme) }
            val today = model.today
            if (today != null && model.filter == ShelfFilter()) item(span = StaggeredGridItemSpan.FullLine) { Throwback(today) { onMeme(today.id, "today") } }
            if (model.memes.isEmpty()) item(span = StaggeredGridItemSpan.FullLine) { NothingHere(model, onAdd) }
        }
    }
    if (filtering) FilterSheet(graph, model) { filtering = false }
}

/** The masonry. [head] adds full-width rows above it. */
@Composable
fun MemeGrid(
    model: ShelfModel, from: String, bottom: Dp, onMeme: (String, String) -> Unit,
    head: androidx.compose.foundation.lazy.staggeredgrid.LazyStaggeredGridScope.() -> Unit,
) {
    val state = rememberLazyStaggeredGridState()
    val nearEnd by remember { derivedStateOf { (state.layoutInfo.visibleItemsInfo.lastOrNull()?.index ?: 0) >= state.layoutInfo.totalItemsCount - 8 } }
    LaunchedEffect(nearEnd, model.memes.size) { if (nearEnd) model.more() }
    LaunchedEffect(model.filter) { if (!state.isScrollInProgress && state.firstVisibleItemIndex > 6) state.scrollToItem(0) }
    LazyVerticalStaggeredGrid(
        StaggeredGridCells.Adaptive(158.dp), state = state, modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(start = 14.dp, end = 14.dp, bottom = bottom + 16.dp),
        horizontalArrangement = Arrangement.spacedBy(12.dp), verticalItemSpacing = 12.dp,
    ) {
        head()
        items(model.memes, key = { it.id }, contentType = { "meme" }) { meme -> MemeCard(meme, from) { onMeme(meme.id, from) } }
    }
}

/** A meme in its own colours: the picture, its name, and who sent it. */
@OptIn(ExperimentalFoundationApi::class)
@Composable
fun LazyStaggeredGridItemScope.MemeCard(meme: Meme, from: String, onClick: () -> Unit) = MemeCard(meme, from, Modifier.animateItem(), onClick)

@Composable
fun MemeCard(meme: Meme, from: String, modifier: Modifier = Modifier, onClick: () -> Unit) {
    val colors = remember(meme.theme) { skinOf(meme.theme) }
    val source = remember { MutableInteractionSource() }
    val pressed by source.collectIsPressedAsState()
    val size by animateFloatAsState(if (pressed) .965f else 1f, spring(dampingRatio = .6f, stiffness = 1200f), label = "card")
    Column(
        modifier.fillMaxWidth().graphicsLayer { scaleX = size; scaleY = size }.becomes("$from/${meme.id}")
            .clip(RoundShape).background(colors.panel).border(2.dp, colors.ink, RoundShape)
            .clickable(source, null, onClickLabel = "Open") { onClick() }.semantics(mergeDescendants = true) {},
    ) {
        Box(Modifier.padding(2.dp).fillMaxWidth().aspectRatio(meme.aspect.coerceIn(.5f, 2.2f))) {
            Picture(meme.urls.card ?: meme.urls.poster, Modifier.fillMaxSize().travels("$from/${meme.id}/picture").clip(RoundShape), meme.about ?: meme.name)
            if (meme.isVideo) Mark(Icons.Play, "Video", Modifier.align(Alignment.TopEnd))
            if (meme.favourite) Mark(Icons.HeartFull, "Favourite", Modifier.align(Alignment.TopStart), Cocoa.accent)
        }
        Row(Modifier.padding(horizontal = 11.dp, vertical = 9.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            val naming = meme.title.isNullOrBlank() && (meme.reading == "waiting" || meme.reading == "running")
            Text(if (naming) "Finding a name" else meme.name, Modifier.weight(1f), style = Type.label, color = if (naming) colors.muted else colors.text, maxLines = 2, overflow = TextOverflow.Ellipsis)
            meme.friend?.let { FriendFace(it, 24.dp) }
        }
    }
}

@Composable
private fun Mark(icon: androidx.compose.ui.graphics.vector.ImageVector, name: String, modifier: Modifier, tint: Color = Cocoa.text) =
    Box(modifier.padding(8.dp).size(28.dp).background(Cocoa.ground, CircleShape).border(2.dp, Cocoa.ink, CircleShape), Alignment.Center) {
        Icon(icon, name, Modifier.size(14.dp), tint = tint)
    }

/** A friend as a small disc: their emoji on their colour, or their first letter. */
@Composable
fun FriendFace(friend: FriendRef, side: Dp, modifier: Modifier = Modifier) {
    val color = hex(friend.color, Cocoa.accent)
    Box(modifier.size(side).background(color, CircleShape).border(2.dp, Cocoa.ink, CircleShape).semantics { contentDescription = friend.name }, Alignment.Center) {
        Text(friend.emoji?.takeIf { it.isNotBlank() } ?: friend.name.take(1).uppercase(), style = Type.label.copy(fontSize = (side.value * .46f).sp, lineHeight = (side.value * .6f).sp), color = Cocoa.onAccent)
    }
}

@Composable
fun FriendChips(friends: List<Friend>, picked: String?, onPick: (String?) -> Unit) =
    LazyRow(Modifier.toTheEdges(14.dp), contentPadding = PaddingValues(horizontal = 14.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        item { Chip("Everyone", picked == null, { onPick(null) }) }
        items(friends, key = { it.id }) { f ->
            val on = f.id == picked
            Chunky({ onPick(if (on) null else f.id) }, Modifier.height(41.dp), if (on) skin.accent else skin.raised, if (on) skin.accentEdge else Color(0xFF170F0B), depth = 3.dp, corner = 12.dp, held = on) {
                Row(Modifier.padding(start = 7.dp, end = 13.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(7.dp)) {
                    FriendFace(f.ref, 26.dp)
                    Text(f.name, style = Type.label, color = if (on) skin.onAccent else skin.text, maxLines = 1)
                }
            }
        }
    }

@Composable
private fun Throwback(meme: Meme, onClick: () -> Unit) {
    val colors = remember(meme.theme) { skinOf(meme.theme) }
    Row(
        Modifier.fillMaxWidth().becomes("today/${meme.id}").clip(RoundShape).background(colors.panel).border(2.dp, colors.ink, RoundShape).clickable(onClickLabel = "Open") { onClick() }.padding(8.dp),
        verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Picture(meme.urls.card, Modifier.size(58.dp).travels("today/${meme.id}/picture").clip(RoundShape), null)
        Column(Modifier.weight(1f)) {
            Text(meme.name, style = Type.head, color = colors.text, maxLines = 1, overflow = TextOverflow.Ellipsis)
            Text("Remember this one? " + Words.day(meme.cameOn ?: meme.addedAt), style = Type.small, color = colors.muted, maxLines = 1, overflow = TextOverflow.Ellipsis)
        }
        Icon(Icons.Next, null, Modifier.size(20.dp), tint = colors.accent)
    }
}

/** Shares that are still on their way, or that need a hand. */
@Composable
private fun UploadLines(graph: Graph, online: Boolean, onMeme: (String, String) -> Unit) {
    val items by graph.uploads.items.collectAsState()
    val shown = items.filter { it.state != UploadItem.State.DONE }
    if (shown.isEmpty()) return
    val open = shown.filter { it.open }
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        if (open.isNotEmpty()) {
            val stuck = open.firstNotNullOfOrNull { it.error }
            Row(
                Modifier.fillMaxWidth().background(skin.panel, RoundShape).border(2.dp, skin.line, RoundShape).padding(start = 14.dp, end = 6.dp, top = 4.dp, bottom = 4.dp),
                verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                if (online) NoodleLine(null, Modifier.size(38.dp, 16.dp)) else Icon(Icons.Clock, null, Modifier.size(20.dp), tint = skin.muted)
                val many = Words.count(open.size, "meme")
                Text(if (!online) "$many waiting to go up." else "Sending $many" + if (stuck != null) ". $stuck Trying again by itself." else "", Modifier.weight(1f).padding(vertical = 10.dp), style = Type.small, color = skin.text)
                if (stuck != null) TextLink("Now", { graph.uploads.retry() })
            }
        }
        shown.filterNot { it.open }.forEach { item ->
            val already = item.state == UploadItem.State.ALREADY_THERE
            Row(
                Modifier.fillMaxWidth().background(skin.panel, RoundShape).border(2.dp, skin.line, RoundShape).padding(start = 14.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text(if (already) "You already have this one." else item.error ?: "That didn't work.", Modifier.weight(1f).padding(vertical = 10.dp), style = Type.small, color = skin.text)
                if (already && item.memeId != null) TextLink("See it", { graph.uploads.remove(item.id); graph.refreshMeme(item.memeId); onMeme(item.memeId, "upload") })
                else if (!already) TextLink("Again", { graph.uploads.retry(item.id) })
                QuietIcon(Icons.Close, "Hide", { graph.uploads.remove(item.id) })
            }
        }
    }
}

@Composable
private fun NothingHere(model: ShelfModel, onAdd: () -> Unit) = when {
    model.loading && !model.answered -> Box(Modifier.fillMaxWidth().padding(top = 90.dp), Alignment.Center) { NoodleLine(null, Modifier.size(120.dp, 26.dp)) }
    model.problem != null -> EmptyBowl("Nothing to show", model.problem + " Check the address and that you are on the right network.", Modifier.padding(top = 30.dp))
    !model.answered -> Box(Modifier.height(1.dp))
    model.filter != ShelfFilter() -> EmptyBowl("Nothing like that", "Try fewer words, or everyone instead of one friend.", Modifier.padding(top = 20.dp)) {
        PlainButton("Show everything", { model.change(ShelfFilter()) })
    }
    else -> EmptyBowl("Send yourself a meme.", "Open one in any app, tap Share and pick Meme Server.", Modifier.padding(top = 30.dp)) {
        MainButton("Add one", onAdd, icon = Icons.Add)
    }
}

@Composable
private fun FilterSheet(graph: Graph, model: ShelfModel, onClose: () -> Unit) = Sheet(onClose, "Filter and sort") {
    var tags by remember { mutableStateOf<List<TagCount>>(emptyList()) }
    LaunchedEffect(Unit) { graph.quietly { tags = it.tags() } }
    val f = model.filter
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Text("Kind", style = Type.label, color = skin.muted)
        Choices(listOf(null to "All", "image" to "Pictures", "animated" to "Moving", "video" to "Videos"), f.kind, { model.change(f.copy(kind = it)) }, sheetRow())
    }
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Text("Order", style = Type.label, color = skin.muted)
        Choices(listOf("new" to "Newest", "came" to "By date sent", "old" to "Oldest", "random" to "Shuffled"), f.sort, { model.change(f.copy(sort = it)) }, sheetRow())
    }
    if (tags.isNotEmpty()) Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Text("Tag", style = Type.label, color = skin.muted)
        LazyRow(Modifier.toTheEdges(SheetSide), contentPadding = PaddingValues(horizontal = SheetSide), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            items(tags) { t -> Chip("${t.tag}  ${t.count}", f.tag == t.tag, { model.change(f.copy(tag = if (f.tag == t.tag) null else t.tag)) }) }
        }
    }
    Switch("Favourites only", f.favourite, { model.change(f.copy(favourite = it)) })
    if (f.extras > 0) TextLink("Clear all", { model.change(ShelfFilter(q = f.q, friend = f.friend)) }, icon = Icons.Reset)
}
