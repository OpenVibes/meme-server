package com.openvibes.memeserver.logic

import com.openvibes.memeserver.data.Meme
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.time.temporal.ChronoUnit
import java.util.Locale

/** Plain wording for dates, sizes and lengths. */
object Words {
    private val DAY = DateTimeFormatter.ofPattern("d MMMM", Locale.ENGLISH)
    private val DAY_YEAR = DateTimeFormatter.ofPattern("d MMMM yyyy", Locale.ENGLISH)
    private val CLOCK = DateTimeFormatter.ofPattern("HH:mm", Locale.ENGLISH)

    fun date(iso: String?): LocalDate? = iso?.let { runCatching { LocalDate.parse(it.take(10)) }.getOrNull() }

    fun day(iso: String?, today: LocalDate = LocalDate.now()): String {
        val d = date(iso) ?: return ""
        return d.format(if (d.year == today.year) DAY else DAY_YEAR)
    }

    /** A day in the middle of a sentence: "today", "yesterday", "on 7 December". */
    fun onDay(iso: String?, today: LocalDate = LocalDate.now()): String = when (date(iso)) {
        null -> ""
        today -> "today"
        today.minusDays(1) -> "yesterday"
        else -> "on " + day(iso, today)
    }

    /** "Maya sent this on 22 December, WhatsApp". */
    fun came(meme: Meme, today: LocalDate = LocalDate.now()): String {
        val who = meme.friend?.name
        val on = day(meme.cameOn ?: meme.addedAt, today)
        val where = sourceName(meme.source)
        val start = when {
            who != null && on.isNotEmpty() -> "$who sent this on $on"
            who != null -> "$who sent this"
            on.isNotEmpty() -> "Here since $on"
            else -> "Nobody knows where this came from"
        }
        return if (where != null) "$start, $where" else start
    }

    fun ago(iso: String?, now: Instant = Instant.now(), zone: ZoneId = ZoneId.systemDefault()): String {
        val at = iso?.let { runCatching { Instant.parse(it) }.getOrNull() } ?: return ""
        val minutes = ChronoUnit.MINUTES.between(at, now)
        val day = at.atZone(zone).toLocalDate()
        val today = now.atZone(zone).toLocalDate()
        return when {
            minutes < 1 -> "just now"
            minutes < 60 -> "$minutes min ago"
            day == today -> "today, " + at.atZone(zone).format(CLOCK)
            day == today.minusDays(1) -> "yesterday, " + at.atZone(zone).format(CLOCK)
            else -> day.format(if (day.year == today.year) DAY else DAY_YEAR)
        }
    }

    fun size(bytes: Long): String = when {
        bytes < 1000 -> "$bytes B"
        bytes < 1_000_000 -> "${Math.round(bytes / 1000.0)} KB"
        bytes < 1_000_000_000 -> trim(bytes / 1e6) + " MB"
        else -> trim(bytes / 1e9) + " GB"
    }

    fun seconds(s: Double): String = trim(s) + " s"

    fun count(n: Int, one: String, many: String = one + "s"): String = if (n == 1) "1 $one" else "$n $many"

    private fun trim(v: Double): String = String.format(Locale.ENGLISH, "%.1f", v).removeSuffix(".0")
}
