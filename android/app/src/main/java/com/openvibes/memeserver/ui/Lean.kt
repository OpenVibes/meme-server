package com.openvibes.memeserver.ui

import android.hardware.Sensor
import android.hardware.SensorEvent
import android.hardware.SensorEventListener
import android.hardware.SensorManager
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.State
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.platform.LocalContext
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner

/** How far the phone leans from how it is usually held, −1 … 1 each way, smoothed. Stays at zero when animations are off. */
@Composable
fun rememberLean(): State<Offset> {
    val lean = remember { mutableStateOf(Offset.Zero) }
    if (LocalStill.current) return lean
    val context = LocalContext.current
    val owner = LocalLifecycleOwner.current
    DisposableEffect(owner) {
        val sensors = context.getSystemService(SensorManager::class.java)
        val gravity = sensors.getDefaultSensor(Sensor.TYPE_GRAVITY)
        val listener = object : SensorEventListener {
            private var rest: Offset? = null

            override fun onSensorChanged(event: SensorEvent) {
                val now = Offset(-event.values[0] / 9.81f, event.values[2] / 9.81f)
                // The way the phone is held becomes the middle, slowly, so lying in bed works too.
                val middle = (rest ?: now).let { it + (now - it) * .02f }.also { rest = it }
                val target = (now - middle) * 2.4f
                val next = lean.value + (Offset(target.x.coerceIn(-1f, 1f), target.y.coerceIn(-1f, 1f)) - lean.value) * .14f
                if ((next - lean.value).getDistance() > .002f) lean.value = next
            }

            override fun onAccuracyChanged(sensor: Sensor?, accuracy: Int) = Unit
        }
        val watcher = LifecycleEventObserver { _, event ->
            if (event == Lifecycle.Event.ON_RESUME) gravity?.let { sensors.registerListener(listener, it, SensorManager.SENSOR_DELAY_GAME) }
            if (event == Lifecycle.Event.ON_PAUSE) sensors.unregisterListener(listener)
        }
        owner.lifecycle.addObserver(watcher)
        onDispose {
            owner.lifecycle.removeObserver(watcher)
            sensors.unregisterListener(listener)
        }
    }
    return lean
}
