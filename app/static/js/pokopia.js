/* Pokopia (Spielprofil ditto, 0.99.40): der Reiter Attacken zeigt, welche Attacken Ditto (die Spielfigur) von welchem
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
