// One small icon set: 24 px grid, 2 px round strokes, drawn here.

const PATHS = {
  search: '<circle cx="11" cy="11" r="6.5"/><path d="m16 16 4.5 4.5"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  minus: '<path d="M5 12h14"/>',
  close: '<path d="m6 6 12 12M18 6 6 18"/>',
  check: '<path d="m5 12.5 4.5 4.5L19 7.5"/>',
  heart: '<path d="M12 20C5 15.5 3.5 12 3.5 9A4.5 4.5 0 0 1 12 7a4.5 4.5 0 0 1 8.5 2c0 3-1.5 6.5-8.5 11Z"/>',
  back: '<path d="M20 12H5M11 5.5 4.5 12l6.5 6.5"/>',
  undo: '<path d="M8.5 5 4 9.5 8.5 14"/><path d="M4.5 9.5H14a5.5 5.5 0 0 1 0 11h-3"/>',
  redo: '<path d="M15.5 5 20 9.5 15.5 14"/><path d="M19.5 9.5H10a5.5 5.5 0 0 0 0 11h3"/>',
  play: '<path d="M7.5 5v14l11.5-7Z"/>',
  pause: '<path d="M8.5 5.5v13M15.5 5.5v13"/>',
  sound: '<path d="M4 9.5v5h3.5L12 18.5v-13L7.5 9.5Z"/><path d="M15.5 9a4 4 0 0 1 0 6M18 6.5a8 8 0 0 1 0 11"/>',
  mute: '<path d="M4 9.5v5h3.5L12 18.5v-13L7.5 9.5Z"/><path d="m16 9.5 5 5M21 9.5l-5 5"/>',
  trash: '<path d="M4.5 7h15M9.5 7V4.5h5V7M6.5 7l1 13h9l1-13M10.5 11v5M13.5 11v5"/>',
  download: '<path d="M12 4v11M7 10.5l5 5 5-5M4.5 20h15"/>',
  link: '<path d="M10 14a4 4 0 0 0 5.7 0l3.1-3.1a4 4 0 0 0-5.7-5.7L12 6.3"/><path d="M14 10a4 4 0 0 0-5.7 0l-3.1 3.1a4 4 0 0 0 5.7 5.7l1.1-1.1"/>',
  copy: '<rect x="8.5" y="8.5" width="11.5" height="11.5" rx="2.5"/><path d="M15.5 5.5V5A1.5 1.5 0 0 0 14 3.5H5.5A2 2 0 0 0 3.5 5.5V14A1.5 1.5 0 0 0 5 15.5h.5"/>',
  edit: '<path d="M4 20l1-4.5L16 4.5 19.5 8 8.5 19Z"/><path d="m13.5 7 3.5 3.5"/>',
  friends: '<circle cx="9" cy="8.5" r="3.5"/><path d="M3 19.5c.5-3.8 2.8-5.5 6-5.5s5.5 1.7 6 5.5"/><path d="M15.5 5.3a3.5 3.5 0 0 1 0 6.4M17.5 14.3c2 .7 3.2 2.4 3.5 5.2"/>',
  shelf: '<rect x="4" y="4" width="7" height="9" rx="2"/><rect x="4" y="16" width="7" height="4" rx="1.5"/><rect x="14" y="4" width="6" height="5" rx="1.5"/><rect x="14" y="12" width="6" height="8" rx="2"/>',
  settings: '<path d="M4 7.5h8M18 7.5h2M4 16.5h2M12 16.5h8"/><circle cx="15" cy="7.5" r="2.5"/><circle cx="9" cy="16.5" r="2.5"/>',
  key: '<circle cx="8" cy="15.5" r="4"/><path d="m11 12.5 8-8M16 7.5l2.5 2.5M13.5 10l1.5 1.5"/>',
  logout: '<path d="M10 4.5H6A1.5 1.5 0 0 0 4.5 6v12A1.5 1.5 0 0 0 6 19.5h4M14.5 8l4.5 4-4.5 4M18.5 12H10"/>',
  text: '<path d="M5 7.5V5h14v2.5M12 5v14M9 19h6"/>',
  picture: '<rect x="3.5" y="5" width="17" height="14" rx="3"/><circle cx="9" cy="10" r="1.5"/><path d="m5 17 5-4.5 3 2.5 3-3 4.5 4.5"/>',
  background: '<rect x="4" y="4" width="16" height="16" rx="3"/><path d="M4.5 12 12 4.5M4.5 19 19 4.5M12 19.5l7.5-7.5"/>',
  stickers: '<path d="M4 12a8 8 0 1 1 16 0c0 1-.2 1.5-.5 2h-3.5a2 2 0 0 0-2 2v3.7a8 8 0 0 1-10-7.7Z"/><path d="M14.2 19.6 19.6 14M8.8 10.2v.1M14.2 9.2v.1M8.5 13.5c1 1.2 2 1.7 3.3 1.7"/>',
  effects: '<path d="M11 4c.8 5 2 6.2 7 7-5 .8-6.2 2-7 7-.8-5-2-6.2-7-7 5-.8 6.2-2 7-7Z"/><path d="M18.5 16v4M16.5 18h4"/>',
  move: '<path d="M9.5 6.5 18 12l-8.5 5.5Z"/><path d="M5.5 8.5v7M2.5 10.5v3"/>',
  size: '<rect x="4" y="9" width="9" height="11" rx="2"/><path d="M13 4h7v7M19.5 4.5 15 9"/>',
  layers: '<path d="m12 4 8.5 4.5L12 13 3.5 8.5Z"/><path d="m3.5 13 8.5 4.5 8.5-4.5"/>',
  up: '<path d="m6 14.5 6-6 6 6"/>',
  down: '<path d="m6 9.5 6 6 6-6"/>',
  left: '<path d="m14.5 6-6 6 6 6"/>',
  right: '<path d="m9.5 6 6 6-6 6"/>',
  flip: '<path d="M12 4v16M8.5 7.5 3.5 16.5h5ZM15.5 7.5l5 9h-5Z"/>',
  crop: '<path d="M7.5 3v13.5H21M3 7.5h13.5V21"/>',
  cutout: '<circle cx="6.5" cy="7" r="2.5"/><circle cx="6.5" cy="17" r="2.5"/><path d="M8.7 8.3 20 16.5M8.7 15.7 20 7.5"/>',
  bigger: '<path d="M14 4h6v6M10 20H4v-6M20 4l-6.5 6.5M4 20l6.5-6.5"/>',
  erase: '<path d="m4 14.5 9-9a2 2 0 0 1 2.8 0l3.7 3.7a2 2 0 0 1 0 2.8L12 19.5H8.5L4 15.5ZM9 9.5l6.5 6.5M12 19.5h8"/>',
  idea: '<path d="M8.5 15.5a6 6 0 1 1 7 0V17h-7ZM10 20.5h4"/>',
  dots: '<path d="M5.5 12v.01M12 12v.01M18.5 12v.01" stroke-width="3"/>',
  upload: '<path d="M12 16V5M7 9.5l5-5 5 5M4.5 20h15"/>',
  clock: '<circle cx="12" cy="12" r="8"/><path d="M12 7.5V12l3 2"/>',
  alert: '<path d="M12 4 3 19.5h18ZM12 10v4.5M12 17v.01"/>',
  refresh: '<path d="M19.5 12a7.5 7.5 0 1 1-2.2-5.3L20 9.5M20 4.5v5h-5"/>',
  file: '<path d="M6 3.5h8l4.5 4.5v12.5H6ZM13.5 4v4.5H18M9 13h6M9 16.5h4"/>',
  serve: '<path d="M4 16a8 8 0 0 1 16 0ZM2.5 19.5h19M12 8V5.5M10.5 5.5h3"/><path d="M7.5 13a5 5 0 0 1 2.5-2.7"/>',
  remix: '<path d="M4 20c0-3 1-5 3.5-5s3.5 2 2.5 3.5S7 20.5 4 20ZM10.5 14.5 19 4l1.5 1.5L12 16"/>',
  rotate: '<path d="M18.5 9A7.5 7.5 0 1 0 19.5 12.5M19.5 4.5V9.5h-5"/>',
  dup: '<rect x="4" y="4" width="11" height="11" rx="2.5"/><path d="M12 12.5h5.5M14.7 9.8v5.5" stroke="none"/><path d="M18.5 9.5V17a2.5 2.5 0 0 1-2.5 2.5H8.5"/>',
  alignleft: '<path d="M4 6.5h16M4 12h9M4 17.5h13"/>',
  aligncenter: '<path d="M4 6.5h16M7.5 12h9M5.5 17.5h13"/>',
  alignright: '<path d="M4 6.5h16M11 12h9M7 17.5h13"/>',
  menu: '<path d="M4 7h16M4 12h16M4 17h16"/>',
};

const NS = "http://www.w3.org/2000/svg";

export function icon(name, size = 20) {
  const svg = document.createElementNS(NS, "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("width", size);
  svg.setAttribute("height", size);
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("class", "icon icon-" + name);
  svg.innerHTML = PATHS[name] || "";
  return svg;
}
