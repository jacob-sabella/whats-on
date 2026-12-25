export function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(props)) {
    if (value === undefined || value === null || value === false) continue;
    if (name.startsWith("on")) node.addEventListener(name.slice(2), value);
    else if (name === "class") node.className = value;
    else node.setAttribute(name, value === true ? "" : value);
  }
  node.append(...children.flat().filter((c) => c !== null && c !== undefined && c !== false));
  return node;
}

export async function api(path, options) {
  const response = await fetch(`api/${path}`, options);
  if (!response.ok) throw new Error(`${path}: ${response.status}`);
  return response.json();
}

export function clock(seconds) {
  const date = new Date(seconds * 1000);
  const time = date.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
  if (date.toDateString() === new Date().toDateString()) return time;
  return `${date.toLocaleDateString([], { weekday: "short" })} ${time}`;
}

export function duration(seconds) {
  const minutes = Math.max(1, Math.round(seconds / 60));
  if (minutes < 60) return `${minutes} min`;
  const rest = minutes % 60;
  return rest ? `${Math.floor(minutes / 60)} h ${rest} min` : `${minutes / 60} h`;
}

export const onNow = (item) => item.start * 1000 <= Date.now();

export function when(item) {
  if (!onNow(item)) return clock(item.start);
  return `${duration(item.stop - Date.now() / 1000)} left`;
}

export function progress(item) {
  if (!onNow(item)) return null;
  const done = (Date.now() / 1000 - item.start) / (item.stop - item.start);
  const bar = el("span");
  bar.style.width = `${Math.min(100, done * 100)}%`;
  return el("div", { class: "progress", "aria-hidden": "true" }, bar);
}

/* The programme's picture, then the channel's logo, then its initial. */
export function picture(item) {
  const box = el("div", { class: "picture", "aria-hidden": "true" });
  const sources = [item.image, item.channel.logo].filter(Boolean);
  const next = () => {
    const src = sources.shift();
    if (!src) return box.replaceChildren(item.title[0]);
    const image = el("img", { alt: "", loading: "lazy", referrerpolicy: "no-referrer", onerror: next });
    image.classList.toggle("logo", src === item.channel.logo);
    image.src = src;
    box.replaceChildren(image);
  };
  next();
  return box;
}

export function episode(item) {
  return [item.episode, item.subtitle !== item.title && item.subtitle].filter(Boolean).join(" · ");
}
