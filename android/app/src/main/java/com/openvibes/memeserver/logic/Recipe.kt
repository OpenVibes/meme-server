package com.openvibes.memeserver.logic

import com.openvibes.memeserver.data.MemeJson
import com.openvibes.memeserver.data.StyleDefaults
import kotlinx.serialization.EncodeDefault
import kotlinx.serialization.ExperimentalSerializationApi
import kotlinx.serialization.KSerializer
import kotlinx.serialization.KeepGeneratedSerializer
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonTransformingSerializer
import kotlinx.serialization.json.jsonObject

/**
 * The recipe is all the phone knows about a picture: the server draws it. Fields this version doesn't know are kept in
 * [Recipe.extra] / [Layer.extra] and sent back unchanged, so a newer client's work survives an edit here.
 */
@OptIn(ExperimentalSerializationApi::class)
@KeepGeneratedSerializer
@Serializable(with = RecipeSerializer::class)
data class Recipe(
    @EncodeDefault val v: Int = 1,
    @EncodeDefault val size: Size = Size("original"),
    val background: Backdrop? = null,
    @EncodeDefault val layers: List<Layer> = emptyList(),
    val effects: List<Fx> = emptyList(),
    val motion: Motion? = null,
    val extra: JsonObject? = null,
) {
    fun layer(id: String?) = layers.firstOrNull { it.id == id }

    fun change(id: String, f: (Layer) -> Layer) = copy(layers = layers.map { if (it.id == id) f(it) else it })

    fun without(id: String) = copy(layers = layers.filterNot { it.id == id })

    fun plus(layer: Layer) = copy(layers = layers + layer)

    /** The first free id with this prefix: `t1`, `t2`, `s1` … */
    fun freeId(prefix: String): String = generateSequence(1) { it + 1 }.map { "$prefix$it" }.first { id -> layers.none { it.id == id } }

    /** Draws [id] one step later (towards the front) or earlier. */
    fun reorder(id: String, by: Int): Recipe {
        val from = layers.indexOfFirst { it.id == id }
        if (from < 0) return this
        val to = (from + by).coerceIn(0, layers.lastIndex)
        val list = layers.toMutableList()
        list.add(to, list.removeAt(from))
        return copy(layers = list)
    }

    /**
     * Grows or shrinks the caption bars around the picture. Everything keeps its place on the picture, although the
     * canvas (and with it every fraction) changes height.
     */
    fun withBars(top: Double, bottom: Double, color: String): Recipe {
        val old = size.bars ?: Bars()
        val before = 1 + old.top + old.bottom
        val after = 1 + top + bottom
        val bars = if (top == 0.0 && bottom == 0.0) null else Bars(top, bottom, color)
        return copy(
            size = Size(platform = "original", bars = bars),
            layers = layers.map { it.copy(y = (it.y * before - old.top + top) / after, size = it.size?.let { s -> s * before / after }) },
        )
    }

    /**
     * The same composition on a canvas of another shape: all of it scaled to fit in the middle. [from] and [to] are
     * width / height. What stays empty is filled with a blurred copy unless the person chose a background.
     */
    fun onCanvas(size: Size, from: Double, to: Double, transparent: Boolean = false): Recipe {
        val scale = minOf(to / from, 1.0)
        val fx = from * scale / to
        val unset = background == null || background.kind == "none"
        return copy(
            size = size,
            background = when {
                !unset || (fx > 0.999 && scale > 0.999) -> background
                transparent -> Backdrop("transparent")
                else -> Backdrop("blur", amount = 0.6)
            },
            layers = layers.map {
                it.copy(x = 0.5 + (it.x - 0.5) * fx, y = 0.5 + (it.y - 0.5) * scale, w = it.w?.let { w -> w * fx }, size = it.size?.let { s -> s * scale })
            },
        )
    }

    /**
     * The same picture made for a [width] × [height] place, on a canvas with a long side of [LARGE] or more. Places
     * without a size of their own take the canvas as it is, and an emoji's 128 pixels are too few for a chat.
     */
    fun enlarged(width: Int, height: Int): Recipe {
        val long = maxOf(width, height)
        if (long >= LARGE) return this
        return copy(size = Size(width = (width * LARGE / long).coerceAtLeast(64), height = (height * LARGE / long).coerceAtLeast(64)))
    }

    /** The meme's own picture: the first picture layer. */
    val picture: Layer? get() = layers.firstOrNull { it.type == Layer.PICTURE }

    val moves: Boolean get() = motion != null

    companion object {
        const val MAX_LAYERS = 40
        const val LARGE = 1080
        const val MAX_TEXT = 500
        const val MAX_FRAMES = 144

        /** What the server starts from when a meme has no saved recipe. */
        fun plain() = Recipe(layers = listOf(Layer.picture("pic", "original")))
    }
}

