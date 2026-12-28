// Cards over the desktop, whatever window is open: the game froze or the server
// failed (with a box that uploads the log by itself), and a newer release is out
// (with a button that installs it).

import { act, call, esc, icon, toast } from "./core.js";

const GL = { region: "global", viewer: "" };
const LATEST = "https://api.github.com/repos/maplehugs/umamusume_apworld/releases/latest";

const load = (k) => { try { return localStorage.getItem(k); } catch (e) { return null; } };
const save = (k, v) => { try { localStorage.setItem(k, v); } catch (e) { /* storage blocked: hidden until the page reloads */ } };

const box = document.getElementById("notices");
const pageTitle = document.title;
let state = null;                                       // the last answer of archipelago.notices
let latest = null;                                      // {tag, url} of the newest release
let seenProblem = Number(load("apProblemsSeen") || 0);  // hidden with the X, up to this time
let seenVersion = load("apVersionSeen");
let asked = false;                                      // "Check for updates" pressed: show it even when hidden or turned off
let updating = null;                                    // {from, tag, down} while the server updates itself
let last = "";

// "v0.18.7" > "v0.18.6". A checkout ("dev", "v0.18.6-3-gabc") is never called old.
export function newer(latest, mine) {
  const parse = (v) => /^v?(\d+)\.(\d+)\.(\d+)$/.exec(v || "")?.slice(1).map(Number);
  const a = parse(latest), b = parse(mine);
  if (!a || !b) return false;
  const i = a.findIndex((n, k) => n !== b[k]);
  return i >= 0 && a[i] > b[i];
}

const card = (id, title, body, close = true) => `<section class="notice" data-id="${id}" role="status">
  <div class="row"><b>${title}</b><span class="grow"></span>
    ${close ? `<button class="wbtn" data-n="hide" title="Hide">${icon("close")}</button>` : ""}</div>${body}</section>`;

const problems = () => (state?.problems || []).filter((p) => p.time > seenProblem);

function problemCard(list) {
  if (list.every((p) => p.kind === "locked")) return card("problem", "Not unlocked yet", `<div>${esc(list.at(-1).detail)}</div>`);
  const { auto_report: on, unsent } = state;
  return card("problem", list.some((p) => p.kind === "froze") ? "The game froze and had to restart" : "The server ran into a problem",
    `${list.slice(-3).map((p) => `<div class="faint ap-small">${esc(new Date(p.time * 1000).toLocaleTimeString())} ·
      ${esc(p.endpoint)}: ${esc(p.detail)}</div>`).join("")}
    <label class="check"><input type="checkbox" data-n="auto"${on ? " checked" : ""}> <b>Upload error logs automatically</b></label>
    <div class="faint ap-small">${!on ? "Tick it and this log goes to the developer so it can be fixed, and so do the next ones. Your name, account id, room and passwords are taken out first."
      : unsent ? "uma.5maple.com can't be reached now: the log is kept and goes with the next one."
      : "On: the log goes to the developer by itself. Nothing else to do."}</div>`);
}

function updateCard() {
  return card("update", `${esc(latest.tag)} is out`, `<div>You have ${esc(state.version)}. ${state.can_update
    ? "It downloads and installs by itself; your save and settings stay. <b>Close the game first.</b>"
    : "Download it and keep your <code>server/data</code> folder."}</div>
    <div class="row">${state.can_update ? `<button class="btn sm primary" data-n="update">Update now</button>` : ""}
      <a class="btn sm${state.can_update ? "" : " primary"}" href="${esc(latest.url)}" target="_blank" rel="noopener">${state.can_update ? "What's new" : "Download"}</a>
      <span class="grow"></span>${state.update_check ? `<button class="btn sm" data-n="never">Don't ask again</button>` : ""}</div>`);
}

function render() {
  if (!state) return;
  const list = problems();
  const old = latest && newer(latest.tag, state.version) && (asked || (state.update_check && seenVersion !== latest.tag));
  const html = updating ? card("update", `Updating to ${esc(updating.tag)}`,
    `<div>The server closes, downloads about 40 MB and starts again. This page reloads by itself; its window shows the progress.</div>`, false)
    : (list.length ? problemCard(list) : "") + (old ? updateCard() : "");
  document.title = (list.length ? "(!) " : "") + pageTitle;  // the panel is usually behind the game
  if (html !== last) box.innerHTML = last = html;
}

async function refresh() {
  let r;
  try { r = await call("archipelago.notices", {}, GL); } catch (e) {
    if (updating) updating.down = true;
    return;
  }
  state = r;
  if (updating && r.version !== updating.from) return location.reload();
  if (updating?.down) {  // back, with the same version
    updating = null;
    toast("The update didn't go through; nothing was changed. The server's window says why.");
  }
  render();
}

// Asked from the browser, so a slow GitHub never holds up the panel's worker. No answer = no card.
async function askLatest() {
  try {
    const r = await fetch(LATEST);
    if (!r.ok) return false;
    const d = await r.json();
    latest = { tag: d.tag_name, url: d.html_url };
    render();
    return true;
  } catch (e) { return false; }
}

// The Archipelago window's "Check for updates".
export async function checkNow() {
  asked = true;
  if (!await askLatest()) toast("GitHub can't be reached right now");
  else if (!newer(latest.tag, state?.version)) toast(`${state?.version} is the newest version`);
}

box.addEventListener("click", async (e) => {
  const b = e.target.closest("button[data-n]");
  if (!b) return;
  const what = b.dataset.n;
  if (what === "update") {
    const ok = await act(b, "Updating", () => call("_update", {}, GL));
    if (ok) updating = { from: state.version, tag: latest.tag, down: false };
    return render();
  }
  if (what === "never") {
    if (!await act(b, "Saving", () => call("archipelago.update_check", { on: false }, GL), "You can turn it on again in the Archipelago window")) return;
    state.update_check = asked = false;
    return render();
  }
  // Hidden right here, without asking the server: it has to go away even when the server is off.
  if (b.closest(".notice").dataset.id === "update") {
    asked = false;
    save("apVersionSeen", seenVersion = latest.tag);
  } else save("apProblemsSeen", seenProblem = Math.max(...problems().map((p) => p.time)));
  render();
});

box.addEventListener("change", async (e) => {
  if (e.target.dataset.n !== "auto") return;
  const on = e.target.checked;
  await act(e.target, "Uploading the log", () => call("archipelago.auto_report", { on }, GL), on ? "Log uploaded, thank you" : "Error reports are off");
  last = "";
  refresh();
});

export function startNotices() {
  refresh();
  askLatest();
  setInterval(refresh, 4000);
  setInterval(askLatest, 6 * 3600 * 1000);
}
