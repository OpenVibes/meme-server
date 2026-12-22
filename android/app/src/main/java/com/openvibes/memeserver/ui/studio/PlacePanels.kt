package com.openvibes.memeserver.ui.studio

import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.border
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
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.LazyHorizontalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Icon
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp
import com.openvibes.memeserver.logic.Backdrop
import com.openvibes.memeserver.logic.Layer
import com.openvibes.memeserver.logic.Recipe
import com.openvibes.memeserver.logic.Size
import com.openvibes.memeserver.ui.Chunky
import com.openvibes.memeserver.ui.Field
import com.openvibes.memeserver.ui.Icons
import com.openvibes.memeserver.ui.MainButton
import com.openvibes.memeserver.ui.Notice
import com.openvibes.memeserver.ui.Picture
import com.openvibes.memeserver.ui.QuietIcon
import com.openvibes.memeserver.ui.Sheet
import com.openvibes.memeserver.ui.Slide
import com.openvibes.memeserver.ui.Swatches
import com.openvibes.memeserver.ui.copy
import com.openvibes.memeserver.ui.skin
import kotlin.math.roundToInt
import kotlinx.coroutines.launch

/** Background, stickers and size: where the picture stands. */
@Composable
fun BackgroundPanel(model: StudioModel) {
    val now = model.recipe.background
    val kind = now?.kind ?: "none"
    var painting by rememberSaveable { mutableStateOf(false) }
    val pick = rememberLauncherForActivityResult(ActivityResultContracts.PickVisualMedia()) { uri ->
        uri?.let { model.upload(it) { asset -> model.background(Backdrop("picture", asset = asset.id)) } }
    }
    val accent = model.meme?.theme?.accent ?: "#F2A59D"
    val second = model.meme?.theme?.bg ?: "#FFE08A"
    LazyRow(contentPadding = PaddingValues(horizontal = 18.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        fun choice(name: String, b: Backdrop, on: Boolean) = item(key = name) {
            Tile(name, on, { model.background(b) }, width = 78.dp, height = 62.dp) { RecipeThumb(model, remember(b) { Recipe(size = Size(width = 200, height = 160), background = b) }, Modifier.fillMaxSize()) }
        }
        item { Tile("None", kind == "none" || kind == "transparent", { model.background(Backdrop("transparent")) }, width = 78.dp, height = 62.dp) { Checks() } }
        choice("Blur", Backdrop("blur", amount = .6), kind == "blur")
        choice("Colour", Backdrop("color", color = accent), kind == "color")
        choice("Two colours", Backdrop("gradient", color = accent, color2 = second, angle = 90.0), kind == "gradient")
        model.catalogue.patterns.forEach { p -> choice(p.name, Backdrop("pattern", pattern = p.id, color = p.color ?: accent, color2 = p.color2 ?: second), kind == "pattern" && now?.pattern == p.id) }
        items(model.assets.filter { it.kind == "background" || it.kind == "upload" || it.kind == "plate" }, key = { it.id }) { asset ->
            Tile(labelOf(asset), now?.asset == asset.id, { model.background(Backdrop("picture", asset = asset.id)) }, width = 78.dp, height = 62.dp) { Picture(asset.cardUrl ?: asset.url, Modifier.fillMaxSize()) }
        }
        item { IconTile("Your own", Icons.AddPicture, { pick.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly)) }, enabled = model.working == null, width = 78.dp, height = 62.dp) }
        item { IconTile("Paint one", Icons.Background, { painting = true }, enabled = model.working == null && model.catalogue.ready("background"), width = 78.dp, height = 62.dp) }
    }
    Column(Modifier.padding(horizontal = 18.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
        val own = model.ownColours()
        if (now != null && kind != "none" && model.coversAll) Notice("The picture covers all of it.", action = "Cut it out", onAction = model::toggleCutout)
        when (kind) {
            "color" -> Swatches(now?.color, { c -> model.background(now?.copy(color = c)) }, own = own)
            "gradient", "pattern" -> {
                Swatches(now?.color, { c -> model.background(now?.copy(color = c)) }, own = own, label = if (kind == "gradient") "From" else "Ground")
                Swatches(now?.color2, { c -> model.background(now?.copy(color2 = c)) }, own = own, label = if (kind == "gradient") "To" else "Shapes")
                if (kind == "gradient") Slide((now?.angle ?: 90.0).toFloat(), { v -> model.background(now?.copy(angle = v.roundToInt().toDouble()), live = true) }, label = "Angle", shown = "${(now?.angle ?: 90.0).toInt()}°", range = 0f..360f, onDone = model::commit)
            }
            "blur" -> Slide((now?.amount ?: .6).toFloat(), { v -> model.background(now?.copy(amount = round3(v)), live = true) }, label = "Blur", onDone = model::commit)
            "transparent" -> Hint("Stays see-through in PNG, WebP and stickers. JPG and video fill it in.")
        }
        if (!model.catalogue.ready("background")) Hint("Paint one: the model isn't ready on the server.")
    }
    if (painting) Sheet({ painting = false }, "Paint a background") {
        var words by rememberSaveable { mutableStateOf("") }
        Field(words, { words = it }, hint = "a steamy ramen shop at night", lines = 3)
        Hint("English works best. It takes a minute, and you can go on working.")
        MainButton("Paint it", { model.paintBackground(words.trim()); painting = false }, Modifier.fillMaxWidth(), Icons.Background, enabled = words.isNotBlank())
    }
}

