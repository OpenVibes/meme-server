package com.openvibes.memeserver.ui.studio

import android.graphics.ImageDecoder
import android.graphics.drawable.AnimatedImageDrawable
import android.view.HapticFeedbackConstants
import android.widget.ImageView
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.Image
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.gestures.calculatePan
import androidx.compose.foundation.gestures.calculateRotation
import androidx.compose.foundation.gestures.calculateZoom
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.rotate
import androidx.compose.ui.graphics.drawscope.translate
import androidx.compose.ui.graphics.vector.rememberVectorPainter
import androidx.compose.ui.input.pointer.PointerInputScope
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.Density
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import com.openvibes.memeserver.logic.LayerBox
import com.openvibes.memeserver.logic.hit
import com.openvibes.memeserver.ui.Cocoa
import com.openvibes.memeserver.ui.Icons
import com.openvibes.memeserver.ui.NoodleLine
import com.openvibes.memeserver.ui.RoundShape
import com.openvibes.memeserver.ui.skin
import java.nio.ByteBuffer
import kotlin.math.PI
import kotlin.math.atan2
import kotlin.math.cos
import kotlin.math.hypot
import kotlin.math.sin
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.withContext

/** The server's drawing with handles on top. Nothing of the meme itself is drawn here. */
@Composable
fun StudioCanvas(model: StudioModel, modifier: Modifier = Modifier) = BoxWithConstraints(modifier, Alignment.Center) {
    val density = LocalDensity.current
    val margin = 26.dp
    val room = Size(with(density) { (maxWidth - margin * 2).toPx() }.coerceAtLeast(1f), with(density) { (maxHeight - margin * 2).toPx() }.coerceAtLeast(1f))
    val aspect = model.aspect.toFloat()
    val w = minOf(room.width, room.height * aspect)
    val h = w / aspect
    val outer = with(density) { Size(maxWidth.toPx(), maxHeight.toPx()) }
    val frame = Rect(Offset((outer.width - w) / 2, (outer.height - h) / 2), Size(w, h))
    val view = LocalView.current
    val picture = model.picture

    LaunchedEffect(model.guides) {
        if (model.guides.x || model.guides.y || model.guides.turn) view.performHapticFeedback(HapticFeedbackConstants.CLOCK_TICK)
    }
    Box(Modifier.size(with(density) { w.toDp() }, with(density) { h.toDp() }).clip(RoundShape).semantics { contentDescription = "The meme as it will be" }) {
        Checks()
        if (picture != null) Image(remember(picture) { picture.asImageBitmap() }, null, Modifier.fillMaxSize(), contentScale = ContentScale.FillBounds)
        model.moving?.let { MovingPicture(it, Modifier.fillMaxSize()) }
        if (picture == null && model.problem == null) NoodleLine(null, Modifier.align(Alignment.Center).width(130.dp).height(26.dp))
    }
    val delete = rememberVectorPainter(Icons.Close)
    val turn = rememberVectorPainter(Icons.Turn)
    val write = rememberVectorPainter(Icons.Edit)
    val colors = skin
    Canvas(Modifier.fillMaxSize().pointerInput(model, frame) { fingers(model, frame) }) {
        val g = model.guides
        if (g.x) drawLine(colors.accent, Offset(frame.center.x, frame.top), Offset(frame.center.x, frame.bottom), 1.5.dp.toPx())
        if (g.y) drawLine(colors.accent, Offset(frame.left, frame.center.y), Offset(frame.right, frame.center.y), 1.5.dp.toPx())
        val layer = model.selectedLayer ?: return@Canvas
        val box = model.boxes.firstOrNull { it.id == layer.id } ?: return@Canvas
        val at = Grips(box, frame, size, this)
        rotate(box.rotate.toFloat(), at.centre) {
            val o = Offset(at.centre.x - at.halfW, at.centre.y - at.halfH)
            val s = Size(at.halfW * 2, at.halfH * 2)
            drawRoundRect(Cocoa.ground, o, s, CornerRadius(4.dp.toPx()), Stroke(5.dp.toPx()))
            drawRoundRect(Color.White, o, s, CornerRadius(4.dp.toPx()), Stroke(2.dp.toPx()))
        }
        grip(at.scale, turn, colors.accent, colors.onAccent)
        grip(at.remove, delete, colors.raised, colors.text)
        if (layer.isText) grip(at.write, write, colors.raised, colors.text)
    }
}

private fun DrawScope.grip(at: Offset, icon: androidx.compose.ui.graphics.vector.VectorPainter, face: Color, ink: Color) {
    drawCircle(Cocoa.ink, 15.dp.toPx(), at)
    drawCircle(face, 13.dp.toPx(), at)
    val side = 15.dp.toPx()
    translate(at.x - side / 2, at.y - side / 2) { with(icon) { draw(Size(side, side), colorFilter = androidx.compose.ui.graphics.ColorFilter.tint(ink)) } }
}

