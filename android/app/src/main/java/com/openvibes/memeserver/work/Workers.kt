package com.openvibes.memeserver.work

import android.content.Context
import androidx.work.BackoffPolicy
import androidx.work.Constraints
import androidx.work.CoroutineWorker
import androidx.work.ExistingWorkPolicy
import androidx.work.NetworkType
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import com.openvibes.memeserver.Graph
import com.openvibes.memeserver.data.ApiError
import kotlinx.coroutines.delay
import java.util.concurrent.TimeUnit

private val ONLINE = Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build()

/** Sends shared memes to the server, also after the app has gone. */
class UploadWorker(context: Context, params: WorkerParameters) : CoroutineWorker(context, params) {
    override suspend fun doWork(): Result {
        val next = Graph.of(applicationContext).uploads.run()
        if (next != null) later(applicationContext, next - System.currentTimeMillis())
        return Result.success()
    }

    companion object {
        /** Appends, so a file that is on its way isn't cut off by the next one. */
        fun now(context: Context) {
            WorkManager.getInstance(context).enqueueUniqueWork(
                "uploads", ExistingWorkPolicy.APPEND_OR_REPLACE, OneTimeWorkRequestBuilder<UploadWorker>().setConstraints(ONLINE).build(),
            )
        }

        private fun later(context: Context, delayMs: Long) {
            WorkManager.getInstance(context).enqueueUniqueWork(
                "uploads-later", ExistingWorkPolicy.REPLACE,
                OneTimeWorkRequestBuilder<UploadWorker>().setConstraints(ONLINE).setInitialDelay(delayMs.coerceAtLeast(1_000), TimeUnit.MILLISECONDS).build(),
            )
        }
    }
}

/** Waits for the jobs this phone started, once the app has been left, and says when they are done. Then it is over. */
class JobWorker(context: Context, params: WorkerParameters) : CoroutineWorker(context, params) {
    override suspend fun doWork(): Result {
        val graph = Graph.of(applicationContext)
        val stopAt = System.currentTimeMillis() + MAX_WAIT_MS
        while (System.currentTimeMillis() < stopAt) {
            val own = graph.store.ownJobs().firstOrNull() ?: return Result.success()
            val api = graph.api ?: return Result.success()
            try {
                val job = api.job(own.id, wait = 25)
                if (job.finished) {
                    graph.store.forgetJob(own.id)
                    if (job.state != "cancelled") Notify.jobFinished(applicationContext, job, own)
                } else {
                    delay(250)
                }
            } catch (e: ApiError) {
                if (e.status == 404) graph.store.forgetJob(own.id) else return Result.retry()
            }
        }
        return Result.retry()
    }

    companion object {
        /** WorkManager stops a worker after ten minutes; leave before that and come back. */
        private const val MAX_WAIT_MS = 9 * 60_000L
        private const val NAME = "wait-for-jobs"

        fun waitForJobs(context: Context) {
            WorkManager.getInstance(context).enqueueUniqueWork(
                NAME, ExistingWorkPolicy.REPLACE,
                OneTimeWorkRequestBuilder<JobWorker>().setConstraints(ONLINE).setBackoffCriteria(BackoffPolicy.LINEAR, 15, TimeUnit.SECONDS).build(),
            )
        }

        fun cancel(context: Context) { WorkManager.getInstance(context).cancelUniqueWork(NAME) }
    }
}
