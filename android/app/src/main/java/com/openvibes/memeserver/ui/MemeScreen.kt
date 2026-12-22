package com.openvibes.memeserver.ui

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.spring
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.GraphicsLayerScope
import androidx.compose.ui.graphics.TransformOrigin
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.layout.layout
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.openvibes.memeserver.Graph
import com.openvibes.memeserver.data.Files
import com.openvibes.memeserver.data.Meme
import com.openvibes.memeserver.data.Version
import com.openvibes.memeserver.logic.Words
import com.openvibes.memeserver.logic.shareTarget

/** What the page can lead to. */
class MemeDoors(
    val back: () -> Unit, val remix: (versionId: String?) -> Unit, val serve: (versionId: String?) -> Unit, val meme: (id: String, from: String) -> Unit,
    val friend: (id: String, name: String) -> Unit,
)

@Composable
fun MemeScreen(graph: Graph, model: MemeModel, from: String, doors: MemeDoors) {
    val meme = model.meme
    val colors = remember(meme?.theme) { skinOf(meme?.theme) }
    MemeSkin(colors) {
        SystemBars(colors.dark)
        Box(Modifier.fillMaxSize().becomes("$from/${model.id}", corner = 26).background(skin.ground)) {
            if (meme == null) Missing(model, doors.back) else MemePage(graph, model, meme, from, doors)
        }
    }
}

@Composable
private fun Missing(model: MemeModel, back: () -> Unit) = Column(Modifier.statusBarsPadding()) {
    TopBar("", back)
    val problem = model.problem
    if (problem == null) Box(Modifier.fillMaxWidth().padding(top = 160.dp), Alignment.Center) { NoodleLine(null, Modifier.width(120.dp).height(26.dp)) }
    else EmptyBowl("Not here", problem, Modifier.padding(top = 60.dp)) { PlainButton("Try again", { model.load() }) }
}

@Composable
private fun MemePage(graph: Graph, model: MemeModel, meme: Meme, from: String, doors: MemeDoors) {
    var sheet by rememberSaveable { mutableStateOf<String?>(null) }
    var picked by remember { mutableStateOf<Version?>(null) }
    Column(Modifier.fillMaxSize()) {
        Row(Modifier.statusBarsPadding().fillMaxWidth().height(58.dp).padding(horizontal = 8.dp), verticalAlignment = Alignment.CenterVertically) {
            QuietIcon(Icons.Back, "Back", doors.back, tint = skin.text)
            Box(Modifier.weight(1f))
            FavouriteKey(meme.favourite, model::toggleFavourite)
            QuietIcon(Icons.Share, "Send this page", { sheet = "send" }, tint = skin.text)
            QuietIcon(Icons.More, "More", { sheet = "more" }, tint = skin.text)
        }
        Column(Modifier.weight(1f).verticalScroll(rememberScrollState()).padding(bottom = 24.dp)) {
            PoppedPicture(meme, from, Modifier.padding(horizontal = 18.dp, vertical = 14.dp))
            Column(Modifier.padding(horizontal = 20.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                Text(meme.name, style = Type.huge, color = skin.text)
                Row(
                    Modifier.clip(RoundShape).clickable(enabled = meme.friend != null) { meme.friend?.let { doors.friend(it.id, it.name) } },
                    verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp),
                ) {
                    meme.friend?.let { FriendFace(it, 32.dp) }
                    Text(Words.came(meme), style = Type.body, color = skin.muted)
                }
                if (!meme.note.isNullOrBlank()) Text(meme.note, style = Type.head, color = skin.text)
                About(meme)
                Tags(meme.tags)
            }
            if (model.versions.isNotEmpty()) Versions(model.versions) { picked = it }
            if (model.more.isNotEmpty()) MoreFrom(graph, meme, model.more, doors)
        }
        Row(
            Modifier.fillMaxWidth().background(skin.ground).padding(horizontal = 18.dp).padding(top = 10.dp).navigationBarsPadding().padding(bottom = 12.dp),
            horizontalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            MainButton("Remix", { doors.remix(null) }, Modifier.weight(1f), Icons.Remix)
            PlainButton("Serve", { doors.serve(null) }, Modifier.weight(1f), Icons.Serve)
        }
    }
    when (sheet) {
        "send" -> SendSheet(graph, model, meme) { sheet = null }
        "more" -> MoreSheet(model, meme, onEdit = { sheet = "edit" }, onDelete = { sheet = null; model.delete(); doors.back() }) { sheet = null }
        "edit" -> EditSheet(graph, model, meme) { sheet = null }
    }
    picked?.let { v -> VersionSheet(graph, model, v, doors) { picked = null } }
}

