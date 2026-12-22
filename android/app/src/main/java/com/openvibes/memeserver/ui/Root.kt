@file:OptIn(ExperimentalSharedTransitionApi::class)

package com.openvibes.memeserver.ui

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.AnimatedVisibilityScope
import androidx.compose.animation.ExperimentalSharedTransitionApi
import androidx.compose.animation.SharedTransitionLayout
import androidx.compose.animation.core.animateDpAsState
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.spring
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.slideInVertically
import androidx.compose.animation.slideOutVertically
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.asPaddingValues
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBars
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.graphics.lerp
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import androidx.lifecycle.viewmodel.compose.viewModel
import androidx.navigation.NavDestination.Companion.hasRoute
import androidx.navigation.NavGraph.Companion.findStartDestination
import androidx.navigation.NavHostController
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.currentBackStackEntryAsState
import androidx.navigation.compose.rememberNavController
import androidx.navigation.toRoute
import com.openvibes.memeserver.Graph
import com.openvibes.memeserver.ui.studio.StudioDoors
import com.openvibes.memeserver.ui.studio.StudioModel
import com.openvibes.memeserver.ui.studio.StudioScreen
import com.openvibes.memeserver.ui.studio.Tool
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.filterNotNull
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.put

@Serializable data object ShelfRoute
@Serializable data object FriendsRoute
@Serializable data object SettingsRoute
@Serializable data class FriendRoute(val id: String, val name: String)
/** [from] names the place the meme was tapped, so its card can grow into the page and shrink back. */
@Serializable data class MemeRoute(val id: String, val from: String = "")
@Serializable data class StudioRoute(val id: String, val version: String? = null, val tool: String? = null)
@Serializable data class ServeRoute(val id: String, val version: String? = null, val studio: Boolean = false)
@Serializable data class SettingsPageRoute(val page: String)

/** What someone outside asked for: a notification, or a test. */
data class Wish(val open: String, val tool: String? = null)

@Composable
fun Root(graph: Graph, wishes: MutableStateFlow<Wish?>) = MemeSkin {
    val session by graph.session.collectAsState()
    SystemBars(dark = true)
    Box(Modifier.fillMaxSize().background(skin.ground)) {
        if (session == null) SignInScreen(graph) else key(session?.token) { Signed(graph, wishes) }
        if (session == null) MessageBar(graph, Modifier.align(Alignment.BottomCenter).navigationBarsPadding().padding(16.dp))
    }
}

