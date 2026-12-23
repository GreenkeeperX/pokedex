/* Pokédex-Oberfläche, Teil 2 von 10: Kopf, Reiter, Adresse, Spielwahl, Favoriten, Filter.
   Die Teile lädt index.html der Reihe nach; sie teilen sich die globalen Namen (docs/oberflaeche.md). */
"use strict";
/* ------------------------------------------------------------------ Kopf, Reiter, Adresse */
// „vor 3 Tagen“ zu einer ISO-Zeit
function ago(iso) {
  const d = (Date.now() - new Date(iso)) / 60000;
  if (!(d >= 0)) return "";
  if (d < 2) return "gerade eben";
  if (d < 60) return `vor ${Math.round(d)} Minuten`;
  if (d < 60 * 36) return `vor ${Math.round(d / 60)} Stunden`;
  return `vor ${Math.round(d / 1440)} Tagen`;
}
/* Spielauswahl nach Generation gruppiert (neueste oben); die Gruppen machen die lange Liste überschaubar */
const erschienen = (g) => PROFIL(g.kennung).erschienen || "";
// verbunden: nur Spiele, die mit anderen Spielen verbunden sind (Ziele beim Übertragen; 0.99.35: ohne Pokopia)
function gameOptions(skip = null, all = true, verbunden = false) {
  const gs = (S.meta?.spiele || []).filter((g) => g.kennung !== skip && !(verbunden && PROFIL(g.kennung).home === "nein")), groups = [], home = gs.filter((g) => g.home);
  const abl = gs.filter((g) => !g.home && PROFIL(g.kennung).ableger)   // Entscheidung 08.12.2026: GO, Champions, Pokopia für sich
    .sort((a, b) => erschienen(b).localeCompare(erschienen(a)));   // 0.99.37: neueste oben
  gs.filter((g) => !g.home && !PROFIL(g.kennung).ableger).forEach((g) => { if (!groups.length || groups.at(-1)[0] !== g.gen) groups.push([g.gen, []]); groups.at(-1)[1].push(g); });
  return (all ? `<option value="">Alle Spiele (neueste Werte)</option>` : "")
    + (home.length ? `<optgroup label="Sammlung">${home.map((g) => `<option value="${esc(g.kennung)}">${esc(g.name)}</option>`).join("")}</optgroup>` : "")
    + (abl.length ? `<optgroup label="Ableger">${abl.map((g) => `<option value="${esc(g.kennung)}">${esc(g.name)}</option>`).join("")}</optgroup>` : "")
    + groups.map(([gen, xs]) => `<optgroup label="Generation ${gen}">`
    + xs.map((g) => `<option value="${esc(g.kennung)}">${esc(g.name)}</option>`).join("") + `</optgroup>`).join("");
}
function header() {
  drawAktionen();
  const gs = S.meta?.spiele || [];
  const opts = gameOptions();
  $$("select.gamesel").forEach((sel) => { sel.innerHTML = opts; sel.value = gs.some((g) => g.kennung === S.game) ? S.game : ""; });
  metaZeile();
  version();
  renderTheme();
  // 0.56: läuft ein Abgleich, fragt die Seite alle 5 Sekunden nach, in jedem Reiter; sonst blieb „Abgleich läuft“ bis zum Neuladen stehen
  if (S.meta?.abgleich?.running && !syncT) syncT = setTimeout(syncPoll, 5000);
}
/* 0.99.63: Kopfzeile mit Zahlen und Stand. Während eines Abgleichs nur dessen Schritt (die festen Zahlen fallen weg, sonst
   bricht die Zeile um und alles springt); eine Zeile, zu Langes endet mit „…“ (Tooltip zeigt alles) */
function metaZeile() {
  const a = S.meta?.abgleich || {}, last = a.finished || a.started, gs = S.meta?.spiele || [];
  const stale = last && Date.now() - new Date(last) > 2 * (S.meta?.einstellungen?.tage || 7) * 86400000;
  const lauf = `Abgleich läuft${a.step ? ": " + a.step : ""}${a.total ? ` (${a.done}/${a.total})` : ""}`;
  const el = $("#meta");
  el.innerHTML = !S.meta?.has_data ? (a.running ? "Erster Abgleich läuft …" : "Noch keine Daten")
    : a.running ? `<span>${esc(lauf)}</span>`
    : `${S.meta.formen} Pokémon und Formen · ${S.meta.attacken} Attacken · ${gs.filter((g) => !g.home).length} Spiele`
      + (last ? ` · <span class="${stale ? "stale" : ""}" title="${esc(new Date(last).toLocaleString("de-DE"))}">Stand ${esc(ago(last))}</span>` : "");
  el.title = a.running ? lauf : "";
}
let syncT = 0;
/* 0.58.0: fragt den schlanken Stand ab (/api/stand, wenige hundert Byte) statt der ganzen Grunddaten. Solange der Lauf
   läuft, nur die Kopfzeile; meldet der Server das Ende, gilt das sofort (die Meldung „Abgleich läuft“ verschwindet auch
   dann, wenn das Nachladen der Grunddaten scheitert), danach einmal /api/meta für Zahlen, Spiele und neue Daten */
async function syncPoll() {
  syncT = 0;
  let s;
  try { s = await api("/api/stand"); } catch (x) { s = null; }
  if (!s) { if (!syncT) syncT = setTimeout(syncPoll, 15000); return; }
  if (LOADED_VER && s.version && s.version !== LOADED_VER) { location.reload(); return; }
  if (!S.meta) return;
  const fresh = !S.meta.has_data && s.has_data;
  S.meta.abgleich = s.abgleich;
  // 0.99.63: während des Laufs nur die Zeile selbst; header() baute alle 5 s auch Spielauswahl, Hinweise und Knöpfe neu
  if (s.abgleich.running && !fresh) { metaZeile(); if (!syncT) syncT = setTimeout(syncPoll, 5000); return; }
  S.meta.has_data = s.has_data;
  header();
  try {
    const m = await api("/api/meta");
    S.meta = m; Zugang.setze(m.zugang); Bereich.setze(m.bereich);
    S.types = Object.fromEntries((m.typen || []).map((t) => [t.id, t.name]));
    header();
  } catch (x) { hinweis(`Grunddaten nach dem Abgleich nicht geladen (${x.message}). Die Seite neu laden holt sie.`); }
  if (fresh || !S.meta.has_data) route();
}
/* Hell, dunkel oder wie das Gerät: runder Knopf mit Menü, wie im VR-Navigator */
const THEMES = [
  ["system", SVG(`<circle cx="8" cy="8" r="6"/><path d="M8 2a6 6 0 0 1 0 12z" fill="currentColor"/>`), "System", "wie dein Gerät"],
  ["light", SVG(`<circle cx="8" cy="8" r="3"/><path d="M8 1v1.5M8 13.5V15M1 8h1.5M13.5 8H15M3 3l1 1M12 12l1 1M3 13l1-1M12 4l1-1"/>`), "Hell", ""],
  ["dark", SVG(`<path d="M13.5 10A6 6 0 0 1 6 2.5a6 6 0 1 0 7.5 7.5z"/>`), "Dunkel", ""]];
