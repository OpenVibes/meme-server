"""Slugs, titles and file names."""

from __future__ import annotations

import re
import unicodedata

JUNK = re.compile(
    r"(?i)^(img|image|images|video|vid|gif|sticker|stk|screenshot|screen shot|whatsapp|photo|signal|telegram|received|"
    r"download|unnamed|untitled|unknown|file|dsc|pxl|snapchat|fb_img|temp|tmp|blob|clipboard)\b|^[\W\d_]*$|^[0-9a-f-]{16,}$"
)


def slugify(text: str, fallback: str = "meme") -> str:
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    slug = re.sub(r"[^a-z0-9]+", "-", plain).strip("-")[:60].strip("-")
    return slug or fallback


def title_from_file(name: str | None) -> str:
    """A title from a file name a person chose, or "" for the names cameras and chat apps make up."""
    stem = re.sub(r"\.[A-Za-z0-9]{2,5}$", "", (name or "").replace("\\", "/").rsplit("/", 1)[-1])
    stem = re.sub(r"[-_+.\s]+", " ", stem).strip()
    if len(stem) < 3 or JUNK.search(stem) or not re.search(r"[^\W\d_]{3}", stem) or sum(c.isdigit() for c in stem) > len(stem) / 3:
        return ""
    return (stem[0].upper() + stem[1:])[:80]
