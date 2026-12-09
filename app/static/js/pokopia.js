/* Pokopia (Spielprofil ditto, 0.99.40; dorf, 0.99.43: Reiter Team als Dorf mit den Habitaten): der Reiter Attacken zeigt, welche Attacken Ditto (die Spielfigur) von welchem
   Pokémon lernt, wo und wie, mit der Marke „gelernt“. Die Liste ist gepflegt (extra/pokopia_ditto.json, mit Quellen);
   die Marke liegt wie die Haken der Aufträge in user.db (gefunden, Karte „ditto“). */
"use strict";
// 0.99.56: Rezept eines Pokopia-Items als kurzer Text (Tooltips): „Herstellen (Werkbank): 1× Bauholz, 2× Stein“, weitere mit „oder“
const pokoRezeptText = (r) => [r, ...(r.oder || [])].map((x) => `<span class="hint">Herstellen${x.ort ? ` (${esc(x.ort)})` : ""}:</span> `
  + x.zutaten.map((z) => `${z.n}× ${esc(z.name)}`).join(", ") + (x.n > 1 ? ` → ${x.n} Stück` : "")).join("<br><span class=\"hint\">oder</span> ");

async function dittoView() {
  nmItems();                                  // 0.99.68: Items für die Hoverkarten im Text vorladen
  const rid = RID, q = store.get("dittoQ", ""), mode = store.get("dittoMode", "alle");
  main.innerHTML = `<div class="box"><div class="bar"><b>Dittos Attacken in</b> <select class="gamesel"></select>
      <input id="dq" class="grow" type="search" placeholder="Suchen: Attacke, Pokémon, Gebiet, Wirkung" value="${esc(q)}">
      <span class="seg">${[["alle", "Alle"], ["offen", "Offen"], ["gelernt", "Gelernt"]].map(([k, n]) => `<button class="${k === mode ? "on" : ""}" data-dmode="${k}">${n}</button>`).join("")}</span>
      <span id="dn" class="hint"></span></div>
    <div id="dlist"><p class="hint">Lädt …</p></div><p class="hint" id="dsrc"></p></div>`;
  header();
  const [d, g] = await Promise.all([api("/api/pokopia/ditto?" + qs({spiel: S.game})).catch(teil("Dittos Attacken", {attacken: [], quellen: []})),
    api("/api/gefunden?" + qs({spiel: S.game, karte: "ditto"})).catch(teil("Gelernte Attacken", {}))]);
  if (rid !== RID) return;
  const gelernt = new Set(g.ditto || []), xs0 = d.attacken || [];
  const haken = (x) => `<span class="a req${gelernt.has(x.id) ? " on" : ""}" data-dl="${esc(x.id)}" data-tip="${gelernt.has(x.id) ? "Gelernt; Klick: noch nicht gelernt" : "Als gelernt markieren"}">${gelernt.has(x.id) ? "✓" : "○"}</span>`;
  const von = (x) => x.form ? `<a href="#pokemon/${x.form}" data-hc="${x.form}">${img(x.form, "sm")}${esc(x.von)}</a>` : esc(x.von);
  const draw = () => {
    const ql = ($("#dq")?.value || "").trim().toLowerCase(), m = store.get("dittoMode", "alle");
    const xs = xs0.filter((x) => (m === "alle" || (m === "gelernt") === gelernt.has(x.id))
      && (!ql || [x.name, x.von, x.gebiet, x.freischaltung, x.wirkung].join(" ").toLowerCase().includes(ql)));
    $("#dn").textContent = `${xs0.filter((x) => gelernt.has(x.id)).length} von ${xs0.length} gelernt`;
    // 0.99.53: Karten statt Tabelle: das Pokémon groß links, rechts Attacke, Gebiet, Weg, Wirkung und Größe
    $("#dlist").innerHTML = !xs0.length ? `<p class="hint">Keine Liste für dieses Spiel.</p>`
      : `<div class="dittogrid">${xs.map((x) => `<section class="hab ditto${gelernt.has(x.id) ? " on" : ""}">
          <div class="dt-mon">${x.form ? `<a href="#pokemon/${x.form}" data-hc="${x.form}">${img(x.form)}</a>` : `<span class="spr"></span>`}<span>${x.form ? `<a href="#pokemon/${x.form}" data-hc="${x.form}">${esc(x.von)}</a>` : esc(x.von)}</span></div>
          <div class="dt-info"><header><span class="hint" data-tip="Reihenfolge im Spiel (nach BisaFans)">${xs0.indexOf(x) + 1}</span> <b>${esc(x.name)}</b>${x.verstaerkbar ? ` <span class="cls" data-tip="Ein gekochtes Gericht verstärkt die Attacke">Gericht</span>` : ""}${x.seit ? ` <span class="cls" data-tip="${esc(x.seit)}">Update</span>` : ""}${haken(x)}</header>
            <dl><dt>Wirkung</dt><dd>${namenHtml(x.wirkung_hl || x.wirkung)}</dd><dt>So lernst du sie</dt><dd>${namenHtml(x.freischaltung_hl || x.freischaltung)}</dd>
            <dt>Gebiet</dt><dd>${esc(x.gebiet)}</dd>${x.groesse ? `<dt data-tip="Wirkbereich; „nach Ausdauer“: so lange die Ausdauer reicht">Größe</dt><dd>${esc(x.groesse)}</dd>` : ""}</dl></div></section>`).join("")
          || `<p class="hint">Nichts gefunden.</p>`}</div>`;
  };
  $("#dsrc").innerHTML = (d.quellen || []).length ? `Quellen: ${d.quellen.map((s) => `<a href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.name)}</a>`).join(", ")}. Texte eigene Kurzfassung.` : "";
  draw();
  $("#dq").addEventListener("input", () => { store.set("dittoQ", $("#dq").value); draw(); });
  main.querySelectorAll("[data-dmode]").forEach((b) => b.addEventListener("click", () => {
    store.set("dittoMode", b.dataset.dmode); main.querySelectorAll("[data-dmode]").forEach((x) => x.classList.toggle("on", x === b)); draw(); }));
  $("#dlist").addEventListener("click", (e) => {
    const el = e.target.closest("[data-dl]");
    if (!el) return;
    const k = el.dataset.dl, an = !gelernt.has(k);
    const setzen = (v) => { if (v) gelernt.add(k); else gelernt.delete(k); draw(); };
    setzen(an);
    api("/api/gefunden", {spiel: S.game, karte: "ditto", objekt: k, an}).catch(ungespeichert(() => setzen(!an)));
  });
}