function themeNow() { const t = document.documentElement.dataset.theme; return t === "light" || t === "dark" ? t : "system"; }
/* Farbwahl in den Einstellungen eines Gasts: dieselben drei Knöpfe wie im Menü, der gewählte ist markiert */
const themeWahl = () => `<div class="seg" id="thmWahl">${THEMES.map(([k, ic, l]) => `<button type="button" aria-pressed="${k === themeNow()}" class="${k === themeNow() ? "on" : ""}" data-act="thmset" data-v="${k}">${ic} ${l}</button>`).join("")}</div>`;
const themeName = () => THEMES.find((x) => x[0] === themeNow())[2];
function renderTheme() {
  const cur = THEMES.find((x) => x[0] === themeNow()), b = $("#thmBtn");
  b.innerHTML = cur[1];
  b.title = `Ansicht: ${cur[2]}${cur[3] ? ` (${cur[3]})` : ""}. Klick zum Ändern`;
  b.setAttribute("aria-label", b.title);
  $("#thmMenu").innerHTML = THEMES.map(([k, ic, l, h]) => `<button role="menuitemradio" aria-checked="${k === cur[0]}" class="${k === cur[0] ? "on" : ""}" data-act="thmset" data-v="${k}"><span class="ic">${ic}</span>${l}${h ? ` <span class="hint">${h}</span>` : ""}</button>`).join("");
}
function themeMenu(open) { $("#thmMenu").hidden = !open; $("#thmBtn").setAttribute("aria-expanded", open); }
function setTheme(k) {
  if (k === "system") delete document.documentElement.dataset.theme; else document.documentElement.dataset.theme = k;
  try { if (k === "system") localStorage.removeItem("px.theme"); else localStorage.setItem("px.theme", k); } catch (x) { /* privates Fenster */ }
  renderTheme(); themeMenu(false);
  if ($("#thmWahl")) { $("#thmWahl").outerHTML = themeWahl(); $("#thmName").textContent = themeName(); }
}
document.addEventListener("click", (e) => { if (!e.target.closest(".thm")) themeMenu(false); });
/* Kopfzeile und Team-Leiste: nach gut 300 px abwärts gleiten beide sanft weg (die Leiste klappt nur auf ihre Kopfzeile
   zu), ein kurzes Stück aufwärts holt sie zurück; wie im VR-Navigator */
(function () {
  let lastY = scrollY, turn = scrollY, dir = 0, hidden = false;
  const set = (hid) => {
    hidden = hid;
    const el = $("#stick");
    el.classList.toggle("hid", hid);
    document.documentElement.style.setProperty("--stick", hid ? "0px" : el.offsetHeight + "px");
    $("#dock")?.classList.toggle("fold", hid || MAPFOLD);
  };
  addEventListener("scroll", () => {
    const y = scrollY;
    if (Math.abs(y - lastY) < 8 && y > 60) return;
    const d = Math.sign(y - lastY);
    if (d !== dir) { dir = d; turn = lastY; }
    if (dir > 0 && !hidden && y > 300 && y - turn > 300 && $("#thmMenu").hidden && !document.body.classList.contains("dragging")) requestAnimationFrame(() => set(true));
    else if (dir < 0 && hidden && (turn - y > 40 || y < 60)) requestAnimationFrame(() => set(false));
    lastY = y;
  }, {passive: true});
  addEventListener("resize", () => set(hidden));
  set(false);
  window.unfold = () => hidden && set(false);
})();
/* Version in der Kopfzeile; nach einem Update einmal ein Hinweis, was neu ist. Wer das Tool zum
   ersten Mal öffnet, bekommt keinen Hinweis, nur die Version. */
