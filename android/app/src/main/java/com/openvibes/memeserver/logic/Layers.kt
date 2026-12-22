package com.openvibes.memeserver.logic

import com.openvibes.memeserver.data.MemeJson
import kotlinx.serialization.Serializable
import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.cos
import kotlin.math.sin

/** Where the server put a layer: its centre and size as fractions of the canvas, turned by [rotate] degrees. */
@Serializable
data class LayerBox(val id: String, val x: Double = 0.5, val y: Double = 0.5, val w: Double = 0.0, val h: Double = 0.0, val rotate: Double = 0.0) {
    fun transformed(dx: Double, dy: Double, zoom: Double, turn: Double) = copy(
        x = (x + dx).coerceIn(0.0, 1.0), y = (y + dy).coerceIn(0.0, 1.0), w = w * zoom, h = h * zoom, rotate = Layer.tidyAngle(rotate + turn),
    )

    /** [px], [py] are canvas fractions; [aspect] = canvas width / height; [slack] widens the box, as a fraction of the width. */
    fun contains(px: Double, py: Double, aspect: Double, slack: Double = 0.0): Boolean {
        val a = -rotate * PI / 180
        val dx = px - x
        val dy = (py - y) / aspect
        val rx = dx * cos(a) - dy * sin(a)
        val ry = dx * sin(a) + dy * cos(a)
        return abs(rx) <= w / 2 + slack && abs(ry) <= h / aspect / 2 + slack
    }
}

fun parseLayerBoxes(header: String?): List<LayerBox> =
    if (header.isNullOrBlank()) emptyList() else runCatching { MemeJson.decodeFromString<List<LayerBox>>(header) }.getOrDefault(emptyList())

/** The layer under the finger: front to back, small things before the picture that fills the canvas. */
fun hit(boxes: List<LayerBox>, recipe: Recipe, px: Double, py: Double, aspect: Double): String? {
    val touchable = recipe.layers.asReversed().mapNotNull { layer -> boxes.firstOrNull { it.id == layer.id }?.let { layer to it } }
    return touchable.firstOrNull { (layer, box) -> !layer.isPicture && box.contains(px, py, aspect, slack = 0.02) }?.first?.id
        ?: touchable.firstOrNull { (layer, box) -> layer.isPicture && box.contains(px, py, aspect) }?.first?.id
}

/** What a drag may stick to. [x]/[y] say which guide lines to show. */
data class Snap(val dx: Double, val dy: Double, val x: Boolean, val y: Boolean)

/**
 * Pulls a layer whose free position is ([x], [y]) onto the canvas centre lines when it is close.
 * The caller keeps the free position, so a layer lets go again after the finger has moved [reach] away.
 */
fun snapToCentre(x: Double, y: Double, reach: Double = 0.015): Snap {
    val sx = abs(x - 0.5) < reach
    val sy = abs(y - 0.5) < reach
    return Snap(if (sx) 0.5 - x else 0.0, if (sy) 0.5 - y else 0.0, sx, sy)
}

/** Quarter turns hold on the same way: within 3° of 0, ±90 or 180 the angle becomes exact. */
fun snapAngle(angle: Double, reach: Double = 3.0): Double {
    val quarter = Math.round(angle / 90) * 90.0
    return if (abs(angle - quarter) <= reach) Layer.tidyAngle(quarter) else angle
}
