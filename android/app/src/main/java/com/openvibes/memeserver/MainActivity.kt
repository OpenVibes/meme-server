package com.openvibes.memeserver

import android.content.Intent
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.lifecycle.lifecycleScope
import com.openvibes.memeserver.data.Api
import com.openvibes.memeserver.data.ApiError
import com.openvibes.memeserver.data.Session
import com.openvibes.memeserver.ui.Root
import com.openvibes.memeserver.ui.Wish
import com.openvibes.memeserver.work.Notify
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.launch

class MainActivity : ComponentActivity() {
    private val wishes = MutableStateFlow<Wish?>(null)

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge(SystemBarStyle.dark(android.graphics.Color.TRANSPARENT), SystemBarStyle.dark(android.graphics.Color.TRANSPARENT))
        if (Build.VERSION.SDK_INT >= 29) window.isNavigationBarContrastEnforced = false
        val graph = Graph.of(this)
        if (savedInstanceState == null) take(graph, intent)
        setContent { Root(graph, wishes) }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        take(Graph.of(this), intent)
    }

    private fun take(graph: Graph, intent: Intent) {
        intent.getStringExtra(Notify.EXTRA_MEME)?.let { wishes.value = Wish("meme:$it") }
        if (BuildConfig.DEBUG) takeTest(graph, intent)
    }

    /** `adb shell am start … --es test_server … --es test_open studio:first --es test_tool move`, in debug builds only. */
    private fun takeTest(graph: Graph, intent: Intent) {
        val open = intent.getStringExtra("test_open")?.let { Wish(it, intent.getStringExtra("test_tool")) }
        val server = intent.getStringExtra("test_server")?.let(Api::tidyAddress)
        val email = intent.getStringExtra("test_email")
        val password = intent.getStringExtra("test_password")
        val here = graph.session.value
        if (server == null || email == null || password == null || here?.server == server && here.email == email) { if (open != null) wishes.value = open; return }
        lifecycleScope.launch {
            try {
                graph.signIn(Session(server, Api(server, null).login(email, password).token, email))
                wishes.value = open
            } catch (e: ApiError) {
                graph.say(e.message.orEmpty())
            }
        }
    }
}
