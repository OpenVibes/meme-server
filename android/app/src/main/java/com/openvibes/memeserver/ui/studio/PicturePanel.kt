package com.openvibes.memeserver.ui.studio

import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectDragGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxScope
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import com.openvibes.memeserver.data.Asset
import com.openvibes.memeserver.data.WordBox
import com.openvibes.memeserver.logic.Crop
import com.openvibes.memeserver.logic.Layer
import com.openvibes.memeserver.logic.Outline
import com.openvibes.memeserver.ui.Choices
import com.openvibes.memeserver.ui.Icons
import com.openvibes.memeserver.ui.MainButton
import com.openvibes.memeserver.ui.NoodleLine
import com.openvibes.memeserver.ui.Picture
import com.openvibes.memeserver.ui.PlainButton
import com.openvibes.memeserver.ui.QuietIcon
import com.openvibes.memeserver.ui.Sheet
import com.openvibes.memeserver.ui.Slide
import com.openvibes.memeserver.ui.Swatches
import com.openvibes.memeserver.ui.Switch
import com.openvibes.memeserver.ui.copy
import com.openvibes.memeserver.ui.skin
import kotlin.math.abs
import kotlinx.coroutines.launch

@Composable
fun PicturePanel(model: StudioModel) {
    val layer = model.pictureLayer
    var sheet by rememberSaveable { mutableStateOf<String?>(null) }
    var tab by rememberSaveable { mutableStateOf("Change") }
    val add = rememberLauncherForActivityResult(ActivityResultContracts.PickVisualMedia()) { uri -> uri?.let { model.upload(it, model::addPicture) } }
    fun pick() = add.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageAndVideo))
    if (layer == null) return Column(Modifier.padding(horizontal = 18.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
        Hint("There is no picture in this one.")
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            PlainButton("This meme", { model.edit { it.copy(layers = listOf(Layer.picture(it.freeId("p"), "original")) + it.layers) } }, Modifier.weight(1f), Icons.Picture)
            PlainButton("From the phone", { pick() }, Modifier.weight(1f), Icons.AddPicture)
        }
    }

    Row(Modifier.fillMaxWidth().padding(start = 18.dp, end = 10.dp), verticalAlignment = Alignment.CenterVertically) {
        Choices(listOf("Change", "Edges", "Swap").map { it to it }, tab, { tab = it }, Modifier.weight(1f))
        QuietIcon(Icons.Front, "Bring to the front", { model.edit { it.reorder(layer.id, 1) } }, enabled = model.recipe.layers.size > 1)
        QuietIcon(Icons.Behind, "Send back", { model.edit { it.reorder(layer.id, -1) } }, enabled = model.recipe.layers.size > 1)
        if (model.recipe.layers.count { it.isPicture } > 1) QuietIcon(Icons.Trash, "Remove this picture", { model.remove(layer.id) })
    }
    when (tab) {
        "Change" -> {
            val free = model.working == null
            val cut = model.isCutOut
            val haveCut = cut || model.meme?.cutout != null || model.assets.any { it.kind == "cutout" }
            fun ready(m: String) = model.catalogue.ready(m)
            LazyRow(contentPadding = PaddingValues(horizontal = 18.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                item { IconTile("Cut out", Icons.Cut, model::toggleCutout, on = cut, enabled = haveCut || (free && ready("cutout")), width = 76.dp, height = 62.dp) }
                item { IconTile("Flip", Icons.Flip, { model.layer(layer.id) { it.copy(flip = if (it.flip == true) null else true) } }, on = layer.flip == true, width = 76.dp, height = 62.dp) }
                item { IconTile("Crop", Icons.Crop, { sheet = "crop" }, on = layer.crop != null && layer.crop != Crop(), width = 76.dp, height = 62.dp) }
                item { IconTile("Bigger", Icons.Bigger, { sheet = "bigger" }, enabled = free && ready("upscale"), width = 76.dp, height = 62.dp) }
                item { IconTile("Erase words", Icons.Erase, { sheet = "erase" }, enabled = free && ready("erase") && ready("words"), width = 76.dp, height = 62.dp) }
                item { IconTile("Add one", Icons.AddPicture, { pick() }, enabled = free, width = 76.dp, height = 62.dp) }
            }
            val away = listOf("cutout" to "Cut out", "upscale" to "Bigger", "erase" to "Erase words").filter { !ready(it.first) }.map { it.second }
            if (away.isNotEmpty()) Hint("${away.joinToString(", ")}: the models aren't ready on the server.", Modifier.padding(horizontal = 18.dp))
        }
        "Edges" -> Edges(model, layer)
        else -> LazyRow(contentPadding = PaddingValues(horizontal = 18.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            items(model.assets, key = { it.id }) { asset ->
                val ref = model.refOf(asset)
                Tile(labelOf(asset), layer.asset == ref, { model.swapPicture(ref) }, width = 84.dp, height = 70.dp) {
                    if (asset.transparent) Checks()
                    Picture(asset.cardUrl ?: asset.url, Modifier.fillMaxSize())
                }
            }
        }
    }
    when (sheet) {
        "bigger" -> BiggerSheet(model) { sheet = null }
        "erase" -> EraseSheet(model) { sheet = null }
        "crop" -> CropSheet(model, layer) { sheet = null }
    }
}

fun labelOf(asset: Asset) = asset.label?.takeIf { it.isNotBlank() } ?: when (asset.kind) {
    "original" -> "As it came"
    "cutout" -> "Cut out"
    "plate" -> "Empty scene"
    "upscaled" -> "Bigger"
    "erased" -> "No words"
    "clip" -> "Clip"
    "background" -> "Background"
    else -> "Yours"
}

@Composable
private fun Edges(model: StudioModel, layer: Layer) = Column(Modifier.padding(horizontal = 18.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
    val id = layer.id
    val outline = layer.outline
    Swatches(outline?.color, { c -> model.layer(id) { it.copy(outline = (it.outline ?: Outline()).copy(color = c)) } }, own = model.ownColours(), label = "Outline")
    Slide(
        (outline?.width ?: 0.0).toFloat(),
        { v -> model.layer(id, live = true) { it.copy(outline = if (v < .001f) null else (it.outline ?: Outline()).copy(width = round3(v))) } },
        label = "Thickness", range = 0f..0.05f, onDone = model::commit,
    )
    Slide((layer.radius ?: 0.0).toFloat(), { v -> model.layer(id, live = true) { it.copy(radius = round3(v).takeIf { r -> r > 0 }) } }, label = "Corners", range = 0f..0.5f, onDone = model::commit)
    Slide(layer.opacity.toFloat(), { v -> model.layer(id, live = true) { it.copy(opacity = round3(v)) } }, label = "Solid", range = .1f..1f, onDone = model::commit)
    Switch("Shadow", layer.shadow == true, { on -> model.layer(id) { it.copy(shadow = if (on) true else null) } })
}

@Composable
private fun BiggerSheet(model: StudioModel, onClose: () -> Unit) = Sheet(onClose, "Bigger") {
    var scale by rememberSaveable { mutableStateOf(2) }
    var style by rememberSaveable { mutableStateOf("art") }
    Hint("A model on the server redraws it with more pixels. Good before a sticker or a post.")
    Choices(listOf(2 to "Twice", 4 to "Four times"), scale, { scale = it })
    Choices(listOf("art" to "A drawing", "photo" to "A photo"), style, { style = it })
    MainButton("Make it bigger", { model.bigger(scale, style); onClose() }, Modifier.fillMaxWidth(), Icons.Bigger)
}

@Composable
private fun EraseSheet(model: StudioModel, onClose: () -> Unit) = Sheet(onClose, "Erase words", scroll = false) {
    var boxes by remember { mutableStateOf<List<WordBox>?>(null) }
    var picked by remember { mutableStateOf<Set<Int>>(emptySet()) }
    LaunchedEffect(Unit) { model.findWords { found -> boxes = found; picked = found.indices.toSet() } }
    val found = boxes
    PictureFrame(model, model.pictureLayer) { w, h ->
        found?.forEachIndexed { i, b ->
            val on = i in picked
            Box(
                Modifier.offset(w * b.x.toFloat(), h * b.y.toFloat()).size(w * b.w.toFloat(), h * b.h.toFloat())
                    .background(if (on) skin.accent.copy(alpha = .45f) else Color.Transparent, RoundedCornerShape(4.dp)).border(2.dp, if (on) skin.accent else Color.White, RoundedCornerShape(4.dp))
                    .clickable { picked = if (on) picked - i else picked + i },
            )
        }
    }
    when {
        found == null && model.working == "words" -> Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            NoodleLine(null, Modifier.width(52.dp).height(18.dp))
            Hint("Looking for words")
        }
        found == null -> Hint("The server couldn't look for words just now.")
        found.isEmpty() -> Hint("There are no words in this one.")
        else -> {
            Hint("Pink ones go. Tap one to keep it.")
            MainButton("Paint them out", { model.erase(found.filterIndexed { i, _ -> i in picked }); onClose() }, Modifier.fillMaxWidth(), Icons.Erase, enabled = picked.isNotEmpty())
        }
    }
}

/** The uncropped picture at its own shape, with something on top. */
@Composable
private fun PictureFrame(model: StudioModel, layer: Layer?, over: @Composable BoxScope.(Dp, Dp) -> Unit) {
    val asset = model.assets.firstOrNull { it.id == layer?.asset || (layer?.asset == "cutout" && it.id == model.meme?.cutout?.id) }
    val wide = (asset?.width ?: model.meme?.width ?: 1).toFloat() / (asset?.height ?: model.meme?.height ?: 1)
    BoxWithConstraints(Modifier.fillMaxWidth(), Alignment.Center) {
        val h = minOf(maxWidth / wide, 380.dp)
        val w = h * wide
        Box(Modifier.size(w, h).clip(RoundedCornerShape(6.dp))) {
            Checks()
            Picture(model.addressOf(layer), Modifier.fillMaxSize(), scale = ContentScale.FillBounds)
            over(w, h)
        }
    }
}

@Composable
private fun CropSheet(model: StudioModel, layer: Layer, onClose: () -> Unit) = Sheet(onClose, "Crop", scroll = false) {
    var crop by remember { mutableStateOf(layer.crop ?: Crop()) }
    PictureFrame(model, layer) { _, _ -> CropBox(crop, Modifier.fillMaxSize()) { crop = it } }
    Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        PlainButton("Whole picture", { crop = Crop() }, Modifier.weight(1f), enabled = crop != Crop())
        MainButton("Crop", { model.layer(layer.id) { it.copy(crop = crop.takeIf { c -> c != Crop() }) }; onClose() }, Modifier.weight(1f), Icons.Crop)
    }
}

