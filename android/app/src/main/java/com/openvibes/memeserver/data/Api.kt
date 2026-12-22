package com.openvibes.memeserver.data

import com.openvibes.memeserver.BuildConfig
import com.openvibes.memeserver.logic.LayerBox
import com.openvibes.memeserver.logic.Recipe
import com.openvibes.memeserver.logic.UploadQueue
import com.openvibes.memeserver.logic.parseLayerBoxes
import com.openvibes.memeserver.logic.toJson
import kotlinx.coroutines.channels.awaitClose
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.callbackFlow
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.serialization.SerializationException
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonObjectBuilder
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonArray
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.put
import okhttp3.Call
import okhttp3.Callback
import okhttp3.Dispatcher
import okhttp3.HttpUrl.Companion.toHttpUrlOrNull
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.MediaType.Companion.toMediaTypeOrNull
import okhttp3.MultipartBody
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.asRequestBody
import okhttp3.RequestBody.Companion.toRequestBody
import okhttp3.Response
import java.io.File
import java.io.IOException
import java.net.URLEncoder
import java.util.concurrent.TimeUnit
import kotlin.coroutines.resume
import kotlin.coroutines.resumeWithException

/** [status] 0 = no answer at all. [memeId] comes with the 409 for a meme that is already there. */
class ApiError(val status: Int, message: String, val memeId: String? = null) : IOException(message) {
    val signedOut get() = status == 401
    val offline get() = status == 0
    val worthRetrying get() = UploadQueue.worthRetrying(status)
}

/** One drawn preview: the picture, the size it stands for and where each layer ended up. */
class Preview(val bytes: ByteArray, val canvasWidth: Int, val canvasHeight: Int, val boxes: List<LayerBox>)

/** Something the server said on its event stream. */
sealed interface LiveEvent {
    data object Connected : LiveEvent
    data class JobChanged(val job: Job) : LiveEvent
    data class MemeChanged(val id: String, val change: String) : LiveEvent
}

/** What goes with a new meme, whether it is a file or a link. */
data class AddFields(val title: String = "", val note: String = "", val friendName: String = "", val source: String = "", val cameOn: String = "")

/** Meme Server REST API (`/api/v1`), as in CONTRACT.md. */
class Api(base: String, private val token: String?) {
    val base: String = base.trimEnd('/')

    /** Absolute address for a link the server gave, signed or not. */
    fun url(path: String): String = if (path.startsWith("http://") || path.startsWith("https://")) path else base + "/" + path.trimStart('/')

    // ---- account

    suspend fun health(): Health = get("/health", client = quick)
    suspend fun authState(): AuthState = get("/auth/state", client = quick)
    suspend fun login(email: String, password: String): AuthResult = post("/auth/login") { put("email", email); put("password", password) }
    suspend fun register(email: String, password: String, name: String): AuthResult =
        post("/auth/register") { put("email", email); put("password", password); if (name.isNotBlank()) put("name", name) }

    suspend fun me(): User = get("/me")
    suspend fun rename(name: String): User = patch("/me") { put("name", name) }
    suspend fun changePassword(current: String, new: String): User = patch("/me") { put("current_password", current); put("password", new) }
    suspend fun logout() { post<JsonElement>("/auth/logout") }
    suspend fun logoutAll() { post<JsonElement>("/auth/logout-all") }
    suspend fun keys(): List<ApiKey> = get("/keys")
    suspend fun createKey(name: String, scope: String): NewKey = post("/keys") { put("name", name); put("scope", scope) }
    suspend fun deleteKey(id: String) { delete("/keys/$id") }

    // ---- memes

    suspend fun memes(
        q: String = "", friend: String? = null, tag: String? = null, kind: String? = null, favourite: Boolean = false,
        sort: String = "new", limit: Int = 40, cursor: String? = null,
    ): MemePage = get(
        "/memes",
        "q" to q, "friend" to friend, "tag" to tag, "kind" to kind, "favourite" to (if (favourite) "true" else null),
        "sort" to sort, "limit" to limit.toString(), "cursor" to cursor,
    )

