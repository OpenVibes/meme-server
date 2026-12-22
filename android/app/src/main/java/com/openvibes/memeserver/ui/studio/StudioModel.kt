package com.openvibes.memeserver.ui.studio

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.net.Uri
import android.os.SystemClock
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.openvibes.memeserver.Graph
import com.openvibes.memeserver.data.Api
import com.openvibes.memeserver.data.ApiError
import com.openvibes.memeserver.data.Asset
import com.openvibes.memeserver.data.Caption
import com.openvibes.memeserver.data.Catalogue
import com.openvibes.memeserver.data.Meme
import com.openvibes.memeserver.data.Platform
import com.openvibes.memeserver.data.WordBox
import com.openvibes.memeserver.logic.Backdrop
import com.openvibes.memeserver.logic.Fx
import com.openvibes.memeserver.logic.History
import com.openvibes.memeserver.logic.Layer
import com.openvibes.memeserver.logic.LayerBox
import com.openvibes.memeserver.logic.Motion
import com.openvibes.memeserver.logic.PreviewGate
import com.openvibes.memeserver.logic.Recipe
import com.openvibes.memeserver.logic.Size
import com.openvibes.memeserver.logic.snapAngle
import com.openvibes.memeserver.logic.snapToCentre
import com.openvibes.memeserver.ui.copy
import java.io.IOException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Semaphore
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.put

enum class Tool(val label: String) { TEXT("Text"), PICTURE("Picture"), BACKGROUND("Background"), STICKERS("Stickers"), EFFECTS("Effects"), MOVE("Move"), SIZE("Size") }

/** Which guide lines to show, and whether the angle just became exact. */
data class Guides(val x: Boolean = false, val y: Boolean = false, val turn: Boolean = false)

/**
 * The Studio edits a recipe; the server draws it. While a finger moves, its box moves here at once and the drawing follows:
 * at most one question every 120 ms, never more than two on the way, answers older than the picture on screen dropped.
 */
class StudioModel(val graph: Graph, val memeId: String, private val versionId: String?, start: Tool?) : ViewModel() {
    val meme: Meme? get() = graph.memes[memeId]
    val catalogue: Catalogue get() = graph.catalogue.value

    private var history by mutableStateOf(History(Recipe.plain()))

    /** What is being drawn: the last step, or the one the finger is still busy with. */
    var recipe by mutableStateOf(history.now)
        private set
    var ready by mutableStateOf(false)
        private set
    val canUndo get() = history.canUndo
    val canRedo get() = history.canRedo

    var tool by mutableStateOf(start)
    var selected by mutableStateOf<String?>(null)
        private set

    /** Bumped when a selected text is tapped again: the words field takes the keyboard. */
    var writing by mutableIntStateOf(0)
        private set
    var guides by mutableStateOf(Guides())
        private set

    var picture by mutableStateOf<Bitmap?>(null)
        private set
    var moving by mutableStateOf<ByteArray?>(null)
        private set
    var play by mutableStateOf(true)
        private set
    var aspect by mutableStateOf(1.0)
        private set
    var boxes by mutableStateOf<List<LayerBox>>(emptyList())
        private set
    var problem by mutableStateOf<String?>(null)
        private set

    var assets by mutableStateOf<List<Asset>>(emptyList())
        private set
    var captions by mutableStateOf<List<Caption>>(emptyList())
        private set

    /** What a model is busy with for this screen, and what the server says about it. */
    var working by mutableStateOf<String?>(null)
        private set
    var workNote by mutableStateOf<String?>(null)
        private set
    var workProgress by mutableStateOf<Float?>(null)
        private set

    val selectedLayer: Layer? get() = recipe.layer(selected)

    /** The picture the Picture tool works on: the selected one, else the meme's own. */
    val pictureLayer: Layer? get() = selectedLayer?.takeIf { it.isPicture } ?: recipe.picture