function version() {
  const v = S.meta?.version;
  if (!v) return;
  let seen = null;
  try { seen = localStorage.getItem("px.version"); if (seen === null) localStorage.setItem("px.version", seen = v); } catch (x) { seen = v; }
  const neu = seen !== v;
  const b = $("#ver");
  b.hidden = false; b.textContent = "v" + v; b.classList.toggle("frisch", neu);
  const box = $("#neu");
  if (!neu) { box.innerHTML = ""; return; }
  // 0.58.0: die Punkte dieser Version kommen bei Bedarf (/api/neuigkeiten?version=…), nicht mehr mit jeder Abfrage der Grunddaten
  const cur = S.neuCur && S.neuCur[0] === v ? S.neuCur : null;
  box.innerHTML = `<div class="note neu"><b>Neu in Version ${esc(v)}</b>${cur ? `<ul>${cur[2].map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}
    ${S.neuErr ? `<div class="hint">Die Punkte dieser Version ließen sich nicht laden (${esc(S.neuErr)}).</div>` : ""}
    <button data-act="neu">Alle Versionen</button> <button class="primary" data-act="neuok">Verstanden</button></div>`;
  if (!cur && !S.neuErr && !S.neuLoad) {
    S.neuLoad = true;
    api("/api/neuigkeiten?version=" + encodeURIComponent(v)).then((d) => { S.neuCur = d[0] || [v, "", []]; }, (x) => { S.neuErr = x.message; })
      .finally(() => { S.neuLoad = false; version(); });
  }
}
async function versionsDialog() {
  let all, err = "";
  try { all = S.neuAll || (S.neuAll = await api("/api/neuigkeiten")); } catch (x) { all = []; err = x.message; }
  let d = $("#vdlg");
  if (!d) {
    d = document.createElement("dialog"); d.id = "vdlg"; document.body.append(d);
    // Klick neben den Dialog (auf den abgedunkelten Rand) schließt ihn
    d.addEventListener("click", (e) => { if (e.target === d) d.close(); });
  }
  d.innerHTML = `<div class="dh"><h2>Was ist neu?</h2><form method="dialog"><button class="x" aria-label="Schließen" title="Schließen">✕</button></form></div><div class="db">`
    + (err ? `<div class="note stop">Die Versionsgeschichte ließ sich nicht laden: ${esc(err)}</div>` : "")
    + all.map(([v, datum, punkte]) =>
      `<h3>Version ${esc(v)} <span class="hint">${esc(datum)}</span></h3><ul>${punkte.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>`).join("") + `</div>`;
  d.showModal();
}
function nav(tab) {
  $("#nav").innerHTML = TABS.map(([k, n]) => k === "karte" && BATTLE() ? ["kampf", "Kampf"] : k === "karte" && GO() ? ["aktuell", "Aktuell"] : [k, n])
    .filter(([k]) => !(k === "karte" && SAMMLUNG()))       // 0.99.11: HOME hat keine Karte
    // 0.99.63: in Pokopia heißt der Team-Reiter „Dorf“ (Wunsch User), an seinem Platz
    .map(([k, n]) => k === "team" && PROFIL().dorf ? [k, "Dorf"] : [k, n])
    .flatMap((x) => x[0] === "karte" && RAIDS() ? [x, ["raids", "Raids"]] : x[0] === "karte" && REQ_GAME() ? [x, ["auftraege", "Aufträge"]] : [x])
    // 0.99.35: ohne Team (Pokopia) bleibt der Reiter an seinem Platz, ausgegraut, damit nichts verrutscht
    .map(([k, n]) => k === "team" && PROFIL().team === false && !PROFIL().dorf ? `<a class="aus" aria-disabled="true" data-tip="In ${esc(gameName())} gibt es keine Kämpfe und kein Team">${n}</a>`
      : `<a href="#${k === "home" && store.get("homeAnsicht", "") === "planer" ? "home/planer" : k}" class="${k === tab || k === reiterVon(tab) ? "on" : ""}">${n}</a>`).join("");
}
// Auf einer Unterseite bleibt der Reiter markiert, von dem man kam (ohne Herkunft: Fortschritt bei HOME, sonst die Liste)
function reiterVon(tab) {
  if (!istUnterseite(tab)) return "";
  return herkunftName(HERKUNFT) ? (HERKUNFT.slice(1) || "pokemon").split("/")[0] : tab === "fortschritt" ? "home" : "pokemon";
}
// Zweiter Klick auf den offenen Reiter: nach oben
document.addEventListener("click", (e) => {
  const a = e.target.closest("#nav a");
  if (a && a.getAttribute("href") === (location.hash || "#pokemon")) { e.preventDefault(); window.scrollTo({top: 0, behavior: "smooth"}); }
});
/* Einklappbare Boxen: <h2 data-fold="schlüssel"> klappt die Box zu, <div class="fsec"><h3 data-fold> nur den Abschnitt.
   Der Zustand steht im Browser; neue Überschriften bekommen ihn, sobald sie im Bild sind */
const foldBox = (h) => h.closest(".fsec, .box") || h.parentElement;
function applyFolds(root = main) {
  $$("[data-fold]:not([data-fi])", root).forEach((h) => {
    h.dataset.fi = "1";
    if (!h.dataset.tip) h.title = "Klick: ein- oder ausklappen";
    foldBox(h).classList.toggle("zu", !!store.get("zu:" + h.dataset.fold, false));
  });
}
new MutationObserver(() => { applyFolds(); klappSync(); }).observe(main, {childList: true, subtree: true});
document.addEventListener("click", (e) => {
  const h = e.target.closest("[data-fold]");
  if (!h || e.target.closest("a, button, input, select, label")) return;
  const zu = !foldBox(h).classList.contains("zu");
  foldBox(h).classList.toggle("zu", zu);
  store.set("zu:" + h.dataset.fold, zu);
  klappSync();
});
/* 0.99.92: „alle aufklappen“ und „alle zuklappen“ als zwei Symbole wie im VR-Navigator und im eShop-Kompass (dort foldIcons):
   Pfeile auseinander öffnen, Pfeile zueinander schließen. menge ist ein Selektor für alles, was sie klappen: Kästen mit
   data-fold oder details. Ohne eigene Knopf-Attribute (attr) klappen sie selbst (data-klapp); mit attr behält der Teil
   seinen Klick (Karte, Living-Dex-Planer). Ein Symbol ist grau, wenn es nichts ändern würde (klappSync) */
const KLAPP_SVG = (d) => `<svg viewBox="0 0 16 16" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${d}"/></svg>`;
const KLAPP_AUF = KLAPP_SVG("M5 5.5 8 2.5l3 3M5 10.5l3 3 3-3M3 8h10"), KLAPP_ZU = KLAPP_SVG("M5 2.5l3 3 3-3M5 13.5l3-3 3 3M3 8h10");
const klappSymbole = (menge, o = {}) => {
  const attr = o.attr || ((auf) => `data-klapp="${auf ? "auf" : "zu"}"`);
  return `<span class="gfold" role="group" aria-label="Alle auf- oder zuklappen" data-menge="${esc(menge)}">` +
    `<button type="button" ${attr(true)} aria-label="alle aufklappen" data-tip="${esc(o.auf || "Alle aufklappen")}">${KLAPP_AUF}</button>` +
    `<button type="button" ${attr(false)} aria-label="alle zuklappen" data-tip="${esc(o.zu || "Alle zuklappen")}">${KLAPP_ZU}</button></span>`;
};
const klappOffen = (x) => x.matches("details") ? x.open : !foldBox(x).classList.contains("zu");
function klappSync() {
  $$(".gfold[data-menge]").forEach((g) => {
    const st = $$(g.dataset.menge).map(klappOffen), [a, z] = g.querySelectorAll("button");
    a.disabled = !st.length || st.every(Boolean);
    z.disabled = !st.length || !st.some(Boolean);
  });
}
document.addEventListener("toggle", (e) => { if (e.target.matches?.("details")) klappSync(); }, true);
document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-klapp]");
  if (!b) return;
  e.preventDefault();
  const auf = b.dataset.klapp === "auf";
  for (const x of $$(b.closest(".gfold").dataset.menge)) {
    if (x.matches("details")) x.open = auf;
    else { foldBox(x).classList.toggle("zu", !auf); store.set("zu:" + x.dataset.fold, !auf); }
  }
  klappSync();
});
let RID = 0;                // jede neue Adresse zählt hoch; ältere Antworten schreiben dann nichts mehr
let HERE = "", FROM = "";   // aktuelle und vorige Adresse, für „Zurück“ auf der Detailseite
/* 0.94.0: Unterseiten rund um die Sammlung (Fortschritt, Was fehlt, Tauschliste, Sammelobjekte, Shiny-Jagd, Nuzlocke) haben
   eine gemeinsame Leiste: links „← Herkunft“, die Seite, von der man in diese Gruppe kam (bleibt beim Wechsel zwischen den
   Unterseiten und nach einer Detailseite stehen, im Tab gemerkt), daneben alle Unterseiten. Der Reiter der Herkunft bleibt markiert. */