// 0.99.43: Reiter Team in Pokopia (Spielprofil dorf): das Dorf mit allen Habitaten aus dem PokéWiki. Je Habitat Aufbau (mit
// Item-Bildern), Pokémon mit Häufigkeit, Tageszeit, Wetter und Gebiet; Marke „gebaut“ (gefunden, Karte „habitat“). Gefangene
// Pokémon tragen den Ball wie im Pokémon-Reiter; „Pokémon fehlen“ zeigt Habitate, die noch Ungefangenes bringen.
const HAB_ZEIT = {morgen: "Morgen", mittag: "Mittag", abend: "Abend", nacht: "Nacht"};
const HAB_WETTER = {sonne: "Sonne", "bewölkt": "Wolken", regen: "Regen"};
// 0.99.44: Häufigkeit farbig wie Ampelwerte (häufig grün, selten gelb, extrem selten rot), Erklärung im Tooltip
const HAB_RATE = {"Häufig": ["h", "Häufig: erscheint oft, sobald das Habitat steht"], "Selten": ["s", "Selten: braucht oft etwas Geduld"],
  "Extrem selten": ["x", "Extrem selten: kann lange dauern"]};
// Zahl farbig: alles erreicht grün, etwas erreicht gelb, nichts gedämpft (nur die Zahl, nicht der Text)
const habZahl = (n, von, tip) => `<b class="hz ${n >= von && von ? "voll" : n ? "teil" : "null"}" data-tip="${esc(tip)}">${n}/${von}</b>`;

let dorfMarken = null;       // Zuhörer für neu gesetzte Bälle, je Ansicht einer
// Zeiten und Wetter als kurzer Text; alle Zeiten oder jedes Wetter bleiben weg (keine Einschränkung)
const habWann = (m) => {
  const z = m.zeiten.length && m.zeiten.length < 4 ? m.zeiten.map((k) => HAB_ZEIT[k] || k).join(", ") : "";
  const w = m.wetter.length && m.wetter.length < 3 ? m.wetter.map((k) => HAB_WETTER[k] || k).join(", ") : "";
  return [z, w].filter(Boolean).join(" · ");
};
// 0.99.45: Umschalter Habitate/Bewohner im Dorf; die Wahl bleibt gespeichert
const dorfSicht = () => `<span class="seg">${[["habitate", "Habitate", "Alle Habitate: Aufbau und welche Pokémon sie anlocken"],
  ["bewohner", "Bewohner", "Alle Pokémon: Talente, Umgebung, Lieblingsdinge und ihre Habitate"],
  ["challenges", "Challenges", "PokéLife-Challenges: Aufgabe, Belohnung und ab welchem Umgebungslevel, zum Abhaken"],
  ["wuensche", "Wünsche", "Wünsche der Pokémon je Gebiet: wer was möchte, Aufgabe und Rezept, zum Abhaken (Bulbapedia, englisch)"]].map(([k, n, t]) =>
  `<button class="${store.get("dorfSicht", "habitate") === k ? "on" : ""}" data-dsicht="${k}" data-tip="${t}">${n}</button>`).join("")}</span>`;
const dorfSichtKlick = () => main.querySelectorAll("[data-dsicht]").forEach((b) => b.addEventListener("click", () => {
  store.set("dorfSicht", b.dataset.dsicht); route(); }));
// Umgebung als Farbe der passenden Typfarbe (hell = Elektro, warm = Feuer, kühl = Eis, feucht = Wasser, trocken = Boden, dunkel = Unlicht)
const UMGEBUNG = {"Hell": "t13", "Warm": "t10", "Kühl": "t15", "Feuchte Luft": "t11", "Trockene Luft": "t5", "Dunkel": "t17"};
const umgChip = (u, n) => u ? `<span class="umg ${UMGEBUNG[u] || ""}" data-bumg="${esc(u)}" data-tip="Umgebung, in der es sich wohlfühlt${n ? ` (${n} Pokémon)` : ""}; Klick: alle mit dieser Umgebung">${esc(u)}</span>` : "";