/** Drag an edge or a corner to change the frame, its middle to move it. */
@Composable
private fun CropBox(crop: Crop, modifier: Modifier, onChange: (Crop) -> Unit) {
    val now by rememberUpdatedState(crop)
    val colors = skin
    Canvas(modifier.pointerInput(Unit) {
        val reach = 26.dp.toPx()
        var grab = BooleanArray(4)      // left, top, right, bottom
        var from = Crop()
        var moved = Offset.Zero
        detectDragGestures(onDragStart = { p ->
            from = now
            moved = Offset.Zero
            val l = from.x * size.width
            val t = from.y * size.height
            val r = l + from.w * size.width
            val b = t + from.h * size.height
            grab = booleanArrayOf(abs(p.x - l) < reach, abs(p.y - t) < reach, abs(p.x - r) < reach, abs(p.y - b) < reach)
        }) { change, by ->
            change.consume()
            moved += by
            onChange(from.pulled(grab, (moved.x / size.width).toDouble(), (moved.y / size.height).toDouble()))
        }
    }) {
        val o = Offset((crop.x * size.width).toFloat(), (crop.y * size.height).toFloat())
        val s = Size((crop.w * size.width).toFloat(), (crop.h * size.height).toFloat())
        val shade = Color.Black.copy(alpha = .6f)
        drawRect(shade, Offset.Zero, Size(size.width, o.y))
        drawRect(shade, Offset(0f, o.y + s.height), Size(size.width, size.height - o.y - s.height))
        drawRect(shade, Offset(0f, o.y), Size(o.x, s.height))
        drawRect(shade, Offset(o.x + s.width, o.y), Size(size.width - o.x - s.width, s.height))
        drawRect(Color.White, o, s, style = Stroke(2.dp.toPx()))
        listOf(o, o + Offset(s.width, 0f), o + Offset(0f, s.height), o + Offset(s.width, s.height)).forEach {
            val r = 9.dp.toPx()
            val at = Offset(it.x.coerceIn(r, size.width - r), it.y.coerceIn(r, size.height - r))    // whole, also at the picture's edge
            drawCircle(colors.ink, r, at)
            drawCircle(colors.accent, 7.dp.toPx(), at)
        }
    }
}
