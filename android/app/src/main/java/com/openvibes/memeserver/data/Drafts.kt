package com.openvibes.memeserver.data

import android.content.Context
import com.openvibes.memeserver.logic.Recipe
import java.io.File

/** One unfinished recipe per meme, on this phone only. */
class Drafts(context: Context) {
    private val dir = File(context.filesDir, "drafts")

    private fun file(memeId: String) = File(dir, memeId.filter { it.isLetterOrDigit() || it == '_' || it == '-' } + ".json")

    fun load(memeId: String): Recipe? = Store.read(file(memeId))?.let { runCatching { MemeJson.decodeFromString(Recipe.serializer(), it) }.getOrNull() }

    fun save(memeId: String, recipe: Recipe) = Store.write(file(memeId), MemeJson.encodeToString(Recipe.serializer(), recipe))

    fun remove(memeId: String) { file(memeId).delete() }
}