/** Screen places of a selected layer's corners. The handles stay on the canvas ([room]) even when their corner is outside it. */
private class Grips(box: LayerBox, frame: Rect, room: Size, density: Density) {
    private val pad = with(density) { 6.dp.toPx() }
    private val least = with(density) { 17.dp.toPx() }
    private val edge = with(density) { 17.dp.toPx() }
    private val inside = Rect(edge, edge, room.width - edge, room.height - edge)
    val centre = Offset(frame.left + (box.x * frame.width).toFloat(), frame.top + (box.y * frame.height).toFloat())
    val halfW = (box.w * frame.width / 2).toFloat() + pad
    val halfH = ((box.h * frame.height / 2).toFloat() + pad).coerceAtLeast(least)
    private val angle = box.rotate * PI / 180
    val scale = corner(1f, 1f)
    val remove = corner(-1f, -1f)
    val write = corner(1f, -1f)

    private fun corner(sx: Float, sy: Float): Offset {
        val x = halfW * sx
        val y = halfH * sy
        val at = centre + Offset((x * cos(angle) - y * sin(angle)).toFloat(), (x * sin(angle) + y * cos(angle)).toFloat())
        return Offset(at.x.coerceIn(inside.left, inside.right), at.y.coerceIn(inside.top, inside.bottom))
    }
}

private enum class Grip { SCALE, REMOVE, WRITE }

/**
 * One finger moves what it touches; the meme's own picture only once it is selected, so a stray drag doesn't shift it.
 * Two fingers scale and turn the selected layer from anywhere. The round corner handle scales and turns with one.
 */
private suspend fun PointerInputScope.fingers(model: StudioModel, frame: Rect) = awaitEachGesture {
    val down = awaitFirstDown()
    val reach = 24.dp.toPx()
    val aspect = (frame.width / frame.height).toDouble()
    val fx = ((down.position.x - frame.left) / frame.width).toDouble()
    val fy = ((down.position.y - frame.top) / frame.height).toDouble()
    val grips = model.boxes.firstOrNull { it.id == model.selected }?.let { Grips(it, frame, Size(size.width.toFloat(), size.height.toFloat()), this) }
    val grip = grips?.let { g ->
        listOf(Grip.SCALE to g.scale, Grip.REMOVE to g.remove, Grip.WRITE to g.write)
            .filter { it.first != Grip.WRITE || model.selectedLayer?.isText == true }
            .minByOrNull { (it.second - down.position).getDistance() }?.takeIf { (it.second - down.position).getDistance() < reach }?.first
    }
    val touched = if (grip == null) hit(model.boxes, model.recipe, fx, fy, aspect) else model.selected
    val movable = touched?.takeIf { it == model.selected || model.recipe.layer(it)?.isPicture == false }

    var pan = Offset.Zero
    var zoom = 1f
    var turn = 0f
    var holding = false
    var travelled = 0f
    val from = grips?.let { down.position - it.centre } ?: Offset.Zero
    while (true) {
        val event = awaitPointerEvent()
        val fingers = event.changes.count { it.pressed }
        if (fingers == 0) break
        travelled += (event.calculatePan()).getDistance()
        val two = fingers >= 2
        if (!holding && (travelled > viewConfiguration.touchSlop || two) && grip != Grip.REMOVE && grip != Grip.WRITE) {
            val target = if (two) model.selected ?: touched else movable
            holding = target != null && model.grab(target)
        }
        if (holding) {
            if (grip == Grip.SCALE && !two) {
                val now = event.changes.first { it.pressed }.position - grips!!.centre
                zoom = (hypot(now.x, now.y) / hypot(from.x, from.y).coerceAtLeast(1f)).coerceIn(.05f, 20f)
                turn = ((atan2(now.y, now.x) - atan2(from.y, from.x)) * 180 / PI).toFloat()
            } else {
                pan += event.calculatePan()
                zoom *= event.calculateZoom()
                turn += event.calculateRotation()
            }
            model.drag((pan.x / frame.width).toDouble(), (pan.y / frame.height).toDouble(), zoom.toDouble(), turn.toDouble())
        }
        event.changes.forEach { it.consume() }
    }
    when {
        holding -> model.letGo()
        travelled > viewConfiguration.touchSlop -> Unit
        grip == Grip.REMOVE -> model.selected?.let(model::remove)
        grip == Grip.WRITE -> model.select(model.selected)
        grip == null -> model.select(touched)
    }
}

/** Plays an animated WebP from memory. */
@Composable
private fun MovingPicture(bytes: ByteArray, modifier: Modifier) {
    var drawable by remember { mutableStateOf<android.graphics.drawable.Drawable?>(null) }
    LaunchedEffect(bytes) {
        drawable = withContext(Dispatchers.Default) { runCatching { ImageDecoder.decodeDrawable(ImageDecoder.createSource(ByteBuffer.wrap(bytes))) }.getOrNull() }
        (drawable as? AnimatedImageDrawable)?.apply { repeatCount = AnimatedImageDrawable.REPEAT_INFINITE; start() }
    }
    if (drawable != null) AndroidView({ ImageView(it).apply { scaleType = ImageView.ScaleType.FIT_XY } }, modifier, update = { it.setImageDrawable(drawable) })
}

/** What see-through looks like. */
@Composable
fun Checks(modifier: Modifier = Modifier) = Canvas(modifier.fillMaxSize()) {
    val side = 11.dp.toPx()
    drawRect(Color(0xFF3A2C23))
    var row = 0
    while (row * side < size.height) {
        var col = row % 2
        while (col * side < size.width) {
            drawRect(Color(0xFF4A3A2F), Offset(col * side, row * side), Size(side, side))
            col += 2
        }
        row++
    }
}