@Composable
private fun Signed(graph: Graph, wishes: MutableStateFlow<Wish?>) {
    val nav = rememberNavController()
    val entry by nav.currentBackStackEntryAsState()
    val here = entry?.destination
    val tab = listOf(ShelfRoute, FriendsRoute, SettingsRoute).firstOrNull { here?.hasRoute(it::class) == true }
    var adding by rememberSaveable { mutableStateOf(false) }
    val shelf = viewModel { ShelfModel(graph) }
    val still = LocalStill.current
    val barHeight = 76.dp + WindowInsets.navigationBars.asPaddingValues().calculateBottomPadding()
    LaunchedEffect(Unit) {
        wishes.filterNotNull().collect { wishes.value = null; if (it.open == "add") adding = true else nav.grant(graph, it) }
    }

    fun meme(id: String, from: String) = nav.navigate(MemeRoute(id, from)) { launchSingleTop = true }
    Box(Modifier.fillMaxSize()) {
        SharedTransitionLayout(Modifier.fillMaxSize()) {
            CompositionLocalProvider(LocalShared provides if (still) null else this) {
                NavHost(
                    nav, ShelfRoute, Modifier.fillMaxSize(),
                    enterTransition = { fadeIn(tween(if (still) 0 else 240)) }, exitTransition = { fadeOut(tween(if (still) 0 else 200)) },
                    popEnterTransition = { fadeIn(tween(if (still) 0 else 240)) }, popExitTransition = { fadeOut(tween(if (still) 0 else 200)) },
                ) {
                    composable<ShelfRoute> { Screen { ShelfScreen(graph, shelf, barHeight, ::meme) { adding = true } } }
                    composable<FriendsRoute> { Screen { FriendsScreen(graph, barHeight) { id, name -> nav.navigate(FriendRoute(id, name)) } } }
                    composable<SettingsRoute> { Screen { SettingsScreen(graph, barHeight) { nav.navigate(SettingsPageRoute(it.name)) } } }
                    composable<FriendRoute> {
                        val r = it.toRoute<FriendRoute>()
                        Screen { FriendScreen(graph, viewModel { ShelfModel(graph, r.id) }, r.id, r.name, nav::popBackStack, ::meme) }
                    }
                    composable<MemeRoute> {
                        val r = it.toRoute<MemeRoute>()
                        val model = viewModel { MemeModel(graph, r.id) }
                        Screen {
                            MemeScreen(
                                graph, model, r.from,
                                MemeDoors(
                                    back = nav::popBackStack, remix = { v -> nav.navigate(StudioRoute(r.id, v)) }, serve = { v -> nav.navigate(ServeRoute(r.id, v)) }, meme = ::meme,
                                    friend = { id, name -> nav.navigate(FriendRoute(id, name)) },
                                ),
                            )
                        }
                    }
                    composable<StudioRoute> {
                        val r = it.toRoute<StudioRoute>()
                        val model = viewModel { StudioModel(graph, r.id, r.version, Tool.entries.firstOrNull { t -> t.name.equals(r.tool, ignoreCase = true) }) }
                        Screen { StudioScreen(model, StudioDoors(close = nav::popBackStack, serve = { nav.navigate(ServeRoute(r.id, studio = true)) })) }
                    }
                    composable<ServeRoute> {
                        val r = it.toRoute<ServeRoute>()
                        Screen { ServeScreen(viewModel { ServeModel(graph, r.id, r.version, r.studio) }, nav::popBackStack) { nav.navigate(SettingsPageRoute(Page.STICKERS.name)) } }
                    }
                    composable<SettingsPageRoute> {
                        val r = it.toRoute<SettingsPageRoute>()
                        Screen { SettingsPage(graph, Page.valueOf(r.page), nav::popBackStack) { id -> meme(id, "activity") } }
                    }
                }
            }
        }
        AnimatedVisibility(tab != null, enter = fadeIn(), exit = fadeOut()) { StatusStrip() }
        val busyPlace = here?.hasRoute(StudioRoute::class) == true || here?.hasRoute(ServeRoute::class) == true
        val onMeme = here?.hasRoute(MemeRoute::class) == true
        val lift by animateDpAsState(if (tab != null) barHeight else if (onMeme) 90.dp + WindowInsets.navigationBars.asPaddingValues().calculateBottomPadding() else WindowInsets.navigationBars.asPaddingValues().calculateBottomPadding() + 12.dp, label = "lift")
        Column(Modifier.align(Alignment.BottomCenter).padding(bottom = lift + 8.dp).imePadding().padding(horizontal = 14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            MessageBar(graph)
            if (!busyPlace) JobTray(graph, { id -> if (!onMeme || entry?.toRoute<MemeRoute>()?.id != id) meme(id, "tray") })
        }
        AnimatedVisibility(
            tab != null, Modifier.align(Alignment.BottomCenter),
            enter = slideInVertically(spring(dampingRatio = .85f, stiffness = 420f)) { it }, exit = slideOutVertically(tween(180)) { it },
        ) {
            BottomBar(tab, onAdd = { adding = true }) { to ->
                nav.navigate(to) {
                    popUpTo(nav.graph.findStartDestination().id) { saveState = true }
                    launchSingleTop = true
                    restoreState = true
                }
            }
        }
    }
    if (adding) AddSheet(graph) { adding = false }
}

/** Gives a screen its own side of the shared transition. */
@Composable
private fun AnimatedVisibilityScope.Screen(content: @Composable () -> Unit) = CompositionLocalProvider(LocalScreen provides this) { Box(Modifier.fillMaxSize()) { content() } }

@Composable
private fun BottomBar(tab: Any?, onAdd: () -> Unit, go: (Any) -> Unit) = Box(Modifier.fillMaxWidth()) {
    Row(
        Modifier.fillMaxWidth().drawBehind {
            drawRect(Cocoa.panel)
            drawRect(Cocoa.line, size = size.copy(height = 1.dp.toPx()))
        }.pointerInput(Unit) { detectTapGestures { } }.navigationBarsPadding().height(76.dp).padding(horizontal = 10.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Tab(Icons.Shelf, "Shelf", tab == ShelfRoute, Modifier.weight(1f)) { go(ShelfRoute) }
        Tab(Icons.Friends, "Friends", tab == FriendsRoute, Modifier.weight(1f)) { go(FriendsRoute) }
        Tab(Icons.Settings, "Settings", tab == SettingsRoute, Modifier.weight(1f)) { go(SettingsRoute) }
        Chunky(onAdd, Modifier.padding(horizontal = 8.dp).size(66.dp, 56.dp), face = skin.accent, edge = skin.accentEdge, depth = 5.dp, corner = 18.dp, description = "Add a meme") {
            Icon(Icons.Add, null, Modifier.size(28.dp), tint = skin.onAccent)
        }
    }
}

@Composable
private fun Tab(icon: ImageVector, name: String, on: Boolean, modifier: Modifier, onClick: () -> Unit) {
    val lift by animateFloatAsState(if (on) 1f else 0f, spring(dampingRatio = .55f, stiffness = 600f), label = "tab")
    Column(
        modifier.fillMaxHeight().clickable(remember { MutableInteractionSource() }, null, role = Role.Tab, onClick = onClick).semantics { selected = on },
        horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.Center,
    ) {
        Icon(icon, null, Modifier.graphicsLayer { translationY = -2.dp.toPx() * lift }.size(24.dp), tint = lerp(skin.muted, skin.accent, lift.coerceIn(0f, 1f)))
        Text(name, Modifier.padding(top = 4.dp), style = Type.tiny, color = if (on) skin.text else skin.muted)
    }
}

/** `shelf`, `meme:<id>`, `studio:first`, `serve:first`, `friends`, `models` … */
private suspend fun NavHostController.grant(graph: Graph, wish: Wish) {
    val (place, which) = wish.open.split(":", limit = 2).let { it[0] to it.getOrNull(1) }
    val id = if (which == "first") graph.quietlyFirst() ?: return else which
    when (place) {
        "shelf" -> popBackStack(ShelfRoute, inclusive = false)
        "meme" -> if (id != null) navigate(MemeRoute(id, "wish")) { launchSingleTop = true }
        "studio" -> if (id != null) navigate(StudioRoute(id, tool = wish.tool))
        "serve" -> if (id != null) navigate(ServeRoute(id))
        "friends" -> navigate(FriendsRoute)
        "settings" -> navigate(SettingsRoute)
        else -> Page.entries.firstOrNull { it.name.equals(place, ignoreCase = true) }?.let { navigate(SettingsPageRoute(it.name)) }
    }
}

private suspend fun Graph.quietlyFirst(): String? {
    var first: String? = null
    quietly { api -> api.memes(limit = 1).memes.firstOrNull()?.let { memes.put(it); first = it.id } }
    return first
}
