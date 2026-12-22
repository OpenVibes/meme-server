package com.openvibes.memeserver.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.luminance
import androidx.compose.ui.graphics.toArgb
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp

private val BASICS = listOf("#FFFFFF", "#000000", "#FFE08A", "#F2A59D", "#E5484D", "#FF8A3D", "#FFD36E", "#9CD67A", "#2EA98C", "#4C8DFF", "#7B61FF", "#FF5FA2", "#462B1C")

/** Colours in a row: the meme's own first, then the usual ones, then any other. */
@Composable
fun Swatches(picked: String?, onPick: (String) -> Unit, modifier: Modifier = Modifier, own: List<String> = emptyList(), label: String? = null) {
    var mixing by remember { mutableStateOf(false) }
    val all = (own.map { it.uppercase() } + BASICS).distinct()
    val current = picked?.uppercase()
    Row(modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        if (label != null) Text(label, Modifier.width(74.dp), style = Type.label, color = skin.muted, maxLines = 1)
        LazyRow(Modifier.weight(1f).toTheEdges(0.dp, 18.dp), contentPadding = PaddingValues(end = 18.dp), horizontalArrangement = Arrangement.spacedBy(9.dp), verticalAlignment = Alignment.CenterVertically) {
            item {
                val custom = current != null && current !in all
                Box(
                    Modifier.size(34.dp).background(if (custom) hex(current, skin.raised) else skin.raised, CircleShape).border(2.dp, if (custom) skin.text else skin.ink, CircleShape)
                        .clickable(remember { MutableInteractionSource() }, null) { mixing = true }.semantics { contentDescription = "Mix a colour" },
                    Alignment.Center,
                ) { Icon(Icons.Edit, null, Modifier.size(15.dp), tint = if (custom && hex(current, Color.Black).luminance() > .4f) Cocoa.onAccent else Cocoa.text) }
            }
            items(all) { c ->
                val on = c == current
                Box(
                    Modifier.size(34.dp).background(hex(c, Color.White), CircleShape).border(if (on) 3.dp else 2.dp, if (on) skin.text else skin.ink, CircleShape)
                        .clickable(remember { MutableInteractionSource() }, null) { onPick(c) }.semantics { contentDescription = "Colour $c"; selected = on },
                    Alignment.Center,
                ) { if (on) Icon(Icons.Check, null, Modifier.size(16.dp), tint = if (hex(c, Color.White).luminance() > .4f) Cocoa.onAccent else Color.White) }
            }
        }
    }
    if (mixing) Mixer(current ?: "#F2A59D", onPick) { mixing = false }
}

@Composable
private fun Mixer(start: String, onPick: (String) -> Unit, onClose: () -> Unit) = Sheet(onClose, "Mix a colour", scroll = false) {
    val first = remember { FloatArray(3).also { android.graphics.Color.colorToHSV(hex(start, Cocoa.accent).toArgb(), it) } }
    var hue by remember { mutableStateOf(first[0]) }
    var sat by remember { mutableStateOf(first[1]) }
    var light by remember { mutableStateOf(first[2]) }
    var typed by remember { mutableStateOf(start) }
    fun mixed() = Color.hsv(hue.coerceIn(0f, 359.9f), sat, light).toHex().also { typed = it }
    Canvas(Modifier.fillMaxWidth().height(170.dp).clip(RoundShape).border(2.dp, skin.ink, RoundShape).touching { x, y -> sat = x; light = 1 - y; onPick(mixed()) }) {
        drawRect(Brush.horizontalGradient(listOf(Color.White, Color.hsv(hue.coerceIn(0f, 359.9f), 1f, 1f))))
        drawRect(Brush.verticalGradient(listOf(Color.Transparent, Color.Black)))
        knob(Offset(sat * size.width, (1 - light) * size.height), Color.hsv(hue.coerceIn(0f, 359.9f), sat, light))
    }
    Canvas(Modifier.fillMaxWidth().height(34.dp).clip(RoundShape).border(2.dp, skin.ink, RoundShape).touching { x, _ -> hue = x * 360; onPick(mixed()) }) {
        drawRect(Brush.horizontalGradient((0..6).map { Color.hsv((it * 60f).coerceAtMost(359.9f), 1f, 1f) }))
        knob(Offset(hue / 360 * size.width, size.height / 2), Color.hsv(hue.coerceIn(0f, 359.9f), 1f, 1f))
    }
    Row(horizontalArrangement = Arrangement.spacedBy(12.dp), verticalAlignment = Alignment.CenterVertically) {
        Field(typed, { t ->
            typed = t
            if (Regex("#[0-9a-fA-F]{6}").matches(t.trim())) {
                val v = FloatArray(3).also { android.graphics.Color.colorToHSV(hex(t, Cocoa.accent).toArgb(), it) }
                hue = v[0]; sat = v[1]; light = v[2]
                onPick(t.trim().uppercase())
            }
        }, Modifier.weight(1f), hint = "#F2A59D")
        MainButton("Done", onClose)
    }
}

private fun androidx.compose.ui.graphics.drawscope.DrawScope.knob(at: Offset, color: Color) {
    drawCircle(Cocoa.ink, 14.dp.toPx(), at)
    drawCircle(Color.White, 12.dp.toPx(), at)
    drawCircle(color, 9.dp.toPx(), at)
}

/** Where the finger is, as fractions, from the first touch on. */
private fun Modifier.touching(at: (x: Float, y: Float) -> Unit) = pointerInput(Unit) {
    awaitEachGesture {
        var change = awaitFirstDown()
        while (true) {
            change.consume()
            at((change.position.x / size.width).coerceIn(0f, 1f), (change.position.y / size.height).coerceIn(0f, 1f))
            change = awaitPointerEvent().changes.firstOrNull { it.pressed } ?: break
        }
    }
}