async function dorfView() {
  nmItems();                                  // 0.99.68: Items für die Hoverkarten im Text vorladen
  if (store.get("dorfSicht", "habitate") === "bewohner") return bewohnerView();
  if (store.get("dorfSicht", "habitate") === "challenges") return challengeView();
  if (store.get("dorfSicht", "habitate") === "wuensche") return wunschView();
  const rid = RID, q = store.get("dorfQ", ""), mode = store.get("dorfMode", "alle"), dex = store.get("dorfDex", "");
  main.innerHTML = `<div class="box"><div class="bar"><b>Dorf in</b> <select class="gamesel"></select> ${dorfSicht()}
      <input id="hq" class="grow" type="search" placeholder="Suchen: Habitat, Pokémon, Aufbau, Gebiet" value="${esc(q)}">
      <span class="seg" id="hdex"></span>
      <span class="seg">${[["alle", "Alle"], ["offen", "Nicht gebaut"], ["gebaut", "Gebaut"], ["fehlt", "Pokémon fehlen"]].map(([k, n]) =>
        `<button class="${k === mode ? "on" : ""}" data-hmode="${k}"${k === "fehlt" ? ` data-tip="Habitate mit Pokémon, die du noch nicht gefangen hast (Ball im Pokémon-Reiter)"` : ""}>${n}</button>`).join("")}</span>
      <span id="hn" class="hint"></span></div>
    <div id="hlist"><p class="hint">Lädt …</p></div>
    <p class="hint">Quelle: <a href="https://www.pokewiki.de/Habitate_(Pok%C3%A9mon_Pokopia)" target="_blank" rel="noopener">PokéWiki, Habitate</a> (Aufbau, Pokémon, Tageszeit, Wetter; gebietsexklusive Pokémon sind dort teils unvollständig). Bilder der Habitate und Items lädt der Abgleich von <a href="https://www.serebii.net/pokemonpokopia/habitats.shtml" target="_blank" rel="noopener">Serebii</a>; „Beliebige …“ zeigt ein Beispiel.</p></div>`;
  header();
  // 0.99.53: die Pokémon als Karten wie im Pokémon-Reiter (Zeilen der Liste ohne Filter)
  const [d, g, liste] = await Promise.all([api("/api/pokopia/habitate?" + qs({spiel: S.game})).catch(teil("Habitate", {dexe: [], habitate: []})),
    api("/api/gefunden?" + qs({spiel: S.game, karte: "habitat"})).catch(teil("Gebaute Habitate", {})),
    api("/api/pokemon?" + qs({spiel: S.game, limit: 2000})).catch(teil("Pokémon der Habitate", {rows: []}))]);
  if (rid !== RID) return;
  (liste.rows || []).forEach((r) => { ROWS[r.id] = Object.assign(ROWS[r.id] || {}, r); });
  const gebaut = new Set(g.habitat || []), hs0 = d.habitate || [];
  const dexName = Object.fromEntries((d.dexe || []).map((x) => [x.id, x.name]));
  $("#hdex").innerHTML = [{id: "", name: "Alle"}, ...(d.dexe || [])].map((x) => `<button class="${x.id === dex ? "on" : ""}" data-hdex="${x.id}">${esc(x.name)}</button>`).join("");
  const fehlt = (h) => h.pokemon.some((m) => m.form && !isCaught(m.form));
  const mon = (m) => {
    const w = habWann(m), r = HAB_RATE[m.rate] || ["", m.rate];
    const gebiete = m.gebiete.map((x) => `<span class="hab-geb" data-hgeb="${esc(x)}" data-tip="Nur in diesem Gebiet; Klick: alle Habitate mit ${esc(x)}">${esc(x)}</span>`).join(", ");
    const r0 = m.form && ROWS[m.form];
    if (r0?.name) {
      const zusatz = `<span class="s"><span class="cls rate-${r[0]}" data-tip="${esc(r[1])}">${esc(m.rate)}</span>${m.zusatz ? ` <span class="hint" data-tip="Sonderform in Pokopia">(${esc(m.zusatz)})</span>` : ""}</span>`
        + (w || gebiete ? `<span class="s">${w ? `<span data-tip="Erscheint nur zu diesen Zeiten und bei diesem Wetter">${esc(w)}</span>` : ""}${w && gebiete ? " · " : ""}${gebiete ? "nur " + gebiete : ""}</span>` : "");
      return `<li class="habkarte" data-id="${m.form}">${monCard(r0, false, zusatz)}</li>`;
    }
    return `<li data-id="${m.form || ""}">${m.form ? `<a href="#pokemon/${m.form}" data-hc="${m.form}">${img(m.form, "sm")}${esc(m.name)}</a>` : esc(m.name)}${m.zusatz ? ` <span class="hint" data-tip="Sonderform in Pokopia">(${esc(m.zusatz)})</span>` : ""}
      <span class="cls rate-${r[0]}" data-tip="${esc(r[1])}">${esc(m.rate)}</span>${m.form ? acts(m.form) : ""}
      ${w || gebiete ? `<div class="hint">${w ? `<span data-tip="Erscheint nur zu diesen Zeiten und bei diesem Wetter">${esc(w)}</span>` : ""}${w && gebiete ? " · " : ""}${gebiete ? "nur " + gebiete : ""}</div>` : ""}</li>`;
  };
  // 0.99.53: Bausteine als Kacheln mit Bild; „Beliebige …“ zeigt ein Beispiel-Item (extra/pokopia_beispiele.json), ein
  // Baustein mit Talent-Symbol im PokéWiki (Lagerfeuer, Lampen) nennt das Talent, das ihn anzündet oder einschaltet
  const TALENT_ZEICHEN = {"Anzünden": "🔥", "Elektrisieren": "⚡"};
  const baustein = (a) => {
    const name = a.beispiel || a.name, talent = a.talent ? `<br><span class="hint">Braucht ein Pokémon mit dem Talent ${esc(a.talent)}</span>` : "";
    const tip = a.item ? `<b>${esc(a.name)}</b>${a.beispiel ? `<br><span class="hint">Zum Beispiel ${esc(a.beispiel)} (Bild)</span>` : ""}${a.text ? `<br>${esc(a.text)}` : ""}${a.orte ? `<br><span class="hint">Fundorte: ${esc(a.orte)}</span>` : ""}${a.rezept ? `<br>${pokoRezeptText(a.rezept)}` : ""}${talent}<br><span class="hint">Klick: ${esc(name)} im Reiter Items</span>`
      : `<b>${esc(a.name)}</b><br>${/^Beliebig/.test(a.name) ? "Beliebiges Teil dieser Art (Gruppe, kein bestimmtes Item)" : "Kein Item: Gelände oder Aufbau im Spiel"}${talent}`;
    return `<li class="${a.item ? "hab-item" : ""}${a.beispiel ? " bsp" : ""}"${a.item ? ` data-hitem="${esc(name)}"` : ""} data-tip-html="${esc(tip)}">${a.bild ? `<img class="ibild" src="pokopiaitem/${esc(a.item)}" alt="" loading="lazy">` : `<span class="ibild none">${a.item ? "" : "?"}</span>`}<span>${a.n > 1 ? `<b>${a.n}×</b> ` : ""}${esc(a.name)}</span>${a.talent ? `<span class="hab-talent">${TALENT_ZEICHEN[a.talent] || ""}${esc(a.talent)}</span>` : ""}</li>`;
  };
  const draw = () => {
    const ql = ($("#hq")?.value || "").trim().toLowerCase(), m = store.get("dorfMode", "alle"), dx = store.get("dorfDex", "");
    const genau = hs0.some((h) => h.name.toLowerCase() === ql);       // Name eines Habitats (etwa aus den Bewohnern): nur dieses
    const hs = hs0.filter((h) => (!dx || h.dex === dx) && (!genau || h.name.toLowerCase() === ql)
      && (m === "alle" || (m === "gebaut" && gebaut.has(h.id)) || (m === "offen" && !gebaut.has(h.id)) || (m === "fehlt" && fehlt(h)))
      && (!ql || [h.name, h.text, ...h.aufbau.map((a) => a.name), ...h.pokemon.flatMap((x) => [x.name, x.zusatz, ...x.gebiete])].join(" ").toLowerCase().includes(ql)));
    const alle = hs0.filter((h) => !dx || h.dex === dx);
    const mons = [...new Set(alle.flatMap((h) => h.pokemon.map((x) => x.form)).filter(Boolean))];
    $("#hn").innerHTML = `${habZahl(alle.filter((h) => gebaut.has(h.id)).length, alle.length, "Gebaute Habitate")} gebaut · `
      + `${habZahl(mons.filter((x) => isCaught(x)).length, mons.length, "Gefangene Pokémon aus diesen Habitaten")} Pokémon gefangen` + (hs.length < alle.length ? ` · ${hs.length} gezeigt` : "");
    $("#hlist").innerHTML = !hs0.length ? `<p class="hint">Noch keine Habitate: Sie kommen mit dem nächsten Abgleich aus dem PokéWiki.</p>`
      : `<div class="habgrid">${hs.map((h) => `<section class="hab${gebaut.has(h.id) ? " on" : ""}${h.bild ? " mitbild" : ""}">
          ${h.bild ? `<img class="hab-bild" src="pokopiahabitat/${esc(h.id)}" alt="${esc(h.name)}" loading="lazy">` : ""}
          <header><span class="hint" data-tip="Nummer im ${esc(dexName[h.dex] || "")}">${esc(dexName[h.dex] || "")} ${String(h.nr).padStart(3, "0")}</span> <b>${esc(h.name)}</b>
            ${h.pokemon.length ? habZahl(h.pokemon.filter((x) => x.form && isCaught(x.form)).length, h.pokemon.filter((x) => x.form).length, "Pokémon dieses Habitats gefangen") : ""}
            <span class="a req${gebaut.has(h.id) ? " on" : ""}" data-hb="${esc(h.id)}" data-tip="${gebaut.has(h.id) ? "Gebaut; Klick: noch nicht gebaut" : "Als gebaut markieren"}">${gebaut.has(h.id) ? "✓" : "○"}</span></header>
          ${h.text ? `<p class="hint">${namenHtml(h.text_hl || h.text)}</p>` : ""}
          <ul class="hab-aufbau">${h.aufbau.map(baustein).join("")}</ul>
          <ul class="hab-mon">${h.pokemon.map(mon).join("") || `<li class="hint">Pokémon unbekannt</li>`}</ul></section>`).join("")
        || `<p class="hint">Nichts gefunden.</p>`}</div>`;
  };
  draw();
  dorfSichtKlick();
  $("#hq").addEventListener("input", () => { store.set("dorfQ", $("#hq").value); draw(); });
  main.querySelectorAll("[data-hmode]").forEach((b) => b.addEventListener("click", () => {
    store.set("dorfMode", b.dataset.hmode); main.querySelectorAll("[data-hmode]").forEach((x) => x.classList.toggle("on", x === b)); draw(); }));
  $("#hdex").addEventListener("click", (e) => {
    const b = e.target.closest("[data-hdex]");
    if (!b) return;
    store.set("dorfDex", b.dataset.hdex); $$("#hdex button").forEach((x) => x.classList.toggle("on", x === b)); draw();
  });
  // 0.99.44: Gebiet anklicken sucht danach; Baustein anklicken öffnet ihn im Reiter Items; ein Ball neu gesetzt zählt neu
  const suche = (t) => { $("#hq").value = t; store.set("dorfQ", t); draw(); };
  document.removeEventListener("marken", dorfMarken);
  dorfMarken = () => { if (rid === RID) draw(); };
  document.addEventListener("marken", dorfMarken);
  $("#hlist").addEventListener("click", (e) => {
    const geb = e.target.closest("[data-hgeb]"), it = e.target.closest("[data-hitem]");
    if (geb) { e.preventDefault(); suche(geb.dataset.hgeb); return; }
    if (it) { store.set("itemSuche", it.dataset.hitem); location.hash = "#items"; return; }
    const el = e.target.closest("[data-hb]");
    if (!el) return;
    const k = el.dataset.hb, an = !gebaut.has(k);
    const setzen = (v) => { if (v) gebaut.add(k); else gebaut.delete(k); draw(); };
    setzen(an);
    api("/api/gefunden", {spiel: S.game, karte: "habitat", objekt: k, an}).catch(ungespeichert(() => setzen(!an)));
  });
}


