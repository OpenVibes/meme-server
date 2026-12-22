package com.openvibes.memeserver.data

import android.content.Context
import android.content.SharedPreferences
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.AtomicFile
import android.util.Base64
import kotlinx.serialization.KSerializer
import kotlinx.serialization.Serializable
import kotlinx.serialization.builtins.ListSerializer
import java.io.File
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

/** Where the person is signed in. */
data class Session(val server: String, val token: String, val email: String)

/** A job this phone started, remembered so a worker can wait for it when the app is gone. */
@Serializable
data class OwnJob(val id: String, val memeId: String, val what: String)

/** The typed server address, the session token (encrypted with an Android Keystore key), small settings and cached answers. */
class Store(context: Context) {
    private val app = context.applicationContext
    private val prefs: SharedPreferences = app.getSharedPreferences("meme", Context.MODE_PRIVATE)
    private val dir get() = File(app.filesDir, "last").apply { mkdirs() }

    /** Prefills the sign-in screen after signing out; never set by the app itself. */
    val lastServer: String get() = prefs.getString("server", "").orEmpty()
    val lastEmail: String get() = prefs.getString("email", "").orEmpty()

    fun session(): Session? {
        val token = prefs.getString("token", null)?.let(::decrypt) ?: return null
        return Session(lastServer, token, lastEmail).takeIf { it.server.isNotEmpty() }
    }

    fun signIn(s: Session) = prefs.edit().putString("server", s.server).putString("email", s.email).putString("token", encrypt(s.token)).apply()

    fun signOut() {
        prefs.edit().remove("token").remove("own.jobs").remove("last.friend").apply()
        dir.deleteRecursively()
        File(app.filesDir, "drafts").deleteRecursively()
    }

    var lastFriend: String
        get() = prefs.getString("last.friend", "").orEmpty()
        set(v) = prefs.edit().putString("last.friend", v).apply()

    /** What was ticked the last time something was served. */
    var lastPlatforms: Set<String>
        get() = prefs.getStringSet("last.platforms", null).orEmpty()
        set(v) = prefs.edit().putStringSet("last.platforms", v).apply()

    var askedNotifications: Boolean
        get() = prefs.getBoolean("asked.notifications", false)
        set(v) = prefs.edit().putBoolean("asked.notifications", v).apply()

    // ---- jobs this phone started

    fun ownJobs(): List<OwnJob> = synchronized(LOCK) {
        runCatching { MemeJson.decodeFromString(OWN, prefs.getString("own.jobs", "[]")!!) }.getOrDefault(emptyList())
    }

    fun rememberJob(job: OwnJob) = synchronized(LOCK) { writeJobs(ownJobs().filterNot { it.id == job.id } + job) }

    fun forgetJob(id: String) = synchronized(LOCK) { writeJobs(ownJobs().filterNot { it.id == id }) }

    private fun writeJobs(list: List<OwnJob>) { prefs.edit().putString("own.jobs", MemeJson.encodeToString(OWN, list)).commit() }

    // ---- last answers, for a cold start without the server

    fun <T> keep(name: String, serializer: KSerializer<T>, value: T) = write(File(dir, "$name.json"), MemeJson.encodeToString(serializer, value))

    fun <T> kept(name: String, serializer: KSerializer<T>): T? =
        read(File(dir, "$name.json"))?.let { runCatching { MemeJson.decodeFromString(serializer, it) }.getOrNull() }

    // ---- Android Keystore

    private fun secretKey(): SecretKey {
        val ks = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        (ks.getKey(ALIAS, null) as? SecretKey)?.let { return it }
        val gen = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore")
        gen.init(
            KeyGenParameterSpec.Builder(ALIAS, KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setKeySize(256)
                .build(),
        )
        return gen.generateKey()
    }

    private fun encrypt(plain: String): String {
        val c = Cipher.getInstance("AES/GCM/NoPadding")
        c.init(Cipher.ENCRYPT_MODE, secretKey())
        return Base64.encodeToString(c.iv + c.doFinal(plain.toByteArray()), Base64.NO_WRAP)
    }

    private fun decrypt(stored: String): String? = runCatching {
        val raw = Base64.decode(stored, Base64.NO_WRAP)
        val c = Cipher.getInstance("AES/GCM/NoPadding")
        c.init(Cipher.DECRYPT_MODE, secretKey(), GCMParameterSpec(128, raw, 0, 12))
        String(c.doFinal(raw, 12, raw.size - 12))
    }.getOrNull()

    companion object {
        private const val ALIAS = "memeserver-token"
        private val LOCK = Any()
        private val OWN = ListSerializer(OwnJob.serializer())

        /** Never leaves a half-written file behind. */
        fun write(file: File, text: String) {
            file.parentFile?.mkdirs()
            val atomic = AtomicFile(file)
            val out = atomic.startWrite()
            try {
                out.write(text.toByteArray())
                atomic.finishWrite(out)
            } catch (e: java.io.IOException) {
                atomic.failWrite(out)
                throw e
            }
        }

        fun read(file: File): String? = runCatching { AtomicFile(file).readFully().toString(Charsets.UTF_8) }.getOrNull()
    }
}