    // Above init on purpose: a draft from this phone is drawn before the constructor is through.
    private var keeping: Job? = null
    /** Where the size tool started from, so trying five sizes in a row doesn't shrink the picture five times. */
    private var sizeFrom: Pair<Recipe, Double>? = null
    private var sizeResult: Recipe? = null
    private var hold: Hold? = null
    private val gate = PreviewGate()
    private val slots = Semaphore(2)
    private var planned: Job? = null
    private var animating: Job? = null

    init {
        viewModelScope.launch {
            try {
                val draft = if (versionId == null) graph.drafts.load(memeId) else null
                val first = when {
                    versionId != null -> graph.ask { api -> api.versions(memeId).firstOrNull { it.id == versionId }?.recipe ?: api.recipe(memeId) }
                    else -> draft ?: graph.ask { it.recipe(memeId) }
                }
                history = History(first)
                recipe = first
                if (meme == null) graph.quietly { graph.memes.put(it.meme(memeId)) }
                ready = true
                draw()
                if (catalogue.effects.isEmpty()) graph.refreshCatalogue()
                loadAssets()
                if (draft != null) graph.quietly { history = history.over(it.recipe(memeId)) }
            } catch (e: ApiError) {
                problem = e.message
            }
        }
    }

    // ---- editing

    /** One finished step: drawn, undoable, kept as the draft. */
    fun edit(f: (Recipe) -> Recipe) {
        recipe = f(recipe)
        commit()
    }

    /** A step that isn't finished yet, such as a slider under the finger; [commit] ends it. */
    fun shape(f: (Recipe) -> Recipe) {
        val next = f(recipe)
        if (next == recipe) return
        recipe = next
        draw()
    }

    fun commit() {
        if (recipe == history.now) return
        history = history.push(recipe)
        keepDraft()
        draw()
    }

    fun undo() = jump(history.undo())
    fun redo() = jump(history.redo())

    private fun jump(to: History<Recipe>) {
        history = to
        recipe = to.now
        if (recipe.layer(selected) == null) selected = null
        keepDraft()
        draw()
    }

    fun startOver() = edit { Recipe.plain() }.also { selected = null }

    private fun keepDraft() {
        keeping?.cancel()
        keeping = viewModelScope.launch { delay(250); flush() }
    }

    /** Writes the draft now; Serve reads it. */
    suspend fun flush() = withContext(Dispatchers.IO + NonCancellable) { graph.drafts.save(memeId, history.now) }

    override fun onCleared() {
        // The scope is gone by now, and the last edit may still be waiting for its turn.
        if (ready && history.canUndo) graph.drafts.save(memeId, history.now)
    }

    fun select(id: String?) {
        if (id != null && id == selected && recipe.layer(id)?.isText == true) writing++
        selected = id
        when (recipe.layer(id)?.type) {
            Layer.TEXT -> tool = Tool.TEXT
            Layer.STICKER -> if (tool == Tool.TEXT) tool = null
            Layer.PICTURE -> if (tool == Tool.TEXT) tool = Tool.PICTURE
        }
    }

    fun layer(id: String, live: Boolean = false, f: (Layer) -> Layer) = if (live) shape { it.change(id, f) } else edit { it.change(id, f) }

    fun remove(id: String) {
        edit { it.without(id) }
        if (selected == id) selected = null
    }

    private fun add(layer: Layer) {
        if (recipe.layers.size >= Recipe.MAX_LAYERS) return graph.say("${Recipe.MAX_LAYERS} layers is the limit.")
        edit { it.plus(layer) }
        selected = layer.id
    }

    fun addText(style: String, y: Double, words: String = "") {
        val looks = catalogue.textStyles.firstOrNull { it.id == style }?.defaults
        add(Layer.text(recipe.freeId("t"), words.ifEmpty { NO_WORDS }, style, looks, y))
        tool = Tool.TEXT
        if (words.isEmpty()) writing++
    }

    fun restyle(id: String, style: String) {
        fun looks(of: String?) = catalogue.textStyles.firstOrNull { it.id == of }?.defaults
        layer(id) { it.styled(style, looks(style), before = looks(it.style)) }
    }

