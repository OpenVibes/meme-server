package com.openvibes.memeserver.work

import android.Manifest
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat
import com.openvibes.memeserver.MainActivity
import com.openvibes.memeserver.R
import com.openvibes.memeserver.data.Job
import com.openvibes.memeserver.data.OwnJob

object Notify {
    private const val CHANNEL = "ready"
    const val EXTRA_MEME = "meme"

    fun createChannel(context: Context) {
        val channel = NotificationChannel(CHANNEL, "Finished memes", NotificationManager.IMPORTANCE_DEFAULT)
        channel.description = "When something you started on this phone is done"
        context.getSystemService(NotificationManager::class.java).createNotificationChannel(channel)
    }

    fun allowed(context: Context): Boolean =
        if (Build.VERSION.SDK_INT >= 33) ContextCompat.checkSelfPermission(context, Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED
        else NotificationManagerCompat.from(context).areNotificationsEnabled()

    fun jobFinished(context: Context, job: Job, own: OwnJob) {
        if (!allowed(context)) return
        val worked = job.state == "done"
        val open = Intent(context, MainActivity::class.java)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP)
            .putExtra(EXTRA_MEME, own.memeId)
        val tap = PendingIntent.getActivity(context, job.id.hashCode(), open, PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
        val note = NotificationCompat.Builder(context, CHANNEL)
            .setSmallIcon(R.drawable.ic_stat_meme)
            .setColor(ContextCompat.getColor(context, R.color.pink))
            .setContentTitle(if (worked) "Your ${own.what} ${if (own.what.endsWith("s")) "are" else "is"} ready" else "Your ${own.what} didn't work")
            .setContentText(if (worked) "Tap to open the meme." else job.error ?: "Tap to open the meme and try again.")
            .setContentIntent(tap)
            .setAutoCancel(true)
            .build()
        @Suppress("MissingPermission")  // checked by allowed() above
        NotificationManagerCompat.from(context).notify(job.id.hashCode(), note)
    }
}
