package com.openvibes.memeserver

import android.content.Intent
import android.net.Uri
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.spring
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.unit.dp
import androidx.core.content.IntentCompat
import com.openvibes.memeserver.data.LocalFile
import com.openvibes.memeserver.logic.linkIn
import com.openvibes.memeserver.logic.sourceOf
import com.openvibes.memeserver.ui.Icons
import com.openvibes.memeserver.ui.MemeSkin
import com.openvibes.memeserver.ui.NoodleLine
import com.openvibes.memeserver.ui.SaveForm
import com.openvibes.memeserver.ui.Scallion
import com.openvibes.memeserver.ui.Sheet
import com.openvibes.memeserver.ui.Type
import com.openvibes.memeserver.ui.copy
import com.openvibes.memeserver.ui.skin
import java.io.IOException
import kotlinx.coroutines.delay

/** "Meme Server" in every share sheet: a small sheet over the other app, saved in one tap, and back. */
class ShareActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        enableEdgeToEdge()
        super.onCreate(savedInstanceState)
        val uris = sharedFiles(intent)
        val link = if (uris.isEmpty()) linkIn(intent.getStringExtra(Intent.EXTRA_TEXT)) else null
        val source = sourceOf(referrer?.takeIf { it.scheme == "android-app" }?.host)
        setContent { MemeSkin { ShareSheet(Graph.of(this), uris, link, source, ::finish) } }
    }

    private fun sharedFiles(intent: Intent): List<Uri> = when (intent.action) {
        Intent.ACTION_SEND -> listOfNotNull(IntentCompat.getParcelableExtra(intent, Intent.EXTRA_STREAM, Uri::class.java))
        Intent.ACTION_SEND_MULTIPLE -> IntentCompat.getParcelableArrayListExtra(intent, Intent.EXTRA_STREAM, Uri::class.java).orEmpty()
        else -> emptyList()
    }.filter { it.scheme == "content" }     // a file:// address could point into this app's own storage
}

@Composable
private fun ShareSheet(graph: Graph, uris: List<Uri>, link: String?, source: String, onClose: () -> Unit) {
    val files = remember { mutableStateListOf<LocalFile>() }
    var copying by remember { mutableStateOf(uris.isNotEmpty()) }
    var problem by remember { mutableStateOf<String?>(null) }
    var saved by remember { mutableStateOf(false) }
    val session by graph.session.collectAsState()
    LaunchedEffect(Unit) {
        uris.forEach { try { files += graph.uploads.copy(it) } catch (e: IOException) { problem = e.message } }
        copying = false
    }
    Sheet({ if (!saved) files.forEach { it.file.delete() }; onClose() }) {
        when {
            saved -> SavedTick(signedIn = session != null, onClose)
            copying -> Box(Modifier.fillMaxWidth().height(120.dp), Alignment.Center) { NoodleLine(null, Modifier.size(120.dp, 24.dp)) }
            files.isEmpty() && link == null -> Text(problem ?: "There is no picture, video or link in that.", Modifier.padding(vertical = 20.dp), style = Type.head, color = skin.text)
            else -> SaveForm(graph, files, link, source, onRemove = { it.file.delete(); files.remove(it) }) { saved = true }
        }
    }
}

@Composable
private fun SavedTick(signedIn: Boolean, onClose: () -> Unit) {
    val pop = remember { Animatable(.3f) }
    LaunchedEffect(Unit) {
        pop.animateTo(1f, spring(dampingRatio = .45f, stiffness = 600f))
        delay(if (signedIn) 350 else 2200)
        onClose()
    }
    Row(Modifier.fillMaxWidth().height(96.dp), Arrangement.spacedBy(14.dp, Alignment.CenterHorizontally), Alignment.CenterVertically) {
        Icon(Icons.Check, null, Modifier.size(38.dp).graphicsLayer { scaleX = pop.value; scaleY = pop.value }, tint = Scallion)
        Text(if (signedIn) "Saved" else "Saved. It goes up once you sign in to the app.", style = Type.title, color = skin.text)
    }
}
