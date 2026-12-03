/* Living-Dex-Planer im HOME-Reiter. Spieldaten einmal laden, Auswahl und Mengen im Browser halten. */
"use strict";

function homeUnteransichten(aktiv) {
  return `<nav class="home-sub" aria-label="HOME-Ansichten">${[
    ["boxen", "#home", "HOME-Boxen"],
    ["fortschritt", "#fortschritt", "Fortschritt"],
    ["planer", "#home/planer", "Living-Dex-Planer"],
  ].map(([id, href, name]) => `<a class="btn small${id === aktiv ? " on" : ""}" href="${href}"${id === aktiv ? ' aria-current="page"' : ""}>${name}</a>`).join("")}</nav>`;
}

function livingDexSoloarten(e, dlc) {
  const belege = new Map();
  for (const [arten, text] of [
    [e.fang, "PokéAPI-Fundort"],
    [e.fang_pkhex, "PKHeX-Fundort"],
    [e.nester, "Reguläres Dyna-Raid-Nest · PokéAPI"],
    [e.starter, "Starterwahl · PokéAPI"],
    [e.geschenke, "Spielgeschenk · PokéAPI"],
    ...(dlc ? [[dlc.nester, `Reguläres Dyna-Raid-Nest · ${dlc.name}`], [dlc.fang, `PokéAPI-Fundort · ${dlc.name}`], [dlc.geschenke, `Spielgeschenk · ${dlc.name}`]] : []),
    ...[...e.belege, ...(dlc?.belege || [])].map((b) => [b.arten, `${b.weg} · ${b.titel} · ${b.umfang}`]),
  ]) {
    for (const art of arten) {
      if (!belege.has(art)) belege.set(art, []);
      belege.get(art).push(text);
    }
  }
  const levelwege = [...e.levelwege, ...(dlc?.levelwege || [])];
  const zuchtwege = [...e.zuchtwege, ...(dlc?.zuchtwege || [])];
  // Erst innerhalb derselben Edition entwickeln. Das Ergebnis kommt erst danach in die Vereinigung.
  let neu;
  do {
    neu = false;
    for (const w of levelwege) {
      if (belege.has(w.von) && !belege.has(w.art)) {
        belege.set(w.art, [w]);
        neu = true;
      }
    }
    if (belege.has(132)) {  // Ditto und das andere Elterntier müssen in derselben Edition erreichbar sein.
      for (const w of zuchtwege) {
        if (belege.has(w.von) && !belege.has(w.art)) {
          belege.set(w.art, [w]);
          neu = true;
        }
      }
    }
  } while (neu);
  return belege;
}

function livingDexAbdeckung(editionen, wahl, erweiterungen, istErhalt) {
  const treffer = new Map(), luecken = [], solo = new Map();
  let anzahl = 0;
  for (const e of editionen) {
    if (!wahl.has(e.id)) continue;
    anzahl++;
    const dlc = erweiterungen.has(e.id) ? e.dlc : null;
    const basis = new Set(e.dex);
    if (istErhalt) {
      const ergebnis = livingDexSoloarten(e, dlc);
      solo.set(e.id, ergebnis);
      if (!ergebnis.size) luecken.push(e.name);
      if (dlc && ![dlc.fang, dlc.nester, dlc.geschenke, dlc.belege].some((wege) => wege.length) &&
          !dlc.levelwege.some((w) => ergebnis.has(w.von)) &&
          !(ergebnis.has(132) && dlc.zuchtwege.some((w) => ergebnis.has(w.von)))) {
        luecken.push(`${e.name} · ${dlc.name}`);
      }
    } else {
      if (e.dex === null || e.dex_luecke) luecken.push(e.name);
      if (dlc?.luecke) luecken.push(`${e.name} · ${dlc.name}`);
      for (const art of dlc?.dex || []) basis.add(art);
    }
    for (const art of istErhalt ? solo.get(e.id).keys() : basis) {
      if (!treffer.has(art)) treffer.set(art, []);
      treffer.get(art).push(e);
    }
  }
  return {treffer, luecken, anzahl, solo};
}

