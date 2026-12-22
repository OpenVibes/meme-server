@file:OptIn(ExperimentalSharedTransitionApi::class)

package com.openvibes.memeserver.ui

import androidx.compose.animation.AnimatedVisibilityScope
import androidx.compose.animation.ExperimentalSharedTransitionApi
import androidx.compose.animation.SharedTransitionScope
import androidx.compose.animation.core.Spring
import androidx.compose.animation.core.spring
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.runtime.Composable
import androidx.compose.runtime.compositionLocalOf
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.unit.dp

val LocalShared = compositionLocalOf<SharedTransitionScope?> { null }
val LocalScreen = compositionLocalOf<AnimatedVisibilityScope?> { null }

private val Grow = spring(dampingRatio = .82f, stiffness = Spring.StiffnessMediumLow, visibilityThreshold = Rect.VisibilityThreshold)

/** The same picture on two screens: it travels from one place to the other instead of cutting. */
@Composable
fun Modifier.travels(key: String): Modifier {
    val shared = LocalShared.current ?: return this
    val screen = LocalScreen.current ?: return this
    return with(shared) {
        this@travels.sharedElement(rememberSharedContentState(key), screen, boundsTransform = { _, _ -> Grow }, clipInOverlayDuringTransition = OverlayClip(RoundedCornerShape(Round)))
    }
}

/** A surface that turns into another one while its content changes: the card becomes the page. */
@Composable
fun Modifier.becomes(key: String, corner: Int = 14): Modifier {
    val shared = LocalShared.current ?: return this
    val screen = LocalScreen.current ?: return this
    return with(shared) {
        this@becomes.sharedBounds(
            rememberSharedContentState(key), screen, boundsTransform = { _, _ -> Grow },
            resizeMode = SharedTransitionScope.ResizeMode.RemeasureToBounds, clipInOverlayDuringTransition = OverlayClip(RoundedCornerShape(corner.dp)),
        )
    }
}

private val Rect.Companion.VisibilityThreshold get() = Rect(.5f, .5f, .5f, .5f)
