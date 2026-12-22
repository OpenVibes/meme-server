package com.openvibes.memeserver.ui

import android.content.ClipboardManager
import android.net.Uri
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.result.contract.ActivityResultContracts.PickVisualMedia
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import coil.compose.AsyncImage
import com.openvibes.memeserver.Graph
import com.openvibes.memeserver.data.AddFields
import com.openvibes.memeserver.data.LocalFile
import com.openvibes.memeserver.data.Meme
import com.openvibes.memeserver.logic.SOURCES
import com.openvibes.memeserver.logic.linkIn
import java.time.LocalDate
import kotlinx.coroutines.launch
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.put

/** Adding from inside the app: pick, paste, or a link; then the same questions as the share sheet. */
@Composable
fun AddSheet(graph: Graph, onClose: () -> Unit) = Sheet(onClose, "Add") {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val files = remember { mutableStateListOf<LocalFile>() }
    var link by rememberSaveable { mutableStateOf("") }
    fun take(uris: List<Uri>) = scope.launch {
        uris.forEach { uri -> try { files += graph.uploads.copy(uri) } catch (e: java.io.IOException) { graph.say(e.message.orEmpty()) } }
    }
    val pick = rememberLauncherForActivityResult(ActivityResultContracts.PickMultipleVisualMedia(20)) { take(it) }
    val paste = {
        val clip = context.getSystemService(ClipboardManager::class.java).primaryClip
        val items = (0 until (clip?.itemCount ?: 0)).map { clip!!.getItemAt(it) }
        val uris = items.mapNotNull { it.uri }
        val text = items.firstNotNullOfOrNull { linkIn(it.coerceToText(context)?.toString()) }
        when {
            uris.isNotEmpty() -> { take(uris); Unit }
            text != null -> link = text
            else -> graph.say("There is no picture or link on the clipboard.")
        }
    }
    if (files.isEmpty()) {
        Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            MainButton("Pick", { pick.launch(PickVisualMediaRequest(PickVisualMedia.ImageAndVideo)) }, Modifier.weight(1f), Icons.AddPicture)
            PlainButton("Paste", paste, Modifier.weight(1f), Icons.Paste)
        }
        Field(link, { link = it }, hint = "Or a link to one", icon = Icons.Link)
    }
    if (files.isNotEmpty() || linkIn(link) != null) SaveForm(graph, files, linkIn(link), "", onRemove = { files.remove(it) }) { onClose() }
    else Text("From another app it is quicker: Share, then Meme Server.", style = Type.small, color = skin.muted)
}

/** The questions that go with a new meme: from whom, a note, and the rest for those who care. Saving never waits for the server. */
@Composable
fun SaveForm(graph: Graph, files: List<LocalFile>, link: String?, source: String, onRemove: (LocalFile) -> Unit, onSaved: () -> Unit) {
    var friend by rememberSaveable { mutableStateOf(graph.store.lastFriend) }
    var note by rememberSaveable { mutableStateOf("") }
    var title by rememberSaveable { mutableStateOf("") }
    var where by rememberSaveable { mutableStateOf(source) }
    var more by rememberSaveable { mutableStateOf(false) }
    if (files.isNotEmpty()) LazyRow(Modifier.toTheEdges(SheetSide), contentPadding = PaddingValues(horizontal = SheetSide), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        itemsIndexed(files, key = { _, f -> f.file.path }) { _, f -> Thumb(f, big = files.size == 1) { onRemove(f) } }
    }
    if (link != null) Text(link, style = Type.small, color = skin.muted, maxLines = 2, overflow = TextOverflow.Ellipsis)
    FriendPicker(graph, friend) { friend = it }
    Field(note, { note = it }, label = "Note", hint = "Optional")
    Appear(more) {
        Column(verticalArrangement = Arrangement.spacedBy(14.dp)) {
            if (files.size <= 1) Field(title, { title = it }, label = "Title", hint = "Leave it empty and the model names it")
            SourcePicker(where) { where = it }
        }
    }
    if (!more) TextLink("Title and where from", { more = true }, color = skin.muted, icon = Icons.Down)
    MainButton(
        if (files.size > 1) "Save ${files.size}" else "Save",
        { graph.uploads.add(files.toList(), link, AddFields(title.trim(), note.trim(), friend.trim(), where, LocalDate.now().toString())); onSaved() },
        Modifier.fillMaxWidth(), Icons.Check, enabled = files.isNotEmpty() || link != null,
    )
}

@Composable
private fun Thumb(file: LocalFile, big: Boolean, onRemove: () -> Unit) = Box(Modifier.size(if (big) 132.dp else 96.dp).clip(RoundShape).background(skin.ground).border(2.dp, skin.ink, RoundShape)) {
    if (file.mime.startsWith("video/")) LoopVideo(Uri.fromFile(file.file).toString(), Modifier.fillMaxSize())
    else AsyncImage(file.file, file.name, Modifier.fillMaxSize(), contentScale = ContentScale.Crop)
    Box(Modifier.align(Alignment.TopEnd).padding(4.dp).size(28.dp).background(Cocoa.ground, RoundShape), Alignment.Center) {
        QuietIcon(Icons.Close, "Leave this one out", onRemove, Modifier.size(28.dp), tint = Cocoa.text)
    }
}

