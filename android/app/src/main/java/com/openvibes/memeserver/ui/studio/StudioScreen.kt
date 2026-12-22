package com.openvibes.memeserver.ui.studio

import androidx.activity.compose.BackHandler
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.SizeTransform
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.spring
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.slideInVertically
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.isImeVisible
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.openvibes.memeserver.ui.Appear
import com.openvibes.memeserver.ui.Choices
import com.openvibes.memeserver.ui.Chunky
import com.openvibes.memeserver.ui.Field
import com.openvibes.memeserver.ui.Icons
import com.openvibes.memeserver.ui.MainButton
import com.openvibes.memeserver.ui.NoodleLine
import com.openvibes.memeserver.ui.Notice
import com.openvibes.memeserver.ui.NotifyHint
import com.openvibes.memeserver.ui.PlainButton
import com.openvibes.memeserver.ui.QuietIcon
import com.openvibes.memeserver.ui.Sheet
import com.openvibes.memeserver.ui.Type
import com.openvibes.memeserver.ui.copy
import com.openvibes.memeserver.ui.skin
import kotlinx.coroutines.launch

class StudioDoors(val close: () -> Unit, val serve: () -> Unit)

/** The picture in the middle, one row of tools under it, and the open tool's own controls in between. */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun StudioScreen(model: StudioModel, doors: StudioDoors) {
    var sheet by rememberSaveable { mutableStateOf<String?>(null) }
    val typing = WindowInsets.isImeVisible
    val scope = rememberCoroutineScope()
    BackHandler(model.tool != null) { model.tool = null; model.select(null) }
    Column(Modifier.fillMaxSize().background(skin.ground).statusBarsPadding().imePadding()) {
        Row(Modifier.fillMaxWidth().height(60.dp).padding(horizontal = 8.dp), verticalAlignment = Alignment.CenterVertically) {
            QuietIcon(Icons.Close, "Close the Studio", doors.close, tint = skin.text)
            QuietIcon(Icons.Undo, "Undo", model::undo, tint = skin.text, enabled = model.canUndo)
            QuietIcon(Icons.Redo, "Redo", model::redo, tint = skin.text, enabled = model.canRedo)
            if (model.canPlay) QuietIcon(if (model.play) Icons.Pause else Icons.Play, if (model.play) "Hold still" else "Play", model::togglePlay, tint = skin.text)
            Spacer(Modifier.weight(1f))
            SmallKey("Save", model.ready, main = false) { sheet = "save" }
            Spacer(Modifier.width(8.dp))
            SmallKey("Serve", model.ready, main = true) { scope.launch { model.flush(); doors.serve() } }
        }
        Box(Modifier.weight(1f).fillMaxWidth()) {
            StudioCanvas(model, Modifier.fillMaxSize())
            model.problem?.let { Notice(it, Modifier.align(Alignment.BottomCenter).padding(12.dp), action = "Try again", onAction = model::redraw) }
        }
        WorkStrip(model)
        if (model.ready) AnimatedContent(
            model.tool, Modifier.fillMaxWidth(), label = "tool",
            transitionSpec = {
                (fadeIn(tween(160, delayMillis = 60)) + slideInVertically(tween(220)) { it / 6 }) togetherWith fadeOut(tween(90)) using SizeTransform(clip = true) { _, _ -> spring(stiffness = 600f) }
            },
        ) { tool ->
            if (tool == null) Spacer(Modifier.fillMaxWidth())
            else Column(
                Modifier.fillMaxWidth().background(skin.panel).lineOnTop(skin.line).heightIn(max = 316.dp).verticalScroll(rememberScrollState()).padding(vertical = 14.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                when (tool) {
                    Tool.TEXT -> TextPanel(model) { sheet = "ideas" }
                    Tool.PICTURE -> PicturePanel(model)
                    Tool.BACKGROUND -> BackgroundPanel(model)
                    Tool.STICKERS -> StickerPanel(model)
                    Tool.EFFECTS -> EffectsPanel(model)
                    Tool.MOVE -> MovePanel(model)
                    Tool.SIZE -> SizePanel(model)
                }
            }
        }
        if (!typing) ToolBar(model)
    }
    when (sheet) {
        "save" -> SaveSheet(model, done = { sheet = null; doors.close() }) { sheet = null }
        "ideas" -> IdeaSheet(model) { sheet = null }
    }
}

private fun Modifier.lineOnTop(color: Color) = drawBehind { drawRect(color, size = androidx.compose.ui.geometry.Size(size.width, 1.dp.toPx())) }

@Composable
private fun SmallKey(text: String, enabled: Boolean, main: Boolean, onClick: () -> Unit) =
    Chunky(onClick, Modifier.height(43.dp), face = if (main) skin.accent else skin.raised, edge = if (main) skin.accentEdge else skin.ink, depth = 3.dp, enabled = enabled) {
        Text(text, Modifier.padding(horizontal = 16.dp), style = Type.label, color = if (main) skin.onAccent else skin.text)
    }

@Composable
private fun ToolBar(model: StudioModel) = Row(
    Modifier.fillMaxWidth().background(skin.panel).lineOnTop(skin.line).navigationBarsPadding().padding(horizontal = 4.dp, vertical = 6.dp),
) {
    Tool.entries.forEach { tool ->
        val on = model.tool == tool
        val lift by animateFloatAsState(if (on) 1f else 0f, spring(dampingRatio = .55f, stiffness = 700f), label = "tool")
        Column(
            Modifier.weight(1f).height(54.dp).clickable(remember { MutableInteractionSource() }, null, enabled = model.ready, role = Role.Tab) {
                model.tool = if (on) null else tool
                if (tool == Tool.TEXT && model.selectedLayer?.isText != true) model.select(null)
            }.semantics { selected = on },
            horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.Center,
        ) {
            Box(
                Modifier.graphicsLayer { translationY = -2.dp.toPx() * lift }.size(42.dp, 29.dp).background(skin.accent.copy(alpha = lift.coerceIn(0f, 1f)), RoundedCornerShape(10.dp)),
                Alignment.Center,
            ) { Icon(iconOf(tool), null, Modifier.size(20.dp), tint = if (on) skin.onAccent else skin.muted) }
            // seven names in one row have no room to grow with the phone's text size
            Text(tool.label, style = Type.tiny.copy(fontSize = with(LocalDensity.current) { 10.5.dp.toSp() }), color = if (on) skin.text else skin.muted, maxLines = 1)
        }
    }
}

private fun iconOf(tool: Tool) = when (tool) {
    Tool.TEXT -> Icons.Text
    Tool.PICTURE -> Icons.Picture
    Tool.BACKGROUND -> Icons.Background
    Tool.STICKERS -> Icons.Sticker
    Tool.EFFECTS -> Icons.Effects
    Tool.MOVE -> Icons.Move
    Tool.SIZE -> Icons.Size
}

/** What a model is doing for this picture, with the server's own words for it. */
@Composable
private fun WorkStrip(model: StudioModel) = Appear(model.working != null && model.working != "save") {
    Column {
        Row(
            Modifier.fillMaxWidth().padding(horizontal = 18.dp).height(40.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            NoodleLine(model.workProgress, Modifier.width(64.dp).height(18.dp), track = skin.line)
            val what = when (model.working) {
                "cutout" -> "Cutting out"
                "upscale" -> "Making it bigger"
                "words" -> "Looking for words"
                "erase" -> "Painting the words out"
                "clip" -> "Making it move. This takes a minute or two."
                "background" -> "Painting a background"
                "captions" -> "Thinking of captions"
                "upload" -> "Sending the picture"
                else -> ""
            }
            Text(model.workNote?.takeIf { it.isNotBlank() } ?: what, style = Type.small, color = skin.muted, maxLines = 1, overflow = TextOverflow.Ellipsis)
        }
        NotifyHint(model.graph, slow = model.working != null, Modifier.padding(horizontal = 18.dp))
    }
}

@Composable
private fun SaveSheet(model: StudioModel, done: () -> Unit, onClose: () -> Unit) = Sheet(onClose, "Save a version") {
    var name by rememberSaveable { mutableStateOf("") }
    var format by rememberSaveable { mutableStateOf("auto") }
    val moves = model.canPlay
    Field(name, { name = it }, label = "Name", hint = "Not needed")
    Row(Modifier.horizontalScroll(rememberScrollState())) {
        Choices(listOf("auto" to "Best fit") + (if (moves) listOf("gif" to "GIF", "mp4" to "MP4", "webp" to "WebP") else listOf("png" to "PNG", "jpg" to "JPG", "webp" to "WebP")), format, { format = it })
    }
    Hint(if (moves) "It lands on the meme's page when it's drawn. Moving ones take a few seconds." else "It lands on the meme's page when it's drawn.")
    MainButton("Save", { model.save(name.trim(), format, done) }, Modifier.fillMaxWidth(), Icons.Save, busy = model.working == "save")
}

@Composable
private fun IdeaSheet(model: StudioModel, onClose: () -> Unit) = Sheet(onClose, "Idea?") {
    var hint by rememberSaveable { mutableStateOf("") }
    var language by rememberSaveable { mutableStateOf("en") }
    Field(hint, { hint = it }, hint = "What's it about? Not needed")
    Choices(listOf("en" to "English", "hi" to "Hindi", "hinglish" to "Hinglish"), language, { language = it })
    val busy = model.working == "captions"
    if (model.captions.isEmpty() || busy) {
        MainButton("Ask for six", { model.ideas(hint.trim(), language) }, Modifier.fillMaxWidth(), Icons.Idea, enabled = model.working == null || busy, busy = busy)
        if (busy) Hint(model.workNote ?: "The model on your server is thinking.")
    } else {
        model.captions.forEach { c ->
            Chunky({ model.use(c); onClose() }, Modifier.fillMaxWidth()) {
                Column(Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 12.dp), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                    c.top?.takeIf { it.isNotBlank() }?.let { Text(it, style = Type.label, color = skin.text) }
                    c.bottom?.takeIf { it.isNotBlank() }?.let { Text(it, style = Type.label, color = if (c.top.isNullOrBlank()) skin.text else skin.muted) }
                }
            }
        }
        PlainButton("Six more", { model.ideas(hint.trim(), language) }, Modifier.fillMaxWidth(), Icons.Shuffle, enabled = model.working == null)
    }
}