    fun addSticker(sticker: String) = add(Layer.sticker(recipe.freeId("s"), sticker))

    fun addPicture(asset: Asset) = add(Layer.picture(recipe.freeId("p"), refOf(asset), w = 0.5))

    /** Puts another picture where this one is; a crop belongs to the old one. */
    fun swapPicture(asset: String) {
        val layer = pictureLayer ?: return
        layer(layer.id) { it.copy(asset = asset, crop = null) }
    }

    fun refOf(asset: Asset) = when (asset.kind) { "original" -> "original"; "cutout" -> if (meme?.cutout?.id == asset.id) "cutout" else asset.id; else -> asset.id }

    fun background(b: Backdrop?, live: Boolean = false) = if (live) shape { it.copy(background = b) } else edit { it.copy(background = b) }

    /** [layerId] null = the finished picture. */
    fun effects(layerId: String?, live: Boolean = false, f: (List<Fx>) -> List<Fx>) {
        val change = { r: Recipe -> if (layerId == null) r.copy(effects = f(r.effects)) else r.change(layerId) { it.copy(effects = f(it.effects.orEmpty())) } }
        if (live) shape(change) else edit(change)
    }

    fun motion(m: Motion?, live: Boolean = false) {
        if (m != null) play = true
        if (live) shape { it.copy(motion = m) } else edit { it.copy(motion = m) }
    }

    fun resize(platform: Platform) {
        val (base, from) = sizeFrom?.takeIf { sizeResult == recipe } ?: (recipe to aspectOf(recipe.size))
        val size = Size(platform = platform.id)
        val next = if (platform.id == base.size.platform) base else base.onCanvas(size, from, aspectOf(size), platform.transparent)
        edit { next }
        sizeFrom = base to from
        sizeResult = next
    }

    fun bars(top: Double, bottom: Double, color: String, live: Boolean) = if (live) shape { it.withBars(top, bottom, color) } else edit { it.withBars(top, bottom, color) }

    private fun aspectOf(size: Size): Double {
        val platform = catalogue.platform(size.platform)
        val own = (meme?.width ?: 1).toDouble() / (meme?.height ?: 1)
        return when {
            size.width != null && size.height != null -> size.width.toDouble() / size.height
            platform?.width != null && platform.height != null -> platform.width.toDouble() / platform.height
            else -> own / (1 + (size.bars?.top ?: 0.0) + (size.bars?.bottom ?: 0.0))
        }
    }

    // ---- the finger

    private class Hold(val id: String, val layer: Layer, val box: LayerBox)

    val holding get() = hold != null

    fun grab(id: String): Boolean {
        val layer = recipe.layer(id) ?: return false
        val box = boxes.firstOrNull { it.id == id } ?: return false
        hold = Hold(id, layer, box)
        selected = id
        return true
    }

    /** Totals since [grab]: the free position keeps running underneath a snap, so letting go of it feels natural. */
    fun drag(dx: Double, dy: Double, zoom: Double, turn: Double) {
        val h = hold ?: return
        val free = h.layer.transformed(dx, dy, zoom, turn)
        val snap = snapToCentre(free.x, free.y)
        val angle = snapAngle(free.rotate)
        val next = free.copy(x = free.x + snap.dx, y = free.y + snap.dy, rotate = angle)
        guides = Guides(snap.x, snap.y, turn != 0.0 && angle != free.rotate)
        boxes = boxes.map { if (it.id == h.id) h.box.transformed(next.x - h.layer.x, next.y - h.layer.y, zoom, next.rotate - h.layer.rotate) else it }
        shape { it.change(h.id) { next } }
    }

    fun letGo() {
        hold = null
        guides = Guides()
        commit()
    }

    // ---- drawing

    private fun draw() {
        animating?.cancel()
        moving = null
        if (planned?.isActive == true) return       // it will use the newest recipe when its turn comes
        planned = viewModelScope.launch {
            delay(gate.waitMs(SystemClock.uptimeMillis()))
            slots.acquire()
            val asked = recipe
            val ticket = gate.ask(SystemClock.uptimeMillis())
            viewModelScope.launch { try { drawStill(asked, ticket) } finally { slots.release() } }
        }
    }

