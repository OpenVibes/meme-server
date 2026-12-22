# Meme Server: what it is and how it behaves

**Every meme, served hot.** Friends send memes; Meme Server gives each one a page of its own on your home server, then
helps you send it back better: captions, backgrounds, effects, GIFs made by open models on your own GPU, in the exact
size each app wants.

The name is a pun we lean on lightly: a *server* that *serves*. Verbs in the UI: **Add**, **Remix** (open the Studio),
**Serve** (get it out in the right size). Nothing else gets a cute name.

## Look

- Theme from the first meme: a round pink blob with thick brown ink lines slurping yellow noodles. Our mascot, **Slurp**,
  is our own drawing (`brand/`), never the meme itself.
- Colours: cocoa `#17100C` (app ground), panel `#221812`, raised `#2D2019`, line `#3E2D23`, text `#FBEFE6`, muted `#B8A092`,
  **pink `#F2A59D`** = the one accent, ink `#462B1C`, noodle `#FFE08A` only for noodles and "working" progress, scallion `#9CD67A`
  = done. Text on pink is ink `#2A1710`.
- Type: Fredoka (variable, OFL) for headings, buttons and labels; Inter for running text and numbers.
- Shapes: flat, chunky, corner radius 14, a 2 px ink-style outline on the things you press; buttons sit on a small solid
  edge and go down when pressed. No glows, no gradients behind panels, no pills above headlines.
- Motion: 150–250 ms for press and hover, 400–600 ms soft spring for opening. A meme card grows into its page. Reduced
  motion shows the end state.
- Each meme's page wears the meme's own colours (`theme`): ground, accent, text. The rest of the app stays cocoa.

## Screens (web and phone have the same features)

1. **Shelf** (home): search, friend chips with emoji, kind filter, "today's throwback", then a masonry of memes, moving
   ones moving. Empty state: Slurp with an empty bowl, "Send yourself a meme."
2. **Add**: drop, paste (Ctrl/⌘V anywhere), pick files, or a link; on the phone it is the share target ("Meme Server" in
   WhatsApp's share sheet). Several files at once. Fields: from whom (remembers the last friend), where, note, title
   (leave it empty and the model names it). Saving never waits for the models.
3. **Meme page**: the meme big, popped out of its frame when a cutout exists (it follows the pointer/tilt a little); title,
   "Maya sent this on 22 December, WhatsApp", the note, what's in it, the words in it, tags; **Remix** and **Serve** buttons;
   the versions made from it; more from the same friend. Share link and "Take the page with you" (one HTML file).
4. **Studio**: the picture in the middle, tools: Text, Picture (cutout, bigger, erase words, flip, crop), Background, Stickers,
   Effects, Move (motions, and "Animate with words" using the local video model), Size. Handles to drag, scale and turn;
   double-click/tap text to edit; undo/redo; autosaved draft per meme on the device; "Idea?" asks the local model for
   captions. The preview is the server's own drawing, so what you see is what is sent.
5. **Serve**: every platform as a small true-shape preview; tick the ones you want; Serve makes them all. Then Download /
   zip (web), or one tap to WhatsApp, Instagram, X and so on (phone, with real share intents and a real WhatsApp sticker
   pack). Says when something is over a platform's limit and what was done about it.
6. **Friends**: who sends what; a friend's own shelf.
7. **Settings**: account, API keys and agents (MCP command to copy), models (what is ready, licence, memory), trash, activity
   with undo.

## Rules

- The server draws; clients never re-implement drawing.
- Nothing is posted anywhere by itself. Serving makes files; the person shares them.
- A job never blocks the page: progress sits in a small tray, with the note from the server.
- Models off or away: everything that needs none keeps working, and the buttons that need one say so.
- Copy is short, plain and a bit dry. No exclamation marks, no "AI-powered".
- Demo data is made up and drawn by us: no real memes, brands, people or friends' names (use Maya, Leo, Sara, Tom, Ivy).
