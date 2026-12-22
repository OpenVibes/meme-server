package com.openvibes.memeserver.ui

import android.app.Activity
import android.provider.Settings
import androidx.compose.foundation.text.selection.LocalTextSelectionColors
import androidx.compose.foundation.text.selection.TextSelectionColors
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.Immutable
import androidx.compose.runtime.ReadOnlyComposable
import androidx.compose.runtime.SideEffect
import androidx.compose.runtime.remember
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.lerp
import androidx.compose.ui.graphics.luminance
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.text.ExperimentalTextApi
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontVariation
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.DialogWindowProvider
import androidx.core.view.WindowCompat
import com.openvibes.memeserver.R
import com.openvibes.memeserver.data.MemeTheme

/** The colours a screen is drawn in: cocoa everywhere, the meme's own on its page. */
@Immutable
data class Skin(
    val ground: Color, val panel: Color, val raised: Color, val line: Color, val text: Color, val muted: Color,
    val accent: Color, val onAccent: Color, val accentEdge: Color, val ink: Color, val dark: Boolean = true,
)

val Cocoa = Skin(
    ground = Color(0xFF17100C), panel = Color(0xFF221812), raised = Color(0xFF2D2019), line = Color(0xFF3E2D23),
    text = Color(0xFFFBEFE6), muted = Color(0xFFB8A092), accent = Color(0xFFF2A59D), onAccent = Color(0xFF2A1710),
    accentEdge = Color(0xFFB96F66), ink = Color(0xFF462B1C),
)

/** Only for noodles and work in progress. */
val Noodle = Color(0xFFFFE08A)

/** Only for done. */
val Scallion = Color(0xFF9CD67A)

val LocalSkin = staticCompositionLocalOf { Cocoa }

val skin: Skin @Composable @ReadOnlyComposable get() = LocalSkin.current

fun hex(text: String?, fallback: Color): Color {
    val t = text?.trim()?.removePrefix("#") ?: return fallback
    val full = if (t.length == 3) t.map { "$it$it" }.joinToString("") else t
    return full.takeIf { it.length == 6 }?.toLongOrNull(16)?.let { Color(0xFF000000 or it) } ?: fallback
}

fun Color.toHex(): String = "#%02X%02X%02X".format((red * 255 + .5f).toInt(), (green * 255 + .5f).toInt(), (blue * 255 + .5f).toInt())

fun skinOf(theme: MemeTheme?): Skin {
    if (theme == null) return Cocoa
    val bg = hex(theme.bg, Cocoa.ground)
    val panel = hex(theme.panel, Cocoa.panel)
    val ink = hex(theme.ink, Cocoa.text)
    val accent = hex(theme.accent, Cocoa.accent)
    return Skin(
        ground = bg, panel = panel, raised = lerp(panel, ink, .10f), line = lerp(panel, ink, .20f), text = ink, muted = lerp(ink, bg, .28f),
        accent = accent, onAccent = if (accent.luminance() > .28f) Cocoa.onAccent else Color.White, accentEdge = lerp(accent, Color.Black, .32f),
        ink = lerp(bg, Color.Black, .45f), dark = theme.scheme != "light",
    )
}

@OptIn(ExperimentalTextApi::class)
private fun variable(file: Int, vararg weights: Int) = FontFamily(
    weights.map { Font(file, FontWeight(it), variationSettings = FontVariation.Settings(FontVariation.weight(it))) },
)

private val Fredoka = variable(R.font.fredoka, 400, 500, 600)
private val Inter = variable(R.font.inter, 400, 500, 600)

object Type {
    val huge = TextStyle(fontFamily = Fredoka, fontWeight = FontWeight(600), fontSize = 32.sp, lineHeight = 36.sp, letterSpacing = (-0.3).sp)
    val title = TextStyle(fontFamily = Fredoka, fontWeight = FontWeight(600), fontSize = 24.sp, lineHeight = 28.sp, letterSpacing = (-0.2).sp)
    val head = TextStyle(fontFamily = Fredoka, fontWeight = FontWeight(500), fontSize = 18.sp, lineHeight = 23.sp)
    val label = TextStyle(fontFamily = Fredoka, fontWeight = FontWeight(500), fontSize = 15.sp, lineHeight = 19.sp)
    val tiny = TextStyle(fontFamily = Fredoka, fontWeight = FontWeight(500), fontSize = 12.sp, lineHeight = 15.sp)
    val body = TextStyle(fontFamily = Inter, fontWeight = FontWeight(400), fontSize = 15.sp, lineHeight = 22.sp)
    val small = TextStyle(fontFamily = Inter, fontWeight = FontWeight(400), fontSize = 13.sp, lineHeight = 18.sp)
}

/** True when the person turned animations off: moves then jump to their end state. */
val LocalStill = staticCompositionLocalOf { false }

@Composable
fun MemeSkin(skin: Skin = Cocoa, content: @Composable () -> Unit) {
    val context = LocalContext.current
    val still = remember { Settings.Global.getFloat(context.contentResolver, Settings.Global.ANIMATOR_DURATION_SCALE, 1f) == 0f }
    CompositionLocalProvider(
        LocalSkin provides skin,
        LocalStill provides still,
        LocalTextSelectionColors provides TextSelectionColors(skin.accent, skin.accent.copy(alpha = .35f)),
    ) {
        MaterialTheme(
            colorScheme = darkColorScheme(
                primary = skin.accent, onPrimary = skin.onAccent, background = skin.ground, surface = skin.panel, onSurface = skin.text, onBackground = skin.text,
                surfaceContainerLow = skin.panel, scrim = Color.Black,
            ),
            content = content,
        )
    }
}

/** A sheet has a window of its own, whose icons would follow the phone's light or dark setting. Over the scrim they have to be light. */
@Composable
fun SheetBars() {
    val window = (LocalView.current.parent as? DialogWindowProvider)?.window ?: return
    SideEffect {
        val bars = WindowCompat.getInsetsController(window, window.decorView)
        bars.isAppearanceLightStatusBars = false
        bars.isAppearanceLightNavigationBars = false
    }
}

/** Light or dark status bar icons to suit the screen under them; goes back to light icons when the screen leaves. */
@Composable
fun SystemBars(dark: Boolean) {
    val view = LocalView.current
    val window = (view.context as? Activity)?.window ?: return
    DisposableEffect(dark) {
        val bars = WindowCompat.getInsetsController(window, view)
        bars.isAppearanceLightStatusBars = !dark
        bars.isAppearanceLightNavigationBars = !dark
        onDispose {
            bars.isAppearanceLightStatusBars = false
            bars.isAppearanceLightNavigationBars = false
        }
    }
}
