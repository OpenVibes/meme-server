package com.openvibes.memeserver.ui.studio

import androidx.compose.foundation.background
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.material3.Icon
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.unit.dp
import com.openvibes.memeserver.logic.Fx
import com.openvibes.memeserver.logic.Layer
import com.openvibes.memeserver.logic.Motion
import com.openvibes.memeserver.logic.Recipe
import com.openvibes.memeserver.logic.Size
import com.openvibes.memeserver.logic.Words
import com.openvibes.memeserver.ui.Chip
import com.openvibes.memeserver.ui.Choices
import com.openvibes.memeserver.ui.Field
import com.openvibes.memeserver.ui.Icons
import com.openvibes.memeserver.ui.MainButton
import com.openvibes.memeserver.ui.QuietIcon
import com.openvibes.memeserver.ui.Sheet
import com.openvibes.memeserver.ui.Slide
import com.openvibes.memeserver.ui.Swatches
import com.openvibes.memeserver.ui.copy
import com.openvibes.memeserver.ui.skin
import com.openvibes.memeserver.ui.toTheEdges
import kotlin.math.roundToInt

/** The picture filling a square, so every tile shows the same part of it. */
private fun StudioModel.square(side: Int): Recipe {
    val asset = assets.firstOrNull { it.id == pictureLayer?.asset }
    val aspect = (asset?.width ?: meme?.width ?: 1).toDouble() / (asset?.height ?: meme?.height ?: 1)
    return bare(maxOf(1.0, aspect).coerceAtMost(4.0)).copy(size = Size(width = side, height = side))
}