function livingDexSchwestern(editionen, wahl, artenNachId) {
  const gruppen = new Map();
  for (const e of editionen) {
    if (!gruppen.has(e.spiel)) gruppen.set(e.spiel, []);
    gruppen.get(e.spiel).push(e);
  }
  return [...gruppen.values()].filter((es) => es.length > 1 && es.some((e) => wahl.has(e.id))).map((es) => {
    const jeEdition = es.map((e) => livingDexSoloarten(e));
    const zeilen = es.map((e, i) => {
      const nurHier = [...jeEdition[i].keys()].filter((art) => !jeEdition.some((menge, j) => i !== j && menge.has(art)));
      const namen = nurHier.sort((a, b) => a - b).map((id) => esc(artenNachId.get(id).name));
      const summe = jeEdition[i].size;
      return `<details class="ld-variant"><summary><strong>${esc(e.name)}</strong> ·
        ${summe ? `${summe} belegt, ${namen.length} nur hier belegt` : "keine Erhaltsbelege"}${wahl.has(e.id) ? " · ausgewählt" : ""}</summary>
        <p class="hint">${namen.join(", ") || "Keine zusätzlichen Belege im Vergleich."}</p></details>`;
    });
    return `<div class="ld-paar">${zeilen.join("")}</div>`;
  }).join("");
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
  const gruppen = new Map(), quellen = new Map();
  for (const e of d.editionen) {
    if (!gruppen.has(e.gen)) gruppen.set(e.gen, []);
    gruppen.get(e.gen).push(e);
    for (const b of [...e.belege, ...(e.dlc?.belege || [])]) quellen.set(b.url, b);
  }
  const karte = (e) => {
    const an = wahl.has(e.id);
    return `<div class="ld-edition" data-gruppe="${esc(e.spiel)}">
      <button type="button" class="ld-cover" data-wahl="${esc(e.id)}" aria-label="${esc(e.name)}" aria-pressed="${an}">
        ${e.cover ? `<img src="${esc(e.cover)}" loading="lazy" alt="">` : ""}
        <strong>${esc(e.name)}</strong><small>${an ? "Ausgewählt" : "Nicht gewählt"}</small>
      </button>
      <label class="ld-besitz">Besitz <select data-besitz="${esc(e.id)}" aria-label="Besitz für ${esc(e.name)}">
        ${["Offen", "Besessen", "Geplant"].map((s) =>
          `<option value="${s}"${s === besitz.get(e.id) ? " selected" : ""}>${s === "Besessen" ? "Vorhanden" : s}</option>`).join("")}
      </select></label>
      ${e.dlc ? `<label class="ld-dlc" data-tip="Berücksichtigt verfügbare Dex- und Erhaltsdaten des DLC dieser Edition"><input type="checkbox" data-ld-dlc="${esc(e.id)}"
        ${an && erweiterungen.has(e.id) ? "checked" : ""} ${an ? "" : "disabled"}> ${esc(e.dlc.name)}</label>` : ""}
    </div>`;
  };
  main.innerHTML = `<section class="box ld">
    <div class="bar ld-kopf"><h2>Living-Dex-Planer</h2><span class="grow"></span>${homeUnteransichten("planer")}</div>
    <div class="ld-kurz">
      <label class="ld-modus">Auswertung <select id="ld-modus"><option value="dex">Pokédex</option>
        <option value="erhalt">Solo-Erhalt je Edition</option></select></label>
      <h3 id="ld-abdeckung">Pokédex-Abdeckung</h3>
      <p id="ld-zahlen" role="status"></p>
      <p id="ld-luecken" class="hint"></p>
    </div>
    <div class="ld-layout">
      <section aria-labelledby="ld-editionen" class="ld-auswahl">
        <h3 id="ld-editionen">Editionen</h3>
        <p class="hint">Klicke auf eine Edition, um sie mitzurechnen. „Besitz“ ist deine Merkliste.</p>
        ${[...gruppen].map(([gen, es], i) => `<details class="sub"${i < 2 || es.some((e) => wahl.has(e.id)) ? " open" : ""}>
          <summary>Generation ${gen}</summary><div class="ld-covergrid">${es.map(karte).join("")}</div></details>`).join("") ||
          '<p class="hint">Der lokale Import enthält keine Editionen.</p>'}
      </section>
      <section aria-labelledby="ld-abdeckung">
        <details class="sub">
          <summary>Datengrundlage</summary>
          <p class="hint">${esc(d.quelle)}. Dateistand ${esc(d.datenstand)} (UTC). Die Arten stammen aus dem Nationaldex-Bestand des lokalen Imports.
            Die Pokédex-Auswertung verwendet die gemeinsamen Regional- und DLC-Listen. Der Spielpatch ist unbekannt.</p>
          <p class="hint">Solo-Erhalt zählt belegte Fänge und Spielgeschenke sowie einfache Level-Entwicklungen in derselben
            Edition. Alle belegten Starter zählen über mehrere Durchläufe. In Galar und Paldea zählen reguläre eigene Raids. In Paldea zählen auch belegte Eier mit Ditto und einem erreichbaren Elterntier. Tausch und Events bleiben außen vor.</p>
          <p class="hint">${d.exportstand ? `Living Form Dex · letzter übernommener Export ${esc(deTime(d.exportstand))} · ${esc(d.exporthash)}` :
            "Living Form Dex fehlt im lokalen Bestand. Der nächste erfolgreiche Abgleich ergänzt die Editionsdaten."}</p>
          <ul class="hint">${[...quellen.values()].map((b) => `<li><a href="${esc(b.url)}" target="_blank" rel="noopener">${esc(b.titel)}</a></li>`).join("")}</ul>
          <p class="hint">Ohne Auswertung: ${d.unbekannt.map(esc).join(", ")}.</p>
        </details>
        <section id="ld-schwestern" hidden>
          <h3>Schwesterversionen im Vergleich</h3>
          <p class="hint">Vergleich der Basisspiele. „Nur hier belegt“ bedeutet, dass für die andere Edition kein Nachweis vorliegt.</p>
          <div></div>
        </section>
        <details class="sub" id="ld-generationen"><summary>Nach Generation</summary><div></div></details>
        <div id="ld-liste" hidden>
          <div class="bar ld-filter">
            <label>Zeigen <select id="ld-filter"><option value="">Alle Arten</option><option value="ja">Im Dex</option>
              <option value="nein">Kein Eintrag im Import</option><option value="unbekannt">Ungeklärt</option></select></label>
            <label>Sortieren <select id="ld-sort"><option value="art">Nationaldex</option><option value="name">Name</option>
              <option value="gen">Generation</option></select></label>
          </div>
          <div class="scroll"><table class="rows ld-tabelle">
            <thead><tr><th scope="col">Nr.</th><th scope="col">Pokémon</th><th scope="col">Gen.</th><th scope="col" id="ld-statuskopf">Dex-Status</th></tr></thead>
            <tbody></tbody></table></div>
          <div class="bar ld-seiten"><button type="button" class="small" data-ld-seite="-1">Zurück</button>
            <span class="hint" id="ld-seitenstand" aria-live="polite"></span><button type="button" class="small" data-ld-seite="1">Weiter</button></div>
        </div>
      </section>
    </div>
  </section>`;
  const plan = $(".ld", main);
  const artenNachId = new Map(d.arten.map((a) => [a.art, a]));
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
  const filter = $("#ld-filter", liste), sort = $("#ld-sort", liste), modus = $("#ld-modus", plan);
  const schwestern = $("#ld-schwestern", plan), istErhalt = () => modus.value === "erhalt";
  const [zurueck, weiter] = $$("[data-ld-seite]", liste);
  modus.value = store.get("livingDexModus", "dex") === "erhalt" ? "erhalt" : "dex";

  function modusZeichnen() {
    $("#ld-abdeckung", plan).textContent = istErhalt() ? "Belegter Solo-Erhalt" : "Pokédex-Abdeckung";
    $("#ld-statuskopf", liste).textContent = istErhalt() ? "Erhalt in der Auswahl" : "Dex-Status";
    $('option[value="ja"]', filter).textContent = istErhalt() ? "Belegt" : "Im Dex";
    $('option[value="nein"]', filter).hidden = istErhalt();
    filter.value = "";
  }

  function zeichnen() {
    const {treffer, luecken, anzahl, solo} = livingDexAbdeckung(d.editionen, wahl, erweiterungen, istErhalt());
    const vergleich = istErhalt() ? livingDexSchwestern(d.editionen, wahl, artenNachId) : "";
    $("div", schwestern).innerHTML = vergleich;
    schwestern.hidden = !vergleich;
    const nenner = d.arten.length;
    zeichneSummen(treffer, nenner, luecken, anzahl);
    if (!anzahl || !nenner) return;
    const ohneEintrag = istErhalt() || luecken.length ? "unbekannt" : "nein";
    const zeilen = d.arten.filter((a) => !filter.value || filter.value === (treffer.has(a.art) ? "ja" : ohneEintrag));
    if (sort.value === "name") zeilen.sort((a, b) => kollator.compare(a.name, b.name) || a.art - b.art);
    if (sort.value === "gen") zeilen.sort((a, b) => a.gen - b.gen || a.art - b.art);
    const start = seite * seitenlaenge;
    tbody.innerHTML = zeilen.slice(start, start + seitenlaenge).map((a) => {
      const editionen = treffer.get(a.art);
      const status = editionen ? `${istErhalt() ? "Belegt" : "Im Dex"} · ${editionen.map((e) => esc(e.name)).join(", ")}` :
        ohneEintrag === "unbekannt" ? "Ungeklärt" : "Kein Eintrag im Import";
      const belege = istErhalt() && editionen?.flatMap((e) => solo.get(e.id).get(a.art).map((w) => {
        const elternteil = artenNachId.get(w.von)?.name;
        const weg = typeof w === "string" ? w : w.level ? `aus ${elternteil} ab Level ${w.level}` : `Ei von ${elternteil} mit Ditto`;
        return `<li>${esc(e.name)} · ${esc(weg)}</li>`;
      }));
      return `<tr><td>${a.art}</td><td>${a.id ? `<a href="#pokemon/${a.id}">${esc(a.name)}</a>` : esc(a.name)}</td><td>${a.gen}</td>
        <td>${belege ? `<details><summary>${status}</summary><ul class="hint">${belege.join("")}</ul></details>` : status}</td></tr>`;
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
    const status = istErhalt() ? "mit Erhaltsbeleg" : `im Dex${luecken.length ? "" : ` (${anteil(treffer.size, nenner)})`}`;
    zahlen.innerHTML = `<strong>${format.format(treffer.size)} von ${format.format(nenner)} Arten</strong> ${status} ·
      ${format.format(offen)} ${istErhalt() || luecken.length ? "ungeklärt" : "ohne Eintrag im Import"}`;
    lueckenEl.textContent = istErhalt() ? `Belegter Teilbestand. Starter zählen über mehrere Durchläufe.${luecken.length ?
      ` Für ${luecken.join(", ")} fehlen Erhaltsbelege.` : ""}` :
      luecken.length ? `Dex-Daten fehlen ganz oder teilweise für ${luecken.join(", ")}.` : "";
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
    if (feld === modus) {
      store.set("livingDexModus", modus.value);
      modusZeichnen();
    }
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
  modusZeichnen();
  zeichnen();
}