    /** The still shows the composition at rest; motion has its own preview. */
    private suspend fun drawStill(asked: Recipe, ticket: Long) {
        try {
            val preview = graph.ask { it.preview(memeId, asked.copy(motion = null), max = STILL_SIDE) }
            val bitmap = withContext(Dispatchers.Default) { BitmapFactory.decodeByteArray(preview.bytes, 0, preview.bytes.size) } ?: throw ApiError(-1, "The preview didn't arrive whole.")
            if (!gate.accept(ticket)) return
            picture = bitmap
            aspect = preview.canvasWidth.toDouble() / preview.canvasHeight
            problem = null
            if (hold == null && asked == recipe) {
                boxes = preview.boxes
                if (movesByItself(asked)) animate()
            }
        } catch (e: ApiError) {
            if (gate.accept(ticket)) problem = e.message
        }
    }

    private fun movesByItself(r: Recipe) = r.moves || r.layers.any { l ->
        l.isPicture && ((l.asset == "original" && meme?.kind != "image") || assets.any { it.id == l.asset && (it.seconds ?: 0.0) > 0 })
    }

    private fun animate() {
        animating?.cancel()
        if (!play) return
        animating = viewModelScope.launch {
            delay(350)
            val asked = recipe
            try {
                val preview = graph.ask { it.preview(memeId, asked, max = MOVING_SIDE, animated = true) }
                if (asked == recipe && hold == null) moving = preview.bytes
            } catch (e: ApiError) {
                problem = e.message
            }
        }
    }

    val canPlay: Boolean get() = movesByItself(recipe)

    fun togglePlay() {
        play = !play
        if (play) animate() else { animating?.cancel(); moving = null }
    }

    fun redraw() {
        problem = null
        draw()
    }

    // ---- models

    private fun loadAssets() = viewModelScope.launch { graph.quietly { assets = it.assets(memeId) } }

    /** Runs one of the server's models and uses what it made if this screen is still here when it is done. */
    private fun work(name: String, what: String, start: suspend (Api) -> com.openvibes.memeserver.data.Job, use: (com.openvibes.memeserver.data.Job) -> Unit) {
        if (working != null) return
        working = name
        workNote = null
        workProgress = null
        viewModelScope.launch {
            try {
                val job = graph.jobs.track(graph.ask(start), what, memeId)
                val done = graph.jobs.await(job.id) { workNote = it.note; workProgress = it.progress.toFloat().takeIf { p -> p > 0 } }
                if (done.result.assetIds.isNotEmpty()) graph.quietly { assets = it.assets(memeId) }
                use(done)
            } catch (e: ApiError) {
                graph.say(e.message.orEmpty())
            } finally {
                working = null
            }
        }
    }

    private fun useAsset(job: com.openvibes.memeserver.data.Job) {
        val made = job.result.assetIds.firstOrNull()?.let { id -> assets.firstOrNull { it.id == id } } ?: return
        swapPicture(refOf(made))
    }

    /** On: the subject without its background. Off: the whole picture again. */
    fun toggleCutout() {
        val made = assets.firstOrNull { it.kind == "cutout" }
        when {
            isCutOut -> swapPicture("original")
            meme?.cutout != null || made != null -> swapPicture(if (meme?.cutout != null) "cutout" else made!!.id)
            else -> work("cutout", "cutout", { it.cutout(memeId) }) { useAsset(it) }
        }
    }

    private fun assetId(): String? = pictureLayer?.asset?.takeIf { it != "original" }?.let { ref -> if (ref == "cutout") meme?.cutout?.id else ref }

    fun bigger(scale: Int, style: String) = work("upscale", "bigger picture", { it.upscale(memeId, assetId(), scale, style) }, ::useAsset)

    fun findWords(use: (List<WordBox>) -> Unit) = work("words", "list of words", { it.words(memeId) }) { use(it.result.boxes) }