    suspend fun meme(id: String): Meme = get("/memes/$id")
    suspend fun updateMeme(id: String, body: JsonObject): Meme = send("PATCH", "/memes/$id", body)
    suspend fun deleteMeme(id: String) { delete("/memes/$id") }
    suspend fun restoreMeme(id: String) { post<JsonElement>("/memes/$id/restore") }

    suspend fun addFile(file: File, name: String, mime: String, fields: AddFields): Meme {
        val form = MultipartBody.Builder().setType(MultipartBody.FORM)
            .addFormDataPart("file", name, file.asRequestBody(mime.toMediaTypeOrNull()))
        fields.pairs().forEach { (k, v) -> form.addFormDataPart(k, v) }
        return decode(text(request("/memes").post(form.build()).build(), upload))
    }

    suspend fun addUrl(url: String, fields: AddFields): Meme =
        send("POST", "/memes/from-url", buildJsonObject { put("url", url); fields.pairs().forEach { (k, v) -> put(k, v) } }, slow)

    private fun AddFields.pairs() = listOf("title" to title, "note" to note, "friend_name" to friendName, "source" to source, "came_on" to cameOn)
        .filter { it.second.isNotBlank() }

    suspend fun versions(memeId: String): List<Version> = get("/memes/$memeId/versions")
    suspend fun renameVersion(id: String, name: String): Version = patch("/versions/$id") { put("name", name) }
    suspend fun deleteVersion(id: String) { delete("/versions/$id") }
    suspend fun restoreVersion(id: String) { post<JsonElement>("/versions/$id/restore") }
    suspend fun assets(memeId: String): List<Asset> = get("/memes/$memeId/assets")

    suspend fun addAsset(memeId: String, file: File, name: String, mime: String): Asset {
        val form = MultipartBody.Builder().setType(MultipartBody.FORM)
            .addFormDataPart("file", name, file.asRequestBody(mime.toMediaTypeOrNull())).build()
        return decode(text(request("/memes/$memeId/assets").post(form).build(), upload))
    }

    suspend fun readAgain(memeId: String): Job = post("/memes/$memeId/read")
    suspend fun makeLink(memeId: String): Link = post("/memes/$memeId/link")
    suspend fun removeLink(memeId: String) { delete("/memes/$memeId/link") }

    suspend fun friends(): List<Friend> = get("/friends")
    suspend fun createFriend(name: String, emoji: String?, color: String?): Friend =
        post("/friends") { put("name", name); emoji?.let { put("emoji", it) }; color?.let { put("color", it) } }
    suspend fun updateFriend(id: String, name: String, emoji: String?, color: String?): Friend =
        patch("/friends/$id") { put("name", name); emoji?.let { put("emoji", it) }; color?.let { put("color", it) } }
    suspend fun deleteFriend(id: String) { delete("/friends/$id") }

    suspend fun tags(): List<TagCount> = get("/tags")
    suspend fun home(): Home = get("/home")
    suspend fun catalogue(): Catalogue = get("/catalogue")
    suspend fun trash(): List<TrashItem> = listFrom(get("/trash"))
    suspend fun deleteForGood(id: String) { delete("/trash/$id") }

    // ---- drawing

    suspend fun recipe(memeId: String): Recipe {
        val e: JsonElement = get("/memes/$memeId/recipe")
        val body = (e as? JsonObject)?.get("recipe") as? JsonObject ?: e
        return read { MemeJson.decodeFromJsonElement(Recipe.serializer(), body) }
    }