@Serializable
data class Size(
    val platform: String? = null,
    val width: Int? = null,
    val height: Int? = null,
    val bars: Bars? = null,
)

@OptIn(ExperimentalSerializationApi::class)
@Serializable
data class Bars(@EncodeDefault val top: Double = 0.0, @EncodeDefault val bottom: Double = 0.0, @EncodeDefault val color: String = "#FFFFFF")

@Serializable
data class Backdrop(
    val kind: String,
    val color: String? = null,
    val color2: String? = null,
    val angle: Double? = null,
    val pattern: String? = null,
    val asset: String? = null,
    val amount: Double? = null,
)

@Serializable
data class Fx(val id: String, val amount: Double? = null, val color: String? = null, val color2: String? = null)

@Serializable
data class Motion(
    val id: String,
    val amount: Double? = null,
    val target: String? = null,
    val seconds: Double? = null,
    val fps: Int? = null,
    val loop: String? = null,
) {
    /** Keeps `seconds × fps` inside what the server draws. */
    fun withSeconds(s: Double): Motion {
        val secs = s.coerceIn(0.4, 8.0)
        val rate = fps ?: 15
        return copy(seconds = secs, fps = minOf(rate, (Recipe.MAX_FRAMES / secs).toInt()).coerceIn(4, 24))
    }
}

@Serializable
data class Crop(val x: Double = 0.0, val y: Double = 0.0, val w: Double = 1.0, val h: Double = 1.0) {
    /** [edges] says which of left, top, right, bottom the finger holds; none of them = the whole frame moves. */
    fun pulled(edges: BooleanArray, dx: Double, dy: Double): Crop {
        fun tidy(v: Double) = Math.round(v * 1000) / 1000.0
        if (edges.none { it }) return copy(x = tidy((x + dx).coerceIn(0.0, 1 - w)), y = tidy((y + dy).coerceIn(0.0, 1 - h)))
        val l = if (edges[0]) (x + dx).coerceIn(0.0, x + w - LEAST) else x
        val t = if (edges[1]) (y + dy).coerceIn(0.0, y + h - LEAST) else y
        val r = if (edges[2] && !edges[0]) (x + w + dx).coerceIn(l + LEAST, 1.0) else x + w
        val b = if (edges[3] && !edges[1]) (y + h + dy).coerceIn(t + LEAST, 1.0) else y + h
        return Crop(tidy(l), tidy(t), tidy(r - l), tidy(b - t))
    }

    private companion object { const val LEAST = 0.08 }
}

@Serializable
data class Outline(val color: String = "#FFFFFF", val width: Double = 0.012)

