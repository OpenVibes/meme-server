package com.openvibes.memeserver

import android.app.Application
import androidx.lifecycle.DefaultLifecycleObserver
import androidx.lifecycle.LifecycleOwner
import androidx.lifecycle.ProcessLifecycleOwner
import coil.ImageLoader
import coil.ImageLoaderFactory
import coil.decode.ImageDecoderDecoder
import coil.disk.DiskCache
import coil.memory.MemoryCache
import com.openvibes.memeserver.data.Api
import com.openvibes.memeserver.data.Files
import com.openvibes.memeserver.work.Notify
import java.io.File
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch

class MemeApp : Application(), ImageLoaderFactory {
    override fun onCreate() {
        super.onCreate()
        Notify.createChannel(this)
        val graph = Graph.of(this)
        ProcessLifecycleOwner.get().lifecycle.addObserver(object : DefaultLifecycleObserver {
            override fun onStart(owner: LifecycleOwner) = graph.cameToFront()
            override fun onStop(owner: LifecycleOwner) = graph.wentAway()
        })
        graph.scope.launch(Dispatchers.IO) { Files.tidy(this@MemeApp); graph.thumbs.tidy() }
    }

    /** Pictures keep their place on disk under a name that survives new signatures, see [com.openvibes.memeserver.ui.picture]. */
    override fun newImageLoader(): ImageLoader = ImageLoader.Builder(this)
        .okHttpClient(Api.http)
        .components { add(ImageDecoderDecoder.Factory()) }
        .memoryCache { MemoryCache.Builder(this).maxSizePercent(0.25).build() }
        .diskCache { DiskCache.Builder().directory(File(cacheDir, "pictures")).maxSizeBytes(300L * 1024 * 1024).build() }
        .respectCacheHeaders(false)
        .build()
}
