package com.openvibes.memeserver.data

import com.openvibes.memeserver.Graph
import com.openvibes.memeserver.logic.Recipe
import kotlinx.coroutines.sync.Semaphore
import kotlinx.coroutines.sync.withPermit
import java.io.File
import java.security.MessageDigest

/**
 * Small drawings for the pickers, made by the server like everything else. A few at a time, so the big preview is never kept
 * waiting, and kept on disk under what they show: the same effect on the same picture is asked for once.
 */
class Thumbs(private val graph: Graph) {
    private val slots = Semaphore(3)
    private val dir = File(graph.context.cacheDir, "thumbs").apply { mkdirs() }

    fun ready(memeId: String, recipe: Recipe, max: Int, animated: Boolean, platform: String? = null): File? = file(memeId, recipe, max, animated, platform).takeIf { it.exists() }

    /** Null when the server couldn't be asked; asking again later is fine. */
    suspend fun get(memeId: String, recipe: Recipe, max: Int, animated: Boolean, platform: String? = null): File? {
        val file = file(memeId, recipe, max, animated, platform)
        if (file.exists()) return file
        return slots.withPermit {
            try {
                val drawn = graph.ask { it.preview(memeId, recipe, max, platform, animated = animated) }
                val part = File(dir, file.name + ".part")
                part.writeBytes(drawn.bytes)
                file.takeIf { part.renameTo(it) }
            } catch (_: ApiError) {
                null
            }
        }
    }

    private fun file(memeId: String, recipe: Recipe, max: Int, animated: Boolean, platform: String?): File {
        val ownPicture = recipe.picture != null || recipe.background?.kind in setOf("blur", "picture")
        val whose = if (ownPicture) memeId else "any"
        val key = "$whose $max $animated $platform " + MemeJson.encodeToString(Recipe.serializer(), recipe)
        return File(dir, MessageDigest.getInstance("SHA-256").digest(key.toByteArray()).joinToString("", limit = 16, truncated = "") { "%02x".format(it) } + ".webp")
    }

    /** Oldest first, down to about 40 MB. */
    fun tidy() {
        val files = dir.listFiles().orEmpty().sortedByDescending { it.lastModified() }
        var total = 0L
        files.forEach { total += it.length(); if (total > 40_000_000) it.delete() }
    }
}
