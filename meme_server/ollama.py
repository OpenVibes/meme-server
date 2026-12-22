"""The local language model: reads a meme, names it, and writes captions. Always as strict JSON."""

from __future__ import annotations

import base64
import json
import re
import time
import zlib
from typing import Any

import httpx

from .db import Invalid
from .jobs import Busy

KEEP_SECONDS = 60  # how long Ollama keeps the model after an answer, for the next question

READ_SCHEMA = {
    "type": "object",
    "properties": {
        "words": {"type": "string"},
        "about": {"type": "string"},
        "mood": {"type": "string"},
        "title": {"type": "string"},
        "tags": {"type": "array", "items": {"type": "string"}, "maxItems": 6},
    },
    "required": ["words", "about", "mood", "title", "tags"],
}
READ_PROMPT = """This picture is a meme someone sent to a friend. Describe it as JSON.
- words: every word written in the picture, exactly as written, line by line. Empty if there are none. Never invent text.
- about: one plain sentence saying what is in the picture. Present tense, no opinions.
- mood: one lower-case word for the feeling it gives, such as deadpan, smug, cozy, tired, chaotic.
- title: two to five words, dry and specific to this picture, as if naming a file you want to find again. Sentence case. \
No emoji, no quotes, no exclamation mark, never the word "meme".
- tags: three to five single lower-case words a person would search for."""

LANGUAGES = {
    "en": "English",
    "hi": "Hindi, written in Devanagari",
    "hinglish": "Hinglish: Hindi as young Indians text it, in Latin letters, mixed with English",
}

EXAMPLES = {
    "en": [("Me: I'll sleep early tonight", "Me at 3 am"), ("Changed nothing", "Now it works"), ("Salary came", "Salary went")],
    "hi": [("मम्मी: बस दो मिनट का काम है", "दो घंटे बाद"), ("सैलरी आई थी", "आई थी"), ("डाइट कल से पक्का", "आज का सीन")],
    "hinglish": [("Mummy: bas do minute ka kaam hai", "Do ghante baad"), ("Salary aayi thi", "Aayi thi"), ("Diet kal se pakka", "Aaj ka scene")],
}


def caption_schema(count: int) -> dict[str, Any]:
    pair = {
        "type": "object",
        "properties": {"top": {"type": "string"}, "bottom": {"type": "string"}},
        "required": ["top", "bottom"],
    }
    return {
        "type": "object",
        "properties": {"captions": {"type": "array", "items": pair, "minItems": count, "maxItems": count}},
        "required": ["captions"],
    }


def _short(value: Any, limit: int) -> str:
    return re.sub(r"[ \t]+", " ", str(value or "")).strip()[:limit]


def _no_emoji(text: str) -> str:
    return "".join(c for c in text if ord(c) < 0x2600 or 0x3000 <= ord(c) < 0xFE00 or 0x20000 <= ord(c) < 0x30000)


def tidy_read(d: dict[str, Any]) -> dict[str, Any]:
    title = _no_emoji(_short(d.get("title"), 80)).strip(" .!\"'“”‘’")
    words = str(d.get("words") or "").strip()[:4000]
    if words.lower().strip(" .") in ("none", "no text", "no words", "n/a", "null", "empty"):
        words = ""
    tags = [re.sub(r"[^\w-]+", "", str(t).lower())[:24] for t in d.get("tags") or [] if isinstance(t, str)]
    return {
        "title": title[:1].upper() + title[1:],
        "about": _short(d.get("about"), 500),
        "words": words,
        "mood": _short(d.get("mood"), 40).lower().strip(" ."),
        "tags": [t for t in dict.fromkeys(tags) if t and t != "meme"][:5],
    }


