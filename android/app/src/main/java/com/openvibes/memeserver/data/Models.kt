package com.openvibes.memeserver.data

import com.openvibes.memeserver.logic.Recipe
import kotlinx.serialization.ExperimentalSerializationApi
import kotlinx.serialization.KeepGeneratedSerializer
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.JsonTransformingSerializer

/** One reader for the whole app: new optional fields are ignored, nulls take the default, a number is fine where a text id is expected. */
val MemeJson = Json {
    isLenient = true
    ignoreUnknownKeys = true
    coerceInputValues = true
    explicitNulls = false
    encodeDefaults = false
}

@Serializable
data class Health(val app: String = "", val version: String = "", val ok: Boolean = false)

@Serializable
data class AuthState(
    @SerialName("has_owner") val hasOwner: Boolean = true,
    @SerialName("registration_open") val registrationOpen: Boolean = false,
    @SerialName("signed_in") val signedIn: Boolean = false,
)

@Serializable
data class User(val id: String = "", val email: String = "", val name: String? = null, val role: String = "")

@Serializable
data class AuthResult(val token: String, val user: User = User())

@Serializable
data class FriendRef(val id: String, val name: String, val color: String? = null, val emoji: String? = null)

@Serializable
data class Friend(
    val id: String,
    val name: String,
    val color: String? = null,
    val emoji: String? = null,
    @SerialName("memes_count") val memesCount: Int = 0,
    @SerialName("last_meme_at") val lastMemeAt: String? = null,
) {
    val ref get() = FriendRef(id, name, color, emoji)
}

@Serializable
data class MemeTheme(
    val bg: String = "#17100C",
    val panel: String = "#221812",
    val ink: String = "#FBEFE6",
    val accent: String = "#F2A59D",
    val soft: String = "#B8A092",
    val scheme: String = "dark",
)

@Serializable
data class MemeUrls(val original: String? = null, val card: String? = null, val large: String? = null, val poster: String? = null)

@Serializable
data class FileUrls(val file: String? = null, val card: String? = null, val poster: String? = null)

@Serializable
data class Link(val url: String, val token: String = "")

@Serializable
data class Asset(
    val id: String,
    @SerialName("meme_id") val memeId: String = "",
    val kind: String = "",
    val label: String? = null,
    val width: Int? = null,
    val height: Int? = null,
    val seconds: Double? = null,
    val transparent: Boolean = false,
    val url: String? = null,
    @SerialName("card_url") val cardUrl: String? = null,
    @SerialName("made_with") val madeWith: String? = null,
    @SerialName("created_at") val createdAt: String? = null,
)

@Serializable
data class Version(
    val id: String,
    @SerialName("meme_id") val memeId: String = "",
    val name: String? = null,
    val kind: String = "image",
    val platform: String? = null,
    val format: String = "png",
    val width: Int? = null,
    val height: Int? = null,
    val seconds: Double? = null,
    val bytes: Long = 0,
    @SerialName("over_limit") val overLimit: Boolean = false,
    val recipe: Recipe? = null,
    @SerialName("made_by") val madeBy: String? = null,
    val via: String? = null,
    @SerialName("created_at") val createdAt: String? = null,
    val urls: FileUrls = FileUrls(),
    @SerialName("file_name") val fileName: String? = null,
) {
    val isVideo get() = format == "mp4" || format == "webm"
    val moves get() = isVideo || kind == "animated" || (seconds ?: 0.0) > 0.0
    val aspect: Float get() = aspectOf(width, height)
    val saveName: String get() = fileName ?: "$id.$format"
    val mime: String
        get() = when (format) {
            "jpg", "jpeg" -> "image/jpeg"
            "mp4" -> "video/mp4"
            "webm" -> "video/webm"
            else -> "image/$format"
        }
}

@Serializable
data class Meme(
    val id: String,
    val slug: String = "",
    val title: String? = null,
    val note: String? = null,
    val friend: FriendRef? = null,
    val source: String? = null,
    @SerialName("came_on") val cameOn: String? = null,
    @SerialName("added_at") val addedAt: String? = null,
    @SerialName("updated_at") val updatedAt: String? = null,
    val kind: String = "image",
    val width: Int? = null,
    val height: Int? = null,
    val seconds: Double? = null,
    val bytes: Long = 0,
    val tags: List<String> = emptyList(),
    val favourite: Boolean = false,
    val words: String? = null,
    val about: String? = null,
    val mood: String? = null,
    val theme: MemeTheme? = null,
    val urls: MemeUrls = MemeUrls(),
    val cutout: Asset? = null,
    /** The picture with its subject painted away: what a popped-out cutout stands in front of. */
    val plate: Asset? = null,
    @SerialName("versions_count") val versionsCount: Int = 0,
    @SerialName("latest_versions") val latestVersions: List<Version> = emptyList(),
    val reading: String? = null,
    val link: Link? = null,
) {
    val name: String get() = title?.takeIf { it.isNotBlank() } ?: "Untitled"
    val isVideo get() = kind == "video"
    val aspect: Float get() = aspectOf(width, height)
}

@Serializable
data class MemePage(val memes: List<Meme> = emptyList(), val cursor: String? = null, val total: Int = 0)

@Serializable
data class Home(
    @SerialName("memes_count") val memesCount: Int = 0,
    @SerialName("versions_count") val versionsCount: Int = 0,
    val friends: List<Friend> = emptyList(),
    val today: Meme? = null,
    val running: List<Job> = emptyList(),
    @SerialName("store_bytes") val storeBytes: Long = 0,
)

@Serializable
data class TagCount(val tag: String, val count: Int = 0)

@Serializable
data class Caption(val top: String? = null, val bottom: String? = null)