const UNTERSEITEN = [["fortschritt", "Fortschritt", "Wie viel du je Spiel, Generation und Typ schon hast"],
  ["fehlt", "Was fehlt mir noch?", "Welche Pokémon des Spiel-Dex dir noch fehlen und wie du sie bekommst"],
  ["tausch", "Tauschliste", "Was du nur über einen Tauschpartner bekommst, und was du bieten kannst"],
  ["sammeln", "Sammelobjekte", "Sammelobjekte aller Karten des Spiels mit deinem Fortschritt"],
  ["jagd", "Shiny-Jagd", "Zähler für Shiny-Jagden mit Quote je Methode"],
  ["nuzlocke", "Nuzlocke", "Nuzlocke-Lauf: erste Begegnung je Gebiet, Team, Box, Friedhof und Levelgrenze"]];
const istUnterseite = (tab) => UNTERSEITEN.some(([k]) => k === tab);
let HERKUNFT = sessionStorage.getItem("px.herkunft") || "";
function herkunftMerken(tab) {
  if (!istUnterseite(tab)) return;
  const [vt, va] = (FROM.slice(1) || "").split("/");
  if (!FROM || istUnterseite(vt) || (vt === "pokemon" && va)) return;   // innerhalb der Gruppe, nach Detailseite, nach Neuladen
  HERKUNFT = FROM;
  sessionStorage.setItem("px.herkunft", HERKUNFT);
}
function herkunftName(h) {
  const [t, a] = (h.slice(1) || "pokemon").split("/");
  return {pokemon: "Liste", team: PROFIL().dorf ? "Dorf" : "Team", attacken: "Attacken", typen: "Typen", items: "Items", karte: "Karte", raids: "Raids",
    auftraege: "Aufträge", kampf: "Kampf", einstellungen: "Einstellungen", home: a === "planer" ? "Living-Dex-Planer" : "HOME-Boxen"}[t] || "";
}
function unterseiten(aktiv) {
  const h = herkunftName(HERKUNFT) ? HERKUNFT : "#pokemon";
  return `<nav class="bar unterseiten" aria-label="Sammlung"><a class="btn small" href="${esc(h)}" data-tip="Zurück zur Seite, von der du hierher kamst">← ${esc(herkunftName(h))}</a>
    <span class="usep"></span>${UNTERSEITEN.map(([k, n, tip]) => `<a class="btn small${k === aktiv ? " on" : ""}" href="#${k}" data-tip="${esc(tip)}"${k === aktiv ? ' aria-current="page"' : ""}>${esc(n)}</a>`).join("")}</nav>`;
}
let VIEW = "";              // welche Ansicht gerade steht (Reiter, Detailseite, Kartenart)
let busyT = 0;
let ONMAP = false, MAPFOLD = false;   // Karte offen; Team-Leiste dort eingeklappt (bis man sie aufklappt)
async function route() {
  RID++;
  clearNotes();
  clearTimeout(cardTimer); clearTimeout(tipTimer);
  tip.hidden = card.hidden = true;
  if (location.hash !== HERE) { FROM = HERE; HERE = location.hash; }
  const [tab, arg, arg2] = (location.hash.slice(1) || "pokemon").split("/");
  herkunftMerken(tab);
  if (tab === "home") store.set("homeAnsicht", arg === "planer" ? "planer" : "");
  nav(tab);
  // 0.56.2: auf der Karte klappt die Team-Leiste auf ihre Kopfzeile zu; woanders gilt wieder, was vorher galt
  if ((tab === "karte") !== ONMAP) { ONMAP = tab === "karte"; MAPFOLD = ONMAP; $("#dock")?.classList.toggle("fold", MAPFOLD || $("#stick").classList.contains("hid")); }
  const rid = RID;
  if (tab === "karte" && BATTLE()) { location.replace("#kampf"); return; }
  if (tab === "karte" && GO()) { location.replace("#aktuell"); return; }
  if (tab === "karte" && SAMMLUNG()) { location.replace("#home"); return; }      // GO hat keine Karten: was gerade läuft
  if (tab === "team" && PROFIL().team === false && !PROFIL().dorf) { location.replace("#pokemon"); return; }   // 0.99.35: Spiel ohne Team (Pokopia: Dorf, 0.99.43)
  if (tab === "aktuell" && !GO()) { location.replace("#karte"); return; }
  if (tab === "kampf" && !BATTLE()) { location.replace("#karte"); return; }   // Spielwechsel: Kampf gibt es nur im Kampfspiel (Champions)
  if (tab === "raids" && !RAIDS()) { location.replace("#karte"); return; }   // Raids nur mit Tera-Raids (Karmesin/Purpur)
  if (tab === "auftraege" && !REQ_GAME()) { location.replace("#karte"); return; }   // Aufträge nur, wo das Profil welche nennt
  // neue Ansicht: der alte Reiter verschwindet sofort; dieselbe Ansicht mit anderem Inhalt bleibt stehen, oben läuft ein Balken
  const view = tab + (tab === "pokemon" && arg ? "/d" : tab === "home" && arg === "planer" ? "/planer" :
    tab === "karte" ? "/" + (arg === "gebiete" ? "g" : !arg || arg === "mg" ? "mg" : "pla") : "");
  if (view !== VIEW && VIEW) main.innerHTML = `<p class="hint loading">Lädt …</p>`;
  VIEW = view;
  clearTimeout(busyT); busyT = setTimeout(() => { if (rid === RID) document.body.classList.add("busy"); }, 120);
  try {
    if (!S.meta?.has_data && tab !== "einstellungen") return noData();
    await Promise.all([loadChart(), loadFavs(), loadCaught(), REQ_GAME() ? loadReqDone() : null]);
    if (tab === "pokemon" && arg) await detailView(+arg, arg2 === undefined ? null : +arg2);
    else if (tab === "pokemon") await listView();
    else if (tab === "team") await teamView();
    else if (tab === "attacken") await movesView();
    else if (tab === "typen") await chartView();
    else if (tab === "vergleich") await compareView(arg, arg2);
    else if (tab === "initiative") await speedView();
    else if (tab === "kampf") await battleView();
    else if (tab === "raids") await raidsView(arg);
    else if (tab === "aktuell") await goAktuellView();
    else if (tab === "auftraege") await requestsView();
    else if (tab === "items") await itemsView();
    else if (tab === "fehlt") await missingView(arg, arg2);
    else if (tab === "fortschritt") await progressView();
    else if (tab === "home" && arg === "planer") await livingDexView();
    else if (tab === "home") await homeView();
    else if (tab === "jagd") await huntView(arg, arg2);
    else if (tab === "tausch") await tradeView();
    else if (tab === "kette") await chainView(arg, arg2);
    else if (tab === "nuzlocke") await nuzView(arg);
    else if (tab === "sammeln") await collectView();
    else if (tab === "karte" && arg === "gebiete") await areasView(arg2);
    else if (tab === "karte" && (arg === "mg" || !arg)) await mgView(arg2 && decodeURIComponent(arg2), location.hash.split("/")[3]);
    else if (tab === "karte") await mapView(arg, arg2 === undefined ? null : +arg2);
    else if (tab === "einstellungen") await settingsView();
    else location.hash = "pokemon";
  } catch (e) {
    // eine inzwischen überholte Ansicht schreibt keinen Fehler über die neue
    if (rid === RID) main.innerHTML = `<div class="note stop">Fehler: ${esc(e.message)}</div>`;
    else console.warn(e);
  }
  if (rid === RID) { clearTimeout(busyT); document.body.classList.remove("busy"); }
  dock();
}
async function loadFavs(force = false) {
  if (!force && S.favGame === S.game) return;
  S.favs = await api("/api/favoriten?" + qs({spiel: S.game}));
  S.favs.forEach((r) => { ROWS[r.id] = Object.assign(ROWS[r.id] || {}, r); });
  S.favGame = S.game;
}
async function toggleFav(id, on = !isFav(id)) {
  await api("/api/favoriten", {spiel: S.game, id, an: on});
  await loadFavs(true);
  redrawMarks();
  if (location.hash.startsWith("#team")) favBox();
  if (!on) undoToast(`${ROWS[id]?.name || "Pokémon"} ist kein Favorit mehr.`, () => toggleFav(id, true));
}
/* kurze Nachricht unten mit „Rückgängig“ (8 Sekunden); eine neue ersetzt die alte */
let toastT = 0;
function undoToast(text, undo) {
  let el = $("#toast");
  if (!el) { el = document.createElement("div"); el.id = "toast"; el.setAttribute("role", "status"); document.body.appendChild(el); }
  el.innerHTML = `<span>${esc(text)}</span><button class="small" type="button">Rückgängig</button>`;
  el.hidden = false;
  clearTimeout(toastT);
  toastT = setTimeout(() => { el.hidden = true; }, 8000);
  $("button", el).addEventListener("click", () => { el.hidden = true; clearTimeout(toastT); undo(); });
}
async function loadCaught(force = false) {
  if (!force && S.caughtGame === S.game) return;
  const [c, sh, al, lk] = await Promise.all([api("/api/gefangen?" + qs({spiel: S.game})), api("/api/schillernd?" + qs({spiel: S.game})),
    api("/api/alpha?" + qs({spiel: S.game})).catch(teil("Alpha-Pokémon", {ids: [], moeglich: []})),
    api("/api/shinysperre?" + qs({spiel: S.game})).catch(teil("Shiny-Sperren", {tausch: [], nie: [], gen1: false}))]);
  S.caught = new Set(c); S.shiny = new Set(sh); S.alpha = new Set(al.ids); S.alphaOk = new Set(al.moeglich);
  S.shinyLock = new Map([...(lk.tausch || []).map((i) => [i, "tausch"]), ...(lk.nie || []).map((i) => [i, "nie"])]); S.shinyGen1 = !!lk.gen1;
  S.caughtGame = S.game;
}
// 0.51: Shiny-Sperre im Spiel: "nie" (gibt es dort nicht schillernd), "tausch" (nur per Tausch oder Verteilung) oder ""
const shinyLock = (id) => PROFIL().shiny === false ? "nie" : S.shinyLock?.get(id) || (S.shinyGen1 ? "tausch" : "");   // 0.99.39: Spiel ohne Shinys
// Klick am Pokéball: nicht gefangen → gefangen → schillernd → nicht gefangen; „nie“ überspringt schillernd.
// 0.93.0: In der Liste mit „nur schillernde“ schaltet der Ball direkt schillernd; 0.99.11: aus heißt dann nicht gefangen.
const shinyListe = () => PROFIL().shiny !== false && ["schill", "shinyok"].includes(S.filter?.nur) && /^#pokemon\/?$/.test(location.hash || "#pokemon");
async function toggleCaught(id, plain = false) {
  if (shinyListe() && !plain && !BATTLE() && shinyLock(id) !== "nie") {
    if (isShiny(id)) {
      await api("/api/gefangen", {spiel: S.game, id, an: false});
      S.caught.delete(id); S.shiny.delete(id); S.alpha.delete(id);
    } else {
      await api("/api/schillernd", {spiel: S.game, id, an: true});
      S.shiny.add(id); S.caught.add(id);
    }
  } else if (isCaught(id) && !isShiny(id) && !plain && !BATTLE() && shinyLock(id) !== "nie") {
    await api("/api/schillernd", {spiel: S.game, id, an: true});
    S.shiny.add(id);
  } else {
    const on = !isCaught(id);
    await api("/api/gefangen", {spiel: S.game, id, an: on});
    if (on) S.caught.add(id); else { S.caught.delete(id); S.shiny.delete(id); S.alpha.delete(id); }
  }
  redrawMarks();
  if (location.hash.startsWith("#team")) caughtBox();
}
// α: als Alpha gefangen an und aus (setzt auch gefangen)
async function toggleAlpha(id) {
  const on = !isAlpha(id);
  await api("/api/alpha", {spiel: S.game, id, an: on});
  if (on) { S.alpha.add(id); S.caught.add(id); } else S.alpha.delete(id);
  redrawMarks();
  if (location.hash.startsWith("#team")) caughtBox();
}
async function loadChart() {
  if (S.chart && S.chartGame === S.game) return;
  const d = await api("/api/typen?" + qs({spiel: S.game}));
  S.chart = d.tabelle;
  S.chartDoppelt = d.doppelt || null;
  S.chartGen = d.gen;
  S.chartGame = S.game;
}
function setGame(k) {
  S.game = k;
  store.set("game", k);
  header();
  route();
}
function noData() {
  const a = S.meta?.abgleich || {};
  main.innerHTML = `<div class="box"><h2>Noch keine Spieldaten</h2>
    <p>${a.running ? "Der erste Abgleich läuft gerade (PokéAPI und Showdown, einige Minuten). Die Seite lädt neu, sobald er fertig ist."
      : "Der Abgleich holt die Daten von der PokéAPI und von Pokémon Showdown."}</p>
    ${Zugang.gast() ? "" : `<button class="primary" data-act="sync"${a.running ? " disabled" : ""}>Abgleich starten</button>
    <a class="btn" href="#einstellungen">Protokoll ansehen</a>`}</div>`;
  // 0.58.0: kein eigener Zeitgeber mehr; die Kopfzeile fragt den schlanken Stand ab (syncPoll) und lädt neu, sobald Daten da sind
}
let LOADED_VER = null;     // Version, mit der diese Seite geladen wurde
async function refreshMeta() {
  S.favGame = null; S.caughtGame = null;
  S.meta = await api("/api/meta");
  Zugang.setze(S.meta.zugang); Bereich.setze(S.meta.bereich);
  // 0.48.6: Server inzwischen auf neuer Version (Update im Hintergrund): Seite neu laden, sonst bleiben altes CSS und JS
  if (LOADED_VER && S.meta.version && S.meta.version !== LOADED_VER) { location.reload(); return; }
  LOADED_VER = LOADED_VER || S.meta.version;
  S.types = Object.fromEntries((S.meta.typen || []).map((t) => [t.id, t.name]));
  header();
  route();
}