    suspend fun preview(memeId: String, recipe: Recipe, max: Int, platform: String? = null, at: Double? = null, animated: Boolean = false): Preview {
        val body = buildJsonObject {
            put("recipe", recipe.toJson())
            platform?.let { put("platform", it) }
            put("max", max)
            at?.let { put("at", it) }
            if (animated) put("animated", true)
        }
        val req = request("/memes/$memeId/preview").post(body.toString().toRequestBody(JSON)).build()
        return call(req, if (animated) slow else http) { r ->
            val (w, h) = canvasSize(r.header("X-Canvas"))
            Preview(r.body!!.bytes(), w, h, parseLayerBoxes(r.header("X-Layers")))
        }
    }

    suspend fun makeVersion(memeId: String, recipe: Recipe, name: String, format: String): Job = post("/memes/$memeId/versions") {
        put("recipe", recipe.toJson())
        if (name.isNotBlank()) put("name", name)
        put("format", format)
    }

    suspend fun serve(memeId: String, recipe: Recipe?, versionId: String?, platforms: List<String>): Job = post("/memes/$memeId/serve") {
        recipe?.let { put("recipe", it.toJson()) }
        versionId?.let { put("version_id", it) }
        put("platforms", JsonArray(platforms.map(::JsonPrimitive)))
    }

    // ---- models

    suspend fun cutout(memeId: String): Job = post("/memes/$memeId/cutout")
    suspend fun upscale(memeId: String, asset: String?, scale: Int, style: String): Job =
        post("/memes/$memeId/upscale") { asset?.let { put("asset", it) }; put("scale", scale); put("style", style) }
    suspend fun words(memeId: String): Job = post("/memes/$memeId/words")
    suspend fun erase(memeId: String, asset: String?, boxes: List<WordBox>): Job = post("/memes/$memeId/erase") {
        asset?.let { put("asset", it) }
        put("boxes", buildJsonArray { boxes.forEach { b -> add(buildJsonObject { put("x", b.x); put("y", b.y); put("w", b.w); put("h", b.h) }) } })
    }
    suspend fun clip(memeId: String, asset: String?, prompt: String, seconds: Int, motion: Double): Job =
        post("/memes/$memeId/clip") { asset?.let { put("asset", it) }; put("prompt", prompt); put("seconds", seconds); put("motion", motion) }
    suspend fun background(memeId: String, prompt: String): Job = post("/memes/$memeId/background") { put("prompt", prompt) }
    suspend fun captions(memeId: String, hint: String, language: String): Job =
        post("/memes/$memeId/captions") { if (hint.isNotBlank()) put("hint", hint); put("language", language); put("count", 6) }
    suspend fun models(): Models = get("/models")

    suspend fun job(id: String, wait: Int = 0): Job = get("/jobs/$id", "wait" to wait.takeIf { it > 0 }?.toString(), client = slow)
    suspend fun cancelJob(id: String) { post<JsonElement>("/jobs/$id/cancel") }

    suspend fun activity(limit: Int = 60): List<ActivityEntry> = get("/activity", "limit" to limit.toString())
    suspend fun undo(id: String) { post<JsonElement>("/activity/$id/undo") }

    // ---- files

    suspend fun download(path: String, to: File) {
        call(Request.Builder().url(url(path)).also(::auth).build(), slow) { r ->
            to.parentFile?.mkdirs()
            val part = File(to.path + ".part")
            part.outputStream().use { out -> r.body!!.byteStream().copyTo(out) }
            if (!part.renameTo(to)) throw IOException("Couldn't save the file.")
        }
    }

    suspend fun downloadVersion(id: String, to: File) = download("/api/v1/versions/$id/file", to)
    suspend fun downloadPage(memeId: String, to: File) = download("/api/v1/memes/$memeId/page.html", to)