@Serializable
data class WordBox(val x: Double, val y: Double, val w: Double, val h: Double, val text: String? = null)

@Serializable
data class JobResult(
    @SerialName("version_ids") val versionIds: List<String> = emptyList(),
    @SerialName("asset_ids") val assetIds: List<String> = emptyList(),
    val captions: List<Caption> = emptyList(),
    val boxes: List<WordBox> = emptyList(),
)

@Serializable
data class Job(
    val id: String,
    val kind: String = "",
    @SerialName("meme_id") val memeId: String? = null,
    val state: String = "queued",
    val progress: Double = 0.0,
    val note: String? = null,
    val error: String? = null,
    val result: JobResult = JobResult(),
    @SerialName("created_at") val createdAt: String? = null,
    @SerialName("finished_at") val finishedAt: String? = null,
) {
    val finished get() = state == "done" || state == "failed" || state == "cancelled"
}

@Serializable
data class ApiKey(
    val id: String,
    val name: String = "",
    val scope: String = "full",
    val prefix: String? = null,
    @SerialName("created_at") val createdAt: String? = null,
    @SerialName("last_used_at") val lastUsedAt: String? = null,
)

@Serializable
data class NewKey(val key: ApiKey, val token: String)

@Serializable
data class ActivityEntry(
    val id: String,
    val at: String? = null,
    val who: String? = null,
    val via: String? = null,
    val action: String = "",
    val summary: String = "",
    @SerialName("meme_id") val memeId: String? = null,
    val undoable: Boolean = false,
)

@Serializable
data class ModelState(
    val id: String,
    val name: String = "",
    val license: String? = null,
    val ready: Boolean = false,
    val loaded: Boolean = false,
    val note: String? = null,
)

@Serializable
data class Models(val models: List<ModelState> = emptyList(), val gpu: Boolean? = null, @SerialName("free_mb") val freeMb: Int? = null)

@Serializable
data class SafeArea(val top: Double = 0.0, val bottom: Double = 0.0, val left: Double = 0.0, val right: Double = 0.0)

@Serializable
data class Platform(
    val id: String,
    val name: String = id,
    val group: String = "",
    val width: Int? = null,
    val height: Int? = null,
    val formats: List<String> = emptyList(),
    val animated: String? = null,
    @SerialName("max_bytes") val maxBytes: Long? = null,
    @SerialName("max_bytes_animated") val maxBytesAnimated: Long? = null,
    @SerialName("max_seconds") val maxSeconds: Double? = null,
    @SerialName("min_seconds") val minSeconds: Double? = null,
    val transparent: Boolean = false,
    val safe: SafeArea? = null,
    val hint: String? = null,
)

@Serializable
data class EffectInfo(val id: String, val name: String = id, val group: String = "", val amount: Double = 0.6, val colors: List<String> = emptyList())

@Serializable
data class MotionInfo(
    val id: String,
    val name: String = id,
    @SerialName("needs_model") val needsModel: Boolean = false,
    val targets: List<String> = listOf("all"),
    val seconds: Double = 1.6,
    val amount: Double = 0.5,
)

@Serializable
data class FontInfo(val id: String, val name: String = id, val scripts: List<String> = emptyList(), val file: String? = null)

/** What a text layer should look like when someone picks this style. */
@Serializable
data class StyleDefaults(
    val font: String? = null,
    val color: String? = null,
    val stroke: String? = null,
    @SerialName("stroke_width") val strokeWidth: Double? = null,
    val box: String? = null,
    val upper: Boolean? = null,
    val size: Double? = null,
    val w: Double? = null,
)

/** Text styles, patterns and stickers. The contract leaves their shape open: a bare id and an object both work. */
@OptIn(ExperimentalSerializationApi::class)
@KeepGeneratedSerializer
@Serializable(with = NamedSerializer::class)
data class Named(
    val id: String,
    val name: String = id,
    val url: String? = null,
    val color: String? = null,
    val color2: String? = null,
    val defaults: StyleDefaults? = null,
)

@OptIn(ExperimentalSerializationApi::class)
object NamedSerializer : JsonTransformingSerializer<Named>(Named.generatedSerializer()) {
    override fun transformDeserialize(element: JsonElement): JsonElement = if (element is JsonPrimitive) JsonObject(mapOf("id" to element)) else element
}

@Serializable
data class Catalogue(
    val platforms: List<Platform> = emptyList(),
    val effects: List<EffectInfo> = emptyList(),
    val motions: List<MotionInfo> = emptyList(),
    val fonts: List<FontInfo> = emptyList(),
    @SerialName("text_styles") val textStyles: List<Named> = emptyList(),
    val patterns: List<Named> = emptyList(),
    val stickers: List<Named> = emptyList(),
    val models: List<ModelState> = emptyList(),
) {
    fun platform(id: String?) = platforms.firstOrNull { it.id == id }
    fun ready(model: String) = models.firstOrNull { it.id == model }?.ready ?: true
}

/** What `/trash` holds: memes and versions, told apart by their id. */
@Serializable
data class TrashItem(
    val id: String,
    val title: String? = null,
    val name: String? = null,
    val kind: String = "",
    @SerialName("deleted_at") val deletedAt: String? = null,
    @SerialName("trashed_at") val trashedAt: String? = null,
    val urls: FileUrls = FileUrls(),
) {
    val isVersion get() = id.startsWith("ver_")
    val label: String get() = title ?: name ?: "Untitled"
    val since: String? get() = deletedAt ?: trashedAt
}

private fun aspectOf(width: Int?, height: Int?): Float =
    if (width == null || height == null || width <= 0 || height <= 0) 1f else (width.toFloat() / height).coerceIn(0.3f, 3f)