/** Friends as chips, narrowed while typing. A typed name counts at once, so Save never drops it; one nobody has yet makes a new friend. */
@Composable
fun FriendPicker(graph: Graph, picked: String, onPick: (String) -> Unit) {
    val friends by graph.friends.collectAsState()
    var typed by rememberSaveable { mutableStateOf("") }
    var before by rememberSaveable { mutableStateOf("") }
    val known = friends.any { it.name.equals(picked, ignoreCase = true) }
    val fits = friends.filter { typed.isBlank() || it.name.contains(typed.trim(), ignoreCase = true) }
    fun type(text: String) {
        if (typed.isBlank()) before = picked
        typed = text
        val name = text.trim()
        onPick(if (name.isEmpty()) before else friends.firstOrNull { it.name.equals(name, ignoreCase = true) }?.name ?: name)
    }
    LaunchedEffect(Unit) { if (friends.isEmpty()) graph.refreshFriends() }
    Column(verticalArrangement = Arrangement.spacedBy(9.dp)) {
        Text("From whom", style = Type.label, color = skin.muted)
        LazyRow(Modifier.toTheEdges(SheetSide), contentPadding = PaddingValues(horizontal = SheetSide), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            if (picked.isNotBlank() && !known) item {
                if (typed.isBlank()) Chip(picked, true, { onPick("") }, icon = Icons.Person) else Chip("Add $picked", true, { typed = "" }, icon = Icons.Add)
            }
            itemsIndexed(fits.sortedByDescending { it.name.equals(picked, true) }, key = { _, f -> f.id }) { _, f ->
                val on = f.name.equals(picked, true)
                Chip(f.name, on, { onPick(if (on) "" else f.name); typed = "" }, emoji = f.emoji)
            }
        }
        Field(
            typed, ::type, hint = if (friends.isEmpty()) "Type a name" else "Someone else", icon = Icons.Search,
            keyboard = KeyboardOptions(capitalization = KeyboardCapitalization.Words, imeAction = ImeAction.Done),
            actions = KeyboardActions(onDone = { typed = ""; defaultKeyboardAction(ImeAction.Done) }),
        )
    }
}

@Composable
fun SourcePicker(picked: String, onPick: (String) -> Unit) = Column(verticalArrangement = Arrangement.spacedBy(9.dp)) {
    Text("Where from", style = Type.label, color = skin.muted)
    Choices(SOURCES, picked, { onPick(if (it == picked) "" else it) }, sheetRow())
}

/** Everything a person may correct on a meme. */
@Composable
fun EditSheet(graph: Graph, model: MemeModel, meme: Meme, onClose: () -> Unit) = Sheet(onClose, "Edit") {
    var title by rememberSaveable { mutableStateOf(meme.title.orEmpty()) }
    var note by rememberSaveable { mutableStateOf(meme.note.orEmpty()) }
    var friend by rememberSaveable { mutableStateOf(meme.friend?.name.orEmpty()) }
    var where by rememberSaveable { mutableStateOf(meme.source.orEmpty()) }
    var day by rememberSaveable { mutableStateOf(meme.cameOn.orEmpty()) }
    var tags by rememberSaveable { mutableStateOf(meme.tags.joinToString(", ")) }
    var about by rememberSaveable { mutableStateOf(meme.about.orEmpty()) }
    var words by rememberSaveable { mutableStateOf(meme.words.orEmpty()) }
    Field(title, { title = it }, label = "Title")
    Field(note, { note = it }, label = "Note", lines = 2)
    FriendPicker(graph, friend) { friend = it }
    SourcePicker(where) { where = it }
    val dayFits = day.isBlank() || runCatching { LocalDate.parse(day.trim()) }.isSuccess
    Field(day, { day = it }, label = "Came on", hint = "2026-12-22", icon = Icons.Clock)
    if (!dayFits) Text("Write the day as 2026-12-22.", style = Type.small, color = skin.accent)
    Field(tags, { tags = it }, label = "Tags", hint = "ramen, cute", icon = Icons.Tag)
    Field(about, { about = it }, label = "What's in it", lines = 3)
    Field(words, { words = it }, label = "The words in it", lines = 2)
    MainButton("Save", {
        model.edit({
            if (title.trim() != meme.title.orEmpty()) put("title", title.trim())
            if (note.trim() != meme.note.orEmpty()) put("note", note.trim())
            if (friend.trim() != meme.friend?.name.orEmpty()) if (friend.isBlank()) put("friend_id", null as String?) else put("friend_name", friend.trim())
            if (where != meme.source.orEmpty()) put("source", where.ifEmpty { null })
            if (day.trim() != meme.cameOn.orEmpty() && day.isNotBlank()) put("came_on", day.trim())
            val list = tags.split(',').map { it.trim().trimStart('#') }.filter { it.isNotEmpty() }
            if (list != meme.tags) put("tags", JsonArray(list.map(::JsonPrimitive)))
            if (about.trim() != meme.about.orEmpty()) put("about", about.trim())
            if (words.trim() != meme.words.orEmpty()) put("words", words.trim())
        }, onClose)
    }, Modifier.fillMaxWidth(), Icons.Check, enabled = dayFits, busy = model.busy == "edit")
}
