package com.openvibes.memeserver.logic

/** An app a finished version can go to: its name for the button and the packages it may be installed as. */
data class ShareTarget(val name: String, val packages: List<String>, val story: Boolean = false)

private val WHATSAPP = ShareTarget("WhatsApp", listOf("com.whatsapp", "com.whatsapp.w4b"))

private val TARGETS: List<Pair<(String) -> Boolean, ShareTarget>> = listOf(
    { id: String -> id.startsWith("wa-") } to WHATSAPP,
    { id: String -> id == "ig-story" } to ShareTarget("Instagram story", listOf("com.instagram.android"), story = true),
    { id: String -> id.startsWith("ig-") } to ShareTarget("Instagram", listOf("com.instagram.android")),
    { id: String -> id.startsWith("x-") } to ShareTarget("X", listOf("com.twitter.android")),
    { id: String -> id.startsWith("fb-") } to ShareTarget("Facebook", listOf("com.facebook.katana")),
    { id: String -> id == "reddit" } to ShareTarget("Reddit", listOf("com.reddit.frontpage")),
    { id: String -> id.startsWith("discord") } to ShareTarget("Discord", listOf("com.discord")),
    { id: String -> id.startsWith("slack") } to ShareTarget("Slack", listOf("com.Slack")),
    { id: String -> id.startsWith("tg-") } to ShareTarget("Telegram", listOf("org.telegram.messenger", "org.telegram.messenger.web", "org.thunderdog.challegram")),
    { id: String -> id.startsWith("snap") } to ShareTarget("Snapchat", listOf("com.snapchat.android")),
    { id: String -> id.startsWith("tiktok") } to ShareTarget("TikTok", listOf("com.zhiliaoapp.musically", "com.ss.android.ugc.trill")),
    { id: String -> id.startsWith("yt-") } to ShareTarget("YouTube", listOf("com.google.android.youtube")),
    { id: String -> id == "linkedin" } to ShareTarget("LinkedIn", listOf("com.linkedin.android")),
    { id: String -> id == "pinterest" } to ShareTarget("Pinterest", listOf("com.pinterest")),
)

/** Null for `original` and for platforms this version has never heard of: those use the system sheet. */
fun shareTarget(platform: String?): ShareTarget? = platform?.let { id -> TARGETS.firstOrNull { it.first(id) }?.second }

/** The contract's `source` for the app a share came from, or "" when we can't tell. */
fun sourceOf(packageName: String?): String = when {
    packageName == null -> ""
    packageName.startsWith("com.whatsapp") -> "whatsapp"
    packageName == "com.instagram.android" -> "instagram"
    packageName.startsWith("org.telegram") || packageName == "org.thunderdog.challegram" -> "telegram"
    packageName == "com.twitter.android" -> "x"
    packageName == "com.reddit.frontpage" -> "reddit"
    packageName == "com.discord" -> "discord"
    packageName == "com.snapchat.android" -> "snapchat"
    else -> ""
}

val SOURCES = listOf("whatsapp" to "WhatsApp", "instagram" to "Instagram", "telegram" to "Telegram", "x" to "X", "reddit" to "Reddit", "discord" to "Discord", "snapchat" to "Snapchat", "other" to "Somewhere else")

fun sourceName(id: String?): String? = SOURCES.firstOrNull { it.first == id && id != "other" }?.second

/** The first web address in a shared text ("look at this https://…"). */
fun linkIn(text: String?): String? = text?.let { Regex("https?://\\S+").find(it)?.value?.trimEnd('.', ',', ')', ']', '"', '\'') }
