/* Living-Dex-Planer im HOME-Reiter. Spieldaten einmal laden, Auswahl und Mengen im Browser halten. */
"use strict";

function homeUnteransichten(aktiv) {
  return `<nav class="home-sub" aria-label="HOME-Ansichten">${[
    ["boxen", "#home", "HOME-Boxen"],
    ["fortschritt", "#fortschritt", "Fortschritt"],
    ["planer", "#home/planer", "Living-Dex-Planer"],
  ].map(([id, href, name]) => `<a class="btn small${id === aktiv ? " on" : ""}" href="${href}"${id === aktiv ? ' aria-current="page"' : ""}>${name}</a>`).join("")}</nav>`;
}

function livingDexAbdeckung(editionen, wahl, erweiterungen) {
  const treffer = new Map(), luecken = [];
  let anzahl = 0;
  for (const e of editionen) {
    if (!wahl.has(e.id)) continue;
    anzahl++;
    if (e.dex === null || e.dex_luecke) luecken.push(e.name);
    const arten = new Set(e.dex);
    if (e.dlc && erweiterungen.has(e.id)) {
      if (e.dlc.luecke) luecken.push(`${e.name} · ${e.dlc.name}`);
      for (const art of e.dlc.dex || []) arten.add(art);
    }
    for (const art of arten) {
      if (!treffer.has(art)) treffer.set(art, []);
      treffer.get(art).push(e.name);
    }
  }
  return {treffer, luecken, anzahl};
}

