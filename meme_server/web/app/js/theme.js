// A meme's page wears the meme's own colours; everything else is cocoa.

const APP = { bg: "#17100C", scheme: "dark" };

function luminance(hex) {
  const n = parseInt(hex.slice(1), 16);
  const [r, g, b] = [n >> 16, (n >> 8) & 255, n & 255].map((c) => {
    const v = c / 255;
    return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function contrast(a, b) {
  const [x, y] = [luminance(a), luminance(b)].sort((p, q) => q - p);
  return (x + 0.05) / (y + 0.05);
}

const okay = (c) => /^#[0-9a-f]{6}$/i.test(c || "");

export function themeVars(theme) {
  if (!theme || !["bg", "panel", "ink", "accent"].every((k) => okay(theme[k]))) return null;
  const { bg, panel, ink, accent } = theme;
  const onAccent = [bg, ink, "#17100C", "#FFFFFF"].reduce((best, c) => (contrast(c, accent) > contrast(best, accent) ? c : best));
  return {
    "--ground": bg,
    "--panel": panel,
    "--raised": `color-mix(in srgb, ${panel}, ${ink} 9%)`,
    "--line": `color-mix(in srgb, ${bg}, ${ink} 20%)`,
    "--text": ink,
    "--muted": `color-mix(in srgb, ${ink} 74%, ${bg})`,
    "--pink": accent,
    "--on-pink": onAccent,
    "--ink": `color-mix(in srgb, ${bg}, ${theme.scheme === "light" ? "#17100C 80%" : "#000000 45%"})`,
    "--edge": `color-mix(in srgb, ${bg}, ${ink} 24%)`,
  };
}

let worn = [];

export function wear(theme) {
  const root = document.documentElement;
  worn.forEach((k) => root.style.removeProperty(k));
  const vars = themeVars(theme);
  worn = Object.keys(vars || {});
  for (const [k, v] of Object.entries(vars || {})) root.style.setProperty(k, v);
  const scheme = vars ? theme.scheme || "dark" : APP.scheme;
  root.style.colorScheme = scheme;
  document.querySelector("meta[name=theme-color]").content = vars ? theme.bg : APP.bg;
}