class Ollama:
    def __init__(self, url: str, model: str, transport: httpx.BaseTransport | None = None):
        self.url, self.model = url, model
        self.used = 0.0  # when this server last asked it something
        self.http = httpx.Client(
            base_url=url or "http://off", timeout=httpx.Timeout(240, connect=4), transport=transport, trust_env=False
        )

    @property
    def on(self) -> bool:
        return bool(self.url and self.model)

    def close(self) -> None:
        self.http.close()

    def let_go(self) -> bool:
        """Free the memory the model holds, when it is there because of this server. False = there was nothing to free."""
        if not self.on or not self.used or time.monotonic() - self.used > KEEP_SECONDS + 5:
            return False
        self.used = 0.0
        try:
            self.http.post("/api/generate", json={"model": self.model, "keep_alive": 0}, timeout=30).raise_for_status()
            for _ in range(20):
                loaded = [m.get("name") for m in self.http.get("/api/ps", timeout=5).json().get("models", [])]
                if not {self.model, f"{self.model}:latest"} & set(loaded):
                    return True
                time.sleep(0.25)
        except (httpx.HTTPError, ValueError, AttributeError):
            pass
        return False

    def _ask(self, prompt: str, schema: dict[str, Any], picture: bytes | None, heat: float) -> dict[str, Any]:
        if not self.on:
            raise Invalid("The language model is switched off on this server.")
        message: dict[str, Any] = {"role": "user", "content": prompt}
        if picture:
            message["images"] = [base64.b64encode(picture).decode()]
        body = {
            "model": self.model,
            "messages": [message],
            "stream": False,
            "think": False,
            "format": schema,
            "keep_alive": f"{KEEP_SECONDS}s",
            "options": {"temperature": heat, "num_ctx": 8192, "num_predict": 1200},
        }
        try:
            r = self.http.post("/api/chat", json=body)
        except httpx.ReadTimeout as e:
            raise Invalid("The language model took too long.") from e
        except httpx.HTTPError as e:
            raise Busy("Ollama isn't answering. Trying again soon.") from e
        finally:
            self.used = time.monotonic()
        if r.status_code == 404:
            raise Invalid(f"Ollama doesn't have the model {self.model}. Pull it, then try again.")
        if r.status_code >= 500:
            raise Busy("Ollama is short of memory or busy. Trying again soon.")
        if not r.is_success:
            raise Invalid(f"Ollama answered {r.status_code}.")
        try:
            out = json.loads(r.json()["message"]["content"])
        except (ValueError, KeyError, TypeError) as e:
            raise Invalid("The language model's answer made no sense. Try again.") from e
        if not isinstance(out, dict):
            raise Invalid("The language model's answer made no sense. Try again.")
        return out

    def read(self, picture: bytes) -> dict[str, Any]:
        return tidy_read(self._ask(READ_PROMPT, READ_SCHEMA, picture, 0.3))

    def captions(self, picture: bytes | None, about: str, words: str, hint: str, language: str, count: int) -> list[dict[str, str]]:
        examples = "\n".join(json.dumps({"top": t, "bottom": b}, ensure_ascii=False) for t, b in EXAMPLES[language])
        prompt = f"""You write captions for memes. Write {count} captions for this picture, in {LANGUAGES[language]}.
What is in it: {about or "look at the picture"}
{f"Words already in it: {words}" if words else "It has no words yet."}
{f"The person wants: {hint}" if hint else ""}
A caption is two short lines. The top line sets up an everyday situation people know too well; the bottom line turns it, and \
the picture is the reaction. Good ones, about other pictures:
{examples}

Rules: at most eight words a line. Correct grammar, the way young people really talk. Every caption uses a different \
situation: work, friends, family, food, money, sleep or exams. The picture must fit as the reaction. No emoji, hashtags, \
exclamation marks or quotation marks. Never copy the examples and never describe the picture."""
        got = self._ask(prompt, caption_schema(count), picture, 0.8).get("captions") or []
        out = []
        for c in got:
            if isinstance(c, dict):
                top, bottom = (_short(c.get(k), 160).strip("\"“”") for k in ("top", "bottom"))
                if (top or bottom) and {"top": top, "bottom": bottom} not in out:
                    out.append({"top": top, "bottom": bottom})
        if not out:
            raise Invalid("The language model had no ideas. Try again.")
        return out[:count]


class FakeOllama:
    """Answers for the demo and the tests, the same every time for the same picture."""

    on = True

    def close(self) -> None:
        pass

    def let_go(self) -> bool:
        return False

    def read(self, picture: bytes) -> dict[str, Any]:
        choices = [
            ("Quietly judging everyone", "deadpan", ["mood", "stare", "monday"], "A round creature stares ahead without blinking."),
            ("Not today, thanks", "tired", ["mood", "sleep", "monday"], "Someone small lies flat and looks at the ceiling."),
            ("Snack break, unplanned", "cozy", ["food", "snack", "friday"], "A small round thing leans over something to eat."),
        ]
        title, mood, tags, about = choices[zlib.crc32(picture) % len(choices)]
        return {"title": title, "about": about, "words": "", "mood": mood, "tags": tags}

    def captions(self, picture: bytes | None, about: str, words: str, hint: str, language: str, count: int) -> list[dict[str, str]]:
        sets = {
            "en": [
                ("When the fix works", "and nobody knows why"),
                ("Five more minutes", "said four hours ago"),
                ("Me explaining the budget", "to the snack drawer"),
                ("The group chat said casual", "the photos say otherwise"),
                ("Opened the fridge again", "still no new ideas"),
                ("Meeting could be an email", "email could be nothing"),
                ("I read the terms", "the terms read me"),
                ("Day one of eating better", "lunch was cake"),
            ],
            "hi": [
                ("जब मम्मी पूछें खाना खाया", "और मैगी अभी बनी है"),
                ("पाँच मिनट और", "चार घंटे पहले बोला था"),
                ("सोमवार सुबह का मैं", "शुक्रवार का इंतज़ार करते हुए"),
                ("ग्रुप में सबने कहा आ रहे हैं", "पहुँचा सिर्फ़ मैं"),
                ("बजट बनाया था", "फिर भूख लग गई"),
                ("परीक्षा कल है", "सीरीज़ आज है"),
            ],
            "hinglish": [
                ("Jab boss bole quick call", "aur chai abhi bani ho"),
                ("Bas paanch minute", "chaar ghante pehle bola tha"),
                ("Group mein sab aa rahe the", "pahuncha sirf main"),
                ("Salary aayi thi", "ab yaadein hain"),
                ("Diet kal se", "kal kabhi aata nahi"),
                ("Code chal gaya", "ab haath mat lagana"),
            ],
        }[language]
        return [{"top": t, "bottom": b} for t, b in (sets * 2)[:count]]