/* Farben der Gebiete in Legenden: Arceus (wie auf den Karten), damit gleiche Gebiete in langen Listen auffallen */
const AREA_COLOR = {"Obsidian-Grasland": "#6cc463", "Rotes Sumpfland": "#e07a5f", "Kobalt-Küstenland": "#5aa2f0",
  "Kraterberg-Hochland": "#c99a5b", "Weißes Frostland": "#9fd3ee", "Jubeldorf": "#e8c35a"};
const areaName = (ort) => AREA_COLOR[ort] ? `<span class="area" style="--ac:${AREA_COLOR[ort]}">${wikiLink(ort)}</span>` : wikiLink(ort);
/* Fundorte: aus den Spieldaten (PKHeX) mit Stellen und Alpha, sonst aus der PokéAPI */
function encHtml(d) {
  const f = d.fundorte;
  if (d.fundquelle === "PKHeX") {
    if (!f.length) return `<p class="hint">Kommt in diesem Spiel nicht frei vor (etwa Geschenk, Entwicklung, Tausch oder fester Ort). <a class="wl" href="${esc(d.wiki)}" target="_blank" rel="noopener noreferrer">PokéWiki</a></p>`;
    const one = (p) => (p.name || "im ganzen Gebiet") + (p.level ? ` (${p.level})` : p.alpha ? ` (Alpha ${p.alpha})` : "");
    const places = (xs) => xs.length <= 6 ? esc(xs.map(one).join(", "))
      : `${esc(xs.slice(0, 4).map(one).join(", "))} <span class="weitere" data-tip="${esc(xs.map(one).join(", "))}">und ${xs.length - 4} weitere</span>`;
    // Spalten nur, wo es Daten gibt: Stellen und Alpha nur in den Legenden-Spielen, Tageszeit und Wetter nur mit Spawn-Tabellen
    const has = (k) => f.some((e) => Array.isArray(e[k]) ? e[k].some((x) => x.name) : e[k]);
    const cols = [[th("Gebiet"), (e) => `<td>${areaName(e.ort)}${e.karte ? ` <a class="maplink" href="#karte/${e.karte}/${d.id}" data-tip="Spawnpunkte auf der Karte">Karte</a>` : ""}</td>`],
      has("stellen") && [th("Stellen"), (e) => `<td>${places(e.stellen)}</td>`],
      [th("Art"), (e) => `<td>${artCell(e.methode)}</td>`],
      has("zeit") && [th("Tageszeit"), (e) => `<td>${e.zeit ? `<span data-tip="${esc(`An ${e.punkte} Spawnpunkt${e.punkte === 1 ? "" : "en"}, Anteil bis ${String(e.chance).replace(".", ",")} %`)}">${esc(e.zeit).replace(/, /g, ",<br>")}</span>` : ""}</td>`],
      has("wetter") && [th("Wetter"), (e) => `<td>${esc(e.wetter)}</td>`],
      [th("Level"), (e) => `<td class="nw" data-s="${parseInt(e.level || e.alpha) || 0}">${esc(e.level || "–")}</td>`],
      has("alpha") && [th("Alpha"), (e) => `<td class="nw" data-s="${parseInt(e.alpha) || 0}">${e.alpha ? `<span class="alpha">${esc(e.alpha)}</span>${e.nur_alpha ? " (immer Alpha)" : ""}` : ""}</td>`]].filter(Boolean);
    return `<div class="scroll"><table class="sort"><thead><tr>${cols.map((c) => c[0]).join("")}</tr></thead><tbody>
      ${f.map((e) => `<tr>${cols.map((c) => c[1](e)).join("")}</tr>`).join("")}</tbody></table></div>
      <p class="hint">Aus den Spieldaten (PKHeX)${has("stellen") ? ". Stellen: wo das Pokémon im Gebiet erscheinen kann, mit Level" : ""}${has("alpha") ? "; Alpha-Pokémon sind höher" : ""}${has("zeit")
        ? ". Tageszeit und Wetter: aus den Spawn-Tabellen (PLA-Live-Map), nur für frei auftauchende Pokémon" : ""}.${RAIDS()
        ? " Level: von–bis über alle Stellen des Gebiets; Tera-Raids, Massenauftreten und feste Pokémon auf der Karte fehlen noch." : ""}</p>`;
  }
  if (f.length) return `<div class="scroll"><table class="sort"><thead><tr>${th("Ort")}${th("Methode")}${th("Level")}${th("Bedingungen")}${th("Edition")}</tr></thead><tbody>
    ${f.map((e) => `<tr><td>${wikiLink(e.ort)}</td><td>${esc(e.methode)}</td><td data-s="${parseInt(e.level) || 0}">${esc(e.level)}</td><td>${esc(e.bedingungen.join(", "))}</td><td>${esc(e.editionen.join(", "))}</td></tr>`).join("")}</tbody></table></div>`;
  return `<p class="hint">${S.game ? "Die PokéAPI kennt hier keine Fundorte" + `. Bis dahin: <a class="wl" href="${esc(d.wiki)}" target="_blank" rel="noopener noreferrer">Fundorte im PokéWiki</a>` : "Wähle oben ein Spiel."}</p>`;
}

