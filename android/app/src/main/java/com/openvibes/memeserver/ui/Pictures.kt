package com.openvibes.memeserver.ui

import android.graphics.Matrix
import android.view.TextureView
import androidx.annotation.OptIn
import androidx.compose.foundation.layout.Box
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.ColorFilter
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.viewinterop.AndroidView
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LifecycleEventEffect
import androidx.media3.common.MediaItem
import androidx.media3.common.Player
import androidx.media3.common.VideoSize
import androidx.media3.common.util.UnstableApi
import androidx.media3.exoplayer.ExoPlayer
import coil.compose.AsyncImage
import coil.request.ImageRequest
import com.openvibes.memeserver.Graph
import com.openvibes.memeserver.data.Meme

/**
 * `/m/<signature>/<file>`: the signature changes with every answer, the rest names the file. Pictures are cached under the rest,
 * so the last shelf still shows without the server.
 */
fun lastingName(url: String): String {
    val path = url.substringBefore('?')
    val rest = path.substringAfter("/m/", "")
    val signature = rest.substringBefore('/', "")
    return if ('.' in signature) rest.substringAfter('/') else path.substringAfter("/m/")
}

@Composable
fun Picture(
    url: String?, modifier: Modifier = Modifier, description: String? = null, scale: ContentScale = ContentScale.Crop, tint: Color? = null, onLoaded: () -> Unit = {},
) {
    val context = LocalContext.current
    val api = Graph.of(context).api
    if (url == null || api == null) return Box(modifier)
    val request = remember(url) {
        val name = lastingName(url)
        ImageRequest.Builder(context).data(api.url(url)).diskCacheKey(name).memoryCacheKey(name).crossfade(120).build()
    }
    AsyncImage(request, description, modifier, contentScale = scale, colorFilter = tint?.let { ColorFilter.tint(it) }, onSuccess = { onLoaded() })
}

/** The meme itself, as large as it comes: the card first, since the shelf already has it, then the big one. */
@Composable
fun MemePicture(meme: Meme, modifier: Modifier = Modifier, large: Boolean = true) = Box(modifier) {
    Picture(meme.urls.card ?: meme.urls.poster, Modifier.matchParentSize(), meme.about ?: meme.name)
    if (!large) return@Box
    if (meme.isVideo) LoopVideo(meme.urls.original, Modifier.matchParentSize())
    else Picture(meme.urls.large, Modifier.matchParentSize())
}

/** Plays round and round without sound, and only while it is on screen. [url] may be a file on the phone. */
@OptIn(UnstableApi::class)
@Composable
fun LoopVideo(url: String?, modifier: Modifier = Modifier) {
    val context = LocalContext.current
    val address = url?.let { if (it.startsWith("file:")) it else Graph.of(context).api?.url(it) } ?: return
    var showing by remember(address) { mutableStateOf(false) }
    val view = remember(address) { TextureView(context) }
    val player = remember(address) {
        ExoPlayer.Builder(context).build().apply {
            setMediaItem(MediaItem.fromUri(address))
            repeatMode = Player.REPEAT_MODE_ONE
            volume = 0f
            playWhenReady = true
            setVideoTextureView(view)
            addListener(object : Player.Listener {
                override fun onRenderedFirstFrame() { showing = true }
                override fun onVideoSizeChanged(size: VideoSize) = view.cropTo(size)
            })
            prepare()
        }
    }
    LifecycleEventEffect(Lifecycle.Event.ON_STOP) { player.pause() }
    LifecycleEventEffect(Lifecycle.Event.ON_START) { player.play() }
    DisposableEffect(player) { onDispose { player.release() } }
    AndroidView({ view }, modifier.alpha(if (showing) 1f else 0f).onSizeChanged { view.cropTo(player.videoSize) })
}

/** Fills the view and cuts what sticks out, like ContentScale.Crop. */
private fun TextureView.cropTo(size: VideoSize) {
    if (size.width == 0 || size.height == 0) return
    post {
        val view = width.toFloat() / height
        val video = size.width.toFloat() / size.height
        setTransform(Matrix().apply {
            if (video > view) setScale(video / view, 1f, width / 2f, height / 2f) else setScale(1f, view / video, width / 2f, height / 2f)
        })
    }
}