@Composable
private fun FavouriteKey(on: Boolean, onClick: () -> Unit) {
    val beat = remember { Animatable(1f) }
    LaunchedEffect(on) { if (on) { beat.snapTo(.7f); beat.animateTo(1f, spring(dampingRatio = .35f, stiffness = 500f)) } }
    QuietIcon(if (on) Icons.HeartFull else Icons.Heart, if (on) "Not a favourite any more" else "Favourite", onClick, Modifier.graphicsLayer { scaleX = beat.value; scaleY = beat.value }, tint = if (on) skin.accent else skin.text)
}

/**
 * The picture in its frame. With a cutout, the subject steps out of it: first the cutout lies exactly over the picture and the
 * scene behind swaps to the plate (the same picture without the subject), then the subject grows out over the edge of the
 * frame and leans as the phone tilts. It never stands in front of the untouched picture: the subject would be there twice.
 */
@Composable
private fun PoppedPicture(meme: Meme, from: String, modifier: Modifier = Modifier) {
    val cutout = meme.cutout?.takeIf { meme.kind == "image" && it.url != null }
    val pops = cutout != null
    val aspect = meme.aspect
    val screen = LocalConfiguration.current
    val room = screen.screenWidthDp.dp - if (pops) 72.dp else 36.dp         // the subject needs air on both sides
    val height = minOf(room / aspect, screen.screenHeightDp.dp * if (pops) .5f else .56f)
    val lean = if (pops) rememberLean() else null
    val still = LocalStill.current
    val reach = with(LocalDensity.current) { 9.dp.toPx() }

    var cutReady by remember(cutout?.id) { mutableStateOf(false) }
    var plateReady by remember(meme.plate?.id) { mutableStateOf(meme.plate?.url == null) }
    val out = pops && cutReady && plateReady
    val pop = remember { Animatable(0f) }
    LaunchedEffect(out) { if (!out || still) pop.snapTo(if (out) 1f else 0f) else pop.animateTo(1f, spring(dampingRatio = .52f, stiffness = 190f)) }

    Box(modifier.fillMaxWidth().padding(top = if (pops) height * .1f else 0.dp), Alignment.Center) {
        Box(Modifier.size(height * aspect, height)) {
            Box(Modifier.fillMaxSize().clip(RoundShape).background(skin.panel).border(3.dp, skin.ink, RoundShape).padding(3.dp)) {
                if (!out) MemePicture(meme, Modifier.fillMaxSize().travels("$from/${meme.id}/picture").clip(RoundShape))
                if (pops) Picture(meme.plate?.url, Modifier.fillMaxSize().graphicsLayer { alpha = if (out) 1f else 0f }, onLoaded = { plateReady = true })
            }
            if (cutout != null) {
                val subject = Modifier.fillMaxSize().padding(3.dp)
                // A flat shadow, like everything else here: the subject's own shape, a little lower.
                Picture(cutout.url, subject.graphicsLayer { stepOut(pop.value, out, lean?.value, reach); alpha *= .28f * pop.value.coerceIn(0f, 1f); translationY += reach }, tint = skin.ink)
                Picture(cutout.url, subject.graphicsLayer { stepOut(pop.value, out, lean?.value, reach) }, meme.about ?: meme.name, onLoaded = { cutReady = true })
            }
        }
    }
}