const gameAreas = () => (S.meta?.spiele || []).find((g) => g.kennung === S.game)?.gebiete || [];
function areaSelect(f) {
  const gb = gameAreas();
  if (!gb.length) return "";
  return `<label data-tip="Nur Pokémon, die in diesem Gebiet frei vorkommen (aus den Spieldaten, ohne Massenauftreten)">Gebiet <select data-f="gebiet"><option value="">alle</option>${gb.map((g) => `<option${f.gebiet === g ? " selected" : ""}>${esc(g)}</option>`).join("")}</select></label>`;
}
/* ------------------------------------------------------------------ Filter (Liste und Team) */
/* 0.99.86: Knopf „Filter“ der Pokémon-Liste wie in VR-Navigator und eShopKompass. Typ-Art, und/oder und Formen stehen offen in
   der Suchzeile, Typ-Knöpfe und Häkchen darunter; ab 0.99.87 die Häkchen wieder in einer Zeile mit Treffern und Links wie vor
   0.99.86 (sonst bekam „Basiswerte ab“ beim Umbruch eine eigene Zeile); zugeklappt bleiben Suche, Sortierung und „Zurücksetzen“. Am Handy (bis 760 px)
   zu, am PC offen, eine abweichende Wahl merkt sich das Gerät (px.pfold). Regler-Symbol, kein Pfeil, nie gefüllt; offen Rahmen
   und Symbol leicht rot (Markenfarbe). Die Zahl zählt die wirkenden Filter ohne Suche und Sortierung. */
