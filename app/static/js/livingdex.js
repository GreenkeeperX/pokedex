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
  const quellen = [...e.belege, ...(dlc?.belege || [])];
  for (const [arten, text] of [
    [e.fang, "PokéAPI-Fundort"],
    [e.fang_pkhex, "PKHeX-Fundort"],
    [e.nester, "Reguläres Dyna-Raid-Nest · PokéAPI"],
    [e.starter, "Starterwahl · PokéAPI"],
    [e.geschenke, "Spielgeschenk · PokéAPI"],
    ...(dlc ? [[dlc.nester, `Reguläres Dyna-Raid-Nest · ${dlc.name}`], [dlc.fang, `PokéAPI-Fundort · ${dlc.name}`], [dlc.geschenke, `Spielgeschenk · ${dlc.name}`]] : []),
    ...quellen.filter((b) => b.von == null).map((b) => [b.arten, `${b.weg} · ${b.titel} · ${b.umfang}`]),
  ]) {
    for (const art of arten) {
      if (!belege.has(art)) belege.set(art, []);
      belege.get(art).push(text);
    }
  }
  const entwicklungen = [...e.levelwege, ...(dlc?.levelwege || []),
    ...quellen.filter((b) => b.von != null).flatMap((b) => b.arten.map((art) => ({art, von: b.von, bedingung: b.weg})))];
  const zuchtwege = [...e.zuchtwege, ...(dlc?.zuchtwege || [])];
  // Erst innerhalb derselben Edition entwickeln. Das Ergebnis kommt erst danach in die Vereinigung.
  let neu;
  do {
    neu = false;
    for (const w of entwicklungen) {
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
      if (dlc && ![dlc.fang, dlc.nester, dlc.geschenke].some((wege) => wege.length) &&
          !dlc.belege.some((b) => b.von == null || ergebnis.has(b.von)) &&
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
  const [d, marken] = await Promise.all([api("/api/livingdex"),
    api("/api/livingdex/sammlung").catch(teil("Sammlungsmarken", null))]);
  if (rid !== RID) return;

  const ausSpeicher = (key) => {
    const wert = store.get(key, []);
    return new Set(Array.isArray(wert) ? wert : []);
  };
  const wahl = ausSpeicher("livingDexWahl");
  const erweiterungen = ausSpeicher("livingDexDlc");
  const dlcBesitz = ausSpeicher("livingDexDlcBesitz");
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
    return `<div class="ld-edition" style="--edition:#${esc(e.farbe)}" data-gruppe="${esc(e.spiel)}">
      <button type="button" class="ld-cover" data-wahl="${esc(e.id)}" aria-label="${esc(e.name)}" aria-pressed="${an}">
        <span class="ld-huelle"><span aria-hidden="true" class="ld-monogramm">${esc(e.name.slice(0, 2).toUpperCase())}</span>
          ${e.cover ? `<img src="${esc(e.cover)}" loading="lazy" alt="">` : ""}</span>
        <span class="ld-titel"><strong>${esc(e.name)}</strong><small>${an ? "✓ Im Vergleich" : "Vergleichen"}</small></span>
      </button>
      <div class="ld-marken">${[["Besessen", "Vorhanden"], ["Geplant", "Geplant"]].map(([wert, text]) =>
        `<button type="button" class="small" data-besitz="${esc(e.id)}" data-wert="${wert}" aria-label="${text} · ${esc(e.name)}"
        aria-pressed="${besitz.get(e.id) === wert}">${text}</button>`).join("")}</div>
      ${e.dlc ? `<label class="ld-dlc" data-tip="Berücksichtigt verfügbare Dex- und Erhaltsdaten des DLC dieser Edition"><input type="checkbox" data-ld-dlc="${esc(e.id)}"
        ${an && erweiterungen.has(e.id) ? "checked" : ""} ${an ? "" : "disabled"}> ${esc(e.dlc.name)}</label>
      <button type="button" class="small ld-dlc-besitz" data-dlc-besitz="${esc(e.id)}" aria-pressed="${dlcBesitz.has(e.id)}">DLC vorhanden</button>` : ""}
    </div>`;
  };
  main.innerHTML = `<section class="box ld">
    <div class="bar ld-kopf"><h2>Living-Dex-Planer</h2><span class="grow"></span>${homeUnteransichten("planer")}</div>
    <div class="ld-kurz">
      <h3 id="ld-abdeckung">Pokédex-Abdeckung</h3>
      <p id="ld-zahlen" role="status"></p>
      <div id="ld-balken"></div>
      <p id="ld-luecken" class="hint"></p>
    </div>
    <div class="ld-layout">
      <section aria-labelledby="ld-editionen" class="ld-auswahl">
        <h3 id="ld-editionen">Editionen</h3>
        <p class="hint">Wähle Cover für den Vergleich. Mit „Vorhanden“ merkst du dir deine Spiele.</p>
        <button class="small" id="ld-bestand">Vorhandene Editionen vergleichen</button>
        ${[...gruppen].map(([gen, es], i) => `<details class="sub"${i < 2 || es.some((e) => wahl.has(e.id)) ? " open" : ""}>
          <summary>Generation ${gen}</summary><div class="ld-covergrid">${es.map(karte).join("")}</div></details>`).join("") ||
          '<p class="hint">Der lokale Import enthält keine Editionen.</p>'}
      </section>
      <section aria-labelledby="ld-abdeckung">
        <section class="ld-kauf"><h3>Welche Edition ergänzt meine Auswahl?</h3>
          <label>Ausgangspunkt <select id="ld-ausgang"><option value="wahl">Vergleichsauswahl</option>
            <option value="besitz">Meine vorhandenen Spiele und DLCs</option></select></label>
          <label>Plattform <select id="ld-plattform"><option value="">Alle Plattformen</option>${[...new Set(d.editionen.map((e) => e.plattform).filter(Boolean))]
            .map((n) => `<option>${esc(n)}</option>`).join("")}</select></label>
          <div id="ld-spitze"></div>
          <details class="sub" id="ld-plus"><summary>Zusätzliche Arten je Kauf</summary><div></div></details>
          <label>Ziel <select id="ld-kaufziel"><option value="spiele">Möglichst wenige zusätzliche Editionen</option>
            <option value="kaeufe">Möglichst wenige Käufe einschließlich DLC</option></select></label>
          <button class="small" id="ld-kombi">Kombination berechnen</button><div id="ld-vorschlag" role="status"></div>
        </section>
        <details class="sub">
          <summary>Datengrundlage und Regionaldex</summary>
          <label class="ld-modus">Ansicht <select id="ld-modus"><option value="erhalt">Solo-Erhalt je Edition</option>
            <option value="dex">Einträge im Regionaldex</option></select></label>
          <p class="hint">Der Regionaldex listet die Pokémon einer Region. Für die Kaufplanung zählt ein belegter Weg,
            auf dem du die Art in genau dieser Edition selbst erhältst.</p>
          <p class="hint">${esc(d.quelle)}. Dateistand ${esc(d.datenstand)} (UTC). Die Arten stammen aus dem Nationaldex-Bestand des lokalen Imports.
            Die Pokédex-Auswertung verwendet die gemeinsamen Regional- und DLC-Listen. Der Spielpatch ist unbekannt.</p>
          <p class="hint">Solo-Erhalt zählt belegte Fänge und Spielgeschenke sowie belegte Entwicklungen in derselben
            Edition. Alle belegten Starter zählen über mehrere Durchläufe. In Galar und Paldea zählen reguläre eigene Raids. In Paldea zählen auch belegte Eier mit Ditto und einem erreichbaren Elterntier. Tausch und Events bleiben außen vor.</p>
          <p class="hint">${d.exportstand ? `Living Form Dex · letzter übernommener Export ${esc(deTime(d.exportstand))} · ${esc(d.exporthash)}` :
            "Living Form Dex fehlt im lokalen Bestand. Der nächste erfolgreiche Abgleich ergänzt die Editionsdaten."}</p>
          <ul class="hint">${[...quellen.values()].map((b) => `<li><a href="${esc(b.url)}" target="_blank" rel="noopener">${esc(b.titel)}</a></li>`).join("")}</ul>
          <p class="hint">Ohne Auswertung: ${d.unbekannt.map(esc).join(", ")}.</p>
        </details>
        <details class="sub" id="ld-schwestern" hidden>
          <summary>Schwesterversionen im Vergleich</summary>
          <p class="hint">Vergleich der Basisspiele. „Nur hier belegt“ bedeutet, dass für die andere Edition kein Nachweis vorliegt.</p>
          <div></div>
        </details>
        <details class="sub" id="ld-generationen"><summary>Nach Generation</summary><div></div></details>
      </section>
    </div>
    <details class="sub" id="ld-liste" hidden><summary>Pokémon im Vergleich</summary>
          <div class="bar ld-filter">
            <label>Zeigen <select id="ld-filter"><option value="">Alle Arten</option><option value="ja">Im Dex</option>
              <option value="nein">Kein Eintrag im Import</option><option value="unbekannt">Ungeklärt</option></select></label>
            <label>Ansicht <select id="ld-darstellung"><option value="beleg">Erhaltswege</option><option value="box">Boxenraster</option></select></label>
            <label>Sortieren <select id="ld-sort"><option value="art">Nationaldex</option><option value="name">Name</option>
              <option value="gen">Generation</option></select></label>
          </div>
          <div class="hgrid ld-raster" hidden></div>
          <div class="scroll"><table class="rows ld-tabelle">
            <thead><tr><th scope="col">Nr.</th><th scope="col">Pokémon</th><th scope="col">Gen.</th><th scope="col" id="ld-statuskopf">Dex-Status</th></tr></thead>
            <tbody></tbody></table></div>
          <div class="bar ld-seiten"><button type="button" class="small" data-ld-seite="-1">Zurück</button>
            <span class="hint" id="ld-seitenstand" aria-live="polite"></span><button type="button" class="small" data-ld-seite="1">Weiter</button></div>
    </details>
    <details class="sub" id="ld-persoenlich"><summary>Meine Sammlung und Shiny-Ziele</summary><div></div></details>
    <details class="sub" id="ld-lager"><summary>Boxen- und Transferplan</summary><div></div></details>
    <details class="sub"><summary>Pokémon Champions</summary><p>Besucher können von HOME nach Champions und zurück.
      In Champions rekrutierte Pokémon bleiben dort. Für die Besuchsfähigkeit zählt die konkrete Form. Das Kampfreglement gilt je Saison.</p>
      <p><a href="https://champions.pokemon.com/de-de/pokemon/" target="_blank" rel="noopener">Offizielle Besuchsregeln</a>
      · <a href="https://champions.pokemon.com/de-de/gameplay/" target="_blank" rel="noopener">Kampfregeln</a></p><div id="ld-champions"></div></details>
    <details class="sub" id="ld-sicherung"><summary>Plan sichern und einlesen</summary><div></div></details>
  </section>`;
  const plan = $(".ld", main);
  const artenNachId = new Map(d.arten.map((a) => [a.art, a]));
  const mengen = new Map();
  for (const art of d.arten) {
    if (!mengen.has(art.gen)) mengen.set(art.gen, []);
    mengen.get(art.gen).push(art.art);
  }
  const zusammen = [...mengen].sort(([a], [b]) => a - b);
  const seitenlaenge = 30;
  let seite = 0;
  const format = new Intl.NumberFormat("de-DE");
  const kollator = new Intl.Collator("de-DE");
  const zahlen = $("#ld-zahlen", plan), lueckenEl = $("#ld-luecken", plan), liste = $("#ld-liste", plan);
  const nachGen = $("#ld-generationen", plan), tbody = $("tbody", liste);
  const filter = $("#ld-filter", liste), sort = $("#ld-sort", liste), modus = $("#ld-modus", plan);
  const schwestern = $("#ld-schwestern", plan), istErhalt = () => modus.value === "erhalt";
  const [zurueck, weiter] = $$("[data-ld-seite]", liste);
  modus.value = store.get("livingDexAnsicht", "erhalt") === "dex" ? "dex" : "erhalt";
  const bestand = new Map(d.editionen.map((e) => [e.id, livingDexSoloarten(e)]));
  const erweitert = new Map(d.editionen.filter((e) => e.dlc).map((e) => [e.id, livingDexSoloarten(e, e.dlc)]));
  const wege = (e, dlc) => (dlc ? erweitert : bestand).get(e.id);
  let angebote = [], restarten = [];
  const artnamen = (ids) => ids.map((id) => artenNachId.get(id)?.name).filter(Boolean).sort(kollator.compare).map(esc).join(", ");
  livingDexSicherung($("#ld-sicherung div", plan), d);
  // Formenauswahl und Lagerberechnung erst öffnen, wenn sie gebraucht werden.
  const lagerfach = $("#ld-lager", plan), sammlungsfach = $("#ld-persoenlich", plan);
  let lager, sammlung;
  function zusatzZeichnen() {
    if (lagerfach.open) {
      lager ||= livingDexLager($("div", lagerfach), d, wege);
      lager(wahl, erweiterungen);
    }
    if (sammlungsfach.open) {
      sammlung ||= livingDexSammlung($("div", sammlungsfach), d, marken);
      sammlung(wahl);
    }
  }
  for (const fach of [lagerfach, sammlungsfach]) fach.addEventListener("toggle", zusatzZeichnen);
  function kaufZeichnen(basis) {
    const vorhanden = $("#ld-ausgang", plan).value === "besitz";
    const grundspiele = vorhanden ? new Set([...besitz].filter(([, wert]) => wert === "Besessen").map(([id]) => id)) : wahl;
    const pakete = vorhanden ? dlcBesitz : erweiterungen;
    if (vorhanden) basis = livingDexAbdeckung(d.editionen, grundspiele, pakete, true).treffer;
    angebote = livingDexAngebote(d.editionen, grundspiele, pakete, basis, wege, $("#ld-plattform", plan).value);
    const erreichbar = new Set([...basis.keys(), ...angebote.flatMap((p) => p.neu)]);
    restarten = d.arten.filter((a) => !erreichbar.has(a.art)).map((a) => a.art);
    $("#ld-vorschlag", plan).textContent = "";
    const beste = angebote.filter((p) => p.neu.length && p.kosten === 1).slice(0, 3);
    $("#ld-spitze", plan).innerHTML = beste.map((p) => {
      const e = d.editionen.find((e) => e.id === p.edition);
      return `<div class="ld-rang" style="--edition:#${esc(e.farbe)}"><span>${esc(p.name)}</span><b>+${p.neu.length} Arten</b></div>`;
    }).join("");
    $("#ld-plus div", plan).innerHTML = angebote.map((p, i) => `<details class="ld-angebot" data-angebot="${i}"><summary>
      <b>+${p.neu.length}</b> ${esc(p.name)}</summary><p class="hint"></p></details>`).join("") ||
      '<p class="hint">Alle Angebote dieser Plattform sind bereits ausgewählt.</p>';
  }


  $("#ld-plus", plan).addEventListener("toggle", (ev) => {
    const zeile = ev.target;
    if (zeile.open && zeile.hasAttribute("data-angebot")) {
      $("p", zeile).innerHTML = artnamen(angebote[+zeile.dataset.angebot].neu) || "Die Auswahl enthält bereits alle hier belegten Arten.";
    }
  }, true);

  function modusZeichnen() {
    $("#ld-abdeckung", plan).textContent = istErhalt() ? "Belegter Solo-Erhalt" : "Pokédex-Abdeckung";
    $("#ld-statuskopf", liste).textContent = istErhalt() ? "Erhalt in der Auswahl" : "Dex-Status";
    $('option[value="ja"]', filter).textContent = istErhalt() ? "Belegt" : "Im Dex";
    $('option[value="nein"]', filter).hidden = istErhalt();
    filter.value = "";
  }

  function zeichnen(auswahlNeu = true) {
    const {treffer, luecken, anzahl, solo} = livingDexAbdeckung(d.editionen, wahl, erweiterungen, istErhalt());
    const soloBasis = istErhalt() ? treffer : livingDexAbdeckung(d.editionen, wahl, erweiterungen, true).treffer;
    if (auswahlNeu) {
      kaufZeichnen(soloBasis);
      zusatzZeichnen();
      const c = d.regeln.champions, besucher = d.formen.filter((f) => c.formen.includes(f.id));
      const ursprung = d.editionen.find((e) => e.id === c.edition);
      $("#ld-champions", plan).innerHTML = `<p>Für ${esc(ursprung?.name || "Z-A")} bestätigte Besucherformen:
        ${besucher.map((f) => esc(f.name)).join(", ") || "Keine im lokalen Formenkatalog"}.
        ${wahl.has(c.edition) ? `Für ${besucher.filter((f) => soloBasis.get(f.art)?.some((e) => e.id === c.edition)).length} dieser Formen ist die Art im Ursprungsspiel solo belegt.` : ""}
        <a href="${esc(c.quelle)}" target="_blank" rel="noopener">HOME-Beleg · ${esc(c.stand)}</a></p>`;
      $("#ld-bestand", plan).disabled = ![...besitz.values()].includes("Besessen");
      const vergleich = istErhalt() ? livingDexSchwestern(d.editionen, wahl, artenNachId) : "";
      $("div", schwestern).innerHTML = vergleich;
      schwestern.hidden = !vergleich;
    }
    const nenner = d.arten.length;
    zeichneSummen(treffer, nenner, luecken, anzahl);
    if (!anzahl || !nenner) return;
    const ohneEintrag = istErhalt() || luecken.length ? "unbekannt" : "nein";
    const zeilen = d.arten.filter((a) => !filter.value || filter.value === (treffer.has(a.art) ? "ja" : ohneEintrag));
    if (sort.value === "name") zeilen.sort((a, b) => kollator.compare(a.name, b.name) || a.art - b.art);
    if (sort.value === "gen") zeilen.sort((a, b) => a.gen - b.gen || a.art - b.art);
    const start = seite * seitenlaenge;
    const seitenarten = zeilen.slice(start, start + seitenlaenge);
    const raster = $(".ld-raster", liste);
    raster.hidden = $("#ld-darstellung", liste).value !== "box";
    $(".scroll", liste).hidden = !raster.hidden;
    raster.innerHTML = raster.hidden ? "" : seitenarten.map((a) => {
      const tag = a.id ? "a" : "span";
      const status = treffer.has(a.art) ? (istErhalt() ? "Solo belegt" : "Im Regionaldex") : "Ohne Nachweis";
      return `<${tag} class="hp${treffer.has(a.art) ? " hat" : ""}" ${a.id ? `href="#pokemon/${a.id}"` : ""}
        aria-label="${esc(a.name)} · ${status}" data-tip="${esc(a.name)} · ${status}">
        ${a.id ? img(a.id) : ""}<span>${esc(a.name)}</span></${tag}>`;
    }).join("");
    tbody.innerHTML = seitenarten.map((a) => {
      const editionen = treffer.get(a.art);
      const status = editionen ? `${istErhalt() ? "Belegt" : "Im Dex"} · ${editionen.map((e) => esc(e.name)).join(", ")}` :
        ohneEintrag === "unbekannt" ? "Ungeklärt" : "Kein Eintrag im Import";
      const belege = istErhalt() && editionen?.flatMap((e) => solo.get(e.id).get(a.art).map((w) => {
        const elternteil = artenNachId.get(w.von)?.name;
        const weg = typeof w === "string" ? w : w.bedingung ? `aus ${elternteil} · ${w.bedingung}` :
          w.level ? `aus ${elternteil} ab Level ${w.level}` : `Ei von ${elternteil} mit Ditto`;
        return `<li>${esc(e.name)} · ${esc(weg)}</li>`;
      }));
      const gruende = [];
      if (istErhalt()) {
        for (const e of d.editionen.filter((e) => wahl.has(e.id))) {
          if (editionen?.includes(e)) continue;
          const teile = [e.hinweise?.basis, ...(erweiterungen.has(e.id) ? [e.hinweise?.dlc] : [])];
          const grund = teile.flatMap((t) => Object.entries(t || {}).filter(([, ids]) => ids.includes(a.art)).map(([k]) => k));
          if (!erweiterungen.has(e.id) && e.dlc && wege(e, true).has(a.art)) grund.push("Im DLC belegt");
          gruende.push(`<li>${esc(e.name)} · ${esc([...new Set(grund)].join(", ") || "Kein Solo-Weg im lokalen Bestand")}</li>`);
        }
      }
      return `<tr><td>${a.art}</td><td>${a.id ? `<a href="#pokemon/${a.id}">${esc(a.name)}</a>` : esc(a.name)}</td><td>${a.gen}</td>
        <td>${belege || gruende.length ? `<details><summary>${status}</summary><ul class="hint">${[...(belege || []), ...gruende].join("")}</ul></details>` : status}</td></tr>`;
    }).join("") || '<tr><td colspan="4">Keine Arten für diesen Filter.</td></tr>';
    zurueck.disabled = seite === 0;
    weiter.disabled = start + seitenlaenge >= zeilen.length;
    $("#ld-seitenstand", liste).textContent = zeilen.length ? `${start + 1}–${Math.min(start + seitenlaenge, zeilen.length)} von ${format.format(zeilen.length)}` : "0 Arten";
  }

  function zeichneSummen(treffer, nenner, luecken, anzahl) {
    $("#ld-balken", plan).innerHTML = anzahl && nenner ? pbar(treffer.size, nenner) : "";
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

  function auswahlZeigen(knopf, an) {
    knopf.setAttribute("aria-pressed", an);
    $("small", knopf).textContent = an ? "✓ Im Vergleich" : "Vergleichen";
    const dlc = $("[data-ld-dlc]", knopf.parentElement);
    if (dlc) { dlc.disabled = !an; dlc.checked = an && erweiterungen.has(knopf.dataset.wahl); }
  }

  plan.addEventListener("click", (ev) => {
    if (ev.target.closest("#ld-kombi")) {
      const wenigeSpiele = $("#ld-kaufziel", plan).value === "spiele";
      const r = livingDexEinkauf(angebote, wenigeSpiele);
      $("#ld-vorschlag", plan).innerHTML = `<p><strong>${r.zusaetzlich ? `+${r.zusaetzlich} belegte Arten mit ${r.spiele} zusätzlichen Editionen und ${r.anzahl - r.spiele} DLC-Käufen` : "Keine zusätzlich belegten Arten"}</strong></p>
        <p>${r.produkte.map((p) => esc(p.name)).join(" · ")}</p><p class="hint">${r.minimum ? "Minimum für das gewählte Kaufziel und die belegten Arten." : "Beste gefundene Kombination im Suchzeitraum."}
        Basisspiel und DLC zählen je einmal. Die Rechnung gilt für den gewählten Ausgangspunkt und Plattformfilter.</p>
        <details><summary>${restarten.length} Arten auch mit dieser Kombination ungeklärt</summary>
        <p class="hint">${artnamen(restarten) || "Für jede Art ist mindestens ein Weg belegt."}</p></details>`;
      return;
    }
    const dlcMerk = ev.target.closest("[data-dlc-besitz]");
    if (dlcMerk) {
      const id = dlcMerk.dataset.dlcBesitz;
      if (dlcBesitz.has(id)) dlcBesitz.delete(id); else dlcBesitz.add(id);
      dlcMerk.setAttribute("aria-pressed", dlcBesitz.has(id));
      store.set("livingDexDlcBesitz", [...dlcBesitz]);
      zeichnen();
      return;
    }
    const merk = ev.target.closest("[data-besitz]");
    if (merk) {
      const {besitz: id, wert} = merk.dataset;
      if (besitz.get(id) === wert) besitz.delete(id); else besitz.set(id, wert);
      for (const b of $$("[data-besitz]", merk.parentElement)) b.setAttribute("aria-pressed", besitz.get(id) === b.dataset.wert);
      store.set("livingDexBesitz", Object.fromEntries(besitz));
      zeichnen();
      return;
    }
    if (ev.target.closest("#ld-bestand")) {
      wahl.clear();
      erweiterungen.clear();
      for (const [id, wert] of besitz) if (wert === "Besessen") {
        wahl.add(id);
        if (dlcBesitz.has(id)) erweiterungen.add(id);
      }
      store.set("livingDexDlc", [...erweiterungen]);
      for (const b of $$("[data-wahl]", plan)) auswahlZeigen(b, wahl.has(b.dataset.wahl));
      store.set("livingDexWahl", [...wahl]);
      seite = 0;
      zeichnen();
      return;
    }
    const knopf = ev.target.closest("button[data-wahl]");
    if (knopf) {
      const id = knopf.dataset.wahl, an = !wahl.has(id);
      if (an) wahl.add(id);
      else wahl.delete(id);
      auswahlZeigen(knopf, an);
      store.set("livingDexWahl", [...wahl]);
      seite = 0;
      zeichnen();
    }
    const blatt = ev.target.closest("button[data-ld-seite]");
    if (blatt) {
      seite += Number(blatt.dataset.ldSeite);
      zeichnen(false);
      if (blatt.disabled) (seite ? zurueck : weiter).focus();
    }
  });

  plan.addEventListener("change", (ev) => {
    const feld = ev.target;
    if (feld.closest("#ld-persoenlich, #ld-lager, #ld-sicherung")) return;
    if (feld === modus) {
      store.set("livingDexAnsicht", modus.value);
      modusZeichnen();
    }
    if (feld.matches("[data-ld-dlc]")) {
      if (feld.checked) erweiterungen.add(feld.dataset.ldDlc);
      else erweiterungen.delete(feld.dataset.ldDlc);
      store.set("livingDexDlc", [...erweiterungen]);
    }
    seite = 0;
    zeichnen(!feld.closest("#ld-liste"));
  });
  // Der Editionsname bleibt als Fallback sichtbar, wenn ein lokales Bild nicht gelesen werden kann.
  plan.addEventListener("error", (ev) => {
    if (ev.target.matches(".ld-huelle img")) ev.target.hidden = true;
  }, true);
  modusZeichnen();
  zeichnen();
}