// 0.99.45: Bewohner des Dorfs (Reiter Team, Ansicht „Bewohner“): je Pokémon Talente, Umgebung, Lieblingsdinge und Habitate aus
// dem PokéWiki. Talent, Umgebung und Lieblingsding anklicken filtert (noch einmal: Filter weg), ein Habitat führt zur
// Habitat-Ansicht mit diesem Habitat; der Ball hakt ab wie im Pokémon-Reiter.
const BW_DEX = {haupt: ["", "Pokédex"], becken: ["B", "Pokédex des Sprudelbeckens"], event: ["E", "Event-Pokédex"]};

async function bewohnerView() {
  const rid = RID, q = store.get("bwQ", "");
  main.innerHTML = `<div class="box"><div class="bar"><b>Dorf in</b> <select class="gamesel"></select> ${dorfSicht()}
      <input id="bwq" class="grow" type="search" placeholder="Suchen: Pokémon, Talent, Lieblingsding, Habitat, Gebiet" value="${esc(q)}">
      <select id="bwtal" data-tip="Nur Pokémon mit diesem Talent"></select>
      <span class="seg" id="bwumg"></span>
      <span class="seg">${[["alle", "Alle"], ["offen", "Nicht gefangen"]].map(([k, n]) =>
        `<button class="${k === store.get("bwMode", "alle") ? "on" : ""}" data-bwmode="${k}"${k === "offen" ? ` data-tip="Nur Pokémon, die du noch nicht gefangen hast (Ball)"` : ""}>${n}</button>`).join("")}</span>
      <span id="bwn" class="hint"></span></div>
    <div id="bwlieb" class="bw-lieb"></div>
    <div id="bwlist"><p class="hint">Lädt …</p></div>
    <p class="hint">Quelle: <a href="https://www.pokewiki.de/Pok%C3%A9mon_Pokopia" target="_blank" rel="noopener">PokéWiki</a>, Pokémon-Seiten (Abschnitt Pokémon Pokopia). Talente heißen in der Liste „Spezialität“.</p></div>`;
  header();
  const d = await api("/api/pokopia/bewohner?" + qs({spiel: S.game})).catch(teil("Bewohner", {bewohner: [], talente: [], lieblinge: [], umgebungen: []}));
  if (rid !== RID) return;
  const bs = d.bewohner || [], nUmg = Object.fromEntries((d.umgebungen || []).map((x) => [x.name, x.n]));
  const nLieb = Object.fromEntries((d.lieblinge || []).map((x) => [x.name, x.n])), nTal = Object.fromEntries((d.talente || []).map((x) => [x.name, x.n]));
  const segUmg = () => { $("#bwumg").innerHTML = [{name: "", n: bs.length}, ...(d.umgebungen || [])].map((x) =>
    `<button class="${x.name === store.get("bwUmg", "") ? "on" : ""}${x.name ? ` umgb ${UMGEBUNG[x.name] || ""}` : ""}" data-bumg="${esc(x.name)}" data-tip="${x.name ? `Umgebung ${esc(x.name)}` : "Jede Umgebung"} (${x.n} Pokémon)">${x.name ? esc(x.name) : "Alle"}</button>`).join(""); };
  const selTal = () => { $("#bwtal").innerHTML = `<option value="">Talent: alle</option>` + (d.talente || []).slice().sort((a, b) => a.name.localeCompare(b.name, "de")).map((x) =>
    `<option value="${esc(x.name)}"${x.name === store.get("bwTal", "") ? " selected" : ""}>${esc(x.name)} (${x.n})</option>`).join(""); };
  const chip = (attr, wert, an, tip) => `<span class="cls bw-chip${an ? " on" : ""}" ${attr}="${esc(wert)}" data-tip="${esc(tip)}">${esc(wert)}</span>`;
  const draw = () => {
    const ql = ($("#bwq")?.value || "").trim().toLowerCase(), umg = store.get("bwUmg", ""), tal = store.get("bwTal", "");
    const lieb = store.get("bwLieb", ""), mode = store.get("bwMode", "alle");
    const zeig = bs.filter((b) => (!umg || b.umgebung === umg) && (!tal || b.talente.includes(tal)) && (!lieb || b.lieblinge.includes(lieb))
      && (mode !== "offen" || !b.form || !isCaught(b.form))
      && (!ql || [b.name, b.zusatz, b.umgebung, ...b.talente, ...b.lieblinge, ...b.habitate.map((h) => h.name), ...b.gebiete].join(" ").toLowerCase().includes(ql)));
    const formen = [...new Set(bs.map((b) => b.form).filter(Boolean))];
    $("#bwn").innerHTML = `${habZahl(formen.filter((x) => isCaught(x)).length, formen.length, "Gefangene Bewohner")} gefangen` + (zeig.length < bs.length ? ` · ${zeig.length} gezeigt` : "");
    $("#bwlieb").innerHTML = lieb ? `<span class="hint">Lieblingsding</span> ${chip("data-blieb", lieb, true, "Klick: Filter aufheben")}
      <span class="hint">${zeig.length} Pokémon mögen das.</span>` : "";
    $("#bwlist").innerHTML = !bs.length ? `<p class="hint">Noch keine Bewohner: Sie kommen mit dem nächsten Abgleich aus dem PokéWiki.</p>`
      : !zeig.length ? `<p class="hint">Nichts gefunden.</p>`
      : `<table class="rows lines bw"><thead><tr><th class="num" data-tip="Nummer im Pokédex von Pokopia (B: Sprudelbecken, E: Event)">Nr.</th><th>Pokémon</th><th>Talente</th><th>Umgebung</th><th>Lieblingsdinge</th><th>Habitate</th><th class="c" data-tip="Gefangen (Ball); Klick setzt oder nimmt die Marke">Gefangen</th></tr></thead><tbody>
        ${zeig.map((b) => {
          const w = habWann(b), geb = b.gebiete.length ? "nur " + b.gebiete.join(", ") : "", extra = [w, geb].filter(Boolean).join(" · ");
          return `<tr data-id="${b.form || ""}"><td class="num"${BW_DEX[b.dex] ? ` data-tip="Nummer im ${BW_DEX[b.dex][1]}"` : ""}>${b.nr != null ? (BW_DEX[b.dex]?.[0] || "") + String(b.nr).padStart(3, "0") : ""}</td>
          <td class="bw-mon">${b.form ? `<a href="#pokemon/${b.form}" data-hc="${b.form}">${img(b.form, "sm")}${esc(b.name)}</a>` : esc(b.name)}${b.zusatz ? ` <span class="hint" data-tip="Variante in Pokopia">(${esc(b.zusatz)})</span>` : ""}
            ${extra ? `<div class="hint" data-tip="Erscheint nur zu diesen Zeiten, bei diesem Wetter oder in diesen Gebieten">${esc(extra)}</div>` : ""}</td>
          <td>${b.talente.map((t) => chip("data-btal", t, t === store.get("bwTal", ""), `${nTal[t] || 0} Pokémon mit diesem Talent; Klick: nur diese`)).join(" ")}</td>
          <td>${umgChip(b.umgebung, nUmg[b.umgebung])}</td>
          <td class="bw-liebs">${b.lieblinge.map((l) => chip("data-blieb", l, l === lieb, `${nLieb[l] || 0} Pokémon mögen das; Klick: alle zeigen`)).join(" ")}</td>
          <td>${b.habitate.map((h) => h.id ? `<a class="hab-geb" data-bhab="${esc(h.name)}" data-tip="Klick: dieses Habitat im Dorf zeigen">${esc(h.name)}</a>` : esc(h.name)).join("<br>")}</td>
          <td class="c bw-ball">${b.form ? acts(b.form) : ""}</td></tr>`;
        }).join("")}</tbody></table>`;
  };
  segUmg(); selTal(); draw(); dorfSichtKlick();
  document.removeEventListener("marken", dorfMarken);
  dorfMarken = () => { if (rid === RID) draw(); };
  document.addEventListener("marken", dorfMarken);
  $("#bwq").addEventListener("input", () => { store.set("bwQ", $("#bwq").value); draw(); });
  $("#bwtal").addEventListener("change", () => { store.set("bwTal", $("#bwtal").value); draw(); });
  main.querySelectorAll("[data-bwmode]").forEach((b) => b.addEventListener("click", () => {
    store.set("bwMode", b.dataset.bwmode); main.querySelectorAll("[data-bwmode]").forEach((x) => x.classList.toggle("on", x === b)); draw(); }));
  main.querySelector(".box").addEventListener("click", (e) => {
    const u = e.target.closest("[data-bumg]"), t = e.target.closest("[data-btal]"), l = e.target.closest("[data-blieb]"), h = e.target.closest("[data-bhab]");
    if (u) { store.set("bwUmg", store.get("bwUmg", "") === u.dataset.bumg ? "" : u.dataset.bumg); segUmg(); draw(); }
    else if (t) { store.set("bwTal", store.get("bwTal", "") === t.dataset.btal ? "" : t.dataset.btal); selTal(); draw(); }
    else if (l) { store.set("bwLieb", store.get("bwLieb", "") === l.dataset.blieb ? "" : l.dataset.blieb); draw(); window.scrollTo({top: 0}); }
    else if (h) { e.preventDefault(); store.set("dorfQ", h.dataset.bhab); store.set("dorfMode", "alle"); store.set("dorfDex", ""); store.set("dorfSicht", "habitate"); route(); }
  });
}