const PF_NARROW = "(max-width:760px)";
const PF_ICON = `<svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" aria-hidden="true"><path d="M2 4.5h7M13 4.5h1M2 11.5h2M8 11.5h6"/><circle cx="11" cy="4.5" r="1.8"/><circle cx="6" cy="11.5" r="1.8"/></svg>`;
// 0.99.90: auch für die Attacken (Schlüssel „mfold“, eigener Stand je Ansicht)
const pfOpen = (k = "pfold") => { const v = store.get(k, null); return v === null ? !matchMedia(PF_NARROW).matches : v; };
function pfCount(f) {
  const kf = PROFIL().kaempfe !== false;
  return Object.keys(f.typen).length + (f.formen && f.formen !== "relevant" ? 1 : 0) + (f.endstufe ? 1 : 0) + (f.ohne_leg ? 1 : 0)
    + (kf && f.kampf ? 1 : 0) + (f.gen ? 1 : 0) + (f.nur ? 1 : 0) + (f.gebiet ? 1 : 0) + (f.spezial ? 1 : 0) + (kf && +f.min ? 1 : 0) + (f.grau ? 1 : 0);
}
const pfKnopf = (n, open, act = "pfold") =>
  `<button class="pfbtn" data-act="${act}" aria-expanded="${open}" data-tip="${open ? "Filter einklappen" : "Filter zeigen"}">${PF_ICON}Filter<span class="cnt"${n ? "" : " hidden"}>${n}</span></button>`;
