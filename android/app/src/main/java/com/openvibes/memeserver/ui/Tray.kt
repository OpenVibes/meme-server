package com.openvibes.memeserver.ui

import android.Manifest
import android.os.Build
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.animateContentSize
import androidx.compose.animation.expandVertically
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.shrinkVertically
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.openvibes.memeserver.Graph
import com.openvibes.memeserver.data.Job
import com.openvibes.memeserver.data.TrayJob
import com.openvibes.memeserver.work.Notify
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

/** What the server is busy with. One line until it is tapped; never in the way of the page. */
@Composable
fun JobTray(graph: Graph, onOpen: (memeId: String) -> Unit, modifier: Modifier = Modifier) {
    val all by graph.jobs.all.collectAsState()
    val jobs = all.values.sortedWith(compareByDescending<TrayJob> { it.mine }.thenBy { it.job.createdAt })
    var open by rememberSaveable { mutableStateOf(false) }
    LaunchedEffect(jobs.isEmpty()) { if (jobs.isEmpty()) open = false }
    AnimatedVisibility(jobs.isNotEmpty(), modifier, enter = fadeIn() + expandVertically(), exit = fadeOut() + shrinkVertically()) {
        val shown = remember(jobs.isEmpty()) { jobs }.let { if (jobs.isEmpty()) it else jobs }
        Column(
            Modifier.fillMaxWidth().background(skin.raised, RoundShape).border(2.dp, skin.ink, RoundShape).animateContentSize()
                .clickable(remember { androidx.compose.foundation.interaction.MutableInteractionSource() }, null, onClickLabel = if (open) "Close" else "Show all") { open = !open }
                .padding(horizontal = 14.dp),
        ) {
            if (!open || shown.size <= 1) {
                shown.firstOrNull()?.let { JobRow(graph, it, others = shown.size - 1, open, onOpen) }
            } else shown.forEach { JobRow(graph, it, 0, true, onOpen) }
            NotifyHint(graph, slow = shown.any { it.mine && !it.job.finished })
        }
    }
}

@Composable
private fun JobRow(graph: Graph, tray: TrayJob, others: Int, open: Boolean, onOpen: (String) -> Unit) {
    val job = tray.job
    val name = job.memeId?.let { graph.memes[it]?.title }
    Row(Modifier.fillMaxWidth().heightIn(min = 54.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        when (job.state) {
            "done" -> Icon(Icons.Check, null, Modifier.size(22.dp), tint = Scallion)
            "failed" -> Icon(Icons.Alert, null, Modifier.size(22.dp), tint = skin.muted)
            else -> NoodleLine(if (job.state == "running" && job.progress > 0) job.progress.toFloat() else null, Modifier.width(46.dp).height(18.dp), track = skin.line)
        }
        Column(Modifier.weight(1f).padding(vertical = 8.dp)) {
            Text(headline(tray), style = Type.label, color = skin.text, maxLines = 1, overflow = TextOverflow.Ellipsis)
            val detail = if (job.state == "failed") job.error else listOfNotNull(name, job.note?.takeIf { it.isNotBlank() && !job.finished }).joinToString(". ")
            if (!detail.isNullOrBlank()) Text(detail, style = Type.small, color = skin.muted, maxLines = if (open) 4 else 1, overflow = TextOverflow.Ellipsis)
        }
        when {
            others > 0 -> Text("+$others", style = Type.label, color = skin.muted)
            job.finished && job.memeId != null && tray.mine -> TextLink("Open", { graph.jobs.dismiss(job.id); onOpen(job.memeId) })
            open && !job.finished -> QuietIcon(Icons.Close, "Stop this", { graph.jobs.cancel(job.id) })
            open -> QuietIcon(Icons.Close, "Hide", { graph.jobs.dismiss(job.id) })
        }
    }
}

private fun headline(tray: TrayJob): String {
    val what = tray.what.replaceFirstChar(Char::uppercase)
    return when (tray.job.state) {
        "queued" -> "$what, in line"
        "waiting" -> "$what, waiting for the GPU"
        "done" -> "$what done"
        "failed" -> "$what didn't work"
        "cancelled" -> "$what stopped"
        else -> verb(tray.job)
    }
}

private fun verb(job: Job) = when (job.kind) {
    "read" -> "Reading the meme"
    "render" -> "Drawing"
    "serve" -> "Serving"
    "cutout" -> "Cutting out"
    "upscale" -> "Making it bigger"
    "erase" -> "Painting words out"
    "clip" -> "Making it move"
    "background" -> "Painting a background"
    "captions" -> "Thinking of captions"
    "words" -> "Looking for words"
    else -> "Working"
}

/** The one moment the app asks for notifications: something the person started takes a while and they may want to leave. */
@Composable
fun NotifyHint(graph: Graph, slow: Boolean, modifier: Modifier = Modifier) {
    val context = LocalContext.current
    var wanted by remember { mutableStateOf(false) }
    val ask = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { wanted = false }
    LaunchedEffect(slow) {
        if (slow && Build.VERSION.SDK_INT >= 33 && !Notify.allowed(context) && !graph.store.askedNotifications) {
            delay(4_000)
            wanted = true
        }
    }
    Appear(wanted && slow) {
        Row(modifier.fillMaxWidth().padding(bottom = 6.dp), verticalAlignment = Alignment.CenterVertically) {
            Text("Leaving? The app can tell you when it's done.", Modifier.weight(1f), style = Type.small, color = skin.muted)
            TextLink("Tell me", {
                graph.store.askedNotifications = true
                ask.launch(Manifest.permission.POST_NOTIFICATIONS)
            })
            QuietIcon(Icons.Close, "No thanks", { graph.store.askedNotifications = true; wanted = false })
        }
    }
}

/** Whole-width box that floats messages above everything else on the screen. */
@Composable
fun MessageBar(graph: Graph, modifier: Modifier = Modifier) {
    var now by remember { mutableStateOf<com.openvibes.memeserver.Message?>(null) }
    LaunchedEffect(Unit) { graph.messages.collect { now = it } }
    LaunchedEffect(now) { if (now != null) { delay(if (now?.action != null) 7_000 else 4_000); now = null } }
    AnimatedVisibility(now != null, modifier, enter = fadeIn() + expandVertically(), exit = fadeOut() + shrinkVertically()) {
        val message = remember { now } ?: return@AnimatedVisibility
        val current = now ?: message
        Box(Modifier.fillMaxWidth().background(Cocoa.text, RoundShape).border(2.dp, Cocoa.ink, RoundShape)) {
            Row(Modifier.heightIn(min = 50.dp).padding(start = 16.dp, end = 6.dp), verticalAlignment = Alignment.CenterVertically) {
                Text(current.text, Modifier.weight(1f).padding(vertical = 10.dp), style = Type.label, color = Cocoa.onAccent)
                if (current.action != null) TextLink(current.action, { current.onAction(); now = null }, color = Cocoa.ink)
            }
        }
    }
}