// 0.99.47: Reiter Typen in Pokopia (Spielprofil spezialitaeten): statt der Typtabelle die Talente (Spezialitäten), je Talent die
// Pokémon damit, wie viele du schon hast und ein Sprung in die gefilterte Liste. Kämpfe gibt es dort nicht, Typen zählen nicht.
async function talentView() {
  const rid = RID, q = store.get("talentQ", "");
  main.innerHTML = `<div class="box"><div class="bar"><b>Talente in</b> <select class="gamesel"></select>
      <span class="sfeld grow"><input id="tq" type="search" placeholder="Talent oder Pokémon" value="${esc(q)}"><button type="button" class="sx" aria-label="Suche leeren" data-tip="Suche leeren">×</button></span>
      <span class="seg">${[["alle", "Alle"], ["offen", "Nicht gefangen"]].map(([k, n]) =>
        `<button class="${k === store.get("talentMode", "alle") ? "on" : ""}" data-tmode="${k}"${k === "offen" ? ` data-tip="Nur Talente, für die dir noch Pokémon fehlen; gezeigt werden dann nur die ungefangenen"` : ""}>${n}</button>`).join("")}</span>
      <span id="tn" class="hint"></span></div>
    <div id="tlist"><p class="hint">Lädt …</p></div>
    <p class="hint">Talente (in der Liste „Spezialität“): was ein Pokémon im Dorf für dich erledigt. Quelle: Serebii, Namen aus dem PokéWiki. In ${esc(gameName())} gibt es keine Kämpfe, deshalb steht hier keine Typtabelle.</p></div>`;
  header();
  const d = await api("/api/pokemon?" + qs({spiel: S.game, limit: 2000})).catch(teil("Pokémon", {rows: []}));
  if (rid !== RID) return;
  (d.rows || []).forEach((r) => { ROWS[r.id] = Object.assign(ROWS[r.id] || {}, r); });     // 0.99.53: Karten wie im Pokémon-Reiter
  const ids = Object.fromEntries((S.meta?.spezial || []).map((x) => [x.name, x.id]));
  const je = new Map();
  for (const r of d.rows || []) for (const t of r.spezial || []) {
    if (!je.has(t)) je.set(t, []);
    je.get(t).push(r);
  }
  const talente = [...je.keys()].sort((a, b) => a.localeCompare(b, "de"));
  const draw = () => {
    const ql = ($("#tq")?.value || "").trim().toLowerCase(), offen = store.get("talentMode", "alle") === "offen";
    const zeig = talente.map((t) => {
      const alle = je.get(t), passt = !ql || t.toLowerCase().includes(ql);
      const mons = alle.filter((r) => (passt || r.name.toLowerCase().includes(ql)) && (!offen || !isCaught(r.id)));
      return {t, alle, mons};
    }).filter((x) => x.mons.length);
    const formen = [...new Set((d.rows || []).filter((r) => r.spezial?.length).map((r) => r.id))];
    const nGef = formen.filter((x) => isCaught(x)).length;
    $("#tn").innerHTML = `${talente.length} Talente · ${habZahl(nGef, formen.length, "Gefangene Pokémon mit Talent")} gefangen`
      + (offen && !nGef ? ` · <span data-tip="Erst mit gefangenen Pokémon (Ball im Pokémon-Reiter oder hier auf der Karte) blendet „Nicht gefangen“ etwas aus">noch keins gefangen, daher dieselbe Liste</span>` : "");
    $("#tlist").innerHTML = !talente.length ? `<p class="hint">Noch keine Talente: Sie kommen mit dem nächsten Abgleich (Serebii).</p>`
      : !zeig.length ? `<p class="hint">Nichts gefunden.</p>`
      : `<div class="talliste">${zeig.map(({t, alle, mons}) => `<section class="hab">
          <header><b>${esc(t)}</b> ${habZahl(alle.filter((r) => isCaught(r.id)).length, alle.length, `Pokémon mit ${t}, die du hast`)}
            ${ids[t] ? `<a class="hab-geb" href="#pokemon" data-ttal="${esc(ids[t])}" data-tip="Alle Pokémon mit diesem Talent in der Liste zeigen">in der Liste</a>` : ""}</header>
          <ul class="hab-mon">${mons.map((r) => `<li class="habkarte" data-id="${r.id}">${monCard(r)}</li>`).join("")}</ul></section>`).join("")}</div>`;
  };
  draw();
  document.removeEventListener("marken", dorfMarken);
  dorfMarken = () => { if (rid === RID) draw(); };
  document.addEventListener("marken", dorfMarken);
  $("#tq").addEventListener("input", () => { store.set("talentQ", $("#tq").value); draw(); });
  main.querySelectorAll("[data-tmode]").forEach((b) => b.addEventListener("click", () => {
    store.set("talentMode", b.dataset.tmode); main.querySelectorAll("[data-tmode]").forEach((x) => x.classList.toggle("on", x === b)); draw(); }));
  $("#tlist").addEventListener("click", (e) => {
    const a = e.target.closest("[data-ttal]");
    if (!a) return;
    e.preventDefault();
    Object.assign(S.filter, {spezial: a.dataset.ttal, q: ""});
    store.set("filter2", S.filter);
    location.hash = "#pokemon";
  });
}


