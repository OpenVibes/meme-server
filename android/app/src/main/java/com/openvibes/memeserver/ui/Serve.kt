package com.openvibes.memeserver.ui

import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.spring
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.slideInVertically
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.background
import androidx.compose.foundation.border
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
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.openvibes.memeserver.data.Files
import com.openvibes.memeserver.data.Platform
import com.openvibes.memeserver.data.Version
import com.openvibes.memeserver.logic.Words
import com.openvibes.memeserver.logic.shareTarget
import com.openvibes.memeserver.stickers.StickerShelf
import com.openvibes.memeserver.ui.studio.Checks
import com.openvibes.memeserver.ui.studio.RecipeThumb
import com.openvibes.memeserver.ui.studio.Tile

@Composable
fun ServeScreen(model: ServeModel, back: () -> Unit, onStickers: () -> Unit) = Column(Modifier.fillMaxSize().background(skin.ground)) {
    TopBar(if (model.served.isEmpty()) "Serve" else "Ready", if (model.served.isEmpty()) back else model::again, Modifier.statusBarsPadding())
    AnimatedContent(
        model.served.isNotEmpty(), Modifier.weight(1f), label = "served",
        transitionSpec = { (fadeIn(tween(220, 80)) + slideInVertically(spring(dampingRatio = .8f, stiffness = 300f)) { it / 10 }) togetherWith fadeOut(tween(120)) },
    ) { done -> if (done) Served(model, onStickers) else Pick(model) }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun Pick(model: ServeModel) = Column(Modifier.fillMaxSize()) {
    val catalogue by model.graph.catalogue.collectAsState()
    LazyColumn(Modifier.weight(1f), contentPadding = PaddingValues(bottom = 20.dp)) {
        item { SourceRow(model) }
        catalogue.platforms.groupBy { it.group.ifBlank { "Other" } }.forEach { (group, platforms) ->
            item(key = group) {
                Text(group, Modifier.padding(start = 20.dp, top = 22.dp, bottom = 10.dp), style = Type.head, color = skin.text)
                FlowRow(Modifier.padding(horizontal = 20.dp), horizontalArrangement = Arrangement.spacedBy(14.dp), verticalArrangement = Arrangement.spacedBy(16.dp)) {
                    platforms.forEach { p -> PlatformTile(model, p, p.id in model.ticked) { model.toggle(p.id) } }
                }
            }
        }
    }
    Column(Modifier.fillMaxWidth().padding(horizontal = 18.dp).padding(top = 10.dp).navigationBarsPadding().padding(bottom = 12.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
        model.problem?.let { Notice(it) }
        val job = model.job
        if (job != null) Row(Modifier.fillMaxWidth().heightIn(min = 56.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(14.dp)) {
            NoodleLine(job.progress.toFloat().takeIf { it > 0 }, Modifier.width(110.dp).height(24.dp), track = skin.line)
            Text(job.note?.takeIf { it.isNotBlank() } ?: "Serving", style = Type.label, color = skin.text, maxLines = 2, overflow = TextOverflow.Ellipsis)
        } else {
            val n = model.picked.size
            MainButton(if (n == 0) "Tick where it goes" else if (n == 1) "Serve" else "Serve $n", model::serve, Modifier.fillMaxWidth(), Icons.Serve, enabled = n > 0)
        }
    }
}

@Composable
private fun SourceRow(model: ServeModel) {
    if (model.sources.size < 2) return
    LazyRow(contentPadding = PaddingValues(horizontal = 20.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        items(model.sources, key = { it.key }) { s ->
            val name = when (s) { Source.AsItCame -> "As it came"; is Source.Draft -> "From the Studio"; is Source.Made -> s.version.name?.takeIf { it.isNotBlank() } ?: "Made ${Words.ago(s.version.createdAt.orEmpty())}" }
            Tile(name, s.key == model.source.key, { model.use(s) }, width = 92.dp, height = 74.dp) {
                when (s) {
                    Source.AsItCame -> Picture(model.meme?.urls?.card, Modifier.fillMaxSize())
                    is Source.Draft -> RecipeThumb(model.graph, model.memeId, remember(s) { s.recipe.copy(motion = null) }, Modifier.fillMaxSize())
                    is Source.Made -> Picture(s.version.urls.card ?: s.version.urls.poster, Modifier.fillMaxSize())
                }
            }
        }
    }
}

/** The meme in this platform's own shape: what will be cropped, filled or left see-through shows before anything is made. */
@Composable
private fun PlatformTile(model: ServeModel, p: Platform, on: Boolean, onClick: () -> Unit) {
    val shape = if (p.width != null && p.height != null && p.width > 0 && p.height > 0) p.width.toFloat() / p.height else model.aspect.coerceIn(.4f, 2.5f)
    val long = 112.dp
    val w = if (shape >= 1) long else long * shape
    val h = if (shape >= 1) long / shape else long
    val tick by animateFloatAsState(if (on) 1f else 0f, spring(dampingRatio = .5f, stiffness = 700f), label = "tick")
    Column(Modifier.width(maxOf(w, 74.dp * LocalDensity.current.fontScale)), horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Box {
            Chunky(onClick, Modifier.size(w, h + 4.dp), face = skin.panel, edge = if (on) skin.accentEdge else skin.ink, line = if (on) skin.accent else skin.ink, corner = 10.dp, held = on, description = p.name) {
                Box(Modifier.fillMaxSize().padding(2.dp).clip(RoundedCornerShape(8.dp))) {
                    if (p.transparent) Checks()
                    val recipe = model.recipe
                    if (recipe != null) RecipeThumb(model.graph, model.memeId, remember(recipe) { recipe.copy(motion = null) }, Modifier.fillMaxSize(), max = 260, platform = p.id)
                    else Picture((model.source as? Source.Made)?.version?.urls?.card, Modifier.fillMaxSize())
                }
            }
            if (tick > .01f) Box(
                Modifier.align(Alignment.TopEnd).offset(7.dp, (-7).dp).graphicsLayer { scaleX = tick; scaleY = tick }.size(26.dp).background(skin.accent, CircleShape).border(2.dp, skin.ink, CircleShape),
                Alignment.Center,
            ) { Icon(Icons.Check, null, Modifier.size(15.dp), tint = skin.onAccent) }
        }
        Text(p.name, style = Type.tiny, color = if (on) skin.text else skin.muted, maxLines = 2, textAlign = TextAlign.Center)
    }
}

// ---- after serving

@Composable
private fun Served(model: ServeModel, onStickers: () -> Unit) = Column(Modifier.fillMaxSize()) {
    val context = LocalContext.current
    LazyColumn(Modifier.weight(1f), contentPadding = PaddingValues(horizontal = 18.dp, vertical = 6.dp)) {
        items(model.served, key = { it.id }) { v ->
            ServedRow(model, v, onStickers)
            Rule()
        }
    }
    Row(Modifier.fillMaxWidth().padding(horizontal = 18.dp).padding(top = 10.dp).navigationBarsPadding().padding(bottom = 12.dp), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        PlainButton("More sizes", model::again, Modifier.weight(1f), Icons.Size)
        PlainButton(if (model.served.size > 1) "Save all" else "Save", {
            model.fetching("all") {
                model.served.forEach { Files.saveToGallery(context, Files.fetch(model.graph, it), it.mime) }
                model.graph.say(if (model.served.size > 1) "Saved ${model.served.size} to the gallery." else "Saved to the gallery.")
            }
        }, Modifier.weight(1f), Icons.Save, busy = model.busy == "all")
    }
}

@Composable
private fun ServedRow(model: ServeModel, v: Version, onStickers: () -> Unit) {
    val context = LocalContext.current
    val catalogue by model.graph.catalogue.collectAsState()
    val platform = catalogue.platform(v.platform)
    val target = shareTarget(v.platform)
    val direct = remember(target) { Files.installed(context, target) }
    val sticker = v.platform == StickerShelf.PLATFORM
    Row(Modifier.fillMaxWidth().padding(vertical = 14.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(14.dp)) {
        Box(Modifier.size(84.dp), Alignment.Center) {
            Box(Modifier.aspectRatio(v.aspect.coerceIn(.4f, 2.4f), matchHeightConstraintsFirst = v.aspect < 1).clip(RoundedCornerShape(8.dp)).background(skin.panel)) {
                if (platform?.transparent == true) Checks()
                Picture(v.urls.card ?: v.urls.poster, Modifier.fillMaxSize())
            }
        }
        Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
            Text(platform?.name ?: v.name ?: "Meme", style = Type.head, color = skin.text)
            Text(describe(v), style = Type.small, color = skin.muted)
            fitNote(v, platform)?.let { Text(it, style = Type.small, color = if (v.overLimit) skin.accent else skin.muted) }
            Row(Modifier.padding(top = 6.dp), horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
                when {
                    sticker -> ShareKey("Sticker pack", false, onStickers)
                    else -> ShareKey(if (direct) target!!.name else "Share", model.busy == v.id) { model.fetching(v.id) { Files.share(context, listOf(Files.fetch(model.graph, v)), v.mime, target) } }
                }
                if (direct || sticker) QuietIcon(Icons.Share, "Share somewhere else", { model.fetching(v.id) { Files.share(context, listOf(Files.fetch(model.graph, v)), v.mime) } })
                QuietIcon(Icons.Save, "Save to the gallery", { model.fetching(v.id) { Files.saveToGallery(context, Files.fetch(model.graph, v), v.mime); model.graph.say("Saved to the gallery.") } })
            }
        }
    }
}

@Composable
private fun ShareKey(text: String, busy: Boolean, onClick: () -> Unit) = Chunky(onClick, Modifier.height(43.dp), face = skin.accent, edge = skin.accentEdge, depth = 3.dp, enabled = !busy) {
    Text(text, Modifier.padding(horizontal = 16.dp), style = Type.label, color = skin.onAccent, maxLines = 1)
}

/** What the app's limits did to it, if anything. */
fun fitNote(v: Version, p: Platform?): String? {
    if (p == null) return null
    val limit = (if (v.moves) p.maxBytesAnimated ?: p.maxBytes else p.maxBytes)?.let(Words::size)
    return when {
        v.overLimit -> "Still over ${limit ?: "the limit"}. The app may refuse it or squeeze it."
        p.width != null && v.width != null && v.width < p.width -> "Made smaller to stay under ${limit ?: "the limit"}."
        else -> null
    }
}