/** [pop] 0 = in its place in the picture, 1 = out. */
private fun GraphicsLayerScope.stepOut(pop: Float, visible: Boolean, lean: Offset?, reach: Float) {
    alpha = if (visible) 1f else 0f
    transformOrigin = TransformOrigin(.5f, 1f)
    scaleX = 1f + .2f * pop
    scaleY = scaleX
    if (lean != null) {
        translationX = lean.x * reach
        translationY = lean.y * reach * .6f
        rotationZ = lean.x * 1.2f
    }
}

@Composable
private fun About(meme: Meme) {
    val context = LocalContext.current
    val reading = meme.reading == "waiting" || meme.reading == "running"
    if (reading && meme.about.isNullOrBlank()) Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        NoodleLine(null, Modifier.width(38.dp).height(16.dp))
        Text("Working out what this is", style = Type.small, color = skin.muted)
    }
    if (!meme.about.isNullOrBlank()) Text(meme.about, style = Type.body, color = skin.text)
    if (!meme.words.isNullOrBlank()) Row(
        Modifier.fillMaxWidth().background(skin.panel, RoundShape).border(2.dp, skin.line, RoundShape).padding(start = 14.dp, end = 4.dp, top = 6.dp, bottom = 6.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Column(Modifier.weight(1f).padding(vertical = 6.dp), verticalArrangement = Arrangement.spacedBy(2.dp)) {
            Text("The words in it", style = Type.tiny, color = skin.muted)
            Text(meme.words, style = Type.body, color = skin.text, maxLines = 6, overflow = TextOverflow.Ellipsis)
        }
        QuietIcon(Icons.Copy, "Copy the words", { copy(context, meme.words) })
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun Tags(tags: List<String>) {
    if (tags.isEmpty()) return
    FlowRow(horizontalArrangement = Arrangement.spacedBy(14.dp)) { tags.forEach { Text("#$it", style = Type.label, color = skin.accent) } }
}

@Composable
private fun Versions(versions: List<Version>, onPick: (Version) -> Unit) = Column(Modifier.padding(top = 28.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
    Text("Made from this", Modifier.padding(horizontal = 20.dp), style = Type.head, color = skin.text)
    LazyRow(contentPadding = PaddingValues(horizontal = 20.dp), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        items(versions, key = { it.id }) { v -> VersionTile(v, Modifier.height(136.dp)) { onPick(v) } }
    }
}

/** A finished version in its true shape. */
@OptIn(ExperimentalFoundationApi::class)
@Composable
fun VersionTile(version: Version, modifier: Modifier = Modifier, onClick: () -> Unit) = Chunky(
    onClick, modifier.aspectRatio(version.aspect.coerceIn(.45f, 2f), matchHeightConstraintsFirst = true), face = skin.panel, description = version.name ?: "Version",
) {
    Picture(version.urls.card ?: version.urls.poster, Modifier.fillMaxSize().padding(2.dp).clip(RoundShape), null, androidx.compose.ui.layout.ContentScale.Fit)
}

@Composable
private fun MoreFrom(graph: Graph, meme: Meme, ids: List<String>, doors: MemeDoors) = Column(Modifier.padding(top = 28.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
    Text("More from ${meme.friend?.name ?: "the shelf"}", Modifier.padding(horizontal = 20.dp), style = Type.head, color = skin.text)
    LazyRow(contentPadding = PaddingValues(horizontal = 20.dp), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        items(ids, key = { it }) { id ->
            val other = graph.memes[id] ?: return@items
            MemeCard(other, "more-${meme.id}", Modifier.width(140.dp)) { doors.meme(id, "more-${meme.id}") }
        }
    }
}

// ---- sheets

@Composable
private fun SendSheet(graph: Graph, model: MemeModel, meme: Meme, onClose: () -> Unit) = Sheet(onClose, "Send this page") {
    val context = LocalContext.current
    Text("The link opens for anyone who can reach your server. The file opens for everyone else.", style = Type.body, color = skin.muted)
    MainButton("Share the link", { model.link { url -> shareText(context, url); onClose() } }, Modifier.fillMaxWidth(), Icons.Link, busy = model.busy == "link")
    PlainButton("Take the page with you", {
        model.fetching("page") { Files.share(context, listOf(Files.fetchPage(graph, meme)), "text/html"); onClose() }
    }, Modifier.fillMaxWidth(), Icons.File, busy = model.busy == "page")
    if (meme.link != null) Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        TextLink("Copy the link", { copy(context, meme.link.url); onClose() }, icon = Icons.Copy)
        TextLink("Turn it off", { model.unlink(); onClose() }, color = skin.muted, icon = Icons.Close)
    }
}

@Composable
private fun MoreSheet(model: MemeModel, meme: Meme, onEdit: () -> Unit, onDelete: () -> Unit, onClose: () -> Unit) = Sheet(onClose) {
    Column {
        IndexRow(Icons.Edit, "Edit", null, onEdit)
        Rule()
        IndexRow(Icons.Refresh, "Look at it again", null, { model.readAgain(); onClose() })
        Rule()
        IndexRow(Icons.Trash, "Delete", "Kept for 30 days", onDelete)
    }
    val facts = listOfNotNull(
        meme.width?.let { "$it × ${meme.height}" }, meme.seconds?.let(Words::seconds), Words.size(meme.bytes), meme.addedAt?.let { "added " + Words.ago(it) },
    )
    Text(facts.joinToString(", "), style = Type.small, color = skin.muted)
}

@Composable
fun VersionSheet(graph: Graph, model: MemeModel, version: Version, doors: MemeDoors, onClose: () -> Unit) = Sheet(onClose) {
    val context = LocalContext.current
    var name by remember { mutableStateOf(version.name.orEmpty()) }
    Box(Modifier.fillMaxWidth().heightIn(max = 330.dp), Alignment.Center) {
        Box(Modifier.aspectRatio(version.aspect.coerceIn(.45f, 2.4f), matchHeightConstraintsFirst = version.aspect < 1.1f).clip(RoundShape).background(skin.ground).border(2.dp, skin.ink, RoundShape)) {
            Picture(version.urls.card ?: version.urls.poster, Modifier.fillMaxSize(), version.name)
            if (version.isVideo) LoopVideo(version.urls.file, Modifier.fillMaxSize()) else Picture(version.urls.file, Modifier.fillMaxSize())
        }
    }
    Field(name, { name = it }, hint = "Name", trailing = {
        if (name.isNotBlank() && name != version.name) QuietIcon(Icons.Check, "Save the name", { model.renameVersion(version, name.trim()) }, tint = skin.accent)
    })
    Text(describe(version), style = Type.small, color = skin.muted)
    Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        MainButton("Share", { model.fetching("share") { shareVersion(context, graph, version) } }, Modifier.weight(1f), Icons.Share, busy = model.busy == "share")
        PlainButton("Save", {
            model.fetching("save") { Files.saveToGallery(context, Files.fetch(graph, version), version.mime); graph.say("Saved to the gallery."); onClose() }
        }, Modifier.weight(1f), Icons.Save, busy = model.busy == "save")
    }
    Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
        if (version.recipe != null) TextLink("Remix this", { onClose(); doors.remix(version.id) }, icon = Icons.Remix)
        TextLink("Other sizes", { onClose(); doors.serve(version.id) }, icon = Icons.Serve)
        TextLink("Delete", { model.deleteVersion(version); onClose() }, color = skin.muted, icon = Icons.Trash)
    }
}

fun describe(v: Version): String = listOfNotNull(
    v.format.uppercase(), v.width?.let { "$it × ${v.height}" }, v.seconds?.takeIf { it > 0 }?.let(Words::seconds), Words.size(v.bytes), if (v.overLimit) "over the limit" else null,
    v.madeBy?.takeIf { it != "you" }?.let { "made by $it" },
).joinToString(", ")

/** Straight to the version's own app when it is installed, else the system sheet. */
suspend fun shareVersion(context: Context, graph: Graph, version: Version) {
    Files.share(context, listOf(Files.fetch(graph, version)), version.mime, com.openvibes.memeserver.logic.shareTarget(version.platform))
}

fun copy(context: Context, text: String) = context.getSystemService(ClipboardManager::class.java).setPrimaryClip(ClipData.newPlainText("Meme Server", text))

fun shareText(context: Context, text: String) =
    context.startActivity(Files.chooser(context, Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, text)))
