import { api, clock, duration, el, episode, picture, progress, when } from "./common.js";

const view = document.getElementById("view");
const statusLine = document.getElementById("status");
const toast = document.getElementById("toast");
const filters = { q: "", category: "", group: "", now: true };
let toastTimer;
let drawing = 0;

function showStatus(status) {
  let text = "";
  if (!status.ready) text = status.error ?? "Fetching the guide…";
  else if (status.error) {
    const age = duration(Date.now() / 1000 - status.fetched_at);
    text = `${status.error} Showing the copy from ${age} ago.`;
  }
  statusLine.textContent = text;
}

function notify(text, undo) {
  clearTimeout(toastTimer);
  const button = undo && el("button", { type: "button", onclick: () => { toast.hidden = true; undo(); } }, "Undo");
  toast.replaceChildren(...[el("span", {}, text), button].filter(Boolean));
  toast.hidden = false;
  toastTimer = setTimeout(() => { toast.hidden = true; }, 6000);
}

async function setFlag(kind, value, verdict) {
  try {
    await api("flags", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ kind, value, verdict }),
    });
    return true;
  } catch {
    notify("That didn't save. Try again.");
    return false;
  }
}

/* Like and Not for me. Pressing the active one clears it. */
function flagButtons(kind, value, current, changed) {
  const buttons = {};
  const paint = () => {
    for (const [verdict, button] of Object.entries(buttons)) {
      button.setAttribute("aria-pressed", String(current === verdict));
    }
  };
  const apply = async (verdict) => {
    const before = current;
    if (!(await setFlag(kind, value, verdict))) return;
    current = verdict;
    paint();
    changed?.();
    const text = { like: `Liked ${value}`, hide: `Hidden: ${value}` }[verdict] ?? `Cleared ${value}`;
    notify(text, () => apply(before));
  };
  const make = (verdict, symbol, label) => {
    buttons[verdict] = el("button", {
      type: "button", class: `flag ${verdict}`, title: label, "aria-label": `${label}: ${value}`,
      onclick: () => apply(current === verdict ? null : verdict),
    }, symbol);
  };
  make("like", "♥", "Like");
  make("hide", "✕", "Not for me");
  paint();
  return el("div", { class: "flags" }, buttons.like, buttons.hide);
}

function reasons(item) {
  const text = item.why.filter((w) => w.kind !== "title").map((w) => (w.kind === "keyword" ? `“${w.value}”` : w.value));
  return text.length ? el("p", { class: "why" }, `Because you like ${[...new Set(text)].join(", ")}`) : null;
}

function card(item, changed) {
  const { channel } = item;
  const extra = [
    item.also_on.length && `Also on ${item.also_on.slice(0, 2).join(", ")}${item.also_on.length > 2 ? ` and ${item.also_on.length - 2} more` : ""}`,
    item.next_start && `On again at ${clock(item.next_start)}`,
  ].filter(Boolean).join(" · ");
  return el("article", { class: "card" },
    picture(item),
    el("div", { class: "body" },
      el("p", { class: "meta" },
        el("strong", {}, when(item)),
        ` · ${[channel.number, channel.name].filter(Boolean).join(" ")}`),
      el("h3", {}, item.title),
      episode(item) && el("p", { class: "episode" }, episode(item)),
      item.description && el("p", { class: "description" }, item.description),
      reasons(item),
      extra && el("p", { class: "extra" }, extra),
      progress(item),
      el("div", { class: "actions" },
        flagButtons("title", item.title, item.flag, changed),
        channel.watch && el("a", { class: "watch", href: channel.watch, title: "Opens in your video player" }, "Watch"))));
}

function section(title, items, changed) {
  if (!items.length) return null;
  return el("section", {}, el("h2", {}, title),
    el("div", { class: "cards" }, items.map((item) => card(item, changed))));
}

async function home() {
  const data = await api("picks");
  showStatus(data.status);
  if (!data.has_likes) {
    return [el("section", { class: "empty" },
      el("h2", {}, "Tell it what you like"),
      el("p", {}, "Nothing shows up here until you do. Start with a few shows, or pick some genres."),
      el("p", {}, el("a", { class: "button", href: "#browse" }, "Find shows"), " ",
        el("a", { class: "button", href: "#likes" }, "Pick genres")))];
  }
  const sections = [
    section("On now", data.now, draw),
    section("On now in genres you like", data.now_genres, draw),
    section("Later", data.later, draw),
    section("Later in genres you like", data.later_genres, draw),
  ].filter(Boolean);
  if (sections.length || !data.status.ready) return sections;
  return [el("section", { class: "empty" },
    el("h2", {}, "Nothing you like is on"),
    el("p", {}, "Nothing in the next 12 hours matches your likes."),
    el("p", {}, el("a", { class: "button", href: "#browse" }, "Browse everything")))];
}

function picker(label, values, selected, choose) {
  return el("label", {}, label,
    el("select", { onchange: (event) => choose(event.target.value) },
      el("option", { value: "" }, "Any"),
      values.map(({ value }) => el("option", { value, selected: value === selected }, value))));
}