async function livingDexView() {
  const rid = RID;
  const d = await api("/api/livingdex");
  if (rid !== RID) return;

  const ausSpeicher = (key) => {
    const wert = store.get(key, []);
    return new Set(Array.isArray(wert) ? wert : []);
  };
  const wahl = ausSpeicher("livingDexWahl");
  const erweiterungen = ausSpeicher("livingDexDlc");
  const gespeichert = store.get("livingDexBesitz", {});
  const besitz = new Map(Object.entries(gespeichert || {}));
  const gruppen = new Map();
  for (const e of d.editionen) {
    if (!gruppen.has(e.gen)) gruppen.set(e.gen, []);
    gruppen.get(e.gen).push(e);
  }
  const karte = (e) => {
    const an = wahl.has(e.id);
    return `<div class="ld-edition" data-gruppe="${esc(e.spiel)}">
      <button type="button" class="ld-cover" data-wahl="${esc(e.id)}" aria-label="${esc(e.name)}" aria-pressed="${an}">
        ${e.cover ? `<img src="${esc(e.cover)}" loading="lazy" alt="">` : ""}
        <strong>${esc(e.name)}</strong><small>${an ? "Ausgewählt" : "Nicht gewählt"}</small>
      </button>
      <label class="ld-besitz">Besitz <select data-besitz="${esc(e.id)}" aria-label="Besitz für ${esc(e.name)}">
        ${["Offen", "Besessen", "Geplant"].map((s) => `<option${s === besitz.get(e.id) ? " selected" : ""}>${s}</option>`).join("")}
      </select></label>
      ${e.dlc ? `<label class="ld-dlc" data-tip="Ergänzt die Dex-Gebiete dieser Edition"><input type="checkbox" data-ld-dlc="${esc(e.id)}"
        ${an && erweiterungen.has(e.id) ? "checked" : ""} ${an ? "" : "disabled"}> ${esc(e.dlc.name)}</label>` : ""}
    </div>`;
  };
  main.innerHTML = `<section class="box ld">
    <div class="bar ld-kopf"><h2>Living-Dex-Planer</h2><span class="grow"></span>${homeUnteransichten("planer")}</div>
    <div class="ld-kurz">
      <h3 id="ld-abdeckung">Pokédex-Abdeckung</h3>
      <p id="ld-zahlen" role="status"></p>
      <p id="ld-luecken" class="hint"></p>
    </div>
    <div class="ld-layout">
      <section aria-labelledby="ld-editionen" class="ld-auswahl">
        <h3 id="ld-editionen">Editionen</h3>
        ${[...gruppen].map(([gen, es], i) => `<details class="sub"${i < 2 || es.some((e) => wahl.has(e.id)) ? " open" : ""}>
          <summary>Generation ${gen}</summary><div class="ld-covergrid">${es.map(karte).join("")}</div></details>`).join("") ||
          '<p class="hint">Der lokale Import enthält keine Editionen.</p>'}
      </section>
      <section aria-labelledby="ld-abdeckung">
        <details class="sub">
          <summary>Datengrundlage</summary>
          <p class="hint">${esc(d.quelle)}. Dateistand ${esc(d.datenstand)} (UTC). Die Arten stammen aus dem Nationaldex-Bestand des lokalen Imports.
            Die Abdeckung zählt Einträge in Regional- und ausgewählten DLC-Dexen. Schwesterversionen nutzen dieselben Gruppendaten.
            Der Spielpatch ist unbekannt.</p>
          <p class="hint">Ohne Auswertung: ${d.unbekannt.map(esc).join(", ")}.</p>
        </details>
        <details class="sub" id="ld-generationen"><summary>Nach Generation</summary><div></div></details>
        <div id="ld-liste" hidden>
          <div class="bar ld-filter">
            <label>Zeigen <select id="ld-filter"><option value="">Alle Arten</option><option value="ja">Im Dex</option>
              <option value="nein">Kein Eintrag im Import</option><option value="unbekannt">Ungeklärt</option></select></label>
            <label>Sortieren <select id="ld-sort"><option value="art">Nationaldex</option><option value="name">Name</option>
              <option value="gen">Generation</option></select></label>
          </div>
          <div class="scroll"><table class="rows ld-tabelle">
            <thead><tr><th scope="col">Nr.</th><th scope="col">Pokémon</th><th scope="col">Gen.</th><th scope="col">Dex-Status</th></tr></thead>
            <tbody></tbody></table></div>
          <div class="bar ld-seiten"><button type="button" class="small" data-ld-seite="-1">Zurück</button>
            <span class="hint" id="ld-seitenstand" aria-live="polite"></span><button type="button" class="small" data-ld-seite="1">Weiter</button></div>
        </div>
      </section>
    </div>
  </section>`;
  const plan = $(".ld", main);
  const mengen = new Map();
  for (const art of d.arten) {
    if (!mengen.has(art.gen)) mengen.set(art.gen, []);
    mengen.get(art.gen).push(art.art);
  }
  const zusammen = [...mengen].sort(([a], [b]) => a - b);
  const seitenlaenge = 25;
  let seite = 0;
  const format = new Intl.NumberFormat("de-DE");
  const kollator = new Intl.Collator("de-DE");
  const zahlen = $("#ld-zahlen", plan), lueckenEl = $("#ld-luecken", plan), liste = $("#ld-liste", plan);
  const nachGen = $("#ld-generationen", plan), tbody = $("tbody", liste);
  const filter = $("#ld-filter", liste), sort = $("#ld-sort", liste);
  const [zurueck, weiter] = $$("[data-ld-seite]", liste);

  function zeichnen() {
    const {treffer, luecken, anzahl} = livingDexAbdeckung(d.editionen, wahl, erweiterungen);
    const nenner = d.arten.length;
    zeichneSummen(treffer, nenner, luecken, anzahl);
    if (!anzahl || !nenner) return;
    const ohneEintrag = luecken.length ? "unbekannt" : "nein";
    const zeilen = d.arten.filter((a) => !filter.value || filter.value === (treffer.has(a.art) ? "ja" : ohneEintrag));
    if (sort.value === "name") zeilen.sort((a, b) => kollator.compare(a.name, b.name) || a.art - b.art);
    if (sort.value === "gen") zeilen.sort((a, b) => a.gen - b.gen || a.art - b.art);
    const start = seite * seitenlaenge;
    tbody.innerHTML = zeilen.slice(start, start + seitenlaenge).map((a) => {
      const inDex = treffer.get(a.art);
      return `<tr><td>${a.art}</td><td>${a.id ? `<a href="#pokemon/${a.id}">${esc(a.name)}</a>` : esc(a.name)}</td><td>${a.gen}</td>
        <td>${inDex ? `Im Dex · ${inDex.map(esc).join(", ")}` : luecken.length ? "Ungeklärt" : "Kein Eintrag im Import"}</td></tr>`;
    }).join("") || '<tr><td colspan="4">Keine Arten für diesen Filter.</td></tr>';
    zurueck.disabled = seite === 0;
    weiter.disabled = start + seitenlaenge >= zeilen.length;
    $("#ld-seitenstand", liste).textContent = zeilen.length ? `${start + 1}–${Math.min(start + seitenlaenge, zeilen.length)} von ${format.format(zeilen.length)}` : "0 Arten";
  }

  function zeichneSummen(treffer, nenner, luecken, anzahl) {
    liste.hidden = nachGen.hidden = !anzahl || !nenner;
    if (liste.hidden) {
      zahlen.textContent = nenner ? "Wähle mindestens eine Edition aus." : "Der lokale Import enthält keine Arten.";
      lueckenEl.textContent = "";
      return;
    }
    const offen = nenner - treffer.size;
    zahlen.innerHTML = `<strong>${format.format(treffer.size)} von ${format.format(nenner)} Arten</strong> im Dex${luecken.length ? "" : ` (${anteil(treffer.size, nenner)})`} ·
      ${format.format(offen)} ${luecken.length ? "ungeklärt" : "ohne Eintrag im Import"}`;
    lueckenEl.textContent = luecken.length ? `Dex-Daten fehlen ganz oder teilweise für ${luecken.join(", ")}.` : "";
    $("div", nachGen).innerHTML = zusammen.map(([gen, ids]) => {
      const n = ids.filter((id) => treffer.has(id)).length;
      return `<div class="ld-gen"><span>Generation ${gen}</span>${pbar(n, ids.length)}<span>${n} / ${ids.length}</span></div>`;
    }).join("");
  }

  plan.addEventListener("click", (ev) => {
    const knopf = ev.target.closest("button[data-wahl]");
    if (knopf) {
      const id = knopf.dataset.wahl, an = !wahl.has(id);
      if (an) wahl.add(id);
      else wahl.delete(id);
      knopf.setAttribute("aria-pressed", an);
      $("small", knopf).textContent = an ? "Ausgewählt" : "Nicht gewählt";
      const dlc = $("[data-ld-dlc]", knopf.parentElement);
      if (dlc) { dlc.disabled = !an; dlc.checked = an && erweiterungen.has(id); }
      store.set("livingDexWahl", [...wahl]);
      seite = 0;
      zeichnen();
    }
    const blatt = ev.target.closest("button[data-ld-seite]");
    if (blatt) {
      seite += Number(blatt.dataset.ldSeite);
      zeichnen();
      if (blatt.disabled) (seite ? zurueck : weiter).focus();
    }
  });

  plan.addEventListener("change", (ev) => {
    const feld = ev.target;
    if (feld.matches("[data-besitz]")) {
      besitz.set(feld.dataset.besitz, feld.value);
      store.set("livingDexBesitz", Object.fromEntries(besitz));
      return;
    }
    if (feld.matches("[data-ld-dlc]")) {
      if (feld.checked) erweiterungen.add(feld.dataset.ldDlc);
      else erweiterungen.delete(feld.dataset.ldDlc);
      store.set("livingDexDlc", [...erweiterungen]);
    }
    seite = 0;
    zeichnen();
  });
  // Der Editionsname bleibt als Fallback sichtbar, wenn ein lokales Bild nicht gelesen werden kann.
  plan.addEventListener("error", (ev) => { if (ev.target.tagName === "IMG") ev.target.hidden = true; }, true);
  zeichnen();
}
