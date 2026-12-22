package com.openvibes.memeserver.ui

import androidx.activity.compose.BackHandler
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.core.spring
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.slideInHorizontally
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import com.openvibes.memeserver.Graph
import com.openvibes.memeserver.data.Api
import com.openvibes.memeserver.data.ApiError
import com.openvibes.memeserver.data.Session
import kotlinx.coroutines.launch

const val PASSWORD_RULE = "At least 10 characters"

/** First the address, typed by the person; then an account on it. A server without an owner gets its first account here. */
@Composable
fun SignInScreen(graph: Graph) {
    var server by rememberSaveable { mutableStateOf<String?>(null) }
    var newServer by rememberSaveable { mutableStateOf(false) }
    val scope = rememberCoroutineScope()
    var busy by remember { mutableStateOf(false) }
    var problem by remember { mutableStateOf<String?>(null) }

    fun run(f: suspend () -> Unit) {
        if (busy) return
        busy = true
        problem = null
        scope.launch { try { f() } catch (e: ApiError) { problem = e.message } finally { busy = false } }
    }
    BackHandler(server != null) { server = null; problem = null }
    Column(
        Modifier.fillMaxSize().background(skin.ground).imePadding().verticalScroll(rememberScrollState()).statusBarsPadding().navigationBarsPadding().padding(horizontal = 26.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Slurp(Modifier.padding(top = 46.dp).size(168.dp))
        AnimatedContent(
            server, Modifier.fillMaxWidth().padding(top = 18.dp, bottom = 26.dp), label = "step",
            transitionSpec = {
                val way = if (targetState != null) 1 else -1
                (fadeIn(tween(220, 60)) + slideInHorizontally(spring(dampingRatio = .85f, stiffness = 380f)) { way * it / 5 }) togetherWith fadeOut(tween(110))
            },
        ) { at ->
            if (at == null) Address(graph.store.lastServer.removePrefix("http://"), busy, problem) { typed ->
                val base = Api.tidyAddress(typed)
                if (base == null) problem = "That doesn't look like an address."
                else run {
                    val api = Api(base, null)
                    if (api.health().app.isEmpty()) throw ApiError(-1, Api.NOT_OURS)
                    newServer = !api.authState().hasOwner
                    server = base
                }
            } else Account(at, newServer, graph.store.lastEmail, busy, problem, back = { server = null; problem = null }) { email, password, name ->
                run {
                    val api = Api(at, null)
                    val result = if (newServer) api.register(email, password, name) else api.login(email, password)
                    graph.signIn(Session(at, result.token, result.user.email.ifEmpty { email }))
                }
            }
        }
    }
}

@Composable
private fun Address(last: String, busy: Boolean, problem: String?, onNext: (String) -> Unit) = Column(verticalArrangement = Arrangement.spacedBy(14.dp)) {
    var typed by rememberSaveable { mutableStateOf(last) }
    Text("Where is your Meme Server?", Modifier.fillMaxWidth(), style = Type.title, color = skin.text, textAlign = TextAlign.Center)
    Text("The address you open it at in a browser.", Modifier.fillMaxWidth(), style = Type.body, color = skin.muted, textAlign = TextAlign.Center)
    Field(
        typed, { typed = it }, hint = "100.64.0.1:8740", icon = Icons.Server,
        keyboard = KeyboardOptions(keyboardType = KeyboardType.Uri, imeAction = ImeAction.Go, autoCorrectEnabled = false), actions = KeyboardActions(onGo = { onNext(typed) }),
    )
    problem?.let { Notice(it) }
    MainButton("Next", { onNext(typed) }, Modifier.fillMaxWidth(), enabled = typed.isNotBlank(), busy = busy)
}

@Composable
private fun Account(server: String, first: Boolean, lastEmail: String, busy: Boolean, problem: String?, back: () -> Unit, onGo: (email: String, password: String, name: String) -> Unit) =
    Column(verticalArrangement = Arrangement.spacedBy(14.dp)) {
        var email by rememberSaveable { mutableStateOf(lastEmail) }
        var password by remember { mutableStateOf("") }
        var name by rememberSaveable { mutableStateOf("") }
        val able = email.isNotBlank() && password.length >= if (first) 10 else 1
        fun go() { if (able) onGo(email.trim(), password, name.trim()) }
        Text(if (first) "Make the first account" else "Sign in", Modifier.fillMaxWidth(), style = Type.title, color = skin.text, textAlign = TextAlign.Center)
        if (first) Text("Nobody lives on this server yet. The first account owns it.", Modifier.fillMaxWidth(), style = Type.body, color = skin.muted, textAlign = TextAlign.Center)
        if (first) Field(name, { name = it }, label = "Your name", hint = "Optional", icon = Icons.Person, keyboard = KeyboardOptions(capitalization = KeyboardCapitalization.Words, imeAction = ImeAction.Next))
        Field(email, { email = it }, label = "Email", keyboard = KeyboardOptions(keyboardType = KeyboardType.Email, imeAction = ImeAction.Next, autoCorrectEnabled = false))
        Field(
            password, { password = it }, label = "Password", hint = if (first) PASSWORD_RULE else "", password = true,
            keyboard = KeyboardOptions(keyboardType = KeyboardType.Password, imeAction = ImeAction.Go), actions = KeyboardActions(onGo = { go() }),
        )
        if (first) Appear(password.length in 1..9) { Text(PASSWORD_RULE, style = Type.small, color = skin.muted) }
        problem?.let { Notice(it) }
        MainButton(if (first) "Make the account" else "Sign in", ::go, Modifier.fillMaxWidth(), enabled = able, busy = busy)
        TextLink(server.substringAfter("://"), back, Modifier.align(Alignment.CenterHorizontally), color = skin.muted, icon = Icons.Back)
    }
