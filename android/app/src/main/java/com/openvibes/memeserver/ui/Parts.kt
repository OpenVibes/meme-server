package com.openvibes.memeserver.ui

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.spring
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.gestures.detectHorizontalDragGestures
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.collectIsFocusedAsState
import androidx.compose.foundation.interaction.collectIsPressedAsState
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxScope
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.defaultMinSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBars
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.windowInsetsTopHeight
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.Text
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.PathMeasure
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.graphics.lerp
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.layout
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.ProgressBarRangeInfo
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.progressBarRangeInfo
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.setProgress
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import com.openvibes.memeserver.R
import kotlin.math.PI
import kotlin.math.sin

val Round = 14.dp
val RoundShape = RoundedCornerShape(Round)

/** Something you press: a flat face on a small solid edge that goes down under the finger. */
@OptIn(ExperimentalFoundationApi::class)
@Composable
fun Chunky(
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
    face: Color = skin.raised,
    edge: Color = skin.ink,
    line: Color = skin.ink,
    depth: Dp = 4.dp,
    corner: Dp = Round,
    enabled: Boolean = true,
    /** Stays down, for things that are switched on. */
    held: Boolean = false,
    description: String? = null,
    onLongClick: (() -> Unit)? = null,
    content: @Composable BoxScope.() -> Unit,
) {
    val source = remember { MutableInteractionSource() }
    val pressed by source.collectIsPressedAsState()
    val down by animateFloatAsState(if (pressed) 1f else if (held) .6f else 0f, spring(dampingRatio = .6f, stiffness = 1600f), label = "press")
    val shape = RoundedCornerShape(corner)
    Box(
        modifier
            .semantics { if (description != null) contentDescription = description; if (held) selected = true }
            .combinedClickable(source, indication = null, enabled = enabled, role = Role.Button, onClick = onClick, onLongClick = onLongClick)
            .graphicsLayer { alpha = if (enabled) 1f else .45f }
            .drawBehind {
                val d = depth.toPx()
                val r = CornerRadius(corner.toPx())
                val w = 2.dp.toPx()
                drawRoundRect(edge, Offset(0f, d), Size(size.width, size.height - d), r)
                drawRoundRect(line, Offset(w / 2, d + w / 2), Size(size.width - w, size.height - d - w), r, Stroke(w))
            }
            .padding(bottom = depth)
            .graphicsLayer { translationY = down * depth.toPx() }
            .clip(shape)
            .background(face)
            .border(2.dp, line, shape),
        contentAlignment = Alignment.Center,
        content = content,
    )
}

@Composable
fun MainButton(text: String, onClick: () -> Unit, modifier: Modifier = Modifier, icon: ImageVector? = null, enabled: Boolean = true, busy: Boolean = false) =
    TextKey(text, onClick, modifier, icon, enabled && !busy, busy, skin.accent, skin.accentEdge, skin.onAccent)

@Composable
fun PlainButton(text: String, onClick: () -> Unit, modifier: Modifier = Modifier, icon: ImageVector? = null, enabled: Boolean = true, busy: Boolean = false) =
    TextKey(text, onClick, modifier, icon, enabled && !busy, busy, skin.raised, lerp(skin.raised, Color.Black, .45f), skin.text)