    /** Live job and meme changes; ends with an error when the line drops, so the caller decides when to try again. */
    fun events(): Flow<LiveEvent> = callbackFlow {
        val call = stream.newCall(request("/events").header("Accept", "text/event-stream").build())
        call.enqueue(object : Callback {
            override fun onFailure(call: Call, e: IOException) { close(ApiError(0, OFFLINE)) }

            override fun onResponse(call: Call, response: Response) {
                val end = runCatching {
                    response.use { r ->
                        if (!r.isSuccessful) throw failure(r.code, r.body?.string().orEmpty())
                        val source = r.body!!.source()
                        trySend(LiveEvent.Connected)
                        var name = ""
                        while (true) {
                            val line = source.readUtf8Line() ?: break
                            when {
                                line.startsWith("event:") -> name = line.substringAfter(':').trim()
                                line.startsWith("data:") -> parseEvent(name, line.substringAfter(':').trim())?.let { trySend(it) }
                                line.isEmpty() -> name = ""
                            }
                        }
                    }
                }.exceptionOrNull()
                close(end as? ApiError ?: ApiError(0, OFFLINE))
            }
        })
        awaitClose { call.cancel() }
    }

    // ---- plumbing

    private suspend inline fun <reified T> get(path: String, vararg args: Pair<String, String?>, client: OkHttpClient = http): T =
        decode(text(request(path + query(args)).get().build(), client))

    private suspend inline fun <reified T> post(path: String, noinline body: JsonObjectBuilder.() -> Unit = {}): T = send("POST", path, buildJsonObject(body))

    private suspend inline fun <reified T> patch(path: String, noinline body: JsonObjectBuilder.() -> Unit): T = send("PATCH", path, buildJsonObject(body))

    private suspend fun delete(path: String) { text(request(path).delete().build(), http) }

    private suspend inline fun <reified T> send(method: String, path: String, body: JsonObject, client: OkHttpClient = http): T =
        decode(text(request(path).method(method, body.toString().toRequestBody(JSON)).build(), client))

    private inline fun <reified T> decode(text: String): T = read {
        if (T::class == JsonElement::class) (if (text.isBlank()) JsonObject(emptyMap()) else MemeJson.parseToJsonElement(text)) as T
        else MemeJson.decodeFromString<T>(text)
    }

    private inline fun <T> read(f: () -> T): T = try {
        f()
    } catch (_: SerializationException) {
        throw ApiError(-1, NOT_OURS)
    } catch (_: IllegalArgumentException) {
        throw ApiError(-1, NOT_OURS)
    }

    private fun request(path: String): Request.Builder =
        Request.Builder().url("$base/api/v1$path").header("Accept", "application/json").header("X-Meme-Client", "android").also(::auth)

    private fun auth(b: Request.Builder) {
        b.header("User-Agent", "MemeServer-Android/" + BuildConfig.VERSION_NAME)
        if (token != null) b.header("Authorization", "Bearer $token")
    }

    private suspend fun text(req: Request, client: OkHttpClient): String = call(req, client) { it.body?.string().orEmpty() }

    /** Runs off the main thread, body included, and stops the request when the coroutine is cancelled. */
    private suspend fun <T> call(req: Request, client: OkHttpClient, read: (Response) -> T): T = suspendCancellableCoroutine { cont ->
        val call = client.newCall(req)
        cont.invokeOnCancellation { call.cancel() }
        call.enqueue(object : Callback {
            override fun onFailure(call: Call, e: IOException) {
                if (cont.isActive) cont.resumeWithException(ApiError(0, OFFLINE))
            }

            override fun onResponse(call: Call, response: Response) {
                val outcome = runCatching {
                    response.use { r -> if (r.isSuccessful) read(r) else throw failure(r.code, r.body?.string().orEmpty()) }
                }.recoverCatching { e -> throw if (e is ApiError) e else ApiError(0, OFFLINE) }
                if (cont.isActive) outcome.fold({ cont.resume(it) }, { cont.resumeWithException(it) })
            }
        })
    }