@Composable
fun StickerPanel(model: StudioModel) {
    val layer = model.selectedLayer?.takeIf { it.isSticker }
    var typing by rememberSaveable { mutableStateOf(false) }
    if (layer != null) Row(Modifier.fillMaxWidth().padding(start = 18.dp, end = 10.dp), verticalAlignment = Alignment.CenterVertically) {
        Slide(layer.opacity.toFloat(), { v -> model.layer(layer.id, live = true) { it.copy(opacity = round3(v)) } }, Modifier.weight(1f), label = "Solid", range = .1f..1f, onDone = model::commit)
        QuietIcon(Icons.Front, "Bring to the front", { model.edit { it.reorder(layer.id, 1) } })
        QuietIcon(Icons.Behind, "Send back", { model.edit { it.reorder(layer.id, -1) } })
        QuietIcon(Icons.Trash, "Remove this sticker", { model.remove(layer.id) })
    }
    LazyHorizontalGrid(
        GridCells.Fixed(3), Modifier.fillMaxWidth().height(204.dp), contentPadding = PaddingValues(horizontal = 18.dp),
        horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(6.dp),
    ) {
        item { Chunky({ typing = true }, Modifier.size(62.dp, 64.dp), depth = 3.dp, description = "Any emoji") { Icon(Icons.Edit, null, Modifier.size(22.dp), tint = skin.text) } }
        items(model.catalogue.stickers, key = { it.id }) { s ->
            Chunky({ model.addSticker(s.id) }, Modifier.size(62.dp, 64.dp), face = Color(0xFF7A6253), depth = 3.dp, description = s.name) {
                RecipeThumb(model, remember(s) { Recipe(size = Size(width = 128, height = 128), background = Backdrop("transparent"), layers = listOf(Layer.sticker("s", s.id).copy(w = .92))) }, Modifier.size(46.dp), max = 128, platform = "original")
            }
        }
    }
    if (typing) Sheet({ typing = false }, "Any emoji") {
        var emoji by remember { mutableStateOf("") }
        Field(emoji, { emoji = it.trim() }, hint = "One from your keyboard")
        val fits = emoji.length in 1..32 && emoji.any { it.code > 127 }
        MainButton("Put it on", { model.addSticker(emoji); typing = false }, Modifier.fillMaxWidth(), Icons.Sticker, enabled = fits)
    }
}

@Composable
fun SizePanel(model: StudioModel) {
    val size = model.recipe.size
    val original = (size.platform ?: "original") == "original" && size.width == null
    val row = rememberLazyListState((model.catalogue.platforms.indexOfFirst { it.id == size.platform } - 1).coerceAtLeast(0))
    LazyRow(state = row, contentPadding = PaddingValues(horizontal = 18.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        items(model.catalogue.platforms, key = { it.id }) { p ->
            val own = (model.meme?.width ?: 1).toFloat() / (model.meme?.height ?: 1)
            val shape = if (p.width != null && p.height != null) p.width.toFloat() / p.height else own
            Tile(p.name, if (p.id == "original") original else size.platform == p.id, { model.resize(p) }) {
                val w = if (shape >= 1) 56.dp else 56.dp * shape
                Box(Modifier.size(w, w / shape).background(skin.line, RoundedCornerShape(4.dp)).border(2.dp, skin.muted, RoundedCornerShape(4.dp)))
            }
        }
    }
    Column(Modifier.padding(horizontal = 18.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
        model.catalogue.platform(size.platform)?.let { p ->
            val pixels = if (p.width != null) "${p.width} × ${p.height}" else "The picture's own shape"
            Hint(listOfNotNull(pixels, p.hint).joinToString(". "))
        }
        if (original) {
            val bars = size.bars
            val color = bars?.color ?: "#FFFFFF"
            Slide((bars?.top ?: 0.0).toFloat(), { v -> model.bars(round3(v), bars?.bottom ?: 0.0, color, live = true) }, label = "Bar on top", range = 0f..0.6f, onDone = model::commit)
            Slide((bars?.bottom ?: 0.0).toFloat(), { v -> model.bars(bars?.top ?: 0.0, round3(v), color, live = true) }, label = "Bar below", range = 0f..0.6f, onDone = model::commit)
            if (bars != null) Swatches(color, { c -> model.bars(bars.top, bars.bottom, c, live = false) }, own = model.ownColours(), label = "Colour")
        }
    }
}