async function browseView() {
  const facets = await api("facets");
  const results = el("div");
  let latest = 0;
  const search = async () => {
    const mine = ++latest;
    try {
      const data = await api(`browse?${new URLSearchParams(filters)}`);
      if (mine !== latest) return;
      showStatus(data.status);
      const shown = data.items.length;
      const count = shown < data.total ? `First ${shown} of ${data.total} titles` : `${shown} title${shown === 1 ? "" : "s"}`;
      results.replaceChildren(el("p", { class: "count" }, count),
        el("div", { class: "cards" }, data.items.map((item) => card(item))));
    } catch {
      if (mine === latest) results.replaceChildren(failure());
    }
  };
  let typing;
  const set = (name) => (value) => { filters[name] = value; search(); };
  const form = el("form", { class: "filters", role: "search", onsubmit: (event) => event.preventDefault() },
    el("label", {}, "Search",
      el("input", { type: "search", value: filters.q, placeholder: "Show or channel", oninput: (event) => {
        clearTimeout(typing);
        typing = setTimeout(set("q"), 200, event.target.value);
      } })),
    picker("Genre", [...facets.category].sort(byValue), filters.category, set("category")),
    facets.group.length > 0 && picker("Channel group", [...facets.group].sort(byValue), filters.group, set("group")),
    el("label", { class: "check" },
      el("input", { type: "checkbox", checked: filters.now, onchange: (event) => set("now")(event.target.checked) }),
      "On now only"));
  await search();
  return [form, results];
}

const byValue = (a, b) => a.value.localeCompare(b.value);

async function likes() {
  const [facets, flags] = await Promise.all([api("facets"), api("flags")]);
  const verdicts = new Map(flags.map((flag) => [`${flag.kind}:${flag.value.toLowerCase()}`, flag.verdict]));
  const row = (kind, value) => el("li", {},
    el("span", {}, value), flagButtons(kind, value, verdicts.get(`${kind}:${value.toLowerCase()}`) ?? null));
  const flagged = (kind) => flags.filter((flag) => flag.kind === kind).map((flag) => flag.value);

  const list = (title, kind, values, note) => {
    const chosen = flagged(kind);
    const seen = new Set(chosen.map((value) => value.toLowerCase()));
    const rows = [...chosen, ...values.filter((value) => !seen.has(value.toLowerCase()))].map((value) => row(kind, value));
    const box = el("ul", { class: "choices" }, rows);
    const filter = rows.length > 24 && el("input", {
      type: "search", placeholder: `Filter ${title.toLowerCase()}`, "aria-label": `Filter ${title.toLowerCase()}`,
      oninput: (event) => {
        const text = event.target.value.toLowerCase();
        for (const item of rows) item.hidden = !item.firstChild.textContent.toLowerCase().includes(text);
      },
    });
    return el("section", {}, el("h2", {}, title), note && el("p", { class: "note" }, note),
      filter, rows.length ? box : el("p", { class: "note" }, "None yet."));
  };

  const keyword = el("input", { type: "text", maxlength: 200, required: true, placeholder: "An actor, a team, a topic", "aria-label": "New keyword" });
  const addKeyword = async (event) => {
    event.preventDefault();
    if (keyword.value.trim() && await setFlag("keyword", keyword.value, "like")) draw();
  };
  const keywords = list("Keywords", "keyword", [], "Whole words, found in titles, episode names and descriptions.");
  keywords.append(el("form", { class: "add", onsubmit: addKeyword }, keyword, el("button", { type: "submit", class: "button" }, "Add")));

  return [
    list("Shows", "title", [], "Use ♥ and ✕ on any show in Browse to add it here."),
    keywords,
    list("Genres", "category", facets.category.map((f) => f.value), "Broad, so these fill a short list of their own. ✕ keeps a genre out completely."),
    facets.group.length > 0 && list("Channel groups", "group", facets.group.map((f) => f.value)),
    list("Channels", "channel", facets.channel.map((f) => f.value), "A liked channel shows what's on it now."),
  ].filter(Boolean);
}

function failure() {
  return el("section", { class: "empty" }, el("h2", {}, "Can't reach What's On"),
    el("p", {}, "Check that it's running."),
    el("p", {}, el("button", { type: "button", class: "button", onclick: draw }, "Try again")));
}

const views = { home, browse: browseView, likes };
const current = () => (location.hash.slice(1) in views ? location.hash.slice(1) : "home");

async function draw() {
  const mine = ++drawing;
  const name = current();
  for (const link of document.querySelectorAll("nav a")) {
    if (link.hash === `#${name}`) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  let content;
  try {
    content = await views[name]();
  } catch {
    content = [failure()];
  }
  if (mine === drawing) view.replaceChildren(...content);
}

window.addEventListener("hashchange", () => { scrollTo(0, 0); draw(); });
setInterval(() => { if (!document.hidden && current() === "home") draw(); }, 60_000);
draw();
