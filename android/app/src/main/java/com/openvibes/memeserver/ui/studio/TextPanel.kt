package com.openvibes.memeserver.ui.studio

import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.isImeVisible
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.platform.LocalSoftwareKeyboardController
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.unit.dp
import com.openvibes.memeserver.logic.Backdrop
import com.openvibes.memeserver.logic.Layer
import com.openvibes.memeserver.logic.Recipe
import com.openvibes.memeserver.logic.Size
import com.openvibes.memeserver.ui.Choices
import com.openvibes.memeserver.ui.Field
import com.openvibes.memeserver.ui.IconKey
import com.openvibes.memeserver.ui.Icons
import com.openvibes.memeserver.ui.QuietIcon
import com.openvibes.memeserver.ui.Slide
import com.openvibes.memeserver.ui.Swatches
import com.openvibes.memeserver.ui.TextLink
import com.openvibes.memeserver.ui.Type
import com.openvibes.memeserver.ui.copy
import com.openvibes.memeserver.ui.skin
import kotlin.math.roundToInt
import kotlinx.coroutines.delay

@Composable
fun TextPanel(model: StudioModel, onIdea: () -> Unit) {
    val layer = model.selectedLayer?.takeIf { it.isText }
    if (layer == null) NewText(model, onIdea) else key(layer.id) { EditText(model, layer) }
}

@Composable
private fun NewText(model: StudioModel, onIdea: () -> Unit) {
    Row(Modifier.fillMaxWidth().padding(start = 18.dp, end = 10.dp), verticalAlignment = Alignment.CenterVertically) {
        Text("Add words", Modifier.weight(1f), style = Type.head, color = skin.text)
        TextLink("Idea?", onIdea, icon = Icons.Idea)
    }
    StyleRow(model, null) { style ->
        val taken = model.recipe.layers.filter { it.isText }.map { it.y }
        val y = when {
            taken.none { it < .3 } -> .09
            taken.none { it > .7 } -> .91
            else -> .5
        }
        model.addText(style, y)
    }
    if (model.recipe.layers.any { it.isText }) Hint("Tap words in the picture to change them.", Modifier.padding(horizontal = 18.dp))
}