    fun erase(boxes: List<WordBox>) = work("erase", "clean picture", { it.erase(memeId, assetId(), boxes) }, ::useAsset)

    fun clip(prompt: String, seconds: Int, amount: Double) = work("clip", "clip", { it.clip(memeId, assetId(), prompt, seconds, amount) }) { play = true; useAsset(it) }

    fun paintBackground(prompt: String) = work("background", "background", { it.background(memeId, prompt) }) { job ->
        job.result.assetIds.firstOrNull()?.let { background(Backdrop("picture", asset = it)) }
    }

    fun ideas(hint: String, language: String) = work("captions", "ideas", { it.captions(memeId, hint, language) }) { captions = it.result.captions }

    /** Fits an idea into the words that are already there, or adds them where memes have them. */
    fun use(caption: Caption) = edit { r ->
        val classic = catalogue.textStyles.firstOrNull { it.id == "classic" }?.defaults
        var next = r
        listOf(caption.top to 0.09, caption.bottom to 0.91).forEach { (words, y) ->
            if (words.isNullOrBlank()) return@forEach
            val there = next.layers.firstOrNull { it.isText && if (y < .5) it.y < .4 else it.y > .6 }
            next = if (there != null) next.change(there.id) { it.copy(text = words) } else next.plus(Layer.text(next.freeId("t"), words, "classic", classic, y))
        }
        next
    }

    fun upload(uri: Uri, use: (Asset) -> Unit) {
        if (working != null) return
        working = "upload"
        viewModelScope.launch {
            try {
                val local = graph.uploads.copy(uri)
                val asset = try { graph.ask { it.addAsset(memeId, local.file, local.name, local.mime) } } finally { local.file.delete() }
                assets = assets + asset
                use(asset)
            } catch (e: IOException) {
                graph.say(e.message.orEmpty())
            } finally {
                working = null
            }
        }
    }

    // ---- finishing

    fun save(name: String, format: String, done: () -> Unit) {
        working = "save"
        viewModelScope.launch {
            try {
                val what = when (format) { "gif" -> "GIF"; "mp4" -> "video"; "auto" -> if (canPlay) "GIF" else "picture"; else -> if (canPlay && format == "webp") "sticker" else "picture" }
                graph.jobs.track(graph.ask { it.makeVersion(memeId, history.now, name, format) }, what, memeId)
                done()
            } catch (e: ApiError) {
                graph.say(e.message.orEmpty())
            } finally {
                working = null
            }
        }
    }

    // ---- small drawings for the pickers

    /** This meme's picture alone: what an effect or a motion does to it, whatever else is on the canvas. */
    fun bare(w: Double = 1.0) = Recipe(layers = listOf(Layer.picture("pic", pictureLayer?.asset ?: "original", w)))

    /** The picture hides the background completely. */
    val coversAll: Boolean get() {
        val layer = recipe.picture ?: return false
        val box = boxes.firstOrNull { it.id == layer.id } ?: return false
        val seeThrough = layer.asset == "cutout" || assets.any { it.id == layer.asset && it.transparent }
        return !seeThrough && box.w > .98 && box.h > .98
    }

    val isCutOut: Boolean get() = pictureLayer?.asset.let { a -> a == "cutout" || assets.any { it.id == a && it.kind == "cutout" } }

    /** Address of the picture as it is before cropping, for the crop and erase sheets. */
    fun addressOf(layer: Layer?): String? = when (val a = layer?.asset) {
        null, "original" -> meme?.urls?.let { it.large ?: it.poster ?: it.card }
        "cutout" -> meme?.cutout?.let { it.url ?: it.cardUrl }
        else -> assets.firstOrNull { it.id == a }?.let { if ((it.seconds ?: 0.0) > 0) it.cardUrl else it.url ?: it.cardUrl }
    }

    companion object {
        /** Stands in for a text nobody has written yet, so the server has something to draw and the finger something to hold. */
        const val NO_WORDS = "Your words"
        private const val STILL_SIDE = 720
        private const val MOVING_SIDE = 480
    }
}
