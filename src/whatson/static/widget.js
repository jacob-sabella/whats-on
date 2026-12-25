import { api, el, episode, picture, progress, when } from "./common.js";

const view = document.getElementById("view");
const limit = Number(new URLSearchParams(location.search).get("limit")) || 6;

function row(item) {
  const detail = [item.channel.name, episode(item)].filter(Boolean).join(" · ");
  return el("li", {}, el("a", { href: "./", target: "_blank", rel: "noopener" },
    picture(item),
    el("span", { class: "body" },
      el("strong", {}, item.title),
      el("span", { class: "episode" }, detail),
      progress(item)),
    el("span", { class: "when" }, when(item))));
}

const message = (text) => el("p", { class: "note" }, el("a", { href: "./", target: "_blank", rel: "noopener" }, text));

async function draw() {
  try {
    const data = await api("picks");
    const items = [...data.now, ...data.now_genres, ...data.later, ...data.later_genres].slice(0, limit);
    if (items.length) view.replaceChildren(el("ul", { class: "rows" }, items.map(row)));
    else if (!data.status.ready) view.replaceChildren(message("No guide right now"));
    else view.replaceChildren(message(data.has_likes ? "Nothing you like is on" : "Pick what you like"));
  } catch {
    view.replaceChildren(message("Can't reach What's On"));
  }
}

setInterval(() => { if (!document.hidden) draw(); }, 60_000);
draw();