// 0.99.48: PokéLife-Challenges im Dorf (Ansicht „Challenges“): Aufgabe, Belohnung, ab welchem Umgebungslevel, Beschreibung, mit
// Haken „erledigt“ (gefunden, Karte „challenge“). Die täglichen stehen darunter ohne Haken, weil sie jeden Tag neu kommen.
async function challengeView() {
  const rid = RID;
  main.innerHTML = `<div class="box"><div class="bar"><b>Dorf in</b> <select class="gamesel"></select> ${dorfSicht()}
      <span class="sfeld grow"><input id="cq" type="search" placeholder="Suchen: Titel, Aufgabe, Belohnung" value="${esc(store.get("chQ", ""))}"><button type="button" class="sx" aria-label="Suche leeren" data-tip="Suche leeren">×</button></span>
      <span class="seg">${[["alle", "Alle"], ["offen", "Offen"], ["erledigt", "Erledigt"]].map(([k, n]) =>
        `<button class="${k === store.get("chMode", "alle") ? "on" : ""}" data-chmode="${k}">${n}</button>`).join("")}</span>
      <span id="chn" class="hint"></span></div>
    <div id="chlist"><p class="hint">Lädt …</p></div>
    <p class="hint">Quelle: <a href="https://www.pokewiki.de/Pok%C3%A9mon_Pokopia" target="_blank" rel="noopener">PokéWiki, Pokémon Pokopia</a> (Abschnitt Challenges). Die Wünsche der Pokémon stehen in der Ansicht „Wünsche“.</p></div>`;
  header();
  const [d, g] = await Promise.all([api("/api/pokopia/challenges?" + qs({spiel: S.game})).catch(teil("Challenges", {challenges: []})),
    api("/api/gefunden?" + qs({spiel: S.game, karte: "challenge"})).catch(teil("Erledigte Challenges", {}))]);
  if (rid !== RID) return;
  const fertig = new Set(g.challenge || []), cs = d.challenges || [];
  const draw = () => {
    const ql = ($("#cq")?.value || "").trim().toLowerCase(), m = store.get("chMode", "alle");
    const passt = (c) => !ql || [c.titel, c.aufgabe, c.belohnung, c.text].join(" ").toLowerCase().includes(ql);
    const haupt = cs.filter((c) => !c.taeglich), tg = cs.filter((c) => c.taeglich && passt(c));
    const zeig = haupt.filter((c) => passt(c) && (m === "alle" || (m === "erledigt") === fertig.has(c.titel)));
    $("#chn").innerHTML = `${habZahl(haupt.filter((c) => fertig.has(c.titel)).length, haupt.length, "Erledigte Challenges")} erledigt`;
    const zeile = (c, haken) => `<tr class="${haken && fertig.has(c.titel) ? "fertig" : ""}">${haken ? `<td><span class="a req${fertig.has(c.titel) ? " on" : ""}" data-ch="${esc(c.titel)}" data-tip="${fertig.has(c.titel) ? "Erledigt; Klick: wieder offen" : "Als erledigt markieren"}">${fertig.has(c.titel) ? "✓" : "○"}</span></td>` : ""}
      <td><b>${esc(c.titel)}</b>${c.text ? `<div class="hint">${namenHtml(c.text_hl || c.text)}</div>` : ""}</td><td>${namenHtml(c.aufgabe_hl || c.aufgabe) || `<span class="hint">–</span>`}</td>
      <td>${namenHtml(c.belohnung_hl || c.belohnung)}</td>${haken ? `<td class="num">${c.level != null ? `<span data-tip="Erforderliches Umgebungslevel">${c.level}</span>` : ""}</td>` : ""}</tr>`;
    $("#chlist").innerHTML = !cs.length ? `<p class="hint">Noch keine Challenges: Sie kommen mit dem nächsten Abgleich aus dem PokéWiki.</p>`
      : `<table class="rows lines chtab"><thead><tr><th></th><th>Challenge</th><th>Aufgabe</th><th>Belohnung</th><th class="num" data-tip="Erforderliches Umgebungslevel">Level</th></tr></thead>
        <tbody>${zeig.map((c) => zeile(c, true)).join("") || `<tr><td colspan="5" class="hint">Nichts gefunden.</td></tr>`}</tbody></table>
        ${tg.length ? `<h3>Tägliche Challenges</h3><table class="rows lines chtab"><thead><tr><th>Challenge</th><th>Aufgabe</th><th>Belohnung</th></tr></thead>
        <tbody>${tg.map((c) => zeile(c, false)).join("")}</tbody></table>` : ""}`;
  };
  draw(); dorfSichtKlick();
  $("#cq").addEventListener("input", () => { store.set("chQ", $("#cq").value); draw(); });
  main.querySelectorAll("[data-chmode]").forEach((b) => b.addEventListener("click", () => {
    store.set("chMode", b.dataset.chmode); main.querySelectorAll("[data-chmode]").forEach((x) => x.classList.toggle("on", x === b)); draw(); }));
  $("#chlist").addEventListener("click", (e) => {
    const el = e.target.closest("[data-ch]");
    if (!el) return;
    const k = el.dataset.ch, an = !fertig.has(k);
    const setzen = (v) => { if (v) fertig.add(k); else fertig.delete(k); draw(); };
    setzen(an);
    api("/api/gefunden", {spiel: S.game, karte: "challenge", objekt: k, an}).catch(ungespeichert(() => setzen(!an)));
  });
}