@Composable
fun EffectsPanel(model: StudioModel) {
    val layer = model.selectedLayer
    var onLayer by rememberSaveable(layer?.id) { mutableStateOf(false) }
    val target = layer?.id?.takeIf { onLayer }
    val active = if (target == null) model.recipe.effects else layer?.effects.orEmpty()
    var last by rememberSaveable { mutableStateOf<String?>(null) }
    val all = model.catalogue.effects
    var group by rememberSaveable { mutableStateOf<String?>(null) }
    val base = remember(model.pictureLayer?.asset, model.assets) { model.square(200) }

    Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()).padding(horizontal = 18.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        if (layer != null) {
            Chip("Whole meme", !onLayer, { onLayer = false })
            Chip(if (layer.isPicture) "This picture" else if (layer.isText) "These words" else "This sticker", onLayer, { onLayer = true })
            Box(Modifier.width(2.dp).height(38.dp).background(skin.line))
        }
        Chip("All", group == null, { group = null })
        all.map { it.group }.distinct().filter { it.isNotBlank() }.forEach { g -> Chip(g, group == g, { group = g }) }
    }
    LazyRow(contentPadding = PaddingValues(horizontal = 18.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        items(all.filter { group == null || it.group == group }, key = { it.id }) { e ->
            val on = active.any { it.id == e.id }
            val fx = Fx(e.id, e.amount, e.colors.getOrNull(0), e.colors.getOrNull(1))
            Tile(e.name, on, {
                if (on && last != e.id) last = e.id
                else {
                    model.effects(target) { list -> if (on) list.filterNot { it.id == e.id } else if (list.size < 12) list + fx else list }
                    last = if (on) active.lastOrNull { it.id != e.id }?.id else e.id
                }
            }) { RecipeThumb(model, remember(base, e) { base.copy(effects = listOf(fx)) }, Modifier.fillMaxSize(), max = 200) }
        }
    }
    val shown = active.firstOrNull { it.id == last } ?: active.lastOrNull()
    if (shown != null) Column(Modifier.padding(horizontal = 18.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
        fun change(live: Boolean, f: (Fx) -> Fx) = model.effects(target, live) { list -> list.map { if (it.id == shown.id) f(it) else it } }
        val info = all.firstOrNull { it.id == shown.id }
        Row(verticalAlignment = Alignment.CenterVertically) {
            Slide((shown.amount ?: info?.amount ?: .6).toFloat(), { v -> change(true) { it.copy(amount = round3(v)) } }, Modifier.weight(1f), label = info?.name ?: shown.id, onDone = model::commit)
            QuietIcon(Icons.Close, "Take ${info?.name ?: shown.id} off", { model.effects(target) { list -> list.filterNot { it.id == shown.id } } })
        }
        if (!info?.colors.isNullOrEmpty()) {
            Swatches(shown.color ?: info?.colors?.getOrNull(0), { c -> change(false) { it.copy(color = c) } }, own = model.ownColours(), label = "Dark")
            Swatches(shown.color2 ?: info?.colors?.getOrNull(1), { c -> change(false) { it.copy(color2 = c) } }, own = model.ownColours(), label = "Light")
        }
    }
}

@Composable
fun MovePanel(model: StudioModel) {
    val now = model.recipe.motion
    var animating by rememberSaveable { mutableStateOf(false) }
    val base = remember(model.pictureLayer?.asset, model.assets) { model.square(160) }
    val hasText = model.recipe.layers.any { it.isText }
    val row = rememberLazyListState(model.catalogue.motions.indexOfFirst { it.id == now?.id }.coerceAtLeast(0))
    LazyRow(state = row, contentPadding = PaddingValues(horizontal = 18.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        item { IconTile("Still", Icons.Pause, { model.motion(null) }, on = now == null) }
        item { IconTile("With words", Icons.Film, { animating = true }, enabled = model.working == null && model.catalogue.ready("clip")) }
        items(model.catalogue.motions, key = { it.id }) { m ->
            val ready = !m.needsModel || model.catalogue.ready(m.id)
            val wordsOnly = m.targets.all { it == "text" }
            Tile(m.name, now?.id == m.id, {
                val target = now?.target?.takeIf { it in m.targets } ?: m.targets.firstOrNull()
                model.motion(Motion(m.id, amount = m.amount, target = target).withSeconds(m.seconds))
            }, enabled = ready && (hasText || !wordsOnly)) {
                val show = remember(base, m) {
                    val r = if (wordsOnly) base.plus(Layer.text("t", "Words", "classic", null, .5).copy(size = .28, color = "#FFFFFF", stroke = "#000000", strokeWidth = .08)) else base
                    r.copy(motion = Motion(m.id, amount = m.amount, target = m.targets.firstOrNull(), seconds = minOf(m.seconds, 1.6), fps = 8))
                }
                if (ready) RecipeThumb(model, show, Modifier.fillMaxSize(), max = 160, animated = true) else Icon(Icons.Move, null, Modifier.size(24.dp), tint = skin.muted)
            }
        }
    }
    Column(Modifier.padding(horizontal = 18.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
        if (now != null) {
            val info = model.catalogue.motions.firstOrNull { it.id == now.id }
            Row(Modifier.toTheEdges(18.dp).horizontalScroll(rememberScrollState()).padding(horizontal = 18.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                if (info != null && info.targets.size > 1) {
                    info.targets.forEach { t ->
                        Chip(when (t) { "picture" -> "The picture"; "text" -> "The words"; else -> "All of it" }, now.target == t, { model.motion(now.copy(target = t)) }, enabled = t != "text" || hasText)
                    }
                    Box(Modifier.width(2.dp).height(38.dp).background(skin.line))
                }
                Chip("Round and round", (now.loop ?: "loop") == "loop", { model.motion(now.copy(loop = null)) })
                Chip("There and back", now.loop == "pingpong", { model.motion(now.copy(loop = "pingpong")) })
            }
            Slide((now.amount ?: .5).toFloat(), { v -> model.motion(now.copy(amount = round3(v)), live = true) }, label = "How much", onDone = model::commit)
            val seconds = now.seconds ?: 1.6
            Slide(seconds.toFloat(), { v -> model.motion(now.withSeconds((v * 10).roundToInt() / 10.0), live = true) }, label = "Length", shown = Words.seconds(seconds), range = .4f..6f, onDone = model::commit)
        }
        if (!model.catalogue.ready("clip")) Hint("With words: the video model isn't ready on the server.")
    }
    if (animating) Sheet({ animating = false }, "Animate with words") {
        var words by rememberSaveable { mutableStateOf("") }
        var seconds by rememberSaveable { mutableStateOf(2) }
        var amount by rememberSaveable { mutableStateOf(.5f) }
        Hint("Say what happens. The model on your server draws the frames; your text stays crisp on top.")
        Field(words, { words = it }, hint = "slurps the noodles and blinks", lines = 3)
        Choices(listOf(2 to "2 s", 3 to "3 s", 4 to "4 s"), seconds, { seconds = it })
        Slide(amount, { amount = it }, label = "How much")
        MainButton("Animate", { model.clip(words.trim(), seconds, round3(amount)); animating = false }, Modifier.fillMaxWidth(), Icons.Film, enabled = words.isNotBlank())
        Hint("Takes a minute or two. You can leave; it lands in Picture, under Swap.")
    }
}
