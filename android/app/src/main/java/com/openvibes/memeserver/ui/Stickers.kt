package com.openvibes.memeserver.ui

import android.content.ActivityNotFoundException
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import coil.compose.AsyncImage
import com.openvibes.memeserver.Graph
import com.openvibes.memeserver.logic.SavedSticker
import com.openvibes.memeserver.logic.StickerPack
import com.openvibes.memeserver.logic.StickerRules
import com.openvibes.memeserver.logic.Words
import com.openvibes.memeserver.stickers.StickerShelf
import com.openvibes.memeserver.ui.studio.Hint
import java.io.IOException
import kotlinx.coroutines.launch

/** WhatsApp takes stickers only as packs of 3 to 30, still and moving ones apart. This is where they wait for each other. */
@Composable
fun StickersScreen(graph: Graph, back: () -> Unit) {
    val shelf = graph.stickers
    val saved by shelf.saved.collectAsState()
    val refused by shelf.refused.collectAsState()
    val packs = remember(saved) { shelf.packs() }
    var looking by remember { mutableStateOf(true) }
    var problem by remember { mutableStateOf<String?>(null) }
    var picked by remember { mutableStateOf<String?>(null) }
    LaunchedEffect(Unit) { problem = try { shelf.sync(); null } catch (e: IOException) { e.message }; looking = false }
    Column(Modifier.fillMaxSize().background(skin.ground)) {
        TopBar("WhatsApp stickers", back, Modifier.statusBarsPadding())
        Column(Modifier.weight(1f).verticalScroll(rememberScrollState()).padding(horizontal = 20.dp).navigationBarsPadding().padding(top = 6.dp, bottom = 24.dp), verticalArrangement = Arrangement.spacedBy(30.dp)) {
            if (looking) NoodleLine(null, Modifier.width(64.dp).height(18.dp))
            problem?.let { Notice(it) }
            packs.forEach { pack -> Pack(graph, pack) { picked = it } }
            val left = saved.filter { it.left }
            if (left.isNotEmpty()) {
                Text("Left out", style = Type.head, color = skin.text)
                StickerGrid(graph, left) { picked = it }
            }
            if (refused.isNotEmpty()) Hint(Words.count(refused.size, "sticker") + " can't go in: " + refused.values.distinct().joinToString(" "))
            if (!looking && packs.isEmpty() && left.isEmpty()) EmptyBowl("No stickers yet", "Open a meme, tap Serve and tick WhatsApp sticker. Three make a pack.", Modifier.padding(top = 40.dp))
        }
    }
    picked?.let { id -> saved.firstOrNull { it.versionId == id }?.let { StickerSheet(graph, it) { picked = null } } }
}

@Composable
private fun Pack(graph: Graph, pack: StickerPack, onPick: (String) -> Unit) = Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
    val context = LocalContext.current
    val apps = remember { StickerShelf.whatsApps(context) }
    var inWhatsApp by remember(pack.id, pack.dataVersion) { mutableStateOf(apps.any { StickerShelf.isAdded(context, pack, it) }) }
    var refusal by remember(pack.dataVersion) { mutableStateOf<String?>(null) }
    val add = rememberLauncherForActivityResult(ActivityResultContracts.StartActivityForResult()) { result ->
        refusal = result.data?.getStringExtra("validation_error")
        inWhatsApp = apps.any { StickerShelf.isAdded(context, pack, it) }
    }
    Row(verticalAlignment = Alignment.CenterVertically) {
        Text(pack.name, Modifier.weight(1f), style = Type.head, color = skin.text)
        Text("${pack.stickers.size} of ${StickerRules.MAX}", style = Type.small, color = skin.muted)
    }
    StickerGrid(graph, pack.stickers, onPick)
    when {
        !pack.ready -> {
            val more = if (pack.missing == 1) "one more is" else "${pack.missing} more are"
            Hint("WhatsApp wants at least 3 in a pack, so $more needed. Serve another meme as a " + (if (pack.animated) "moving " else "") + "WhatsApp sticker.")
        }
        apps.isEmpty() -> Hint("WhatsApp isn't on this phone.")
        inWhatsApp -> Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Icon(Icons.Check, null, Modifier.size(20.dp), tint = Scallion)
            Hint("In WhatsApp. New stickers join by themselves.")
        }
        else -> MainButton("Add to WhatsApp", {
            try {
                graph.stickers.tray(pack)
                add.launch(StickerShelf.addIntent(pack, apps.singleOrNull()))
            } catch (_: ActivityNotFoundException) {
                refusal = "This WhatsApp doesn't take sticker packs."
            } catch (e: IOException) {
                refusal = e.message
            }
        }, Modifier.fillMaxWidth(), Icons.Sticker)
    }
    refusal?.let { Notice("WhatsApp said no: $it") }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun StickerGrid(graph: Graph, stickers: List<SavedSticker>, onPick: (String) -> Unit) = FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
    stickers.forEach { s ->
        Chunky({ onPick(s.versionId) }, Modifier.size(78.dp, 82.dp), face = skin.panel, description = s.label) {
            AsyncImage(graph.stickers.fileOf(s), null, Modifier.fillMaxSize().padding(8.dp))
        }
    }
}

private val EMOJIS = listOf("😂", "🤣", "💀", "😭", "🥹", "😎", "🤡", "👀", "🔥", "💯", "🙃", "😤", "🤯", "👍", "🙏", "❤️", "💔", "🍜")

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun StickerSheet(graph: Graph, sticker: SavedSticker, onClose: () -> Unit) = Sheet(onClose, sticker.label.ifBlank { "Sticker" }) {
    Box(Modifier.fillMaxWidth(), Alignment.Center) { AsyncImage(graph.stickers.fileOf(sticker), null, Modifier.size(170.dp)) }
    Hint("Up to 3 emoji. WhatsApp shows this sticker when you type one of them.")
    FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        EMOJIS.forEach { e ->
            val on = e in sticker.emojis
            Chunky({
                val next = if (on) sticker.emojis - e else (sticker.emojis + e).takeLast(StickerRules.MAX_EMOJIS)
                graph.stickers.setEmojis(sticker.versionId, next)
            }, Modifier.size(48.dp, 51.dp), face = if (on) skin.accent else skin.raised, edge = if (on) skin.accentEdge else skin.ink, depth = 3.dp, held = on, description = e) { Text(e, style = Type.title) }
        }
    }
    Switch("Leave it out of the pack", sticker.left, { graph.stickers.leaveOut(sticker.versionId, it) })
}