@Composable
private fun StyleRow(model: StudioModel, picked: String?, onPick: (String) -> Unit) = LazyRow(contentPadding = PaddingValues(horizontal = 18.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
    items(model.catalogue.textStyles, key = { it.id }) { style ->
        val look = remember(style) { sample(Layer.text("t", "Words", style.id, style.defaults, .5).copy(size = .36)) }
        Tile(style.name, style.id == picked, { onPick(style.id) }, width = 96.dp, height = 62.dp) { RecipeThumb(model, look, Modifier.fillMaxSize()) }
    }
}

/** A text on a plain ground: the same drawing for every meme, so it is asked for once. */
private fun sample(text: Layer) = Recipe(size = Size(width = 240, height = 156), background = Backdrop("color", color = "#4A3A2F"), layers = listOf(text))

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun EditText(model: StudioModel, layer: Layer) {
    val id = layer.id
    val typing = WindowInsets.isImeVisible
    val focus = remember { FocusRequester() }
    val keyboard = LocalSoftwareKeyboardController.current
    var tab by rememberSaveable { mutableStateOf("Style") }
    LaunchedEffect(model.writing) { if (model.writing > 0) { focus.requestFocus(); keyboard?.show() } }
    LaunchedEffect(layer.text) { delay(700); model.commit() }
    DisposableEffect(id) { onDispose { model.commit() } }

    Row(Modifier.fillMaxWidth().padding(start = 18.dp, end = 10.dp), verticalAlignment = Alignment.CenterVertically) {
        Field(
            layer.text?.takeIf { it != StudioModel.NO_WORDS }.orEmpty(),
            { words -> model.layer(id, live = true) { it.copy(text = words.take(Recipe.MAX_TEXT).ifEmpty { StudioModel.NO_WORDS }) } },
            Modifier.weight(1f).focusRequester(focus), hint = StudioModel.NO_WORDS, lines = 3,
            keyboard = KeyboardOptions(capitalization = KeyboardCapitalization.Sentences),
        )
        if (typing) QuietIcon(Icons.Check, "Done writing", { keyboard?.hide(); model.commit() }, tint = skin.accent)
        else QuietIcon(Icons.Trash, "Remove these words", { model.remove(id) })
    }
    if (typing) return StyleRow(model, layer.style) { model.restyle(id, it) }

    Choices(listOf("Style", "Font", "Colour", "Shape").map { it to it }, tab, { tab = it }, Modifier.horizontalScroll(rememberScrollState()).padding(horizontal = 18.dp))
    when (tab) {
        "Style" -> StyleRow(model, layer.style) { model.restyle(id, it) }
        "Font" -> LazyRow(contentPadding = PaddingValues(horizontal = 18.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            items(model.catalogue.fonts, key = { it.id }) { font ->
                val look = remember(font) { sample(Layer(id = "t", type = Layer.TEXT, w = .9, text = font.name, style = "plain", font = font.id, size = .3, color = "#FFFFFF", align = "center")) }
                Tile(font.name, font.id == layer.font, { model.layer(id) { it.copy(font = font.id) } }, width = 96.dp, height = 62.dp) { RecipeThumb(model, look, Modifier.fillMaxSize()) }
            }
        }
        "Colour" -> Column(Modifier.padding(horizontal = 18.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            val own = remember(model.meme?.theme) { model.ownColours() }
            Swatches(layer.color, { c -> model.layer(id) { it.copy(color = c) } }, own = own, label = "Words")
            if (layer.style in BOXED) Swatches(layer.box, { c -> model.layer(id) { it.copy(box = c) } }, own = own, label = "Behind")
            else {
                Swatches(layer.stroke, { c -> model.layer(id) { it.copy(stroke = c, strokeWidth = it.strokeWidth?.takeIf { w -> w > 0 } ?: .08) } }, own = own, label = "Edge")
                Slide((layer.strokeWidth ?: 0.0).toFloat(), { v -> model.layer(id, live = true) { it.copy(strokeWidth = round3(v), stroke = it.stroke ?: "#000000") } }, label = "Edge width", range = 0f..0.2f, onDone = model::commit)
            }
        }
        else -> Column(Modifier.padding(horizontal = 18.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
                listOf("left" to Icons.Left, "center" to Icons.Center, "right" to Icons.Right).forEach { (align, icon) ->
                    IconKey(icon, "Align $align", { model.layer(id) { it.copy(align = align) } }, on = (layer.align ?: "center") == align)
                }
                Spacer(Modifier.width(8.dp))
                IconKey(Icons.Upper, "Capitals", { model.layer(id) { it.copy(upper = it.upper != true) } }, on = layer.upper == true)
                IconKey(Icons.Front, "Bring to the front", { model.edit { r -> r.reorder(id, 1) } })
                IconKey(Icons.Behind, "Send back", { model.edit { r -> r.reorder(id, -1) } })
            }
            if (layer.style == "bubble") Choices(listOf("left" to "Tail left", "right" to "Tail right", "none" to "No tail"), layer.tail ?: "left", { t -> model.layer(id) { it.copy(tail = t) } })
            Slide((layer.size ?: Layer.DEFAULT_TEXT_SIZE).toFloat(), { v -> model.layer(id, live = true) { it.copy(size = round3(v)) } }, label = "Size", range = .02f..(.35f), onDone = model::commit)
            Slide((layer.w ?: 1.0).toFloat(), { v -> model.layer(id, live = true) { it.copy(w = round3(v)) } }, label = "Line width", range = .15f..1f, onDone = model::commit)
            Slide(layer.opacity.toFloat(), { v -> model.layer(id, live = true) { it.copy(opacity = round3(v)) } }, label = "Solid", range = .1f..1f, onDone = model::commit)
        }
    }
}

private val BOXED = setOf("bar", "bubble", "label")

fun round3(v: Float): Double = (v * 1000).roundToInt() / 1000.0
