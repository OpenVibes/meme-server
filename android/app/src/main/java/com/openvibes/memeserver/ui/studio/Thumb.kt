package com.openvibes.memeserver.ui.studio

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxScope
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import coil.compose.AsyncImage
import coil.request.ImageRequest
import com.openvibes.memeserver.Graph
import com.openvibes.memeserver.logic.Recipe
import com.openvibes.memeserver.ui.Chunky
import com.openvibes.memeserver.ui.NoodleLine
import com.openvibes.memeserver.ui.Type
import com.openvibes.memeserver.ui.skin
import kotlinx.coroutines.delay

/** A small drawing of [recipe], made by the server and kept on the phone. */
@Composable
fun RecipeThumb(model: StudioModel, recipe: Recipe, modifier: Modifier = Modifier, max: Int = 240, animated: Boolean = false, platform: String? = null) =
    RecipeThumb(model.graph, model.memeId, recipe, modifier, max, animated, platform)

@Composable
fun RecipeThumb(
    graph: Graph, memeId: String, recipe: Recipe, modifier: Modifier = Modifier, max: Int = 240, animated: Boolean = false, platform: String? = null, scale: ContentScale = ContentScale.Crop,
) {
    val thumbs = graph.thumbs
    val file by produceState(remember(recipe) { thumbs.ready(memeId, recipe, max, animated, platform) }, recipe) {
        value = thumbs.ready(memeId, recipe, max, animated, platform)
        if (value != null) return@produceState
        delay(80)       // tiles that fly past aren't worth a drawing
        while (value == null) {
            value = thumbs.get(memeId, recipe, max, animated, platform)
            if (value == null) delay(4_000)
        }
    }
    val context = LocalContext.current
    Box(modifier, Alignment.Center) {
        val drawn = file
        if (drawn == null) NoodleLine(null, Modifier.size(30.dp, 14.dp), color = skin.line)
        else AsyncImage(remember(drawn) { ImageRequest.Builder(context).data(drawn).crossfade(120).build() }, null, Modifier.fillMaxSize(), contentScale = scale)
    }
}

/** One choice in a picker: what it does, drawn, with its name under it. */
@Composable
fun Tile(
    name: String, on: Boolean, onClick: () -> Unit, modifier: Modifier = Modifier, width: Dp = 84.dp, height: Dp = 84.dp, enabled: Boolean = true,
    content: @Composable BoxScope.() -> Unit,
) = Column(modifier.width(width), horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(5.dp)) {
    Chunky(
        onClick, Modifier.size(width, height + 4.dp), face = skin.raised, edge = if (on) skin.accentEdge else skin.ink, line = if (on) skin.accent else skin.ink,
        held = on, enabled = enabled, description = name,
    ) {
        Box(Modifier.fillMaxSize().padding(2.dp).clip(RoundedCornerShape(12.dp)), Alignment.Center, content = content)
    }
    Text(name, style = Type.tiny, color = if (on) skin.text else skin.muted, maxLines = 2, overflow = TextOverflow.Ellipsis, textAlign = TextAlign.Center)
}

@Composable
fun IconTile(name: String, icon: ImageVector, onClick: () -> Unit, on: Boolean = false, enabled: Boolean = true, width: Dp = 84.dp, height: Dp = 84.dp) =
    Tile(name, on, onClick, width = width, height = height, enabled = enabled) { Icon(icon, null, Modifier.size(26.dp), tint = if (on) skin.accent else skin.text) }

/** Colours that belong to this meme, offered first. */
fun StudioModel.ownColours(): List<String> = meme?.theme?.let { listOf(it.accent, it.bg, it.ink) }.orEmpty()

@Composable
fun Hint(text: String, modifier: Modifier = Modifier) = Text(text, modifier, style = Type.small, color = skin.muted)