    companion object {
        const val OFFLINE = "Can't reach the server."
        const val NOT_OURS = "That address answered, but not like a Meme Server."
        private val JSON = "application/json; charset=utf-8".toMediaType()

        val http: OkHttpClient = OkHttpClient.Builder()
            .connectTimeout(8, TimeUnit.SECONDS)
            .readTimeout(25, TimeUnit.SECONDS)
            .writeTimeout(30, TimeUnit.SECONDS)
            .dispatcher(Dispatcher().apply { maxRequestsPerHost = 20 })     // one server, and the event stream holds a slot
            .build()
        private val quick = http.newBuilder().readTimeout(8, TimeUnit.SECONDS).build()
        private val slow = http.newBuilder().readTimeout(90, TimeUnit.SECONDS).build()
        private val upload = http.newBuilder().readTimeout(120, TimeUnit.SECONDS).writeTimeout(120, TimeUnit.SECONDS).build()

        /** The server pings every 20 s, so a minute of silence means the line is gone. */
        private val stream = http.newBuilder().readTimeout(60, TimeUnit.SECONDS).build()

        fun failure(status: Int, body: String): ApiError {
            val obj = runCatching { MemeJson.parseToJsonElement(body) as? JsonObject }.getOrNull()
            val said = (obj?.get("detail") as? JsonPrimitive)?.contentOrNull?.takeIf { it.isNotBlank() }
            val message = said ?: when (status) {
                401 -> "Signed out. Sign in again."
                403 -> "This account can't do that."
                404 -> "Not found on this server."
                413 -> "That file is larger than the server accepts."
                429 -> "Too many tries. Wait a few minutes."
                else -> "The server answered $status."
            }
            return ApiError(status, message, (obj?.get("meme_id") as? JsonPrimitive)?.contentOrNull)
        }

        fun parseEvent(name: String, data: String): LiveEvent? = runCatching {
            when (name) {
                "job" -> LiveEvent.JobChanged(MemeJson.decodeFromString(Job.serializer(), data))
                "meme" -> (MemeJson.parseToJsonElement(data) as JsonObject).let { o ->
                    LiveEvent.MemeChanged((o["id"] as JsonPrimitive).content, (o["change"] as? JsonPrimitive)?.contentOrNull ?: "updated")
                }
                else -> null
            }
        }.getOrNull()

        fun canvasSize(header: String?): Pair<Int, Int> {
            val parts = header.orEmpty().lowercase().split('x').mapNotNull { it.trim().toIntOrNull() }
            return if (parts.size == 2 && parts.all { it > 0 }) parts[0] to parts[1] else 1 to 1
        }

        /** A bare list, or a list inside an object such as `{"memes":[…],"versions":[…]}`. */
        internal inline fun <reified T> listFrom(e: JsonElement): List<T> {
            val items = when (e) {
                is JsonArray -> e
                is JsonObject -> e.values.filterIsInstance<JsonArray>().flatten()
                else -> emptyList()
            }
            return items.mapNotNull { runCatching { MemeJson.decodeFromJsonElement(kotlinx.serialization.serializer<T>(), it) }.getOrNull() }
        }

        private fun query(args: Array<out Pair<String, String?>>): String {
            val used = args.filter { !it.second.isNullOrEmpty() }
            return if (used.isEmpty()) "" else "?" + used.joinToString("&") { (k, v) -> "$k=" + URLEncoder.encode(v, "UTF-8") }
        }

        /** Turns what a person types (`100.64.0.1`, `my-server:8740/app/`) into a base address, or null. */
        fun tidyAddress(typed: String): String? {
            val t = typed.trim().ifEmpty { return null }
            val full = if ("://" in t) t else "http://$t"
            val url = full.toHttpUrlOrNull() ?: return null
            val explicitPort = Regex("^[a-z]+://[^/]*:\\d+").containsMatchIn(full.lowercase())
            val port = if (!explicitPort && url.scheme == "http") 8740 else url.port
            val standard = (url.scheme == "https" && port == 443) || (url.scheme == "http" && port == 80)
            val host = if (':' in url.host) "[${url.host}]" else url.host
            return "${url.scheme}://$host" + if (standard) "" else ":$port"
        }
    }
}