const pfBtn = (f, open) => pfKnopf(pfCount(f), open);
function filterBar(f, id, opts = {}) {
  // 0.99.39: Spiel ohne Kämpfe (Pokopia): kein „stark gegen“, keine Kampfformen, keine Basiswerte; ohne Shinys keine Shiny-Filter;
  // mit Spezialitäten ein Filter danach (Spielprofil kaempfe, shiny, spezialitaeten)
  const kf = PROFIL().kaempfe !== false, sh = PROFIL().shiny !== false, spz = PROFIL().spezialitaeten ? S.meta?.spezial || [] : [];
  const bub = Object.entries(S.types).map(([t, n]) => {
    const st = f.typen[t] || 0;
    return `<button class="tb t t${t}${st === 1 ? " in" : st === -1 ? " out" : ""}" data-fb="${id}" data-t="${t}" aria-pressed="${st === 1}">${esc(n)}</button>`;
  }).join("") + `<span class="hint bhint">Klick: gewählt · nochmal: ausgeschlossen (rot) · nochmal: egal</span>`;
  const fold = id === "lf", open = fold ? pfOpen() : true;
  const sfeld = opts.search === false ? "" : `<span class="sfeld grow"><input data-f="q" type="search" placeholder="Name oder Nummer" value="${esc(f.q)}"><button type="button" class="sx" aria-label="Suche leeren" data-tip="Suche leeren">×</button></span>`;
  const sortSel = opts.sort === false ? "" : `<select data-f="sort"><option value="nr" data-tip="Nummer im Pokédex des Spiels; Spiele mit mehreren Dexen der Reihe nach">Nummer</option><option value="nat">Nationale Nummer</option><option value="name">Name</option>${kf ? `<option value="summe">Basiswerte</option>
        <option value="ang">Angriff</option><option value="spang">Sp.-Angriff</option><option value="init">Initiative</option><option value="kp">KP</option><option value="vert">Verteidigung</option>` : ""}${PROFIL().forschung ? `<option value="forschung" data-tip="Wo bis zum Forschungslevel 10 noch die meisten Punkte offen sind (abgehakte Stufen zählen nicht)">Offene Forschung</option>` : ""}</select>`;
  const reset = `<button data-act="freset" data-fid="${id}">Zurücksetzen</button>`;
  const typArt = `      ${kf ? `<span class="seg" data-tip="${esc("Gewählte Typen: „Typ ist“ = das Pokémon hat den Typ.\n„stark gegen“ = ein eigener Typ trifft ihn sehr effektiv, und seine Attacken treffen das Pokémon höchstens normal (beide eigenen Typen zusammengerechnet). Mit „klar“ nur, wenn sie höchstens ½ treffen.")}">
        <button data-fa="typ" class="${f.art !== "gegen" ? "on" : ""}">Typ ist</button><button data-fa="gegen" class="${f.art === "gegen" ? "on" : ""}">stark gegen</button></span>
      <label class="klar" data-tip="Nur klar stark: trifft sehr effektiv und steckt höchstens ½ ein"${f.art === "gegen" ? "" : " hidden"}><input type="checkbox" data-f="klar"${f.klar ? " checked" : ""}> klar</label>` : ""}
      <span class="seg" data-tip="Mehrere gewählte Typen: „und“ = alle zugleich, „oder“ = einer davon reicht">
        <button data-fm="und" class="${f.modus === "und" ? "on" : ""}">und</button><button data-fm="oder" class="${f.modus === "oder" ? "on" : ""}">oder</button></span>
      <select data-f="formen" data-tip="${esc(FORMEN_TIP)}"><option value="relevant">Formen mit eigenen Werten</option><option value="standard">nur Standardform</option><option value="alle">alle Formen</option></select>`;
  return `<div class="filters" id="${id}">
    ${fold ? `<div class="bar">${sfeld}<span class="pfin"${open ? "" : " hidden"}>${typArt}</span>${sortSel}${pfBtn(f, open)}${reset}</div><div class="pfold" id="pfold"${open ? "" : " hidden"}>` : `<div class="bar">${sfeld}${typArt}${sortSel}${reset}</div>`}
    <div class="bubbles">${bub}</div>${fold ? "</div>" : ""}
    <div class="bar">${fold ? `<span class="pfin"${open ? "" : " hidden"}>` : ""}
      <label><input type="checkbox" data-f="endstufe"${f.endstufe ? " checked" : ""}> nur Endstufen</label>
      <label><input type="checkbox" data-f="ohne_leg"${f.ohne_leg ? " checked" : ""}> ohne Legendäre</label>
      ${kf ? `<label data-tip="Mega-Entwicklungen und Gigadynamax-Formen gibt es nur im Kampf"><input type="checkbox" data-f="kampf"${f.kampf ? " checked" : ""}> mit Mega und Gigadynamax</label>` : ""}
      <label data-tip="„bis“: Pokémon bis zu dieser Generation; „nur“: nur Pokémon, die in dieser Generation neu kamen"><select data-f="genmodus"><option value="bis">bis</option><option value="nur"${f.genmodus === "nur" ? " selected" : ""}>nur</option></select>
        Gen <select data-f="gen"><option value="">alle</option>${[1, 2, 3, 4, 5, 6, 7, 8, 9].map((g) => `<option${+f.gen === g ? " selected" : ""}>${g}</option>`).join("")}</select></label>
      <label data-tip="Nur deine Favoriten (Stern), deine Sammlung (als gefangen markiert, Pokéball) oder deine schillernden Pokémon im gewählten Spiel. „Als Shiny erhältlich“: alle des Spiels, die es dort selbst schillernd gibt (ohne Shiny-Sperre und ohne „nur per Tausch“; in Generation I gibt es keine); beide Shiny-Ansichten zeigen die schillernden Bilder."><select data-f="nur"><option value="">alle Pokémon</option><option value="fav"${f.nur === "fav" ? " selected" : ""}>nur Favoriten</option><option value="gef"${f.nur === "gef" ? " selected" : ""}>nur aus deiner Sammlung</option>${sh ? `<option value="schill"${f.nur === "schill" ? " selected" : ""}>nur schillernde</option><option value="shinyok"${f.nur === "shinyok" ? " selected" : ""}>als Shiny erhältlich</option>` : ""}</select></label>
      ${areaSelect(f)}
      ${spz.length ? `<label data-tip="Nur Pokémon mit dieser Spezialität (Talent: was sie im Spiel für dich erledigen; Serebii, Namen aus dem PokéWiki)">Spezialität <select data-f="spezial"><option value="">alle</option>${spz.map((x) => `<option value="${esc(x.id)}"${f.spezial === x.id ? " selected" : ""}>${esc(x.name)}</option>`).join("")}</select></label>` : ""}
      ${id === "lf" ? `<label data-tip="Nicht gefangene ausgrauen. Nur Ansicht: Pokémon, die in diesem Spiel nicht als gefangen markiert sind, erscheinen blass (wie fehlende Plätze in den HOME-Boxen). Die Liste bleibt vollständig."><input type="checkbox" data-f="grau"${f.grau ? " checked" : ""}> ausgrauen</label>` : ""}
      ${kf ? `<label>Basiswerte ab <input class="klein" data-f="min" type="number" min="0" max="800" step="10" style="width:80px" value="${esc(f.min)}"></label>` : ""}
      ${fold ? "</span>" : ""}<span class="hint grow" data-cnt="${id}"></span>${id === "lf" ? `${sh ? `<a class="btn small" href="#jagd" data-tip="Zähler für Shiny-Jagden mit Quote je Methode">Shiny-Jagd</a>` : ""}${kf ? `<a class="btn small" href="#nuzlocke" data-tip="Nuzlocke-Lauf: erste Begegnung je Gebiet, Team, Box, Friedhof und Levelgrenze">Nuzlocke</a>` : ""}<a class="btn small" href="#fortschritt" data-tip="Wie viel du je Spiel, Generation und Typ schon hast">Fortschritt</a><a class="btn small" href="#fehlt" data-tip="Welche Pokémon des Spiel-Dex dir noch fehlen und wie du sie bekommst">Was fehlt mir noch?</a>` : ""}</div></div>`;
}
function pfUpd(f, box) { const c = $(".pfbtn .cnt", box); if (c) { const n = pfCount(f); c.textContent = n; c.hidden = !n; } }
function bindFilter(f, id, onChange, save) {
  const box = $("#" + id);
  $('[data-f="formen"]', box).value = f.formen;
  if ($('[data-f="sort"]', box)) $('[data-f="sort"]', box).value = sortOk(f.sort);
  let timer;
  const changed = () => { save(); pfUpd(f, box); clearTimeout(timer); timer = setTimeout(onChange, 180); };
  $$("[data-f]", box).forEach((el) => el.addEventListener(el.type === "search" || el.type === "number" ? "input" : "change", () => {
    f[el.dataset.f] = el.type === "checkbox" ? el.checked : el.value;
    changed();
  }));
  $$("[data-fa]", box).forEach((b) => b.addEventListener("click", () => {
    f.art = b.dataset.fa;
    $$("[data-fa]", box).forEach((x) => x.classList.toggle("on", x === b));
    if ($(".klar", box)) $(".klar", box).hidden = f.art !== "gegen";
    changed();
  }));
  $$("[data-fm]", box).forEach((b) => b.addEventListener("click", () => {
    f.modus = b.dataset.fm;
    $$("[data-fm]", box).forEach((x) => x.classList.toggle("on", x === b));
    changed();
  }));
  $$("[data-fb]", box).forEach((b) => b.addEventListener("click", () => {
    const t = b.dataset.t, st = f.typen[t] || 0, next = st === 0 ? 1 : st === 1 ? -1 : 0;
    if (next) f.typen[t] = next; else delete f.typen[t];
    b.classList.toggle("in", next === 1);
    b.classList.toggle("out", next === -1);
    changed();
  }));
}
/* 0.99.39: Filter, die es im Spiel nicht gibt (Spielprofil), zählen nicht, bleiben aber für andere Spiele gemerkt */
const sortOk = (s) => PROFIL().kaempfe === false && !["nr", "nat", "name"].includes(s) ? "nr" : s;
function filterQuery(f) {
  const kf = PROFIL().kaempfe !== false, gegen = kf && f.art === "gegen";
  const nur = PROFIL().shiny === false && ["schill", "shinyok"].includes(f.nur) ? "" : f.nur || "";
  return {q: f.q, formen: f.formen, sort: sortOk(f.sort), endstufe: f.endstufe ? 1 : "", ohne_leg: f.ohne_leg ? 1 : "", kampf: kf && f.kampf ? 1 : "",
    gen: f.gen, genmodus: f.gen && f.genmodus === "nur" ? "nur" : "", min: kf ? f.min : "", modus: f.modus, nur, gebiet: f.gebiet && gameAreas().includes(f.gebiet) ? f.gebiet : "", klar: gegen && f.klar ? 1 : "",
    spezial: PROFIL().spezialitaeten ? f.spezial || "" : "",
    [gegen ? "gegen" : "typen"]: Object.keys(f.typen).filter((t) => f.typen[t] === 1).join(","),
    ohne: Object.keys(f.typen).filter((t) => f.typen[t] === -1).join(",")};
}