/** One layer of any type; fields that belong to another type stay null and are never sent. */
@OptIn(ExperimentalSerializationApi::class)
@KeepGeneratedSerializer
@Serializable(with = LayerSerializer::class)
data class Layer(
    val id: String,
    val type: String,
    @EncodeDefault val x: Double = 0.5,
    @EncodeDefault val y: Double = 0.5,
    val w: Double? = null,
    val rotate: Double = 0.0,
    val opacity: Double = 1.0,
    val asset: String? = null,
    val flip: Boolean? = null,
    val crop: Crop? = null,
    val radius: Double? = null,
    val outline: Outline? = null,
    val shadow: Boolean? = null,
    val effects: List<Fx>? = null,
    val text: String? = null,
    val style: String? = null,
    val font: String? = null,
    val size: Double? = null,
    val color: String? = null,
    val stroke: String? = null,
    @SerialName("stroke_width") val strokeWidth: Double? = null,
    val box: String? = null,
    val align: String? = null,
    val upper: Boolean? = null,
    val tail: String? = null,
    val sticker: String? = null,
    val extra: JsonObject? = null,
) {
    val isText get() = type == TEXT
    val isPicture get() = type == PICTURE
    val isSticker get() = type == STICKER

    /** Moves by fractions of the canvas, scales and turns. The centre stays on the canvas so a layer can't get lost. */
    fun transformed(dx: Double = 0.0, dy: Double = 0.0, zoom: Double = 1.0, turn: Double = 0.0): Layer = copy(
        x = (x + dx).coerceIn(0.0, 1.0),
        y = (y + dy).coerceIn(0.0, 1.0),
        w = w?.let { (it * zoom).coerceIn(0.03, 4.0) },
        size = if (isText) ((size ?: DEFAULT_TEXT_SIZE) * zoom).coerceIn(0.015, 0.6) else size,
        rotate = tidyAngle(rotate + turn),
    )

    /**
     * Takes on a text style with the looks the server suggests for it; place and words stay. A size or width someone set by hand
     * stays too: only one that still equals the old style's own ([before]) follows the new style.
     */
    fun styled(style: String, looks: StyleDefaults?, before: StyleDefaults? = null) = copy(
        style = style, font = looks?.font ?: font, color = looks?.color ?: color, stroke = looks?.stroke ?: stroke, strokeWidth = looks?.strokeWidth ?: strokeWidth,
        box = looks?.box ?: box, upper = looks?.upper ?: upper,
        size = (if (size == null || size == before?.size) looks?.size else null) ?: size ?: DEFAULT_TEXT_SIZE,
        w = (if (w == null || w == before?.w) looks?.w else null) ?: w,
        tail = if (style == "bubble") tail ?: "left" else null,
    )

    companion object {
        const val PICTURE = "picture"
        const val TEXT = "text"
        const val STICKER = "sticker"
        const val DEFAULT_TEXT_SIZE = 0.09

        fun picture(id: String, asset: String, w: Double = 1.0) = Layer(id, PICTURE, w = w, asset = asset)

        fun sticker(id: String, sticker: String) = Layer(id, STICKER, x = 0.5, y = 0.5, w = 0.24, sticker = sticker)

        fun text(id: String, text: String, style: String, looks: StyleDefaults?, y: Double) =
            Layer(id, TEXT, x = 0.5, y = y, w = looks?.w ?: 0.92, text = text, align = "center").styled(style, looks)

        /** −180 … 180, one decimal: what a person would type. */
        fun tidyAngle(a: Double): Double {
            var r = a % 360
            if (r > 180) r -= 360
            if (r <= -180) r += 360
            return Math.round(r * 10) / 10.0
        }
    }
}

object RecipeSerializer : KeepUnknown<Recipe>(
    Recipe.generatedSerializer(),
    known = setOf("v", "size", "background", "layers", "effects", "motion"),
)

object LayerSerializer : KeepUnknown<Layer>(
    Layer.generatedSerializer(),
    known = setOf(
        "id", "type", "x", "y", "w", "rotate", "opacity", "asset", "flip", "crop", "radius", "outline", "shadow", "effects", "text", "style", "font",
        "size", "color", "stroke", "stroke_width", "box", "align", "upper", "tail", "sticker",
    ),
)

/** Moves unknown JSON fields in and out of an `extra` object. */
abstract class KeepUnknown<T : Any>(inner: KSerializer<T>, private val known: Set<String>) : JsonTransformingSerializer<T>(inner) {
    override fun transformDeserialize(element: JsonElement): JsonElement {
        val obj = element.jsonObject
        val extra = obj.filterKeys { it !in known }
        return if (extra.isEmpty()) obj else JsonObject(obj.filterKeys { it in known } + ("extra" to JsonObject(extra)))
    }

    override fun transformSerialize(element: JsonElement): JsonElement {
        val obj = element.jsonObject
        val extra = obj["extra"] as? JsonObject ?: return obj
        return JsonObject(extra + obj.filterKeys { it != "extra" })
    }
}

fun Recipe.toJson(): JsonElement = MemeJson.encodeToJsonElement(Recipe.serializer(), this)