// 0.99.52: Wünsche der Pokémon im Dorf (Ansicht „Wünsche“, Bulbapedia „Request (Pokopia)“, Texte englisch): je Gebiet eine
// Tabelle mit Haken „erledigt“ (gefunden, Karte „wunsch“, Objekt = schluessel), Filter nach Gebiet, Art des Wunschs und Stand.
const WUNSCH_TYP = {"Habitat": "Habitat", "Item": "Item", "Storyline": "Geschichte", "Action": "Aktion", "Important": "Wichtig"};
/* 0.99.65: hervorgehobene Wörter wie im Spiel («F8970C|Wort» aus Bulbapedia) farbig; spielTextRoh für die Suche */
/* 0.99.69: dazu Namen von Items und Pokémon wie in namenHtml (englisch im Text, Hoverkarte deutsch) */
const spielText = (s) => namenHtml((s || "").replace(/«([0-9A-F]{6})\|([^«»]*)»/g, "\u0001$1\u0002$2\u0003"))
  .replace(/\u0001([0-9A-F]{6})\u0002([^\u0003]*)\u0003/g, (_, f, t) => `<span class="spielfarbe" style="--sf:#${f}">${t}</span>`);
const spielTextRoh = namenRoh;
const wunschTyp = (t) => { const b = (t || "").replace(/\*+$/, ""); return (WUNSCH_TYP[b] || b) + (t || "").slice(b.length); };
async function wunschView() {
  const rid = RID;
  nmItems();                                  // 0.99.69: Items für die Hoverkarten in Aufgabe und Rezept
  main.innerHTML = `<div class="box"><div class="bar"><b>Dorf in</b> <select class="gamesel"></select> ${dorfSicht()}
      <span class="sfeld grow"><input id="wq" type="search" placeholder="Suchen: Wunsch, Pokémon, Aufgabe, Rezept" value="${esc(store.get("wuQ", ""))}"><button type="button" class="sx" aria-label="Suche leeren" data-tip="Suche leeren">×</button></span>
      <select id="wgeb" data-tip="Gebiet"></select> <select id="wtyp" data-tip="Art des Wunschs"></select>
      <span class="seg">${[["alle", "Alle"], ["offen", "Offen"], ["erledigt", "Erledigt"]].map(([k, n]) =>
        `<button class="${k === store.get("wuMode", "alle") ? "on" : ""}" data-wumode="${k}">${n}</button>`).join("")}</span>
      <span id="wun" class="hint"></span></div>
    <div id="wulist"><p class="hint">Lädt …</p></div>
    <p class="hint">Quelle: <a href="https://bulbapedia.bulbagarden.net/wiki/Request_(Pokopia)" target="_blank" rel="noopener">Bulbapedia, Request (Pokopia)</a>. Die Texte sind englisch, weil keine deutsche Quelle die Wünsche als Liste führt; Pokémon-Namen sind übersetzt.</p></div>`;
  header();
  const [d, g] = await Promise.all([api("/api/pokopia/wuensche?" + qs({spiel: S.game})).catch(teil("Wünsche", {gebiete: [], wuensche: []})),
    api("/api/gefunden?" + qs({spiel: S.game, karte: "wunsch"})).catch(teil("Erledigte Wünsche", {}))]);
  if (rid !== RID) return;
  const fertig = new Set(g.wunsch || []), ws = d.wuensche || [];
  const typen = [...new Set(ws.map((w) => w.typ).filter(Boolean))];
  const geb = store.get("wuGebiet", ""), typ = store.get("wuTyp", "");
  $("#wgeb").innerHTML = `<option value="">Alle Gebiete</option>` + (d.gebiete || []).map((x) => `<option${x === geb ? " selected" : ""} value="${esc(x)}">${esc(x || "Ohne Gebiet")}</option>`).join("");
  $("#wtyp").innerHTML = `<option value="">Alle Arten</option>` + typen.map((x) => `<option${x === typ ? " selected" : ""} value="${esc(x)}">${esc(wunschTyp(x))}</option>`).join("");
  const von = (w) => w.form ? `<a href="#pokemon/${w.form}" data-hc="${w.form}">${img(w.form, "sm")}${esc(w.von)}</a>` : esc(w.von);
  const draw = () => {
    const ql = ($("#wq")?.value || "").trim().toLowerCase(), m = store.get("wuMode", "alle");
    const gb = $("#wgeb").value, tp = $("#wtyp").value;
    const zeig = ws.filter((w) => (!gb || w.gebiet === gb) && (!tp || w.typ === tp)
      && (!ql || [w.titel, w.von, w.von_en, spielTextRoh(w.aufgabe), spielTextRoh(w.rezept), w.typ, wunschTyp(w.typ)].join(" ").toLowerCase().includes(ql))
      && (m === "alle" || (m === "erledigt") === fertig.has(w.schluessel)));
    $("#wun").innerHTML = `${habZahl(ws.filter((w) => fertig.has(w.schluessel)).length, ws.length, "Erledigte Wünsche")} erledigt`;
    const zeile = (w) => { const an = fertig.has(w.schluessel);
      return `<tr class="${an ? "fertig" : ""}"><td><span class="a req${an ? " on" : ""}" data-wu="${esc(w.schluessel)}" data-tip="${an ? "Erledigt; Klick: wieder offen" : "Als erledigt markieren"}">${an ? "✓" : "○"}</span></td>
      <td><b>${esc(w.titel)}</b>${w.typ ? `<div class="hint">${esc(wunschTyp(w.typ))}</div>` : ""}</td><td>${von(w)}</td>
      <td>${spielText(w.aufgabe) || `<span class="hint">–</span>`}</td><td>${spielText(w.rezept)}</td></tr>`; };
    const gruppen = [...new Set(zeig.map((w) => w.gebiet))];
    $("#wulist").innerHTML = !ws.length ? `<p class="hint">Noch keine Wünsche: Sie kommen mit dem nächsten Abgleich von Bulbapedia.</p>`
      : !zeig.length ? `<p class="hint">Nichts gefunden.</p>`
      : gruppen.map((x) => { const alle = ws.filter((w) => w.gebiet === x), z = zeig.filter((w) => w.gebiet === x);
        return `<h3>${esc(x || "Ohne Gebiet")} ${habZahl(alle.filter((w) => fertig.has(w.schluessel)).length, alle.length, "Erledigt in diesem Gebiet")}</h3>
        <table class="rows lines chtab"><thead><tr><th></th><th>Wunsch</th><th>Von</th><th>Aufgabe</th><th>Rezept</th></tr></thead>
        <tbody>${z.map(zeile).join("")}</tbody></table>`; }).join("");
  };
  draw(); dorfSichtKlick();
  $("#wq").addEventListener("input", () => { store.set("wuQ", $("#wq").value); draw(); });
  $("#wgeb").addEventListener("change", () => { store.set("wuGebiet", $("#wgeb").value); draw(); });
  $("#wtyp").addEventListener("change", () => { store.set("wuTyp", $("#wtyp").value); draw(); });
  main.querySelectorAll("[data-wumode]").forEach((b) => b.addEventListener("click", () => {
    store.set("wuMode", b.dataset.wumode); main.querySelectorAll("[data-wumode]").forEach((x) => x.classList.toggle("on", x === b)); draw(); }));
  $("#wulist").addEventListener("click", (e) => {
    const el = e.target.closest("[data-wu]");
    if (!el) return;
    const k = el.dataset.wu, an = !fertig.has(k);
    const setzen = (v) => { if (v) fertig.add(k); else fertig.delete(k); draw(); };
    setzen(an);
    api("/api/gefunden", {spiel: S.game, karte: "wunsch", objekt: k, an}).catch(ungespeichert(() => setzen(!an)));
  });
}
