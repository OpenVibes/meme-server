// Words and numbers, the same way everywhere.

export const SOURCES = {
  whatsapp: "WhatsApp", instagram: "Instagram", telegram: "Telegram", x: "X", reddit: "Reddit",
  discord: "Discord", snapchat: "Snapchat", other: "Somewhere else",
};

export function bytes(n) {
  if (n == null) return "";
  if (n < 1000) return `${n} B`;
  if (n < 1e6) return `${Math.round(n / 1000)} KB`;
  if (n < 1e9) return `${Number((n / 1e6).toFixed(n < 1e7 ? 1 : 0))} MB`;
  return `${Number((n / 1e9).toFixed(1))} GB`;
}

const localDay = (iso) => (iso?.length === 10 ? new Date(iso + "T12:00:00") : new Date(iso));

export function day(iso) {
  if (!iso) return "";
  const d = localDay(iso);
  const sameYear = d.getFullYear() === new Date().getFullYear();
  return d.toLocaleDateString("en-GB", { day: "numeric", month: "long", ...(sameYear ? {} : { year: "numeric" }) });
}

export function ago(iso) {
  if (!iso) return "";
  const s = (Date.now() - localDay(iso)) / 1000;
  if (iso.length === 10) {
    const days = Math.round((new Date().setHours(12, 0, 0, 0) - localDay(iso)) / 864e5);
    if (days <= 0) return "today";
    if (days === 1) return "yesterday";
    if (days < 7) return `${days} days ago`;
    return day(iso);
  }
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`;
  if (s < 172800) return "yesterday";
  if (s < 604800) return `${Math.floor(s / 86400)} days ago`;
  return day(iso);
}

export const plural = (n, one, many = one + "s") => `${n.toLocaleString("en-GB")} ${n === 1 ? one : many}`;
export const seconds = (s) => (s == null ? "" : `${Number(s.toFixed(1))} s`);

export function story(meme) {
  const when = day(meme.came_on || meme.added_at);
  const where = meme.source && meme.source !== "other" ? `, ${SOURCES[meme.source] || meme.source}` : "";
  return meme.friend ? `${meme.friend.name} sent this on ${when}${where}` : `Added on ${when}${where}`;
}

export function describeVersion(v) {
  const size = `${v.width}×${v.height}`;
  return [v.format?.toUpperCase(), size, v.seconds ? seconds(v.seconds) : null, bytes(v.bytes)].filter(Boolean).join(", ");
}

// Some places allow more for a file that moves. A sticker can be either, so the length decides.
export const limitFor = (platform, moves) => (moves && platform?.max_bytes_animated) || platform?.max_bytes || null;