@Composable
private fun TextKey(
    text: String, onClick: () -> Unit, modifier: Modifier, icon: ImageVector?, enabled: Boolean, busy: Boolean, face: Color, edge: Color, ink: Color,
) = Chunky(onClick, modifier.defaultMinSize(minHeight = 52.dp), face, edge, enabled = enabled) {
    Row(Modifier.padding(horizontal = 18.dp, vertical = 11.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        when {
            busy -> NoodleLine(null, Modifier.width(26.dp).height(12.dp), color = ink)
            icon != null -> Icon(icon, null, Modifier.size(20.dp), tint = ink)
        }
        Text(text, style = Type.label, color = ink, maxLines = 1, overflow = TextOverflow.Ellipsis)
    }
}

/** A square key with only an icon. */
@Composable
fun IconKey(
    icon: ImageVector, description: String, onClick: () -> Unit, modifier: Modifier = Modifier, side: Dp = 46.dp, on: Boolean = false, enabled: Boolean = true,
) = Chunky(
    onClick, modifier.size(side, side + 3.dp), face = if (on) skin.accent else skin.raised, edge = if (on) skin.accentEdge else lerp(skin.raised, Color.Black, .45f),
    depth = 3.dp, corner = 13.dp, enabled = enabled, held = on, description = description,
) { Icon(icon, null, Modifier.size(21.dp), tint = if (on) skin.onAccent else skin.text) }

/** An icon without a key around it, for quiet places. Keeps a 44 dp target. */
@OptIn(ExperimentalFoundationApi::class)
@Composable
fun QuietIcon(icon: ImageVector, description: String, onClick: () -> Unit, modifier: Modifier = Modifier, tint: Color = skin.muted, enabled: Boolean = true) {
    val source = remember { MutableInteractionSource() }
    val pressed by source.collectIsPressedAsState()
    Box(
        modifier.size(44.dp).combinedClickable(source, null, enabled = enabled, role = Role.Button, onClickLabel = description, onClick = onClick)
            .semantics { contentDescription = description }
            .graphicsLayer { val s = if (pressed) .86f else 1f; scaleX = s; scaleY = s; alpha = if (enabled) 1f else .35f },
        contentAlignment = Alignment.Center,
    ) { Icon(icon, null, Modifier.size(22.dp), tint = tint) }
}

@Composable
fun Chip(text: String, on: Boolean, onClick: () -> Unit, modifier: Modifier = Modifier, icon: ImageVector? = null, emoji: String? = null, enabled: Boolean = true) =
    Chunky(
        onClick, modifier.height(41.dp), face = if (on) skin.accent else skin.raised, edge = if (on) skin.accentEdge else lerp(skin.raised, Color.Black, .45f),
        depth = 3.dp, corner = 12.dp, held = on, enabled = enabled,
    ) {
        Row(Modifier.padding(horizontal = 13.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            val ink = if (on) skin.onAccent else skin.text
            if (icon != null) Icon(icon, null, Modifier.size(17.dp), tint = ink)
            if (emoji != null) Text(emoji, style = Type.label)
            if (text.isNotEmpty()) Text(text, style = Type.label, color = ink, maxLines = 1)
        }
    }

/** A choice row: chips that wrap or scroll are up to the caller. */
@Composable
fun <T> Choices(options: List<Pair<T, String>>, picked: T, onPick: (T) -> Unit, modifier: Modifier = Modifier) =
    Row(modifier, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        options.forEach { (value, name) -> Chip(name, value == picked, { onPick(value) }) }
    }

@Composable
fun Field(
    value: String, onValue: (String) -> Unit, modifier: Modifier = Modifier, label: String? = null, hint: String = "", icon: ImageVector? = null,
    password: Boolean = false, lines: Int = 1, enabled: Boolean = true, style: TextStyle = Type.body,
    keyboard: KeyboardOptions = KeyboardOptions.Default, actions: KeyboardActions = KeyboardActions.Default, trailing: (@Composable () -> Unit)? = null,
) {
    val source = remember { MutableInteractionSource() }
    val focused by source.collectIsFocusedAsState()
    Column(modifier, verticalArrangement = Arrangement.spacedBy(6.dp)) {
        if (label != null) Text(label, style = Type.label, color = skin.muted)
        BasicTextField(
            value, onValue, Modifier.fillMaxWidth().semantics { if (label != null) contentDescription = label }, enabled = enabled, singleLine = lines == 1,
            maxLines = if (lines == 1) 1 else lines * 2, textStyle = style.copy(color = skin.text), cursorBrush = SolidColor(skin.accent), keyboardOptions = keyboard, keyboardActions = actions,
            visualTransformation = if (password) PasswordVisualTransformation() else VisualTransformation.None, interactionSource = source,
        ) { inner ->
            Row(
                Modifier.background(skin.panel, RoundShape).border(2.dp, if (focused) skin.accent else skin.line, RoundShape)
                    .heightIn(min = if (lines == 1) 50.dp else (28 + 22 * lines).dp).padding(horizontal = 14.dp, vertical = if (lines == 1) 0.dp else 13.dp),
                verticalAlignment = if (lines == 1) Alignment.CenterVertically else Alignment.Top, horizontalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                if (icon != null) Icon(icon, null, Modifier.size(20.dp), tint = skin.muted)
                Box(Modifier.weight(1f)) {
                    if (value.isEmpty()) Text(hint, style = style, color = skin.muted.copy(alpha = .75f), maxLines = if (lines == 1) 1 else 3, overflow = TextOverflow.Ellipsis)
                    inner()
                }
                trailing?.invoke()
            }
        }
    }
}

/** A thick slider. [onDone] fires when the finger leaves, which is when an edit becomes one undo step. */
@Composable
fun Slide(
    value: Float, onValue: (Float) -> Unit, modifier: Modifier = Modifier, label: String? = null, shown: String? = null,
    range: ClosedFloatingPointRange<Float> = 0f..1f, onDone: () -> Unit = {},
) {
    val change by rememberUpdatedState(onValue)
    val done by rememberUpdatedState(onDone)
    val span = range.endInclusive - range.start
    val part = ((value - range.start) / span).coerceIn(0f, 1f)
    val colors = skin
    Row(modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        if (label != null) Text(label, Modifier.width(74.dp), style = Type.label, color = colors.muted, maxLines = 2, overflow = TextOverflow.Ellipsis)
        Canvas(
            Modifier.weight(1f).height(40.dp)
                .semantics {
                    contentDescription = label ?: "Amount"
                    progressBarRangeInfo = ProgressBarRangeInfo(value, range)
                    setProgress { change(it.coerceIn(range)); done(); true }
                }
                .pointerInput(range) { detectTapGestures { change(range.start + ((it.x / size.width).coerceIn(0f, 1f)) * span); done() } }
                .pointerInput(range) {
                    detectHorizontalDragGestures(onDragEnd = { done() }, onDragCancel = { done() }) { e, _ ->
                        e.consume()
                        change(range.start + ((e.position.x / size.width).coerceIn(0f, 1f)) * span)
                    }
                },
        ) {
            val r = 12.dp.toPx()
            val y = size.height / 2
            val x = r + (size.width - 2 * r) * part
            drawLine(colors.ink, Offset(r, y), Offset(size.width - r, y), 14.dp.toPx(), StrokeCap.Round)
            drawLine(colors.line, Offset(r, y), Offset(size.width - r, y), 10.dp.toPx(), StrokeCap.Round)
            drawLine(colors.accent, Offset(r, y), Offset(x, y), 10.dp.toPx(), StrokeCap.Round)
            drawCircle(colors.ink, r + 1.dp.toPx(), Offset(x, y))
            drawCircle(colors.text, r - 1.dp.toPx(), Offset(x, y))
        }
        if (shown != null) Text(shown, Modifier.width(44.dp), style = Type.small, color = colors.muted, textAlign = TextAlign.End, maxLines = 1)
    }
}

@OptIn(ExperimentalFoundationApi::class)
@Composable
fun Switch(text: String, on: Boolean, onChange: (Boolean) -> Unit, modifier: Modifier = Modifier, note: String? = null) {
    val slide by animateFloatAsState(if (on) 1f else 0f, spring(dampingRatio = .7f, stiffness = 900f), label = "switch")
    val colors = skin
    Row(
        modifier.fillMaxWidth().heightIn(min = 48.dp).combinedClickable(remember { MutableInteractionSource() }, null, role = Role.Switch) { onChange(!on) }
            .semantics { stateDescription = if (on) "On" else "Off" },
        verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Column(Modifier.weight(1f)) {
            Text(text, style = Type.label, color = colors.text)
            if (note != null) Text(note, style = Type.small, color = colors.muted)
        }
        Canvas(Modifier.size(50.dp, 30.dp)) {
            val r = CornerRadius(size.height / 2)
            drawRoundRect(lerp(colors.line, colors.accent, slide), cornerRadius = r)
            drawRoundRect(colors.ink, Offset(1.dp.toPx(), 1.dp.toPx()), Size(size.width - 2.dp.toPx(), size.height - 2.dp.toPx()), r, Stroke(2.dp.toPx()))
            val x = size.height / 2 + (size.width - size.height) * slide
            drawCircle(colors.ink, 11.dp.toPx(), Offset(x, size.height / 2))
            drawCircle(colors.text, 9.dp.toPx(), Offset(x, size.height / 2))
        }
    }
}

/** Progress as a noodle: slurped from left to right, or wriggling when nobody knows how long it takes. */
@Composable
fun NoodleLine(progress: Float?, modifier: Modifier = Modifier, color: Color = Noodle, track: Color = Color.Transparent) {
    val still = LocalStill.current
    val wriggle = rememberInfiniteTransition(label = "noodle")
    val phase by wriggle.animateFloat(0f, 1f, infiniteRepeatable(tween(1100, easing = LinearEasing), RepeatMode.Restart), label = "phase")
    val shown by animateFloatAsState(progress ?: 1f, tween(400), label = "progress")
    Canvas(modifier.semantics { progressBarRangeInfo = if (progress == null) ProgressBarRangeInfo.Indeterminate else ProgressBarRangeInfo(progress, 0f..1f) }) {
        val thick = (size.height * .38f).coerceAtMost(5.dp.toPx())
        val swing = (size.height - thick) / 2
        val wave = size.height * 2.1f
        val path = Path()
        val shift = if (still) 0f else phase * 2 * PI.toFloat()
        var x = thick
        while (x <= size.width - thick) {
            val y = size.height / 2 + sin(x / wave * 2 * PI.toFloat() - shift) * swing
            if (x == thick) path.moveTo(x, y) else path.lineTo(x, y)
            x += 2f
        }
        val stroke = Stroke(thick, cap = StrokeCap.Round)
        if (track != Color.Transparent) drawPath(path, track, style = stroke)
        val part = Path()
        PathMeasure().apply { setPath(path, false) }.let { it.getSegment(0f, it.length * shown.coerceIn(0f, 1f), part, true) }
        drawPath(part, color, style = stroke)
    }
}

/** Slurp, breathing a little. */
@Composable
fun Slurp(modifier: Modifier = Modifier, emptyBowl: Boolean = false) {
    val still = LocalStill.current
    val breath by rememberInfiniteTransition(label = "slurp").animateFloat(0f, 1f, infiniteRepeatable(tween(1500), RepeatMode.Reverse), label = "breath")
    Image(
        painterResource(if (emptyBowl) R.drawable.slurp_empty else R.drawable.slurp), null,
        modifier.graphicsLayer {
            val b = if (still) 0f else breath
            transformOrigin = androidx.compose.ui.graphics.TransformOrigin(.5f, 1f)
            scaleY = 1f + b * .025f
            scaleX = 1f - b * .012f
        },
    )
}

/** Nothing here yet: Slurp, one line, maybe one thing to do. */
@Composable
fun EmptyBowl(title: String, text: String? = null, modifier: Modifier = Modifier, action: (@Composable () -> Unit)? = null) =
    Column(modifier.fillMaxWidth().padding(24.dp), horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(10.dp)) {
        Slurp(Modifier.size(132.dp).aspectRatio(1f), emptyBowl = true)
        Text(title, style = Type.title, color = skin.text, textAlign = TextAlign.Center)
        if (text != null) Text(text, style = Type.body, color = skin.muted, textAlign = TextAlign.Center)
        if (action != null) { Spacer(Modifier.height(4.dp)); action() }
    }

/** One plain line about something being off, with an icon. */
@Composable
fun Notice(text: String, modifier: Modifier = Modifier, icon: ImageVector = Icons.Alert, action: String? = null, onAction: () -> Unit = {}) =
    Row(
        modifier.fillMaxWidth().background(skin.panel, RoundShape).border(2.dp, skin.line, RoundShape).padding(start = 14.dp, end = 6.dp).heightIn(min = 48.dp),
        verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Icon(icon, null, Modifier.size(19.dp), tint = skin.muted)
        Text(text, Modifier.weight(1f).padding(vertical = 10.dp), style = Type.small, color = skin.text)
        if (action != null) TextLink(action, onAction)
    }

@OptIn(ExperimentalFoundationApi::class)
@Composable
fun TextLink(text: String, onClick: () -> Unit, modifier: Modifier = Modifier, color: Color = skin.accent, icon: ImageVector? = null, enabled: Boolean = true) =
    Row(
        modifier.heightIn(min = 44.dp).combinedClickable(remember { MutableInteractionSource() }, null, enabled = enabled, role = Role.Button, onClick = onClick).padding(horizontal = 8.dp)
            .graphicsLayer { alpha = if (enabled) 1f else .45f },
        verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp),
    ) {
        if (icon != null) Icon(icon, null, Modifier.size(18.dp), tint = color)
        Text(text, style = Type.label, color = color)
    }

/** The free space at both sides of a sheet. */
val SheetSide = 20.dp

/** Slides up from the bottom, in the screen's own colours. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun Sheet(onClose: () -> Unit, title: String? = null, scroll: Boolean = true, content: @Composable ColumnScope.() -> Unit) = ModalBottomSheet(
    onDismissRequest = onClose, modifier = Modifier.statusBarsPadding().padding(top = 8.dp), sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true),
    shape = RoundedCornerShape(topStart = 22.dp, topEnd = 22.dp), containerColor = skin.panel, contentColor = skin.text, scrimColor = Color.Black.copy(alpha = .55f),
    dragHandle = { Handle() },
) {
    SheetBars()
    val inner = Modifier.fillMaxWidth().imePadding().navigationBarsPadding()
    Column((if (scroll) inner.verticalScroll(rememberScrollState()) else inner).padding(horizontal = SheetSide).padding(bottom = 18.dp), verticalArrangement = Arrangement.spacedBy(14.dp)) {
        if (title != null) Text(title, style = Type.title, color = skin.text)
        content()
    }
}

@Composable
fun Handle(modifier: Modifier = Modifier) = Box(modifier.padding(top = 10.dp, bottom = 12.dp).size(42.dp, 5.dp).background(skin.line, CircleShape))

/** Keeps the clock readable over whatever scrolls under it. */
@Composable
fun StatusStrip(color: Color = skin.ground) = Box(Modifier.fillMaxWidth().windowInsetsTopHeight(WindowInsets.statusBars).background(color))

/** Lets a sideways row run to the screen's edges although whatever holds it keeps [start] and [end] free. */
fun Modifier.toTheEdges(start: Dp, end: Dp = start) = layout { measurable, constraints ->
    val wide = constraints.maxWidth + (start + end).roundToPx()
    val placed = measurable.measure(constraints.copy(minWidth = wide, maxWidth = wide))
    layout(constraints.maxWidth, placed.height) { placed.place(-start.roundToPx(), 0) }
}

/** A sideways row of keys in a sheet, scrolling from edge to edge. */
@Composable
fun sheetRow(): Modifier = Modifier.toTheEdges(SheetSide).horizontalScroll(rememberScrollState()).padding(horizontal = SheetSide)

/** The bar on top of a screen that isn't a tab: back, a name, and up to three things to do. */
@Composable
fun TopBar(title: String, onBack: () -> Unit, modifier: Modifier = Modifier, actions: @Composable RowScope.() -> Unit = {}) =
    Row(modifier.fillMaxWidth().height(60.dp).padding(horizontal = 8.dp), verticalAlignment = Alignment.CenterVertically) {
        QuietIcon(Icons.Back, "Back", onBack, tint = skin.text)
        Text(title, Modifier.weight(1f).padding(start = 4.dp), style = Type.head, color = skin.text, maxLines = 1, overflow = TextOverflow.Ellipsis)
        actions()
    }

/** One line in an index: an icon, a name, what it holds right now, and a way in. */
@OptIn(ExperimentalFoundationApi::class)
@Composable
fun IndexRow(icon: ImageVector, title: String, value: String?, onClick: () -> Unit, modifier: Modifier = Modifier) {
    val source = remember { MutableInteractionSource() }
    val pressed by source.collectIsPressedAsState()
    val inset by animateFloatAsState(if (pressed) 1f else 0f, spring(stiffness = 1400f), label = "row")
    Row(
        modifier.fillMaxWidth().combinedClickable(source, null, role = Role.Button, onClick = onClick).heightIn(min = 62.dp).graphicsLayer { translationX = inset * 6.dp.toPx() },
        verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        Icon(icon, null, Modifier.size(23.dp), tint = skin.accent)
        Text(title, style = Type.head, color = skin.text)
        Text(value.orEmpty(), Modifier.weight(1f), style = Type.small, color = skin.muted, textAlign = TextAlign.End, maxLines = 1, overflow = TextOverflow.Ellipsis)
        Icon(Icons.Next, null, Modifier.size(18.dp), tint = skin.muted)
    }
}

@Composable
fun Rule(modifier: Modifier = Modifier) = Box(modifier.fillMaxWidth().height(1.dp).background(skin.line))

@Composable
fun Appear(visible: Boolean, content: @Composable () -> Unit) = AnimatedVisibility(visible) { content() }
