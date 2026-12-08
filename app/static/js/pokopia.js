/* Pokopia (Spielprofil ditto, 0.99.40; dorf, 0.99.43: Reiter Team als Dorf mit den Habitaten): der Reiter Attacken zeigt, welche Attacken Ditto (die Spielfigur) von welchem
   Pokémon lernt, wo und wie, mit der Marke „gelernt“. Die Liste ist gepflegt (extra/pokopia_ditto.json, mit Quellen);
   die Marke liegt wie die Haken der Aufträge in user.db (gefunden, Karte „ditto“). */
"use strict";

async function dittoView() {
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
    $("#dlist").innerHTML = !xs0.length ? `<p class="hint">Keine Liste für dieses Spiel.</p>`
      : `<div class="scroll sticky"><table class="rows sort vlines dittoliste"><thead><tr>${thc("Nr.", "Reihenfolge im Spiel (nach BisaFans)")}${th("Attacke")}${th("von")}${th("Gebiet")}${th("So lernst du sie", "", true)}${th("Wirkung", "", true)}${th("Größe", "Wirkbereich; „nach Ausdauer“: so lange die Ausdauer reicht")}${th("", "", true)}</tr></thead>
        <tbody>${xs.map((x) => `<tr><td class="c num" data-s="${xs0.indexOf(x) + 1}">${xs0.indexOf(x) + 1}</td>
          <td data-s="${esc(x.name)}"><b>${esc(x.name)}</b>${x.verstaerkbar ? ` <span class="cls" data-tip="Ein gekochtes Gericht verstärkt die Attacke">Gericht</span>` : ""}${x.seit ? ` <span class="cls" data-tip="${esc(x.seit)}">Update</span>` : ""}</td>
          <td class="nw" data-s="${esc(x.von)}">${von(x)}</td><td data-s="${esc(x.gebiet)}">${esc(x.gebiet)}</td>
          <td class="why">${esc(x.freischaltung)}</td><td class="why">${esc(x.wirkung)}</td><td data-s="${esc(x.groesse)}">${esc(x.groesse)}</td><td class="c">${haken(x)}</td></tr>`).join("")
          || `<tr><td colspan="8" class="hint">Nichts gefunden.</td></tr>`}</tbody></table></div>`;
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
// Pokémon (Ball im Pokémon-Reiter) tragen einen Haken; „Pokémon fehlen“ zeigt Habitate, die noch Ungefangenes bringen.
const HAB_ZEIT = {morgen: "Morgen", mittag: "Mittag", abend: "Abend", nacht: "Nacht"};
const HAB_WETTER = {sonne: "Sonne", "bewölkt": "Wolken", regen: "Regen"};

async function dorfView() {
  const rid = RID, q = store.get("dorfQ", ""), mode = store.get("dorfMode", "alle"), dex = store.get("dorfDex", "");
  main.innerHTML = `<div class="box"><div class="bar"><b>Dorf in</b> <select class="gamesel"></select>
      <input id="hq" class="grow" type="search" placeholder="Suchen: Habitat, Pokémon, Aufbau, Gebiet" value="${esc(q)}">
      <span class="seg" id="hdex"></span>
      <span class="seg">${[["alle", "Alle"], ["offen", "Nicht gebaut"], ["gebaut", "Gebaut"], ["fehlt", "Pokémon fehlen"]].map(([k, n]) =>
        `<button class="${k === mode ? "on" : ""}" data-hmode="${k}"${k === "fehlt" ? ` data-tip="Habitate mit Pokémon, die du noch nicht gefangen hast (Ball im Pokémon-Reiter)"` : ""}>${n}</button>`).join("")}</span>
      <span id="hn" class="hint"></span></div>
    <div id="hlist"><p class="hint">Lädt …</p></div>
    <p class="hint">Quelle: <a href="https://www.pokewiki.de/Habitate_(Pok%C3%A9mon_Pokopia)" target="_blank" rel="noopener">PokéWiki, Habitate</a> (Aufbau, Pokémon, Tageszeit, Wetter; gebietsexklusive Pokémon sind dort teils unvollständig). Bilder der Items lädt der Abgleich.</p></div>`;
  header();
  const [d, g] = await Promise.all([api("/api/pokopia/habitate?" + qs({spiel: S.game})).catch(teil("Habitate", {dexe: [], habitate: []})),
    api("/api/gefunden?" + qs({spiel: S.game, karte: "habitat"})).catch(teil("Gebaute Habitate", {}))]);
  if (rid !== RID) return;
  const gebaut = new Set(g.habitat || []), hs0 = d.habitate || [];
  const dexName = Object.fromEntries((d.dexe || []).map((x) => [x.id, x.name]));
  $("#hdex").innerHTML = [{id: "", name: "Alle"}, ...(d.dexe || [])].map((x) => `<button class="${x.id === dex ? "on" : ""}" data-hdex="${x.id}">${esc(x.name)}</button>`).join("");
  const fehlt = (h) => h.pokemon.some((m) => m.form && !isCaught(m.form));
  const wann = (m) => {
    const z = m.zeiten.length && m.zeiten.length < 4 ? m.zeiten.map((k) => HAB_ZEIT[k] || k).join(", ") : "";
    const w = m.wetter.length && m.wetter.length < 3 ? m.wetter.map((k) => HAB_WETTER[k] || k).join(", ") : "";
    return [z, w].filter(Boolean).join(" · ");
  };
  const mon = (m) => {
    const got = m.form && isCaught(m.form), extra = [wann(m), m.gebiete.length ? "nur " + m.gebiete.join(", ") : ""].filter(Boolean).join(" · ");
    return `<li class="${got ? "got" : ""}">${m.form ? `<a href="#pokemon/${m.form}" data-hc="${m.form}">${img(m.form, "sm")}${esc(m.name)}</a>` : esc(m.name)}${m.zusatz ? ` <span class="hint">(${esc(m.zusatz)})</span>` : ""}
      ${got ? `<span class="hab-ok" data-tip="gefangen">✓</span>` : ""} <span class="cls${m.rate === "Häufig" ? "" : " selten"}">${esc(m.rate)}</span>${extra ? `<div class="hint">${esc(extra)}</div>` : ""}</li>`;
  };
  const baustein = (a) => `<li>${a.bild ? `<img class="ibild" src="pokopiaitem/${esc(a.item)}" alt="" loading="lazy">` : a.item ? `<span class="ibild none"></span>` : ""}${a.n > 1 ? `${a.n}× ` : ""}${esc(a.name)}</li>`;
  const draw = () => {
    const ql = ($("#hq")?.value || "").trim().toLowerCase(), m = store.get("dorfMode", "alle"), dx = store.get("dorfDex", "");
    const hs = hs0.filter((h) => (!dx || h.dex === dx)
      && (m === "alle" || (m === "gebaut" && gebaut.has(h.id)) || (m === "offen" && !gebaut.has(h.id)) || (m === "fehlt" && fehlt(h)))
      && (!ql || [h.name, h.text, ...h.aufbau.map((a) => a.name), ...h.pokemon.flatMap((x) => [x.name, x.zusatz, ...x.gebiete])].join(" ").toLowerCase().includes(ql)));
    const alle = hs0.filter((h) => !dx || h.dex === dx);
    $("#hn").textContent = `${alle.filter((h) => gebaut.has(h.id)).length} von ${alle.length} gebaut` + (hs.length < alle.length ? ` · ${hs.length} gezeigt` : "");
    $("#hlist").innerHTML = !hs0.length ? `<p class="hint">Noch keine Habitate: Sie kommen mit dem nächsten Abgleich aus dem PokéWiki.</p>`
      : `<div class="habgrid">${hs.map((h) => `<section class="hab${gebaut.has(h.id) ? " on" : ""}">
          <header><span class="hint">${esc(dexName[h.dex] || "")} ${String(h.nr).padStart(3, "0")}</span> <b>${esc(h.name)}</b>
            <span class="a req${gebaut.has(h.id) ? " on" : ""}" data-hb="${esc(h.id)}" data-tip="${gebaut.has(h.id) ? "Gebaut; Klick: noch nicht gebaut" : "Als gebaut markieren"}">${gebaut.has(h.id) ? "✓" : "○"}</span></header>
          ${h.text ? `<p class="hint">${esc(h.text)}</p>` : ""}
          <ul class="hab-aufbau">${h.aufbau.map(baustein).join("")}</ul>
          <ul class="hab-mon">${h.pokemon.map(mon).join("") || `<li class="hint">Pokémon unbekannt</li>`}</ul></section>`).join("")
        || `<p class="hint">Nichts gefunden.</p>`}</div>`;
  };
  draw();
  $("#hq").addEventListener("input", () => { store.set("dorfQ", $("#hq").value); draw(); });
  main.querySelectorAll("[data-hmode]").forEach((b) => b.addEventListener("click", () => {
    store.set("dorfMode", b.dataset.hmode); main.querySelectorAll("[data-hmode]").forEach((x) => x.classList.toggle("on", x === b)); draw(); }));
  $("#hdex").addEventListener("click", (e) => {
    const b = e.target.closest("[data-hdex]");
    if (!b) return;
    store.set("dorfDex", b.dataset.hdex); $$("#hdex button").forEach((x) => x.classList.toggle("on", x === b)); draw();
  });
  $("#hlist").addEventListener("click", (e) => {
    const el = e.target.closest("[data-hb]");
    if (!el) return;
    const k = el.dataset.hb, an = !gebaut.has(k);
    const setzen = (v) => { if (v) gebaut.add(k); else gebaut.delete(k); draw(); };
    setzen(an);
    api("/api/gefunden", {spiel: S.game, karte: "habitat", objekt: k, an}).catch(ungespeichert(() => setzen(!an)));
  });
}
