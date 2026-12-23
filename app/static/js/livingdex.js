/* Living-Dex-Planer im HOME-Reiter. Spieldaten einmal laden, Auswahl und Mengen im Browser halten. */
"use strict";

/* Zahl der zusätzlichen Arten, fett im einheitlichen Grün (0.92.0 als abgestufte Plakette; seit 0.96.0 wieder einfarbig,
   Wunsch User). max bleibt für die Aufrufer, wird aber nicht mehr gebraucht. */
function livingDexZahl(n, max, text = `+${n}`) {
  return `<b class="ld-zahl">${esc(text)}</b>`;
}

function homeUnteransichten(aktiv) {
  return `<nav class="home-sub" aria-label="HOME-Ansichten">${[
    ["boxen", "#home", "HOME-Boxen"],
    ["fortschritt", "#fortschritt", "Fortschritt"],
    ["planer", "#home/planer", "Living-Dex-Planer"],
  ].map(([id, href, name]) => `<a class="btn small${id === aktiv ? " on" : ""}" href="${href}"${id === aktiv ? ' aria-current="page"' : ""}>${name}</a>`).join("")}</nav>`;
}

// Ein Erhaltsweg als Text: belegter Weg (Text), Entwicklung ab Level, Entwicklung mit Bedingung oder Zucht mit Ditto.
function livingDexWegText(w, artenNachId) {
  if (typeof w === "string") return w;
  const elternteil = artenNachId.get(w.von)?.name || `#${w.von}`;
  return w.bedingung ? `${w.bedingung} · benötigt ${elternteil}` : w.level ? `aus ${elternteil} ab Level ${w.level}` : `Ei von ${elternteil} mit Ditto`;
}

/* Erhaltswege kurz als Marken: Art des Wegs und, wenn es kein Quellenname ist, das Wozu (Wahl, Ort, DLC); der ganze Text
   steht im Tooltip. Gleiche Kurzformen erscheinen einmal. */
const LD_QUELLEN = new Set(["PokéAPI", "PKHeX", "Bulbapedia", "Serebii", "PokéWiki", "Living Form Dex", "Basisspiel"]);
function livingDexWegChips(wege) {
  const kurz = new Map();
  for (const w of wege) {
    const [roh, ...rest] = w.split(" · "), art = roh.replace(/^(PokéAPI|PKHeX)-/, "");
    const zusatz = rest.filter((t) => !LD_QUELLEN.has(t));
    const k = zusatz.length && !w.startsWith("aus ") && !w.startsWith("Ei ") ? `${art} (${zusatz[0]})` : art;
    if (!kurz.has(k)) kurz.set(k, []);
    kurz.get(k).push(w);
  }
  return [...kurz].map(([k, voll]) => `<span class="cls" data-tip="${esc([...new Set(voll)].join("\n"))}">${esc(k)}</span>`).join(" ");
}

/* 0.99.7: Detailseite in Pokémon HOME: wo es die Art gibt, je Edition mit Weg, erst deine Auswahl (Living-Dex-Planer), dann
   die übrigen Editionen, je Generation; dazu laufende und frühere Events und Pokémon GO. Der Katalog lädt einmal je Seite. */
let LD_KATALOG = null;
// 0.99.11: Editionsfarben je Spielname (für Hover-Karten außerhalb des Planers); einmal je Seite aus dem Katalog
let LD_FARBEN = null;
async function livingDexSpielfarben() {
  if (LD_FARBEN) return LD_FARBEN;
  LD_KATALOG = LD_KATALOG || api("/api/livingdex", undefined, true).catch((e) => { LD_KATALOG = null; throw e; });
  const d = await LD_KATALOG.catch(teil("Editionsfarben", {editionen: []}));
  LD_FARBEN = new Map((S.meta?.spiele || []).map((g) => [g.name, d.editionen.filter((e) => e.spiel === g.kennung)]));
  return LD_FARBEN;
}
// 0.99.12: Spielname in Editionsfarbe (bei Spielpaaren jede Edition in ihrer Farbe) statt eines Punkts davor
// 0.99.14: überall Name in Editionsfarbe statt Punkt davor (Entscheidung 08.12.2026)
const livingDexEdName = (e, inhalt = esc(e.name)) => `<span class="edname" style="--edition:#${esc(e.farbe || "637788")}">${inhalt}</span>`;
function livingDexSpielFarbig(name) {
  const eds = LD_FARBEN?.get(name) || [];
  if (!eds.length) return esc(name);
  return name.split(" / ").map((teil) => {
    const e = eds.find((x) => x.name === teil) || eds[0];
    return livingDexEdName(e, esc(teil));
  }).join(" / ");
}
function livingDexErhaltBox(el, art, formId) {
  if (!el) return;
  LD_KATALOG = LD_KATALOG || api("/api/livingdex", undefined, true).catch((e) => { LD_KATALOG = null; throw e; });
  LD_KATALOG.then((d) => {
    if (!el.isConnected) return;
    const artenNachId = new Map(d.arten.map((a) => [a.art, a]));
    const wahl = new Set(store.get("livingDexWahl", []) || []);
    const dlcWahl = new Set(store.get("livingDexDlc", []) || []);
    const zeilen = [];
    for (const e of d.editionen) {
      // Mit DLC rechnen, wenn die Edition einen hat: in deiner Auswahl nur, wenn du ihn gewählt hast.
      const dlc = e.dlc && (!wahl.has(e.id) || dlcWahl.has(e.id)) ? e.dlc : null;
      const wege = livingDexSoloarten(e, dlc).get(art);
      if (wege) zeilen.push({e, wege: wege.map((w) => livingDexWegText(w, artenNachId))});
    }
    const sonder = d.regeln.sonderwege.filter((r) => r.art === art);
    const jetzt = Date.now();
    const gruppe = (liste) => {
      const gens = new Map();
      for (const z of liste) {
        if (!gens.has(z.e.gen)) gens.set(z.e.gen, []);
        gens.get(z.e.gen).push(z);
      }
      // Schwestereditionen (dasselbe Spiel) mit denselben Wegen in einer Zeile; 0.99.14: je Spiel eine eigene Zeile
      const zeile = (zs) => {
        const gleich = new Map();
        for (const z of zs) {
          const chips = livingDexWegChips(z.wege);
          const schluessel = `${z.e.spiel}\u0000${chips}`;
          if (!gleich.has(schluessel)) gleich.set(schluessel, {chips, eds: []});
          gleich.get(schluessel).eds.push(z.e);
        }
        return [...gleich.values()].map(({chips, eds}) => `<li><b>${eds.map((e) => livingDexEdName(e)).join(" / ")}</b> ${chips}</li>`).join("");
      };
      return [...gens].sort(([a], [b]) => b - a).map(([gen, zs]) => `<h3>Generation ${gen}</h3><ul class="ld-erhaltliste">${zeile(zs)}</ul>`).join("");
    };
    const meine = zeilen.filter((z) => wahl.has(z.e.id)), andere = zeilen.filter((z) => !wahl.has(z.e.id));
    const ohneWeg = d.editionen.filter((e) => wahl.has(e.id) && !meine.some((z) => z.e === e));
    const formHinweis = formId !== artenNachId.get(art)?.id ? "<p class=\"hint\">Gezählt wird die Art; ob eine Form in einer Edition vorkommt, steht im Pokémon-Reiter des Spiels.</p>" : "";
    el.innerHTML = `<h2 data-fold="erhalt">Erhalt in den Editionen</h2>${formHinweis}
      ${wahl.size ? `<details class="sub nosep" open><summary>In deiner Auswahl · ${meine.length} von ${wahl.size} Editionen</summary>
        ${meine.length ? gruppe(meine) : '<p class="hint">In keiner deiner Editionen ohne Events und Tausch belegt.</p>'}
        ${ohneWeg.length && meine.length ? `<p class="hint">Nicht in: ${ohneWeg.map((e) => livingDexEdName(e)).join(", ")}</p>` : ""}</details>` :
        '<p class="hint">Im <a href="#home/planer">Living-Dex-Planer</a> gewählte Editionen stehen hier zuerst.</p>'}
      <details class="sub"${wahl.size ? "" : " open"}><summary>${wahl.size ? "Weitere Editionen" : "Alle Editionen"} · ${andere.length}</summary>
        ${andere.length ? gruppe(andere) : '<p class="hint">Keine weitere Edition.</p>'}</details>
      ${sonder.length ? `<details class="sub"><summary>Events, Boni und Aktionen · ${sonder.length}</summary><ul class="ld-erhaltliste">${sonder.map((r) =>
        `<li><b>${r.editionen.map((id) => ((e) => e ? livingDexEdName(e) : esc(id))(d.editionen.find((e) => e.id === id))).join(" / ")}</b>
        ${r.bis ? (Date.parse(r.bis) > jetzt ? `<span class="ld-aktionsart">läuft bis ${esc(deTime(r.bis))}</span>` : `<span class="hint">bis ${esc(deTime(r.bis))}</span>`) : ""}
        <span class="hint">${esc(r.weg)}</span>${r.quelle ? ` <a href="${esc(r.quelle)}" target="_blank" rel="noopener">Quelle</a>` : ""}</li>`).join("")}</ul></details>` : ""}
      ${d.go?.arten?.includes(art) ? '<p class="hint">Pokémon GO: veröffentlicht, über HOME übertragbar (ob die Art gerade erscheint, wechselt).</p>' : ""}
      <p class="hint">Ohne Tausch mit anderen Spielern; Entwicklungen und Zucht innerhalb derselben Edition. Rechnung wie im <a href="#home/planer">Living-Dex-Planer</a>.</p>`;
  }).catch(teil("Erhaltswege", null));
}

// ohne: Arten aus Entweder-oder-Wahlen, die in diesem Durchgang nicht gewählt sind; ihre Linie fehlt dann mit.
// mitWahlen: Arten aus Entweder-oder-Wahlen zählen als Weg (für die Durchgänge aus, dort ohnehin ausgeschlossen).
// 0.99.19: Ohne Ausschluss hängt das Ergebnis nur an Edition und DLC. Es bleibt je Katalogobjekt gemerkt (der Katalog
// bleibt beim erneuten Öffnen derselbe, siehe api(…, true)); niemand verändert die zurückgegebene Map.
const LD_SOLO = new WeakMap();
function livingDexSoloarten(e, dlc, ohne = null, mitWahlen = true) {
  if (!ohne?.size && mitWahlen) {
    const merk = LD_SOLO.get(e) || new Map();
    LD_SOLO.set(e, merk);
    if (!merk.has(dlc || null)) merk.set(dlc || null, livingDexSoloartenNeu(e, dlc, null, true));
    return merk.get(dlc || null);
  }
  return livingDexSoloartenNeu(e, dlc, ohne, mitWahlen);
}
function livingDexSoloartenNeu(e, dlc, ohne, mitWahlen) {
  const belege = new Map();
  const quellen = [...e.belege, ...(dlc?.belege || [])];
  for (const [arten, text] of [
    [e.fang, "PokéAPI-Fundort"],
    [e.fang_pkhex, "PKHeX-Fundort"],
    [e.nester, "Reguläres Dyna-Raid-Nest · PokéAPI"],
    [e.starter, "Starterwahl · PokéAPI"],
    [e.geschenke, "Spielgeschenk · PokéAPI"],
    ...(mitWahlen ? (e.wahlen || []).filter((g) => (!g.dlc || dlc) && !g.form).map((g) => [g.arten, `Entweder-oder-Wahl · ${g.name} · ${g.quelle}`]) : []),
    ...(dlc ? [[dlc.nester, `Reguläres Dyna-Raid-Nest · ${dlc.name}`], [dlc.fang, `PokéAPI-Fundort · ${dlc.name}`], [dlc.geschenke, `Spielgeschenk · ${dlc.name}`]] : []),
    ...quellen.filter((b) => b.von == null).map((b) => [b.arten, `${b.weg} · ${b.titel} · ${b.umfang}`]),
  ]) {
    for (const art of arten) {
      if (ohne?.has(art)) continue;
      if (!belege.has(art)) belege.set(art, []);
      belege.get(art).push(text);
    }
  }
  const entwicklungen = [...e.levelwege, ...(dlc?.levelwege || []),
    ...quellen.filter((b) => b.von != null).flatMap((b) => b.arten.map((art) => ({art, von: b.von, braucht: b.braucht, bedingung: b.weg})))];
  const zuchtwege = [...e.zuchtwege, ...(dlc?.zuchtwege || [])];
  // Erst innerhalb derselben Edition entwickeln. Das Ergebnis kommt erst danach in die Vereinigung.
  let neu;
  do {
    neu = false;
    for (const w of entwicklungen) {
      if (belege.has(w.von) && !belege.has(w.art) && (!w.braucht || w.braucht.every((id) => belege.has(id)))) {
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

function livingDexAbdeckung(editionen, wahl, erweiterungen, istErhalt, ohne = null) {
  const treffer = new Map(), luecken = [], solo = new Map();
  let anzahl = 0;
  for (const e of editionen) {
    if (!wahl.has(e.id)) continue;
    anzahl++;
    const dlc = erweiterungen.has(e.id) ? e.dlc : null;
    const basis = new Set(e.dex);
    if (istErhalt) {
      const ergebnis = livingDexSoloarten(e, dlc, ohne?.get(e.id));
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

/* Durchgänge (0.99.0): Je Entweder-oder-Wahl (Starter, Fossil, Geschenk) gibt es in einem Durchgang nur eine Art.
   Eine Art braucht keinen eigenen Durchgang, wenn eine gewählte Edition sie ohne Wahl bietet. Die übrigen verteilt der Plan
   auf die Durchgänge der Editionen, die sie anbieten: zuerst die Arten mit den wenigsten Angeboten, zuerst in freie Plätze
   vorhandener Durchgänge, sonst mit einem weiteren Durchgang. Das ist eine Näherung, kein Beweis der kleinsten Zahl. ausschluss: was ein einziger Durchgang je Edition nicht bringt. */
/* 0.99.6: fest: was du in einem Durchgang schon gewählt oder festgelegt hast, je Edition und Wahl die Option je Durchgang
   ({"x|Starterwahl (Kalos)": {"0": "650"}}). Feste Optionen stehen vorab; der Rest verteilt sich um sie herum. */
// vorhanden: Arten, die schon als vorhanden gelten (Option „Vollständige Sammlung bis 3DS“); ihre Wahlen kosten keinen Durchgang.
// 0.99.23: Bietet eine Edition nichts außerhalb von vorhanden (alle Editionen bis 3DS), braucht sie keinen Durchgang: Sie steht
// unter entfallen statt in den Plänen.
function livingDexDurchgaenge(editionen, wahl, erweiterungen, allein = true, pokedex = false, fest = {}, vorhanden = null, legendaer = null,
  tauschexemplare = null) {
  // Eine Option ist eine Art oder ein Bündel, etwa Serpifeu mit Sodamak in Schwarz/Weiß. Für den Pokédex (registrieren statt
  // besitzen) ist sie eine Entwicklungslinie, wo die Wahl eine hat (Generation 1: Bisasam, Bisaknosp und Bisaflor aus einem Starter).
  const optionen = (g) => (pokedex && g.linien?.length ? g.linien : null) || g.optionen || g.arten.map((art) => [art]);
  const schluessel = (option) => option.join("+");
  const gruppen = new Map(), frei = new Map(), formen = new Map(), entfallen = [];
  for (const e of editionen) {
    if (!wahl.has(e.id)) continue;
    const dlc = erweiterungen.has(e.id) ? e.dlc : null;
    const aktiv = (e.wahlen || []).filter((g) => !g.dlc || dlc);
    // Ein DLC-Bündel ersetzt die Starterwahl (Digda-Suche); Formwahlen (Wulaosu) ändern keine Art und stehen nur im Plan.
    const ersetzt = new Set(aktiv.map((g) => g.ersetzt).filter(Boolean));
    const eigene = aktiv.filter((g) => !g.form && !ersetzt.has(g.name));
    const solo = [...livingDexSoloarten(e, dlc, new Set(eigene.flatMap((g) => g.arten)), false).keys()];
    if (vorhanden?.size && !aktiv.some((g) => g.form) && [...solo, ...eigene.flatMap((g) => g.arten)].every((art) => vorhanden.has(art))) {
      entfallen.push(e);
      continue;
    }
    gruppen.set(e.id, eigene);
    if (aktiv.some((g) => g.form)) formen.set(e.id, aktiv.filter((g) => g.form));
    for (const art of solo) if (!frei.has(art)) frei.set(art, e);
  }
  for (const art of vorhanden || []) if (!frei.has(art)) frei.set(art, {id: "bestand", name: "deiner Sammlung bis 3DS"});
  const angebote = new Map();
  for (const [id, eigene] of gruppen) eigene.forEach((g, i) => {
    for (const option of optionen(g)) if (option.some((art) => !frei.has(art))) {
      const k = schluessel(option);
      if (!angebote.has(k)) angebote.set(k, []);
      angebote.get(k).push([id, i]);
    }
  });
  const laeufe = new Map([...gruppen].filter(([, eigene]) => eigene.length).map(([id]) => [id, 1]));
  const plaetze = new Map(), zuteilung = new Map();
  for (const [id, eigene] of gruppen) eigene.forEach((g, i) => {
    const gueltig = new Set(optionen(g).map(schluessel));
    for (const [lauf, k] of Object.entries(fest?.[`${id}|${g.name}`] || {})) {
      if (!gueltig.has(k) || !(Number(lauf) >= 0)) continue;
      const platz = `${id}|${i}`;
      if (!plaetze.has(platz)) plaetze.set(platz, []);
      plaetze.get(platz)[Number(lauf)] = k;
      if (!zuteilung.has(k)) zuteilung.set(k, {edition: id, lauf: Number(lauf) + 1, fest: true});
      laeufe.set(id, Math.max(laeufe.get(id), Number(lauf) + 1));
    }
  });
  // Erster freier Durchgang einer Wahl (feste Optionen können Lücken lassen).
  const naechster = (platz) => {
    const reihe = plaetze.get(platz) || [];
    let i = 0;
    while (reihe[i] !== undefined) i++;
    return i;
  };
  // Aufwand eines Durchgangs: wie weit er gespielt werden muss (Spielbeginn 1, Geschichte 2, bis nach der Liga 3).
  // Durchgang 1 wird ohnehin ganz gespielt. Jede Wahl belegt ihre Durchgänge von vorn, also liegen späte Wahlen
  // möglichst in denselben Durchgängen, und kurze Durchgänge bleiben kurz.
  const tiefe = (g) => LD_ZEIT[g.zeit] + 1 || 2;
  const laufTiefe = (id, lauf) => lauf === 1 ? 3 : Math.max(0, ...gruppen.get(id)
    .filter((g, i) => plaetze.get(`${id}|${i}`)?.[lauf - 1] !== undefined).map(tiefe));
  for (const [k, orte] of [...angebote].filter(([k]) => !zuteilung.has(k))
    .sort((a, b) => a[1].length - b[1].length || a[0].localeCompare(b[0], "de", {numeric: true}))) {
    // Erst kein weiterer Durchgang, dann möglichst wenig zusätzliche Spieltiefe, dann Editionen mit wenigen Durchgängen.
    const belegt = ([id, i]) => naechster(`${id}|${i}`);
    const kosten = (o) => {
      const lauf = belegt(o) + 1, t = tiefe(gruppen.get(o[0])[o[1]]);
      return lauf <= laeufe.get(o[0]) ? Math.max(0, t - laufTiefe(o[0], lauf)) : 10 + t;
    };
    const ort = orte.map((o, n) => ({o, n, c: kosten(o)}))
      .sort((a, b) => a.c - b.c || laeufe.get(a.o[0]) - laeufe.get(b.o[0]) || a.n - b.n)[0].o;
    if (belegt(ort) + 1 > laeufe.get(ort[0])) laeufe.set(ort[0], laeufe.get(ort[0]) + 1);
    const platz = `${ort[0]}|${ort[1]}`, index = naechster(platz);
    if (!plaetze.has(platz)) plaetze.set(platz, []);
    plaetze.get(platz)[index] = k;
    zuteilung.set(k, {edition: ort[0], lauf: index + 1});
  }
  // Ein Durchgang je Edition: je Wahl die Option des ersten Durchgangs, sonst die erste Option (die es dann anderswo gibt).
  const ausschluss = new Map([...gruppen].map(([id, eigene]) => [id, new Set(eigene.flatMap((g, i) => {
    const erste = plaetze.get(`${id}|${i}`)?.[0] ?? schluessel(optionen(g)[0]);
    const behalten = new Set(erste.split("+").map(Number));
    return g.arten.filter((art) => !behalten.has(art));
  }))]));
  for (const id of formen.keys()) if (!laeufe.has(id)) laeufe.set(id, 1);
  // 0.99.46: Tauschware (legendaer: Set der legendären Arten, sonst aus). Fehlt die Schwester-Edition in der Auswahl, kommen ihre
  // Legendären nur über einen Tausch mit anderen Menschen; dafür bietet man meist ein eigenes Legendäres an. Legendäre gibt es
  // je Spielstand einmal und sie lassen sich nicht züchten: Jede Tauschrunde (je eines der eigenen gegen je eines der anderen)
  // braucht einen weiteren Durchgang bis zum Fang. Durchgang 1 behält sein Exemplar.
  const tauschware = new Map();
  if (legendaer?.size) for (const e of editionen) {
    if (!wahl.has(e.id) || !gruppen.has(e.id) || !e.spiel) continue;
    const schwestern = editionen.filter((s) => s.spiel === e.spiel && s.id !== e.id);
    if (!schwestern.length || schwestern.some((s) => wahl.has(s.id))) continue;
    const mitDlc = erweiterungen.has(e.id);
    const hier = new Set(livingDexSoloarten(e, mitDlc ? e.dlc : null, null, false).keys());
    const dort = new Set(schwestern.flatMap((s) => [...livingDexSoloarten(s, mitDlc ? s.dlc : null, null, false).keys()]));
    const biete = [...hier].filter((art) => legendaer.has(art) && !dort.has(art)).sort((a, b) => a - b);
    const fuer = [...dort].filter((art) => legendaer.has(art) && !hier.has(art) && !frei.has(art)).sort((a, b) => a - b);
    if (!biete.length || !fuer.length) continue;
    const runden = Math.ceil(fuer.length / biete.length);
    tauschware.set(e.id, {biete, fuer, schwestern, runden});
    laeufe.set(e.id, Math.max(laeufe.get(e.id) || 1, runden + 1));
  }
  // 0.99.49: Exklusive ohne Zucht, von denen ein Spielstand ein zweites Exemplar liefert (Ultrabestien, Paradox-Pokémon;
  // regeln.tauschexemplare): Fehlt die Schwester-Edition, reicht für den Tausch ihr zweites Exemplar, kein weiterer Durchgang.
  const zweites = new Map();
  if (legendaer?.size) for (const r of tauschexemplare || []) for (const id of r.editionen || []) {
    const e = editionen.find((x) => x.id === id);
    if (!e?.spiel || !wahl.has(id)) continue;
    const schwestern = editionen.filter((s) => s.spiel === e.spiel && s.id !== id);
    if (!schwestern.length || schwestern.some((s) => wahl.has(s.id))) continue;
    zweites.set(id, [...(zweites.get(id) || []), {arten: r.arten, weg: r.weg, quelle: r.quelle, schwestern}]);
  }
  const plaene = editionen.filter((e) => laeufe.has(e.id)).map((e) => ({edition: e, laeufe: laeufe.get(e.id), formen: formen.get(e.id) || [],
    // Allein: so viele Durchgänge, wie die Edition ohne die übrigen gewählten bräuchte.
    allein: allein ? livingDexDurchgaenge([e], new Set([e.id]), erweiterungen, false, pokedex, {}, vorhanden, legendaer).summe || 1 : null,
    gruppen: [...gruppen.get(e.id).map((g, i) => ({...g, optionen: optionen(g), plaetze: plaetze.get(`${e.id}|${i}`) || []})),
      ...(tauschware.has(e.id) ? [(() => {
        const t = tauschware.get(e.id), k = t.biete.join("+");
        return {name: "Tauschware", arten: t.biete, optionen: [t.biete], zeit: "story", wann: "", tauschware: t,
          plaetze: Array.from({length: t.runden + 1}, (_, i) => i ? k : undefined)};
      })()] : [])]}));
  return {plaene, frei, zuteilung, ausschluss, pokedex, entfallen, tauschware, zweites, bestand: !!vorhanden?.size, summe: plaene.reduce((n, p) => n + p.laeufe, 0)};
}

const LD_ZEIT = {start: 0, story: 1, liga: 2};

/* 0.99.6: erledigt: Set aus "Edition|Durchgang" (Durchgang ab 0). Je Durchgang ein Haken; je Wahl eine Auswahl, mit der du
   festlegst, was du dort nimmst (oder genommen hast). Oben der Stand und der nächste offene Durchgang. */
// 0.99.16: Je Edition die Durchgänge in Spielreihenfolge: zuerst die, die du früh abbrichst, der ganze Durchgang zuletzt.
// Gespeichert wird weiter je Index k (erledigt, feste Wahlen); nur die Anzeige und ihre Nummern folgen der Reihenfolge.
function livingDexLaeufe(p) {
  const laeufe = Array.from({length: p.laeufe}, (_, k) => p.gruppen.filter((g) => g.plaetze[k]).map((g) => ({g, k: g.plaetze[k]})));
  const ab = p.edition.abgabe;
  const halt = (teile, k) => {
    if (!k || !teile.length) return {kurz: "ganz", rang: 3, text: "ganz durchspielen"};
    const letzte = teile.reduce((a, t) => (LD_ZEIT[t.g.zeit] ?? 1) >= (LD_ZEIT[a.g.zeit] ?? 1) ? t : a);
    if (letzte.g.zeit === "liga") return {kurz: "ganz", rang: 3, text: `ganz durchspielen (${esc(letzte.g.wann)})`};
    if (letzte.g.zeit === "start") return {kurz: "Anfang", rang: 1, text: ab ? `nur bis Abgeben geht (${esc(ab.wann)}), dann übertragen und neu beginnen` :
      "nur bis zur Wahl am Spielbeginn, dann übertragen und neu beginnen"};
    return {kurz: `bis ${esc(letzte.g.wann)}`, rang: 2, text: `bis ${esc(letzte.g.wann)}${ab ? ` (Abgeben geht ${esc(ab.wann)})` : ""}, dann übertragen und neu beginnen`};
  };
  const halte = laeufe.map(halt);
  const folge = laeufe.map((_, k) => k).sort((a, b) => halte[a].rang - halte[b].rang || a - b);
  return {laeufe, halte, folge};
}

function livingDexDurchgangsplan(ergebnis, artenNachId, erledigt = new Set()) {
  const name = (art) => artenNachId.get(art)?.name || `#${art}`;
  const optionName = (k) => k.split("+").map((art) => esc(name(Number(art)))).join(" + ");
  const edName = (e) => e.farbe ? livingDexEdName(e) : esc(e.name);
  const namen = (arten) => arten.map((art) => name(art)).join(", ");
  for (const p of ergebnis.plaene) for (const g of p.gruppen) if (g.tauschware) g.wann = `${namen(g.tauschware.biete)} gefangen ${g.tauschware.biete.length > 1 ? "sind" : "ist"}`;
  const reihen = new Map(ergebnis.plaene.map((p) => [p, livingDexLaeufe(p)]));
  // 0.99.23: Editionen, die nichts außerhalb der Sammlung bis 3DS bieten, stehen in einer Zeile statt im Plan.
  const entfallen = ergebnis.entfallen?.length ? `<p class="hint ld-entfallen">Keine Durchgänge nötig dank deiner Sammlung bis 3DS:
    ${ergebnis.entfallen.map(edName).join(" · ")}. Alles, was ${ergebnis.entfallen.length === 1 ? "diese Edition bietet" : "diese Editionen bieten"}, ist dort schon enthalten.</p>` : "";
  if (!ergebnis.plaene.length) return entfallen || '<p class="hint">In deiner Auswahl gibt es keine belegte Entweder-oder-Wahl. Ein Durchgang je Edition genügt.</p>';
  const mehr = ergebnis.plaene.filter((p) => p.laeufe > 1);
  const editionen = `${ergebnis.plaene.length} ${ergebnis.plaene.length === 1 ? "Edition" : "Editionen"}`;
  const fertig = ergebnis.plaene.reduce((n, p) => n + Array.from({length: p.laeufe}, (_, k) => erledigt.has(`${p.edition.id}|${k}`)).filter(Boolean).length, 0);
  const offen = ergebnis.plaene.flatMap((p) => reihen.get(p).folge.map((k, nr) => ({p, k, nr}))).filter(({p, k}) => !erledigt.has(`${p.edition.id}|${k}`));
  const naechster = offen[0];
  const naechstText = naechster ? (() => {
    const teile = naechster.p.gruppen.filter((g) => g.plaetze[naechster.k]).map((g) => optionName(g.plaetze[naechster.k]));
    return `Nächster offener Durchgang: <a href="#" data-ld-springe="${esc(naechster.p.edition.id)}">${edName(naechster.p.edition)}, Durchgang ${naechster.nr + 1}</a>${teile.length ? ` mit ${teile.join(", ")}` : ""}.`;
  })() : "Alle Durchgänge sind erledigt.";
  return `<p>${mehr.length ? `Für alle Arten aus Entweder-oder-Wahlen brauchst du <strong>${ergebnis.summe} Durchgänge</strong> in ${editionen}.` :
      "Ein Durchgang je Edition genügt: Was eine Wahl ausschließt, bietet eine andere gewählte Edition."}</p>
    <div class="ld-durchgangsstand">${pbar(fertig, ergebnis.summe)}<span><b class="ld-z-hat">${fertig}</b> von ${ergebnis.summe} erledigt</span></div>
    <p class="hint">${naechstText}</p>
    ${ergebnis.bestand ? '<p class="hint">„Vollständige Sammlung bis 3DS“ ist an: Wahlen, deren Arten alle bis Zeraora reichen, brauchen keinen Durchgang.</p>' : ""}
    ${entfallen}
    <details class="ld-erklaerung"><summary>So funktioniert der Plan</summary>
    <p>Hake erledigte Durchgänge ab; was du in einem Durchgang anders gewählt hast, stellst du in seiner Zeile um. Der Plan verteilt
      den Rest neu. Je Edition stehen die Durchgänge, die du früh abbrichst, vor dem ganzen. Gespeichert in diesem Browser.</p>
    <p>Gerechnet ist über deine ganze Auswahl: Was eine Edition ohne Wahl bietet oder ein Durchgang einer anderen Edition bringt,
      braucht keinen eigenen Durchgang. „Allein“ nennt die Zahl, wenn du nur diese Edition hättest. Bietet mehr als eine Edition
      eine Wahl, liegt sie dort, wo sie keinen weiteren Durchgang kostet und der Durchgang am kürzesten bleibt; späte Wahlen
      teilen sich Durchgänge, damit die übrigen früh enden.</p>
    <p class="hint">${ergebnis.pokedex ? "Ziel Pokédex: Eine Art zählt, sobald sie registriert ist. Entwickelst du eine gewählte Art, zählen Vor- und Endstufe, auch wenn du danach nur noch die Endstufe besitzt." :
      "Ziel Living Dex: Jede Art soll gleichzeitig in der Sammlung liegen. Entwickeln verbraucht die Vorstufe, wo es keine Zucht gibt (Generation 1, XD)."}</p>
    <p class="hint">Ein neuer Durchgang löscht auf Modulen und 3DS den Spielstand: Pokémon vorher in die Bank oder nach HOME bringen.
      Auf der Switch hat jedes Nutzerkonto einen eigenen Spielstand.</p></details>
    ${ergebnis.plaene.map((p) => {
      // Je Durchgang die festgelegten Optionen; ein weiterer Durchgang endet nach seiner spätesten Wahl und frühestens dann,
      // wenn der Spielstand Pokémon abgeben kann.
      const {laeufe, halte, folge} = reihen.get(p);
      const ab = p.edition.abgabe;
      const abgabe = ab ? `Abgeben (Tausch) geht ${esc(ab.wann)} (<a href="${esc(ab.quelle)}" target="_blank" rel="noopener">Beleg</a>).` :
        "Ab wann dieser Spielstand Pokémon abgeben kann, ist nicht belegt.";
      const kurz = [...folge.map((k) => halte[k]).reduce((m, h) => m.set(h.kurz, (m.get(h.kurz) || 0) + 1), new Map())].map(([t, n]) => `${n}× ${t}`).join(", ");
      const fertigHier = laeufe.filter((_, k) => erledigt.has(`${p.edition.id}|${k}`)).length;
      const auswahl = (t, k) => t.g.optionen.length > 1 ? `<select data-ld-fest="${esc(p.edition.id)}" data-gruppe="${esc(t.g.name)}" data-lauf="${k}"
          aria-label="${esc(t.g.name)} in Durchgang ${k + 1}">${t.g.optionen.map((option) => {
            const ok = option.join("+");
            return `<option value="${esc(ok)}"${ok === t.k ? " selected" : ""}>${optionName(ok)}</option>`;
          }).join("")}</select>` : optionName(t.k);
      return `<details class="ld-durchgang${fertigHier === p.laeufe ? " fertig" : ""}" data-ld-edition="${esc(p.edition.id)}"${p.laeufe > 1 && fertigHier < p.laeufe ? " open" : ""}><summary>${livingDexEdName(p.edition)} · ${p.laeufe} ${p.laeufe === 1 ? "Durchgang" : "Durchgänge"}${fertigHier ? ` · <b class="ld-z-hat">${fertigHier}</b> erledigt` : ""}
        <small class="hint">(${p.laeufe > 1 ? `${kurz}; ` : ""}<span data-tip="So viele Durchgänge bräuchte ${esc(p.edition.name)}, wenn es deine einzige Edition wäre. ${p.laeufe < p.allein ? `Mit deiner übrigen Auswahl genügen ${p.laeufe}, weil andere Editionen die restlichen Wahlen liefern.` : "Deine übrigen Editionen sparen hier keinen Durchgang."}">allein ${p.allein}</span>)</small></summary>
        <ol class="ld-laeufe">${folge.map((k) => {
          const teile = laeufe[k];
          const fertigLauf = erledigt.has(`${p.edition.id}|${k}`);
          return `<li class="${fertigLauf ? "fertig" : ""}"><label class="ld-erledigt" data-tip="Abhaken, wenn du diesen Durchgang gespielt und die Pokémon übertragen hast. Seine Wahlen bleiben dann fest.">
            <input type="checkbox" data-ld-erledigt="${esc(p.edition.id)}|${k}"${fertigLauf ? " checked" : ""}></label>
            <span>${teile.length ? `<strong>${halte[k].text}</strong>: ${teile.map((t) => t.g.tauschware ?
            `${optionName(t.k)} <small class="hint" data-tip="Zum Tauschen mit anderen Menschen: Für ${esc(namen(t.g.tauschware.fuer))} bieten die meisten ein gleichwertiges Pokémon. Dieses Exemplar gibst du ab, das aus dem ersten Durchgang behältst du.">(als Tauschware für ${esc(namen(t.g.tauschware.fuer))})</small>` :
            `${auswahl(t, k)} <small class="hint">(${esc(t.g.name)}, ${esc(t.g.wann)})</small>`).join(", ")}` :
            `<strong>${halte[k].text}</strong>: <span class="hint" data-tip="Für diese Edition ist hier keine bestimmte Wahl nötig: Die übrigen Optionen liefern andere Durchgänge, andere Editionen${ergebnis.bestand ? " oder deine Sammlung bis 3DS" : ""}.">frei wählen</span>`}</span></li>`;
        }).join("")}</ol>
        <details class="ld-erklaerung"><summary>Wahlen und Hinweise</summary>
        ${p.laeufe > 1 ? `<p class="hint">Was hier nicht steht, ist frei wählbar. Abbrechen geht erst, wenn du die Pokémon aus dem Spielstand bekommst. ${abgabe}</p>` : ""}
        ${p.formen.map((g) => `<p class="hint">Nur für Formen: ${esc(g.form.join(" oder "))} (${esc(g.wann)}, <a href="${esc(g.url)}" target="_blank" rel="noopener">${esc(g.quelle)}</a>):
          je Durchgang eine; für alle ${g.form.length} Formen ${g.form.length} Durchgänge.</p>`).join("")}
        <ul class="hint">${p.gruppen.map((g) => g.tauschware ? `<li>Tauschware: ${esc(namen(g.tauschware.fuer))} gibt es nur in
          ${g.tauschware.schwestern.map(edName).join(", ")}, also per Tausch mit anderen. Dafür bietest du ${esc(namen(g.tauschware.biete))} an;
          Legendäre gibt es einmal je Spielstand und sie schlüpfen aus keinem Ei. ${g.tauschware.runden === 1 ? "Ein weiterer Durchgang" : `${g.tauschware.runden} weitere Durchgänge`} bis zum Fang.</li>` : `<li>${g.url ? `<a href="${esc(g.url)}" target="_blank" rel="noopener">${esc(g.name)}</a>` : esc(g.name)}
          (${esc(g.wann)} · ${esc(g.quelle)}): ${g.optionen.map((option) => {
            const k = option.join("+"), weg = ergebnis.zuteilung.get(k);
            const anderswo = option.every((art) => ergebnis.frei.has(art)) ? ergebnis.frei.get(option[0]) : null;
            return optionName(k) + (anderswo ? ` <small>(auch in ${edName(anderswo)})</small>` :
              weg && weg.edition !== p.edition.id ? ` <small>(in ${edName(ergebnis.plaene.find((q) => q.edition.id === weg.edition).edition)})</small>` : "");
          }).join(" oder ")}${g.kopplung ? ` <small>${esc(g.kopplung)}</small>` : ""}</li>`).join("")}
          ${(ergebnis.zweites?.get(p.edition.id) || []).map((z) => `<li>Tauschware ohne weiteren Durchgang: Für die Gegenstücke aus
          ${z.schwestern.map(edName).join(", ")} bietest du ${esc(namen(z.arten))} an. Sie schlüpfen aus keinem Ei, aber ${esc(z.weg)}
          (<a href="${esc(z.quelle)}" target="_blank" rel="noopener">Quelle</a>).</li>`).join("")}</ul></details></details>`;
    }).join("")}`;
}

// Die Überschrift nennt, was außer den Wegen im Spiel mitzählt: „Erhältlich mit Events und Eigentausch“.
function livingDexUeberschrift(mitAltbestand, optionen) {
  const teile = [...(mitAltbestand ? ["3DS-Bestand"] : []), ...optionen.filter(Boolean)];
  const liste = teile.length > 1 ? `${teile.slice(0, -1).join(", ")} und ${teile.at(-1)}` : teile[0];
  return liste ? `Erhältlich mit ${liste}` : "Erhältlich";
}

function livingDexEigentausch(solo, regeln) {
  const extra = new Map();
  // Tauschgruppen: Editionen derselben Generation, die miteinander tauschen können (nicht nur Schwesterausgaben).
  for (const gruppe of regeln.tauschgruppen || regeln.gruppen) {
    const spiele = gruppe.filter((id) => solo.has(id));
    if (spiele.length < 2) continue;
    for (const von of spiele) for (const weg of regeln.wege) {
      if ((weg.edition && weg.edition !== von) || !solo.get(von).has(weg.von)) continue;
      const nach = spiele.find((id) => id !== von && (!weg.partner || solo.get(id).has(weg.partner)));
      if (nach && !extra.has(weg.art)) extra.set(weg.art, {von, nach, weg});
    }
  }
  return extra;
}

// Zusatzwege gelten für die gewählten Editionen als Teil des Ausgangsbestands.
function livingDexZusatzwege(editionen, wahl, dlc, regeln, mitSonderwegen, mitArchiv, jetzt = Date.now()) {
  const funde = new Map();
  for (const e of editionen) {
    if (!wahl.has(e.id)) continue;
    const eintragen = (art, weg, quelle) => {
      if (!funde.has(art)) funde.set(art, []);
      funde.get(art).push({edition: e, weg, quelle});
    };
    if (mitArchiv) for (const art of e.hinweise?.basis?.["Frühere Eventverteilung"] || []) {
      eintragen(art, "Historisch belegte Eventverteilung", "https://luff211.github.io/living-form-dex/");
    }
    if (mitSonderwegen) for (const r of regeln) {
      if (!r.editionen.includes(e.id) || (r.dlc && !dlc.has(e.id))) continue;
      if (r.spielstand && !r.spielstand.some((id) => wahl.has(id))) continue;
      if ((r.ab && jetzt < Date.parse(r.ab)) || (r.bis && jetzt >= Date.parse(r.bis))) continue;
      const frist = r.bis ? ` Die Aktion endet am ${deTime(r.bis)}.` : "";
      eintragen(r.art, r.weg + frist, r.quelle);
    }
  }
  return funde;
}

// 0.99.19: ein Format für alle Daten (toLocaleString legt bei jedem Aufruf ein neues an)
const LD_DATUM = new Intl.DateTimeFormat("de-DE", {dateStyle: "long", timeStyle: "short"});
// Zeitlich begrenzte Wege (z. B. PokéPortal-Eventraids) unabhängig von der Auswahl ankündigen. 0.99.5: klappbar, eingeklappt
// eine Zeile mit Art (in der Farbe der Edition) und frühestem Ende; ausgeblendete Hinweise oben lassen sich hier wieder zeigen.
function livingDexAktionen(d, jetzt = Date.now()) {
  const arten = new Map(d.arten.map((a) => [a.art, a.name])), editionen = new Map(d.editionen.map((e) => [e.id, e]));
  const tag = 24 * 3600 * 1000;
  const datum = (t) => LD_DATUM.format(new Date(t));
  const namen = (ids) => ids.map((id) => editionen.has(id) ? livingDexEdName(editionen.get(id)) : esc(id)).join(", ");
  const artName = (r) => esc(arten.get(r.art) || String(r.art));
  const kurzArt = (r) => r.editionen.length === 1 && editionen.has(r.editionen[0]) ? livingDexEdName(editionen.get(r.editionen[0]), artName(r)) :
    `${artName(r)} (${namen(r.editionen)})`;
  const wege = d.regeln.sonderwege.filter((r) => r.bis && Date.parse(r.bis) > jetzt && (!r.ab || Date.parse(r.ab) - jetzt < 14 * tag))
    .sort((a, b) => Date.parse(a.bis) - Date.parse(b.bis));
  if (!wege.length) return "";
  const zeilen = wege.map((r) => {
    const ende = datum(Date.parse(r.bis) - 60000);
    const beginn = r.ab && Date.parse(r.ab) > jetzt ? datum(Date.parse(r.ab)) : "";
    const knapp = !beginn && Date.parse(r.bis) - jetzt < 7 * tag;
    return `<li class="${knapp ? "knapp" : ""}" data-tip="${esc(r.weg)}"><strong class="ld-aktionsart">${beginn ? "Angekündigt" : knapp ? "Endet bald" : "Läuft gerade"}:</strong>
      ${artName(r)} in ${namen(r.editionen)}
      ${beginn ? `ab <span class="ld-aktionszeit">${esc(beginn)}</span> ` : ""}bis <span class="ld-aktionszeit">${esc(ende)}</span>${r.quelle ? ` · <a href="${esc(r.quelle)}" target="_blank" rel="noopener">Meldung</a>` : ""}</li>`;
  });
  const laufen = wege.filter((r) => !r.ab || Date.parse(r.ab) <= jetzt);
  const kurz = wege.map(kurzArt).join(", ");
  const weg = (store.get("aktionenWeg", []) || []).length;
  return `<details class="ld-aktionsfach"><summary data-tip="Zeitlich begrenzte Erhaltswege in allen Editionen, auch nicht gewählten. Oben auf jeder Seite erscheinen nur die deiner Auswahl.">
      <strong class="ld-aktionsart">${laufen.length ? "Läuft gerade" : "Angekündigt"}:</strong> ${kurz}
      · bis <span class="ld-aktionszeit">${esc(datum(Date.parse(wege[0].bis) - 60000))}</span></summary>
    <ul class="ld-aktionen" aria-label="Zeitlich begrenzte Erhaltswege">${zeilen.join("")}</ul>
    ${weg ? `<p class="hint">${weg} ${weg === 1 ? "Hinweis ist" : "Hinweise sind"} oben ausgeblendet. <button type="button" class="link" id="ld-aktionen-zeigen">Wieder zeigen</button></p>` : ""}
    <p class="hint">Oben auf jeder Seite steht ein laufendes Event nur, wenn seine Edition in deiner Auswahl ist.</p></details>`;
}

// Was gerade in GO in Raids, Eiern und Forschung steckt und in der Auswahl noch fehlt (nur ein Hinweis).
function livingDexGoAktuell(d, fehlt) {
  const namen = new Map(d.arten.map((a) => [a.art, a.name]));
  const wege = new Map();
  for (const w of d.go?.aktuell || []) if (fehlt(w.art)) wege.set(w.art, [...(wege.get(w.art) || []), w.weg]);
  if (!wege.size) return "";
  const arten = [...wege.keys()].sort((a, b) => a - b);
  return `<details class="ld-goaktuell"><summary data-tip="Raids, Eier und Feldforschung in Pokémon GO laut Leek Duck (über ScrapedDuck), Stand ${esc(deTime(d.go.aktuell_stand))}. Wildfänge sind nicht erfasst. Über HOME in die Sammlung übertragbar.">Gerade in GO: ${arten.length} ${arten.length === 1 ? "Art" : "Arten"} ohne anderen Weg in deiner Auswahl</summary>
    ${livingDexBildgruppe(arten)}<ul class="hint">${arten.map((a) => `<li>${esc(namen.get(a) || String(a))} · ${esc([...new Set(wege.get(a))].join(", "))}</li>`).join("")}</ul>
    <p class="hint"><a href="${esc(d.go.aktuell_quelle)}" target="_blank" rel="noopener">ScrapedDuck</a> liest Leek Duck aus, eine inoffizielle Quelle.</p></details>`;
}

function livingDexBildgruppe(ids, quelle = "arten") {
  if (!ids.length) return "";
  return `<div class="ld-bildgruppe" data-quelle="${quelle}" data-bilder="${ids.join(",")}"></div>`;
}

// Kleine Boxen je Ausschnitt, auch bei mehreren hundert Treffern erst beim Aufklappen laden.
/* 0.96.0: Tooltip einer Art in den Bildgruppen: in welchen Editionen sie erhältlich ist, mit der Farbe der Edition */
/* 0.99.5: je Generation eine Zeile, Schwestereditionen (dasselbe Spiel) zusammen: Karmesin / Purpur (in Editionsfarbe, einheitlich halbfett) */
function livingDexEditionenTip(name, editionen, status = "") {
  const kopf = `<b>${esc(name)}</b>${status ? ` · ${esc(status)}` : ""}`;
  if (!editionen.length) return `${kopf}<br>In keiner Edition ohne Events und Tausch belegt.`;
  const gens = new Map();
  for (const e of editionen) {
    if (!gens.has(e.gen)) gens.set(e.gen, new Map());
    const spiele = gens.get(e.gen);
    if (!spiele.has(e.spiel)) spiele.set(e.spiel, []);
    spiele.get(e.spiel).push(e);
  }
  const zeilen = [...gens].sort(([a], [b]) => a - b).map(([gen, spiele]) => `<span class="ld-tipgen">Gen. ${gen}</span><span>${[...spiele.values()].reverse().map((es) =>
    `<span class="ld-tiped">${es.map((e) =>
      livingDexEdName(e, esc(e.name.replace(" (Japan)", " (JP)")))).join(" / ")}</span>`).join("")}</span>`);   // 0.99.17: kurz, damit nichts umbricht
  return `${kopf}<br>Erhältlich in:<div class="ld-tipliste">${zeilen.join("")}</div>`;
}

function livingDexBildseiten(plan, d, woErhaeltlich = null) {
  const arten = new Map(d.arten.map((a) => [a.art, a])), formen = new Map(d.formen.map((f) => [f.id, f]));
  function zeichnen(el, seite) {
    const ids = el.dataset.bilder.split(",").map(Number), start = seite * 30;
    el.dataset.seite = seite;
    const felder = ids.slice(start, start + 30).map((id) => {
      const a = el.dataset.quelle === "formen" ? formen.get(Math.abs(id)) : arten.get(Math.abs(id));
      if (!a) return "";
      const name = a.name + (id < 0 ? " ✦" : "");
      const tip = woErhaeltlich && el.dataset.quelle !== "formen" ? (a.id ? ` data-hc="${a.id}" data-hc-kompakt data-hc-html="${esc(livingDexEditionenTip(name, woErhaeltlich(a.art)))}"` :
        ` data-tip-html="${esc(livingDexEditionenTip(name, woErhaeltlich(a.art)))}"`) : a.id ? ` data-hc="${a.id}"` : ` title="${esc(name)}"`;
      return a.id ? `<a class="hp hat" href="#pokemon/${a.id}"${tip}>${img(a.id)}<span>${esc(name)}</span></a>` :
        `<span class="hp">${esc(name)}</span>`;
    });
    el.innerHTML = `<div class="hgrid ld-raster">${felder.join("")}</div>${ids.length > 30 ?
      `<div class="bar"><button type="button" class="small" data-blatt="-1" ${start ? "" : "disabled"}>Zurück</button>
       <span>${start + 1}–${Math.min(ids.length, start + 30)} von ${ids.length}</span>
       <button type="button" class="small" data-blatt="1" ${start + 30 >= ids.length ? "disabled" : ""}>Weiter</button></div>` : ""}`;
  }
  // 0.99.19: erst alle sichtbaren Gruppen sammeln, dann zeichnen. Vorher erzwang jede Prüfung nach dem Zeichnen der
  // vorigen Gruppe ein neues Layout der ganzen Seite (auf langsamen Rechnern einige hundert Millisekunden).
  function sichtbar() {
    const offen = $$(".ld-bildgruppe:not([data-seite])", plan).filter((el) => !el.closest("details:not([open])"));
    for (const el of offen.filter((x) => x.getClientRects().length)) zeichnen(el, 0);
  }
  plan.addEventListener("toggle", () => requestAnimationFrame(sichtbar), true);
  plan.addEventListener("click", (ev) => {
    const knopf = ev.target.closest("[data-blatt]");
    if (knopf) { const el = knopf.closest(".ld-bildgruppe"); zeichnen(el, Number(el.dataset.seite) + Number(knopf.dataset.blatt)); }
  });
  return sichtbar;
}

function livingDexSchwestern(editionen, wahl, gruppen) {
  const katalog = new Map(editionen.map((e) => [e.id, e]));
  const rang = new Map(editionen.map((e, i) => [e.id, i]));
  const ersterRang = (es) => Math.min(...es.map((e) => rang.get(e.id)));
  const sichtbar = gruppen.map((ids) => ids.map((id) => katalog.get(id)).filter(Boolean))
    .filter((es) => es.length > 1 && es.some((e) => wahl.has(e.id)))
    .sort((a, b) => b[0].gen - a[0].gen || ersterRang(a) - ersterRang(b));
  return sichtbar.map((es) => {
    const mengen = es.map((e) => livingDexSoloarten(e));
    const ids = [...new Set(mengen.flatMap((m) => [...m.keys()]))].sort((a, b) => a - b);
    const schnitte = new Map();
    for (const id of ids) {
      const maske = mengen.reduce((m, menge, i) => menge.has(id) ? m | (1 << i) : m, 0);
      if (!schnitte.has(maske)) schnitte.set(maske, []);
      schnitte.get(maske).push(id);
    }
    const zeile = (i) => livingDexEdName(es[i]);
    const teile = es.map((e, i) => {
      const einzeln = schnitte.get(1 << i) || [];
      return `<details class="ld-variant"><summary data-tip="Die zweite Zahl zählt Arten, für die unter diesen Schwesterversionen nur diese Ausgabe einen eigenen Weg belegt (ohne Tausch und Event).">${zeile(i)} · <b class="fok">${mengen[i].size}</b> belegt${einzeln.length ? ` · <b class="ld-nurhier">${einzeln.length}</b> nur hier` : ""}</summary>
        ${livingDexBildgruppe(einzeln) || '<span class="hint">Jede belegte Art ist auch in einer Schwesteredition belegt.</span>'}</details>`;
    });
    const schnitt = [...schnitte].sort(([a], [b]) => a - b).map(([maske, arten]) => {
      const namen = es.flatMap((e, i) => maske & (1 << i) ? [e.name] : []);
      return `<details><summary>${esc(namen.join(" + "))} · ${arten.length}
        <span class="ld-anteil" aria-hidden="true"><i style="width:${arten.length * 100 / ids.length}%"></i></span></summary>
        ${livingDexBildgruppe(arten)}</details>`;
    });
    return `<div class="ld-paar">${teile.join("")}<details class="ld-variant"><summary>Überschneidung · ${ids.length} verschiedene Arten</summary>
      <p class="hint">Jede Art steht in genau einer Gruppe.</p>${schnitt.join("")}</details></div>`;
  }).join("");
}

// 0.99.16: Tooltip einer Edition in Matrix und UpSet (maskiertes HTML für data-tip-html)
function livingDexVergleichTip(e, menge, mengen) {
  const nurHier = [...menge.keys()].filter((art) => mengen.every((m) => m === menge || !m.has(art))).length;
  return `<div class="ld-tipkopf">${livingDexEdName(e)}</div><div class="muted">Generation ${e.gen}${e.plattform ? ` · ${esc(e.plattform)}` : ""}</div>
    <div><b class="ld-z-hat">${menge.size}</b> Arten erhältlich (ohne Events und Tausch)</div>
    <div><b class="ld-z-offen">${nurHier}</b> davon nur hier unter den verglichenen Editionen</div>`;
}

// Matrix: je Paar die gemeinsamen Arten. Die Farbe zeigt den Anteil an der kleineren Edition (eine Farbe, hell bis kräftig).
function livingDexMatrix(editionen, mengen) {
  if (editionen.length < 2) return "";
  const tips = editionen.map((e, i) => esc(livingDexVergleichTip(e, mengen[i], mengen)));
  const kopf = editionen.map((e, i) => `<th scope="col" data-tip-html="${tips[i]}">${livingDexEdName(e, String(i + 1))}</th>`).join("");
  const zeilen = editionen.map((a, i) => {
    const zellen = editionen.map((b, j) => {
      const gemeinsam = i === j ? mengen[i].size : [...mengen[i].keys()].filter((art) => mengen[j].has(art)).length;
      const kleiner = Math.min(mengen[i].size, mengen[j].size);
      const anteil = kleiner ? gemeinsam / kleiner : 0;
      // Anteil der kleineren Edition: je kräftiger die Farbe, desto mehr (Farben wie bis 0.99.15, Wunsch User 08.12.2026)
      const tip = i === j ? `${livingDexEdName(a)}<br><b class="ld-z-hat">${gemeinsam}</b> Arten erhältlich (die Edition selbst)` :
        `${livingDexEdName(a)} und ${livingDexEdName(b)}<br>teilen <b class="ld-z-hat">${gemeinsam}</b> Arten, <b>${Math.round(anteil * 100)} %</b> der kleineren Edition`;
      return `<td${i === j ? ' class="diag"' : ""} data-paar="${i},${j}" data-tip-html="${esc(tip)}" style="--anteil:${Math.round(anteil * 50)}%">${gemeinsam}</td>`;
    }).join("");
    return `<tr><th scope="row" data-tip-html="${tips[i]}"><span>${i + 1}</span> ${livingDexEdName(a)}</th>${zellen}</tr>`;
  }).join("");
  return `<div class="ld-matrixrahmen"><table class="ld-matrix" aria-label="Gemeinsame Arten je Paar von Editionen">
    <thead><tr><th></th>${kopf}</tr></thead><tbody>${zeilen}</tbody></table></div>`;
}

// UpSet: Arten, die genau in derselben Kombination von Editionen erhältlich sind, die größten Gruppen zuerst.
function livingDexGruppen(mengen, max = 20) {
  const gruppen = new Map();
  for (const art of new Set(mengen.flatMap((m) => [...m.keys()]))) {
    const schluessel = mengen.map((m, i) => m.has(art) ? i : -1).filter((i) => i >= 0).join(",");
    gruppen.set(schluessel, [...(gruppen.get(schluessel) || []), art]);
  }
  return [...gruppen].map(([k, arten]) => ({editionen: k.split(",").map(Number), arten: arten.sort((a, b) => a - b)}))
    .sort((a, b) => b.arten.length - a.arten.length || a.editionen.length - b.editionen.length).slice(0, max);
}

function livingDexUpset(editionen, gruppen, mengen = null) {
  if (editionen.length < 2 || !gruppen.length) return "";
  const hoechst = gruppen[0].arten.length;
  const spalten = gruppen.map((g, k) => {
    const namen = g.editionen.map((i) => editionen[i].name).join(", ");
    const tip = g.editionen.length === editionen.length ? `${g.arten.length} Arten in allen gewählten Editionen` :
      `${g.arten.length} Arten nur in ${namen}`;
    const ohne = editionen.filter((_, i) => !g.editionen.includes(i));
    const tipHtml = `<div class="ld-tipkopf"><b class="ld-z-hat">${g.arten.length}</b> Arten</div>
      <div>${g.editionen.length === editionen.length ? "in allen verglichenen Editionen" : `in genau ${g.editionen.length === 1 ? "dieser Edition" : "diesen Editionen"}:`}</div>
      ${g.editionen.length === editionen.length ? "" : `<div class="ld-tipliste1">${g.editionen.map((i) => livingDexEdName(editionen[i])).join("<br>")}</div>
      <div class="muted">in keiner der übrigen ${ohne.length}</div>`}<div class="muted">Klick: Arten zeigen</div>`;
    const punkte = editionen.map((e, i) => `<i${g.editionen.includes(i) ? ' class="an"' : ""}></i>`).join("");
    return `<button type="button" class="ld-upspalte" aria-pressed="false" data-gruppe="${k}" data-tip-html="${esc(tipHtml)}" aria-label="${esc(tip)}"
      style="--hoehe:${(g.arten.length / hoechst * 100).toFixed(1)}%;--von:${Math.min(...g.editionen)};--bis:${Math.max(...g.editionen)}">
      <span class="wert">${g.arten.length}</span><span class="balken"></span><span class="punkte">${punkte}</span></button>`;
  }).join("");
  const namen = editionen.map((e, i) => `<span${mengen ? ` data-tip-html="${esc(livingDexVergleichTip(e, mengen[i], mengen))}"` : ""}>${livingDexEdName(e)}</span>`).join("");
  return `<div class="ld-upset" style="--zeilen:${editionen.length}"><div class="ld-upnamen">${namen}</div><div class="ld-upspalten">${spalten}</div></div>`;
}

function livingDexUeberschneidung(arten, mengen) {
  const proArt = new Map();
  for (const menge of mengen) for (const art of menge.keys()) proArt.set(art, (proArt.get(art) || 0) + 1);
  const ohne = [], einzeln = [], mehrfach = [];
  for (const {art} of arten) {
    const n = proArt.get(art) || 0;
    (n === 0 ? ohne : n === 1 ? einzeln : mehrfach).push(art);
  }
  return {ohne, einzeln, mehrfach, proArt};
}

async function livingDexView() {
  const rid = RID;
  const [d, marken] = await Promise.all([api("/api/livingdex", undefined, true),
    api("/api/livingdex/sammlung").catch(teil("Sammlungsmarken", null))]);
  if (rid !== RID) return;

  const ausSpeicher = (key) => {
    const wert = store.get(key, []);
    return new Set(Array.isArray(wert) ? wert : []);
  };
  const wahl = ausSpeicher("livingDexWahl");
  const erweiterungen = ausSpeicher("livingDexDlc");
  // Eine ausdrücklich gespeicherte Auswahl (auch eine leere) hat Vorrang vor den alten Besitzmarken.
  if (store.get("livingDexWahl", null) === null) {
    for (const [id, wert] of Object.entries(store.get("livingDexBesitz", {}) || {})) if (wert === "Besessen") wahl.add(id);
    for (const id of ausSpeicher("livingDexDlcBesitz")) if (wahl.has(id)) erweiterungen.add(id);
    store.set("livingDexWahl", [...wahl]);
    store.set("livingDexDlc", [...erweiterungen]);
  }
  const gruppen = new Map(), quellen = new Map();
  const schwestergruppe = new Map(d.regeln.eigentausch.gruppen.flatMap((ids) => ids.map((id) => [id, ids[0]])));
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
        <span class="mk ld-gewaehlt" aria-hidden="true"><span class="m m-team">${icon("team")}</span></span>
        <span class="ld-titel"><strong>${esc(e.name)}</strong></span>
      </button>
      ${e.dlc ? `<label class="ld-dlc" data-tip="Berücksichtigt verfügbare Dex- und Erhaltsdaten des DLC dieser Edition"><input type="checkbox" data-ld-dlc="${esc(e.id)}"
        ${an && erweiterungen.has(e.id) ? "checked" : ""} ${an ? "" : "disabled"}><span>${esc(e.dlc.name)}</span></label>` : ""}
    </div>`;
  };
  main.innerHTML = `<section class="box ld">
    <div class="bar ld-kopf"><h2>Living-Dex-Planer</h2><span class="grow"></span>${homeUnteransichten("planer")}</div>
    <div class="ld-layout">
      <section aria-labelledby="ld-editionen" class="ld-auswahl">
    <div class="ld-kurz">
      <div class="bar ld-kurzkopf"><h3 id="ld-abdeckung">Pokédex-Abdeckung</h3><span class="grow"></span>
        <label class="ld-modus" data-tip="Erhältlich: Arten, die du in den gewählten Editionen ohne Events und ohne Tausch mit anderen Spielern bekommst (Fang, Geschenk, Entwicklung, Zucht, Tausch mit Spielfiguren). Events und Eigentausch lassen sich unter „Was zählt zur Auswahl?“ dazunehmen. Regionaldex: Arten, die nur im Pokédex der Region gelistet sind, egal ob erhältlich.">Zählen nach
          <select id="ld-modus"><option value="erhalt">Erhältlich je Edition</option><option value="dex">Einträge im Regionaldex</option></select></label></div>
      <p id="ld-zahlen" role="status"></p>
      <div id="ld-balken"></div><button type="button" class="link" id="ld-zu-boxen" hidden>Füllbare Plätze im HOME-Boxenraster ansehen</button>
      <p id="ld-luecken" class="hint"></p>
      <p id="ld-durchgangszeile" class="hint"></p>
          <details class="sub" id="ld-zaehlweise" open><summary data-tip="Die Zusatzwege ändern die Abdeckung oben, die Listen und damit, welche Arten ein Kauf noch ergänzt.">Was zählt zur Auswahl? <span id="ld-zaehlstand"></span></summary>
            <label data-tip="Setzt die Arten von Bisasam bis Zeraora als vorhanden voraus. Meltan und Melmetal bleiben Teil der weiteren Planung."><input type="checkbox" id="ld-altbestand"> Vollständige Sammlung bis 3DS voraussetzen <small class="ld-optionplus" id="ld-altplus"></small></label>
            <label data-tip="Zählt frühere Verteilungen aus deinen gewählten Editionen bis 3DS, zum Beispiel Mew oder Celebi."><input type="checkbox" id="ld-events"> Frühere Events bis einschließlich 3DS <small class="ld-optionplus" id="ld-eventplus"></small></label>
            <label data-tip="Zählt alle Arten aus Entweder-oder-Wahlen (Starter, Fossilien, einige Geschenke), als spieltest du eine Edition mehrmals. Ohne Haken zählt je Edition nur der erste Durchgang aus dem Durchgangsplan."><input type="checkbox" id="ld-durchgaenge"> Mehrere Durchgänge je Edition <small class="ld-optionplus" id="ld-durchgaengeplus"></small></label>
            <label data-tip="Zählt Tauschentwicklungen wie Simsala oder Stahlos, wenn du zwei Editionen derselben Generation gewählt hast (etwa Diamant und HeartGold) und die Vorstufe in einer davon erhältlich ist."><input type="checkbox" id="ld-tausch"> Eigentausch zwischen ausgewählten Editionen <small class="ld-optionplus" id="ld-tauschplus"></small></label>
            <label data-tip="Zählt Spielstand-Boni, Geheimgeschenke und Event-Raids im Fangzeitraum. Ohne PokéPortal-Abgleich fehlen aktuelle Raid-Termine."><input type="checkbox" id="ld-sonder"> Spielstand-Boni und Internet-Aktionen <small class="ld-optionplus" id="ld-sonderplus"></small></label>
            <label data-tip="Zählt Arten, die in Pokémon GO veröffentlicht sind (Spieldaten von PvPoke) und sich über HOME übertragen lassen. Viele gibt es in GO nur zeitweise in Events, Raids oder Forschung."><input type="checkbox" id="ld-go"> Pokémon GO (über HOME) <small class="ld-optionplus" id="ld-goplus"></small></label>
            <details class="ld-varianteninfo"><summary data-tip="Annahmen hinter den Zusatzwegen und Stand der Event- und Raid-Daten.">Voraussetzungen und Datenstand</summary><ul id="ld-tauschinfo" class="hint"></ul></details>
          </details>
      ${livingDexAktionen(d)}
      <div id="ld-go-aktuell"></div>
    </div>
        <h3 id="ld-editionen" class="ld-editionenkopf">Editionen${klappSymbole("[data-ld-fach] details", {attr: (auf) => `data-ld-alle="${auf ? "auf" : "zu"}"`, auf: "Alle Generationen aufklappen", zu: "Alle Generationen zuklappen"})}</h3>
        <p class="hint">Wähle deine Editionen aus. Die Auswahl bleibt in diesem Browser gespeichert.</p>
        <div data-ld-fach>${[...gruppen].sort(([a], [b]) => b - a).map(([gen, es], i) => {
          const reihen = new Map();
          for (const e of es) {
            if (!reihen.has(e.reihe)) reihen.set(e.reihe, []);
            reihen.get(e.reihe).push(e);
          }
          return `<details class="sub"${i < 2 || es.some((e) => wahl.has(e.id)) ? " open" : ""}>
            <summary>Generation ${gen}</summary><div class="ld-regionen">${[...reihen].map(([titel, spiele]) => {
              const paare = new Map();
              for (const e of spiele) {
                const gruppe = schwestergruppe.get(e.id) || e.id;
                if (!paare.has(gruppe)) paare.set(gruppe, []);
                paare.get(gruppe).push(e);
              }
              const karten = [...paare.values()].map((es) =>
                `<div class="ld-coverpaar" style="--ld-paar:${es.length}">${es.map(karte).join("")}</div>`).join("");
              return `<div class="ld-region" style="--ld-karten:${Math.min(spiele.length, 5)}">${titel ? `<div class="hint">${esc(titel)}</div>` : ""}
                <div class="ld-covergrid">${karten}</div></div>`;
            }).join("")}</div></details>`;
        }).join("") ||
          '<p class="hint">Der lokale Import enthält keine Editionen.</p>'}</div>
      </section>
      <section class="ld-auswertung" aria-labelledby="ld-abdeckung">
        <details class="ld-kauf haupt" open><summary>Welche Edition ergänzt meine Auswahl?</summary>
          <p class="hint">Käufe ergänzen, was in den neuen Editionen erhältlich ist (ohne Events).</p>
          <label data-tip="Beschränkt die Kaufangebote. Deine bisherigen Editionen zählen auf jeder Plattform weiter.">Plattform <select id="ld-plattform"><option value="">Alle Plattformen</option>${[...new Set(d.editionen.map((e) => e.plattform).filter(Boolean))]
            .map((n) => `<option>${esc(n)}</option>`).join("")}</select></label>
          <div id="ld-spitze"></div>
          <details class="sub" id="ld-plus"><summary data-tip="Jede noch nicht gewählte Edition und jeder DLC mit der Zahl der Arten, die er zu deinem Stand ergänzen würde.">Zusätzliche Arten je Kauf</summary><div></div></details>
          <details class="sub"><summary data-tip="Sucht die kleinste Zahl an Käufen, die alle über Käufe erreichbaren Arten bringt. Nach kurzer Rechenzeit zeigt sie die beste gefundene Lösung.">Kombination für möglichst viele offene Arten</summary><label>Ziel <select id="ld-kaufziel"><option value="spiele">Möglichst wenige zusätzliche Editionen</option>
            <option value="kaeufe">Möglichst wenige Käufe einschließlich DLC</option></select></label>
          <button class="small" id="ld-kombi">Kombination berechnen</button><div id="ld-vorschlag" role="status"></div></details>
        </details>
        <details class="sub haupt" id="ld-generationen"><summary data-tip="Je Generation, wie viele Arten deine Auswahl abdeckt. Klappe eine Generation auf, um die fehlenden Pokémon zu sehen; darunter stehen alle Arten mit Status und Erhaltsweg.">Arten nach Generation${klappSymbole("#ld-generationen, #ld-generationen details:not(#ld-liste)", {attr: (auf) => `data-ld-alle="${auf ? "auf" : "zu"}"`, auf: "Alle Generationen aufklappen", zu: "Alle Generationen zuklappen"})}</summary><div></div>
    <details class="sub" id="ld-liste" hidden><summary data-tip="Alle Arten mit ihrem Status in deiner Auswahl. In der Ansicht „Erhaltswege“ lässt sich je Art aufklappen, woher sie kommt oder warum sie fehlt.">Alle Arten: Status und Erhaltswege</summary>
          <div class="bar ld-filter">
            <span class="sfeld grow"><input id="ld-suche" type="search" placeholder="Name oder Nummer" data-tip="Nach Name oder Nationaldex-Nummer suchen"><button type="button" class="sx" aria-label="Suche leeren" data-tip="Suche leeren">×</button></span>
            <label data-tip="Belegt: mindestens ein Weg in deiner Auswahl. Fehlt in der Auswahl: bis zur neuesten gewählten Generation kein Weg in deinen Editionen; der Status sagt, ob eine andere Edition die Art bietet. Erst später eingeführt: stammt aus einer jüngeren Generation als deine Editionen.">Zeigen <select id="ld-filter"><option value="">Alle Arten</option><option value="ja">Im Dex</option>
              <option value="nein">Kein Eintrag im Import</option><option value="unbekannt">Fehlt in der Auswahl</option><option value="spaeter">Erst später eingeführt</option></select></label>
            <label>Ansicht <select id="ld-darstellung"><option value="box">HOME-Boxenraster</option><option value="beleg">Erhaltswege</option></select></label>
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
        </details>
        <details class="sub haupt" id="ld-durchgangsfach"><summary data-tip="Wie oft du jede gewählte Edition durchspielen musst, um alle Arten aus Entweder-oder-Wahlen zu bekommen, und was du in welchem Durchgang wählst.">Durchgänge je Edition${klappSymbole("#ld-durchgangsfach, #ld-durchgangsfach details", {attr: (auf) => `data-ld-alle="${auf ? "auf" : "zu"}"`, auf: "Alle Editionen aufklappen", zu: "Alle Editionen zuklappen"})}</summary>
          <label class="ld-tauschware" data-tip="Fehlt die Schwester-Edition (etwa Purpur zu Karmesin), kommen ihre Legendären nur über einen Tausch mit anderen Menschen. Dafür planst du ein zweites Exemplar deines Legendären als Tauschware ein: je Tausch ein weiterer Durchgang bis zum Fang."><input type="checkbox" id="ld-tauschware"> Tauschware für Tausche mit anderen einplanen</label>
          <label class="ld-ziel" data-tip="Living Dex: von jeder Art ein Exemplar besitzen. Pokédex: jede Art einmal registrieren; dann zählen die Entwicklungen einer gewählten Art mit.">Ziel
            <select id="ld-ziel"><option value="besitz">Living Dex (jede Art besitzen)</option><option value="dex">Pokédex (jede Art registrieren)</option></select></label><div></div></details>
      </section>
    </div>
        <details class="sub haupt" id="ld-editionsgenerationen"><summary>Arten nach Generation je Edition</summary>
          <div class="bar">
            <label>Edition <select id="ld-einzeledition"><option value="">Edition wählen …</option>
              ${d.editionen.map((e) => `<option value="${esc(e.id)}">${esc(e.name)}</option>`).join("")}</select></label>
            <label>Erfasst <select id="ld-einzelmodus"><option value="dex">Im Regionaldex</option>
              <option value="erhalt">Selbst erhältlich</option></select></label>
            <label id="ld-einzeldlc-label" hidden><input type="checkbox" id="ld-einzeldlc"> DLC einbeziehen</label>
          </div>
          <div id="ld-einzelzahlen" role="status"></div>
        </details>
        <details class="sub haupt" id="ld-ueber">
          <summary data-tip="Zeigt, wie viele Arten in genau einer und wie viele in mehreren Editionen erhältlich sind (ohne Events und Tausch).">Überschneidungen zwischen Editionen</summary>
          <label data-tip="In deiner Auswahl gelten die gewählten DLCs. Die Gesamtansicht berücksichtigt alle DLCs.">Umfang <select id="ld-ueberwahl">
            <option value="auswahl">Meine Auswahl</option><option value="alle">Alle Editionen mit DLC</option></select></label>
          <div></div>
        </details>
        <details class="sub haupt" id="ld-schwestern" hidden>
          <summary data-tip="Stellt die Editionen einer Generation nebeneinander, zum Beispiel Rot, Blau und Gelb, und zeigt, was nur eine davon bietet.">Schwesterversionen im Vergleich</summary>
          <div></div>
        </details>
    <details class="sub ld-lagern haupt" id="ld-lagern"><summary data-tip="Wie viel Platz deine Sammlung braucht und wie sie sich auf Spielstände und HOME verteilt.">Lagern</summary>
      <details class="sub" id="ld-bedarf"><summary data-tip="Wie viele Boxplätze eine Sammlung braucht, je nachdem ob du Formen, Geschlechter, Shinys oder zweite Exemplare mitzählst.">Platzbedarf</summary><div></div></details>
      <details class="sub" id="ld-lager"><summary data-tip="Verteilt die Ziele auf deine Spielstände und HOME nach freien Plätzen und bestätigten Transferwegen. Ändert keine Marken.">Boxen- und Transferplan</summary><div></div></details>
    </details>
    <details class="sub haupt" id="ld-persoenlich"><summary data-tip="Belegte Shiny-Wege und Shiny-Sperren je gewählter Edition, dazu der Stand deiner Shiny-Marken.">Shiny-Ziele je Edition</summary><div></div></details>
    <details class="sub haupt" id="ld-sicherung"><summary data-tip="Auswahl, Lager und Exemplare liegen nur in diesem Browser. Hier lassen sie sich als Datei sichern und wieder einlesen.">Plan sichern und einlesen</summary><div></div></details>
    <details class="sub haupt">
      <summary data-tip="Woher die Erhaltswege stammen, wie gezählt wird und welcher Datenstand gilt.">Quellen und Datenstand</summary>
      <div>
      <p class="hint">Fänge, Starterwahl, Geschenke und belegte Entwicklungen zählen. Entweder-oder-Wahlen (Starter aus der PokéAPI, Fossilien und
        Geschenke aus einer gepflegten Liste mit Belegen) zählen ganz, solange „Mehrere Durchgänge je Edition“ gewählt ist; wie viele Durchgänge das braucht, steht unter „Durchgänge je Edition“.
        Beim Tausch mit einer Spielfigur muss die verlangte Art in derselben Edition erreichbar sein. Die Kaufempfehlung zählt, was in einer Edition ohne Events und Tausch erhältlich ist.</p>
      <p class="hint">${esc(d.quelle)} · ${esc(d.datenstand)} (UTC). Spielpatch unbekannt.
        ${d.exportstand ? `Living Form Dex · ${esc(deTime(d.exportstand))} · ${esc(d.exporthash)}` : "Der Formenkatalog fehlt im letzten Abgleich."}</p>
      <ul class="hint">${[...quellen.values()].map((b) => `<li><a href="${esc(b.url)}" target="_blank" rel="noopener">${esc(b.titel)}</a></li>`).join("")}</ul>
      <p class="hint">Die historische Mew-Verteilung in Kanto ist im <a href="https://bulbapedia.bulbagarden.net/wiki/Mew_(Pok%C3%A9mon)#Event_distributions" target="_blank" rel="noopener">Verteilungsarchiv</a> dokumentiert.</p>
      <p class="hint">Kristall auf der 3DS Virtual Console bietet Celebi nach der Liga. Der reguläre Kristall-Zähler gilt für das Game-Boy-Spiel.
        Für Victini gibt es eine <a href="https://pokemongo.com/news/sept-content-update?hl=en" target="_blank" rel="noopener">GO-Spezialforschung</a>.
        Die <a href="https://pokemongo.com/news/verdant-wonders-2024" target="_blank" rel="noopener">Zarude-Forschung von 2024</a> setzt die damalige Freischaltung voraus. GO fließt bisher nicht in den Editionszähler ein.</p>
      <p class="hint">Noch lückenhaft: ${d.unbekannt.map(esc).join(", ")}.</p></div>
      <details class="sub"><summary data-tip="Welche Formen aus HOME in Pokémon Champions zu Besuch kommen können. In Champions rekrutierte Pokémon können nicht nach HOME.">Besuch in Pokémon Champions</summary><p>Besucher können von HOME nach Champions und zurück.
      In Champions rekrutierte Pokémon bleiben dort. Für die Besuchsfähigkeit zählt die konkrete Form. Das Kampfreglement gilt je Saison.</p>
      <p><a href="https://champions.pokemon.com/de-de/pokemon/" target="_blank" rel="noopener">Offizielle Besuchsregeln</a>
      · <a href="https://champions.pokemon.com/de-de/gameplay/" target="_blank" rel="noopener">Kampfregeln</a></p><div id="ld-champions"></div></details>
    </details>
  </section>`;
  const plan = $(".ld", main);
  const spalte = $(".ld-auswertung", plan);
  const groesse = new ResizeObserver(() => spalte.style.setProperty("--ld-hoehe", spalte.offsetHeight + "px"));
  groesse.observe(spalte);
  const artenNachId = new Map(d.arten.map((a) => [a.art, a]));
  const mengen = new Map();
  for (const art of d.arten) {
    if (!mengen.has(art.gen)) mengen.set(art.gen, []);
    mengen.get(art.gen).push(art.art);
  }
  const zusammen = [...mengen].sort(([a], [b]) => b - a);
  $("#ld-ziel", plan).value = store.get("livingDexZiel", "besitz") === "dex" ? "dex" : "besitz";
  for (const id of ["altbestand", "tausch", "sonder", "events", "go", "durchgaenge", "tauschware"]) {
    $(`#ld-${id}`, plan).checked = store.get(`livingDexOption-${id}`, id === "events" || id === "durchgaenge" || id === "tauschware");
  }
  const altbestand = d.arten.filter((a) => a.art <= d.regeln.nationaldex_bis_3ds).map((a) => a.art);
  const legendaere = new Set(d.arten.filter((a) => a.legendaer).map((a) => a.art));
  // 0.99.46: Vorstufen aus den Levelwegen aller Editionen, für „laut Plan“ bei Entwicklungen
  const vorstufeVon = new Map(d.editionen.flatMap((e) => [...e.levelwege, ...(e.dlc?.levelwege || [])]).map((w) => [w.art, w.von]));
  const seitenlaenge = 30;
  let seite = 0;
  const format = new Intl.NumberFormat("de-DE");
  const kollator = new Intl.Collator("de-DE");
  const zahlen = $("#ld-zahlen", plan), lueckenEl = $("#ld-luecken", plan), liste = $("#ld-liste", plan);
  const nachGen = $("#ld-generationen", plan), tbody = $("tbody", liste);
  const filter = $("#ld-filter", liste), sort = $("#ld-sort", liste), modus = $("#ld-modus", plan);
  const vergleichsfach = $("#ld-ueber", plan), vergleichswahl = $("#ld-ueberwahl", plan);
  const editionsfach = $("#ld-editionsgenerationen", plan), einzelwahl = $("#ld-einzeledition", plan);
  const einzelmodus = $("#ld-einzelmodus", plan), einzeldlc = $("#ld-einzeldlc", plan);
  const passend = d.editionen.filter((e) => e.spiel === S.game);
  einzelwahl.value = passend.length === 1 ? passend[0].id : "";
  const schwestern = $("#ld-schwestern", plan), istErhalt = () => modus.value === "erhalt";
  const [zurueck, weiter] = $$("[data-ld-seite]", liste);
  modus.value = store.get("livingDexAnsicht", "erhalt") === "dex" ? "dex" : "erhalt";
  const bestand = new Map(d.editionen.map((e) => [e.id, livingDexSoloarten(e)]));
  const erweitert = new Map(d.editionen.filter((e) => e.dlc).map((e) => [e.id, livingDexSoloarten(e, e.dlc)]));
  const wege = (e, dlc) => (dlc ? erweitert : bestand).get(e.id);
  let angebote = [], restarten = [];
  const woErhaeltlich = (art) => d.editionen.filter((e) => bestand.get(e.id)?.has(art) || erweitert.get(e.id)?.has(art));
  // 0.99.9: Wo Pokémon GO hilft: veröffentlichte Arten (PvPoke), über HOME übertragbar. Zählt GO noch nicht mit, zeigen
  // Kaufliste, Fehlzahlen und Tabelle, was davon GO ohne Kauf brächte.
  const goSet = new Set(d.go?.arten || []);
  const goZaehlt = () => !!$("#ld-go", plan)?.checked && !$("#ld-go", plan).disabled;
  const goTip = (n, wovon) => `${n} ${wovon} gibt es auch in Pokémon GO (veröffentlicht laut PvPoke), über HOME übertragbar, ohne Kauf. Ob eine Art gerade erscheint, wechselt. Unter „Was zählt zur Auswahl?“ lässt sich GO mitzählen.`;
  const goHinweis = (n, wovon) => n && !goZaehlt() && istErhalt() ? ` <span class="ld-gohinweis" data-tip="${esc(goTip(n, wovon))}">· <b class="ld-z-go">${n}</b> auch in GO</span>` : "";
  const bilderZeigen = livingDexBildseiten(plan, d, woErhaeltlich);
  livingDexPlatzbedarf($("#ld-bedarf div", plan), d);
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
      sammlung ||= livingDexSammlung($("div", sammlungsfach), d, marken, bilderZeigen);
      sammlung(wahl);
    }
  }
  for (const fach of [lagerfach, sammlungsfach]) fach.addEventListener("toggle", zusatzZeichnen);
  function editionsgenerationenZeichnen() {
    if (!editionsfach.open) return;
    const e = d.editionen.find((x) => x.id === einzelwahl.value);
    const ziel = $("#ld-einzelzahlen", plan);
    $("#ld-einzeldlc-label", plan).hidden = !e?.dlc;
    if (!e) {
      ziel.innerHTML = '<p class="hint">Wähle die Edition, die du prüfen möchtest.</p>';
      return;
    }
    const dlc = e.dlc && einzeldlc.checked ? new Set([e.id]) : new Set();
    const {treffer, luecken} = livingDexAbdeckung([e], new Set([e.id]), dlc, einzelmodus.value === "erhalt");
    const zeilen = [...zusammen].reverse().map(([gen, ids]) => [gen, ids, ids.filter((id) => treffer.has(id)).length]);
    ziel.innerHTML = `<p><b>${format.format(treffer.size)} Arten insgesamt</b></p>
      ${luecken.length ? `<p class="hint">Daten fehlen ganz oder teilweise für ${esc(luecken.join(", "))}.</p>` : ""}
      ${zeilen.filter(([gen, , n]) => n || gen <= e.gen).map(([gen, ids, n]) =>
        `<div class="ld-gen"><span>Generation ${gen}</span>${pbar(n, ids.length)}<span>${n} / ${ids.length}</span></div>`).join("")}`;
  }
  editionsfach.addEventListener("toggle", editionsgenerationenZeichnen);
  editionsfach.addEventListener("change", (ev) => {
    if (ev.target === einzelwahl) einzeldlc.checked = false;
    editionsgenerationenZeichnen();
  });

  function ueberschneidungZeichnen() {
    const ziel = $("div", vergleichsfach);
    ueberAuswahl = null;
    if (!vergleichsfach.open) {
      ziel.replaceChildren();
      return;
    }
    const alle = vergleichswahl.value === "alle";
    const editionen = alle ? d.editionen : d.editionen.filter((e) => wahl.has(e.id));
    if (!editionen.length) {
      ziel.innerHTML = '<p class="hint">Wähle mindestens eine Edition aus oder vergleiche alle Editionen.</p>';
      return;
    }
    const mengen = editionen.map((e) => wege(e, alle ? !!e.dlc : erweiterungen.has(e.id)));
    const {ohne, einzeln, mehrfach, proArt} = livingDexUeberschneidung(d.arten, mengen);
    const gruppen = alle ? [] : livingDexGruppen(mengen);
    const zeilen = [
      {titel: "In mehreren Editionen", ids: mehrfach, klasse: "mehrfach"},
      {titel: "In genau einer Edition", ids: einzeln, klasse: "einzeln"},
      {titel: "Fehlen im Vergleich", ids: ohne, klasse: "offen",
        hinweis: "Der Vergleich prüft reguläre Wege wie Fang, Spielgeschenk, Entwicklung und Tausch mit Spielfiguren in den angezeigten Editionen und DLCs. Andere Editionen, Eigentausch, Spielstand-Boni und Events können weitere Wege bieten."},
    ];
    const segmente = zeilen.filter((z) => z.ids.length).map((z) =>
      `<i class="${z.klasse}" style="flex:${z.ids.length}"></i>`).join("");
    const umfang = alle ? "Gesamter Katalog" : "Deine Auswahl";
    ziel.innerHTML = `<p class="hint"><strong>${umfang}</strong> · ${editionen.length} Editionen · erhältlich ohne Events und Tausch</p>
      <div class="ld-ueberbalken" aria-hidden="true">${segmente}</div>${zeilen.map((z) => z.ids.length ?
        `<details class="ld-ueberzeile" data-ueber="${z.klasse}"><summary${z.hinweis ? ` data-tip="${esc(z.hinweis)}"` : ""}><i class="ld-ueberpunkt ${z.klasse}"></i>${z.titel} · ${format.format(z.ids.length)}</summary>
          ${z.klasse === "mehrfach" ? `<p class="hint">In bis zu ${Math.max(...proArt.values())} Editionen belegt.</p>` : ""}
          ${livingDexBildgruppe(z.ids)}</details>` :
        `<p class="hint ld-ueberzeile"><i class="ld-ueberpunkt ${z.klasse}"></i>${z.titel} · 0</p>`).join("")}
      ${editionen.length > 1 ? `<details class="sub ld-ueberteil" open><summary>Gemeinsame Arten je Paar</summary>
      <p class="hint">Jede Zelle zählt die Arten, die beide Editionen bieten. Je kräftiger die Farbe, desto mehr von der kleineren Edition steckt auch in der anderen. Die Diagonale ist die Edition selbst. Ein Klick zeigt die Arten.</p>
      ${livingDexMatrix(editionen, mengen)}</details>` : ""}
      ${gruppen.length && editionen.length > 1 ? `<details class="sub ld-ueberteil" open><summary>Die größten Gruppen</summary>
      <p class="hint">Jede Säule ist eine Gruppe: Arten, die es genau in den Editionen mit gefülltem Punkt darunter gibt und in keiner anderen der verglichenen. Die Zahl nennt, wie viele. Eine Säule mit einem Punkt heißt: nur in dieser Edition. Ein Klick zeigt die Arten.</p>
      ${livingDexUpset(editionen, gruppen, mengen)}</details>` : ""}
      <div class="ld-ueberauswahl" role="status"></div>`;
    ueberAuswahl = {editionen, mengen, gruppen};
    bilderZeigen();
  }
  let ueberAuswahl = null;
  function ueberAuswahlLoeschen() {
    const gewaehlt = $(".gewaehlt", vergleichsfach);
    gewaehlt?.classList.remove("gewaehlt");
    if (gewaehlt?.matches("[data-gruppe]")) gewaehlt.setAttribute("aria-pressed", "false");
    $(".ld-ueberauswahl", vergleichsfach)?.replaceChildren();
  }
  vergleichsfach.addEventListener("toggle", (ev) => {
    const fach = ev.target;
    if (!fach.open && fach.matches(".ld-ueberteil") && $(".gewaehlt", fach)) ueberAuswahlLoeschen();
  }, true);
  vergleichsfach.addEventListener("click", (ev) => {
    const zelle = ev.target.closest("[data-paar]"), spalte = ev.target.closest("[data-gruppe]");
    const gewaehlt = zelle || spalte;
    if (!ueberAuswahl || !gewaehlt) return;
    const abwaehlen = gewaehlt.classList.contains("gewaehlt");
    ueberAuswahlLoeschen();
    if (abwaehlen) return;
    const {editionen, mengen, gruppen} = ueberAuswahl;
    let titel, arten;
    if (zelle) {
      const [i, j] = zelle.dataset.paar.split(",").map(Number);
      arten = [...mengen[i].keys()].filter((art) => mengen[j].has(art)).sort((a, b) => a - b);
      titel = i === j ? `${editionen[i].name}: ${arten.length} Arten` : `${editionen[i].name} und ${editionen[j].name}: ${arten.length} gemeinsame Arten`;
    } else {
      const g = gruppen[Number(spalte.dataset.gruppe)];
      arten = g.arten;
      titel = `Nur in ${g.editionen.map((i) => editionen[i].name).join(", ")}: ${arten.length} Arten`;
    }
    gewaehlt.classList.add("gewaehlt");
    spalte?.setAttribute("aria-pressed", "true");
    $(".ld-ueberauswahl", vergleichsfach).innerHTML = `<p><strong>${esc(titel)}</strong></p>${livingDexBildgruppe(arten)}`;
    bilderZeigen();
  });
  vergleichsfach.addEventListener("toggle", ueberschneidungZeichnen);
  vergleichswahl.addEventListener("change", ueberschneidungZeichnen);

  let letzteBasis = new Map();
  function kaufZeichnen(basis) {
    letzteBasis = basis;
    angebote = livingDexAngebote(d.editionen, wahl, erweiterungen, basis, wege, $("#ld-plattform", plan).value);
    const erreichbar = new Set([...basis.keys(), ...angebote.flatMap((p) => p.neu)]);
    restarten = d.arten.filter((a) => !erreichbar.has(a.art)).map((a) => a.art);
    $("#ld-vorschlag", plan).textContent = "";
    const beste = angebote.filter((p) => p.neu.length && p.kosten === 1).slice(0, 1);
    $("#ld-spitze", plan).innerHTML = beste.map((p) => {
      const e = d.editionen.find((e) => e.id === p.edition);
      return `<div class="ld-rang" style="--edition:#${esc(e.farbe)}"><span>${livingDexEdName(e, esc(p.name))}</span>${livingDexZahl(p.neu.length, p.neu.length, `+${p.neu.length} Arten`)}</div>`;
    }).join("") || '<p class="hint">Ein einzelner Kauf ergänzt derzeit keine belegte Art.</p>';
    // Käufe ohne zusätzliche Art bringen der Liste nichts; sie stehen nur als Zahl darunter.
    const mitNeu = angebote.map((p, i) => [p, i]).filter(([p]) => p.neu.length);
    const max = Math.max(0, ...mitNeu.map(([p]) => p.neu.length));
    const ohne = angebote.length - mitNeu.length;
    const goNeu = istErhalt() && !goZaehlt() ? [...goSet].filter((art) => artenNachId.has(art) && !basis.has(art)).sort((a, b) => a - b) : [];
    // 0.99.13: GO steht nach seiner Zahl zwischen den Käufen (vorher immer oben)
    const groesst = Math.max(max, goNeu.length);
    const zeilenKauf = mitNeu.map(([p, i]) => [p.neu.length, `<details class="ld-angebot" data-angebot="${i}"><summary>
      ${livingDexZahl(p.neu.length, groesst)} ${esc(p.name)}${((n) => goHinweis(n, `der ${p.neu.length} Arten (mit GO brächte dieser Kauf noch ${p.neu.length - n})`))(p.neu.filter((art) => goSet.has(art)).length)}</summary><div></div></details>`]);
    if (goNeu.length) {
      const stelle = zeilenKauf.findIndex(([n]) => n < goNeu.length);
      zeilenKauf.splice(stelle < 0 ? zeilenKauf.length : stelle, 0, [goNeu.length, `<details class="ld-angebot ld-goangebot" data-angebot="go"><summary>${livingDexZahl(goNeu.length, groesst)}
      Pokémon GO <span class="hint">ohne Kauf, über HOME</span></summary><div></div></details>`]);
    }
    $("#ld-plus div", plan).innerHTML = (zeilenKauf.map(([, html]) => html).join("") ||
      `<p class="hint">${angebote.length ? "Kein einzelner Kauf ergänzt eine Art." : "Alle Angebote dieser Plattform sind bereits ausgewählt."}</p>`) +
      (mitNeu.length && ohne ? `<p class="hint">${ohne} weitere ${ohne === 1 ? "Kauf bringt" : "Käufe bringen"} keine zusätzliche Art.</p>` : "");
  }


  $("#ld-plus", plan).addEventListener("toggle", (ev) => {
    const zeile = ev.target;
    if (zeile.open && zeile.hasAttribute("data-angebot")) {
      const arten = zeile.dataset.angebot === "go" ? [...goSet].filter((art) => artenNachId.has(art) && !letzteBasis.has(art)).sort((a, b) => a - b) :
        angebote[+zeile.dataset.angebot].neu;
      $("div", zeile).innerHTML = (livingDexBildgruppe(arten) || "Die Auswahl enthält diese Arten bereits.") + (zeile.dataset.angebot === "go" ?
        '<p class="hint">Veröffentlicht in Pokémon GO laut PvPoke, ohne Rücksicht darauf, ob die Art gerade erscheint. „Gerade in GO“ unter den Fehlenden nennt aktuelle Raids, Eier und Forschung.</p>' : "");
      bilderZeigen();
    }
  }, true);

  function modusZeichnen() {
    $("#ld-abdeckung", plan).textContent = istErhalt() ? "Erhältlich" : "Pokédex-Abdeckung";
    $("#ld-statuskopf", liste).textContent = istErhalt() ? "Erhalt in der Auswahl" : "Dex-Status";
    $('option[value="ja"]', filter).textContent = istErhalt() ? "Belegt" : "Im Dex";
    $('option[value="nein"]', filter).hidden = istErhalt();
    filter.querySelector('option[value="spaeter"]').hidden = !istErhalt();
    filter.value = "";
  }

  let letzteDurchgaenge = null;
  function zeichnen(auswahlNeu = true) {
    const lauf = $("#ld-durchgaenge", plan);
    lauf.disabled = !istErhalt();
    const altFeld = $("#ld-altbestand", plan);
    const durchgaenge = livingDexDurchgaenge(d.editionen, wahl, erweiterungen, true, $("#ld-ziel", plan).value === "dex",
      store.get("livingDexDurchgangFest", {}) || {}, altFeld.checked && !altFeld.disabled ? new Set(altbestand) : null,
      $("#ld-tauschware", plan).checked ? legendaere : null, d.regeln.tauschexemplare);
    letzteDurchgaenge = durchgaenge;
    const mehrfach = !istErhalt() || lauf.checked;
    const {treffer, luecken, anzahl, solo} = livingDexAbdeckung(d.editionen, wahl, erweiterungen, istErhalt(),
      mehrfach ? null : durchgaenge.ausschluss);
    const soloBasis = istErhalt() ? treffer : livingDexAbdeckung(d.editionen, wahl, erweiterungen, true).treffer;
    // Was weitere Durchgänge bringen: Unterschied zwischen allen Wahlen und dem ersten Durchgang je Edition.
    const gegenstueck = istErhalt() ? livingDexAbdeckung(d.editionen, wahl, erweiterungen, true, mehrfach ? durchgaenge.ausschluss : null).treffer : treffer;
    const laufArten = mehrfach ? [...treffer.keys()].filter((art) => !gegenstueck.has(art))
      : [...gegenstueck.keys()].filter((art) => !treffer.has(art));
    $("#ld-durchgangszeile", plan).innerHTML = istErhalt() && durchgaenge.summe > durchgaenge.plaene.length ?
      `Für alle Wahlen: ${durchgaenge.summe} Durchgänge in ${durchgaenge.plaene.length} ${durchgaenge.plaene.length === 1 ? "Edition" : "Editionen"}${mehrfach ? "" : " (gezählt ist nur der erste je Edition)"}.
       <button type="button" class="link" id="ld-zu-durchgaengen">Plan ansehen</button>` : "";
    $("#ld-durchgangsfach div", plan).innerHTML = istErhalt() ? livingDexDurchgangsplan(durchgaenge, artenNachId, new Set(store.get("livingDexDurchgangErledigt", []) || [])) :
      '<p class="hint">Die Durchgänge gehören zur Erhaltsansicht.</p>';
    if (auswahlNeu) {
      ueberschneidungZeichnen();
      zusatzZeichnen();
      const c = d.regeln.champions, besucher = d.formen.filter((f) => c.formen.includes(f.id));
      const ursprung = d.editionen.find((e) => e.id === c.edition);
      $("#ld-champions", plan).innerHTML = `<p>Für ${esc(ursprung?.name || "Z-A")} bestätigte Besucherformen:
        ${besucher.map((f) => esc(f.name)).join(", ") || "Keine im lokalen Formenkatalog"}.
        ${wahl.has(c.edition) ? `Für ${besucher.filter((f) => soloBasis.get(f.art)?.some((e) => e.id === c.edition)).length} dieser Formen ist die Art im Ursprungsspiel erhältlich.` : ""}
        <a href="${esc(c.quelle)}" target="_blank" rel="noopener">HOME-Beleg · ${esc(c.stand)}</a></p>`;
      const vergleich = istErhalt() ? livingDexSchwestern(d.editionen, wahl, d.regeln.eigentausch.gruppen) : "";
      $("div", schwestern).innerHTML = vergleich;
      schwestern.hidden = !vergleich;
    }
    const tauschinfo = $("#ld-tauschinfo", plan);
    const paar = istErhalt() ? livingDexEigentausch(solo, d.regeln.eigentausch) : new Map();
    const handel = $("#ld-tausch", plan);
    handel.disabled = !istErhalt();
    const mitTausch = istErhalt() && handel.checked;
    const sonder = $("#ld-sonder", plan), archiv = $("#ld-events", plan);
    const alt = $("#ld-altbestand", plan);
    alt.disabled = !istErhalt();
    const mitAltbestand = alt.checked && !alt.disabled;
    sonder.disabled = !istErhalt();
    // Die früheren Events stecken im 3DS-Bestand. Abgewählt kehrt die eigene Einstellung zurück.
    archiv.disabled = !istErhalt() || mitAltbestand;
    archiv.checked = mitAltbestand || store.get("livingDexOption-events", true);
    archiv.closest("label").dataset.tip = mitAltbestand ? "In der vollständigen Sammlung bis 3DS bereits enthalten." :
      "Zählt frühere Verteilungen aus deinen gewählten Editionen bis 3DS, zum Beispiel Mew oder Celebi.";
    const mitSonder = sonder.checked && !sonder.disabled, mitArchiv = archiv.checked && istErhalt();
    const ausgangspunkt = anzahl > 0 || mitAltbestand;
    const ausAltbestand = new Set(mitAltbestand ? altbestand.filter((art) => !treffer.has(art)) : []);
    for (const art of ausAltbestand) treffer.set(art, []);
    // Auch abgewählte Wege rechnen, damit der Zugewinn grau dasteht.
    const eventsAlle = livingDexZusatzwege(d.editionen, wahl, erweiterungen, d.regeln.sonderwege, false, true);
    const boniAlle = livingDexZusatzwege(d.editionen, wahl, erweiterungen, d.regeln.sonderwege, true, false);
    const events = mitArchiv ? eventsAlle : new Map(), boni = mitSonder ? boniAlle : new Map();
    const zusatz = new Map();
    const einrechnen = (wege) => {
      let plus = 0;
      for (const [art, belege] of wege) {
        if (!artenNachId.has(art)) continue;
        if (!treffer.has(art)) plus++;
        treffer.set(art, [...new Set([...(treffer.get(art) || []), ...belege.map((b) => b.edition)])]);
        zusatz.set(art, [...(zusatz.get(art) || []), ...belege]);
      }
      return plus;
    };
    const eventPlus = einrechnen(events), sonderPlus = einrechnen(boni);
    let hinzu = 0;
    for (const [art, weg] of paar) if (artenNachId.has(art) && !treffer.has(art)) {
      hinzu++;
      if (mitTausch) treffer.set(art, [d.editionen.find((e) => e.id === weg.nach)]);
    }
    // Pokémon GO zählt zuletzt: nur Arten, die kein anderer Weg schon bringt.
    const goFeld = $("#ld-go", plan);
    goFeld.disabled = !istErhalt() || !d.go?.arten.length;
    goFeld.closest("label").classList.toggle("hint", goFeld.disabled);
    const mitGo = goFeld.checked && !goFeld.disabled, goArten = new Set(d.go?.arten || []);
    const goEdition = {id: "go", name: "Pokémon GO"};
    let goPlus = 0;
    for (const art of goArten) if (artenNachId.has(art) && !treffer.has(art)) {
      goPlus++;
      if (mitGo) treffer.set(art, [goEdition]);
    }
    // Weitere Durchgänge zählen nur, was kein anderer gewählter Zusatzweg schon bringt.
    const neu = (arten) => [...arten].filter((art) => artenNachId.has(art) && !treffer.has(art)).length;
    const altPlus = mitAltbestand ? ausAltbestand.size : neu(altbestand);
    const eventsZeigen = mitArchiv && !mitAltbestand ? eventPlus : neu(eventsAlle.keys());
    const sonderZeigen = mitSonder ? sonderPlus : neu(boniAlle.keys());
    const laufPlus = laufArten.filter((art) => artenNachId.has(art) && !ausAltbestand.has(art) && !events.has(art) &&
      !boni.has(art) && !(mitTausch && paar.has(art)) && !(mitGo && goArten.has(art))).length;
    for (const [id, aktiv, plus] of [
      ["alt", mitAltbestand, altPlus], ["event", mitArchiv && !mitAltbestand, eventsZeigen],
      ["sonder", mitSonder, sonderZeigen], ["tausch", mitTausch, hinzu], ["go", mitGo, goPlus], ["durchgaenge", mehrfach && istErhalt(), laufPlus],
    ]) {
      // 0.99.5: Der Zugewinn steht immer da, abgewählt grau (was die Option brächte), gewählt grün.
      const feld = $(`#ld-${id}plus`, plan);
      feld.textContent = ausgangspunkt && istErhalt() && (aktiv || plus) ? `+${format.format(plus)}` : "";
      feld.classList.toggle("aus", !aktiv);
    }
    const info = istErhalt() ? [
      ...(mitAltbestand ? [`Ausgangsbestand bis 3DS: ${format.format(altbestand.length)} Arten vorausgesetzt.`] : []),
      `Eigentausch: ${hinzu} zusätzliche Arten mit zwei kompatiblen Geräten und lokalem Tausch.`,
      d.go?.stand ? `Pokémon GO: ${d.go.arten.length} veröffentlichte Arten laut PvPoke, Stand ${deTime(d.go.stand)}. Ob eine Art gerade erscheint, wechselt.` : "Pokémon GO: Die Liste erscheint nach dem nächsten Abgleich.",
      `Eventarchiv: ${d.eventarchiv.quelle} · ${d.eventarchiv.datum}. Einzelne frühere Verteilungen waren regional begrenzt.`,
      d.raidstand ? `PokéPortal-Stand ${deTime(d.raidstand)}.` : "Raid-Termine erscheinen nach dem ersten PokéPortal-Abgleich.",
      "Spielstand-Boni und Geheimgeschenke setzen die jeweils angegebenen Voraussetzungen voraus.",
      "Jede zusätzliche Art zählt einmal. Bei mehreren Wegen erhält der erste passende Weg den Zuschlag in der Reihenfolge 3DS-Bestand, frühere Events, Boni und Eigentausch.",
    ] : ["Die Zusatzwege gehören zur Erhaltsansicht."];
    tauschinfo.innerHTML = info.map((text) => `<li>${esc(text)}</li>`).join("");
    $("#ld-zaehlstand", plan).textContent = istErhalt() && ausgangspunkt ? ` · ${format.format(treffer.size)} Arten` : "";
    if (istErhalt()) $("#ld-abdeckung", plan).textContent =
      livingDexUeberschrift(mitAltbestand, ausgangspunkt ? [mitArchiv && !mitAltbestand && "Events", mitSonder && "Boni", mitTausch && "Eigentausch", mitGo && "GO"] : []);
    if (auswahlNeu) kaufZeichnen(istErhalt() ? treffer : soloBasis);
    const nenner = d.arten.length;
    const letzteGen = Math.max(0, ...d.editionen.filter((e) => wahl.has(e.id)).map((e) => e.gen));
    const spaeter = (a) => istErhalt() && a.gen > letzteGen && !treffer.has(a.art);
    zeichneSummen(treffer, nenner, luecken, ausgangspunkt, spaeter, mitAltbestand);
    $("#ld-go-aktuell", plan).innerHTML = istErhalt() && ausgangspunkt ? livingDexGoAktuell(d, (art) => !treffer.has(art) || treffer.get(art)?.[0]?.id === "go") : "";
    bilderZeigen();
    if (!ausgangspunkt || !nenner) return;
    const ohneEintrag = istErhalt() || luecken.length ? "unbekannt" : "nein";
    // 0.99.46: Suche nach Name (Teil, ohne Groß/klein) oder Nummer (genau, führende Nullen egal)
    const such = ($("#ld-suche", liste)?.value || "").trim().toLowerCase(), suchNr = /^#?\d+$/.test(such) ? Number(such.replace("#", "")) : null;
    const zeilen = d.arten.filter((a) => (!filter.value || filter.value === (treffer.has(a.art) ? "ja" : spaeter(a) ? "spaeter" : ohneEintrag))
      && (!such || (suchNr !== null ? a.art === suchNr : a.name.toLowerCase().includes(such))));
    if (sort.value === "name") zeilen.sort((a, b) => kollator.compare(a.name, b.name) || a.art - b.art);
    if (sort.value === "gen") zeilen.sort((a, b) => b.gen - a.gen || a.art - b.art);
    const start = seite * seitenlaenge;
    const seitenarten = zeilen.slice(start, start + seitenlaenge);
    const raster = $(".ld-raster", liste);
    raster.hidden = $("#ld-darstellung", liste).value !== "box";
    $(".scroll", liste).hidden = !raster.hidden;
    raster.innerHTML = raster.hidden ? "" : seitenarten.map((a) => {
      const tag = a.id ? "a" : "span";
      let status = spaeter(a) ? "Erst später eingeführt" : istErhalt() ? fehltText(a.art) : "Ohne Nachweis";
      if (treffer.has(a.art)) {
        status = istErhalt() ? "Erhalt belegt" : "Im Regionaldex";
        if (zusatz.has(a.art)) status = "Mit Zusatzweg belegt";
        if (ausAltbestand.has(a.art)) status = "Im angenommenen 3DS-Bestand";
      }
      return `<${tag} class="hp${treffer.has(a.art) ? " hat" : ""}" ${a.id ? `href="#pokemon/${a.id}"` : ""}
        aria-label="${esc(a.name)} · ${status}" ${a.id ? `data-hc="${a.id}" data-hc-kompakt data-hc-html` : "data-tip-html"}="${esc(livingDexEditionenTip(a.name, woErhaeltlich(a.art), status))}">
        ${a.id ? img(a.id) : ""}<span>${esc(a.name)}</span></${tag}>`;
    }).join("");
    tbody.innerHTML = seitenarten.map((a) => {
      const editionen = treffer.get(a.art);
      // Kommt eine Art nur über einen Zusatzweg dazu, sagt der Status welchen.
      const eigen = [...solo.values()].some((m) => m.has(a.art));
      const herkunft = !istErhalt() ? "Im Dex" : eigen ? "Belegt" : events.has(a.art) ? "Per Event" : boni.has(a.art) ? "Per Bonus" : editionen?.[0]?.id === "go" ? "Per GO" : "Per Eigentausch";
      const status = ausAltbestand.has(a.art) ? "3DS-Bestand vorausgesetzt" : editionen ? `${herkunft} · ${editionen.map((e) => esc(e.name)).join(", ")}` :
        spaeter(a) ? "Erst später eingeführt" : !istErhalt() ? (ohneEintrag === "unbekannt" ? "Ungeklärt" : "Kein Eintrag im Import") :
        fehltText(a.art);
      const tausch = mitTausch && paar.get(a.art);
      const nurTausch = tausch && !ausAltbestand.has(a.art) && !zusatz.has(a.art) && !eigen;
      const belege = nurTausch ? [`<li>Eigentausch · ${esc(artenNachId.get(tausch.weg.von)?.name)} von
        ${esc(d.editionen.find((e) => e.id === tausch.von).name)} nach ${esc(editionen[0].name)}${tausch.weg.item ? ` mit ${esc(tausch.weg.item)}` : ""}${tausch.weg.partner ? ` gegen ${esc(artenNachId.get(tausch.weg.partner)?.name)}` : ""}</li>`] :
        herkunft === "Per GO" ? ["<li>Pokémon GO · in GO veröffentlicht, über HOME übertragbar; ob die Art gerade erscheint, wechselt.</li>"] :
        istErhalt() && editionen?.flatMap((e) => (solo.get(e.id)?.get(a.art) || []).map((w) =>
          `<li>${livingDexEdName(e)} · ${esc(livingDexWegText(w, artenNachId))}</li>`));
      if (ausAltbestand.has(a.art)) belege.push("<li>Als Teil einer vollständigen Sammlung bis einschließlich 3DS vorausgesetzt.</li>");
      const lautPlan = istErhalt() && planHerkunft(a.art);
      const planLi = lautPlan ? [`<li><b>Laut Plan</b> · ${lautPlan}</li>`] : [];
      for (const b of zusatz.get(a.art) || []) {
        belege.push(`<li>${b.edition.farbe ? livingDexEdName(b.edition) : esc(b.edition.name)} · ${esc(b.weg)}${b.quelle ? ` <a href="${esc(b.quelle)}" target="_blank" rel="noopener">Quelle</a>` : ""}</li>`);
      }
      const gruende = [];
      if (istErhalt() && !spaeter(a)) {
        for (const e of d.editionen.filter((e) => wahl.has(e.id))) {
          if (editionen?.includes(e) || e.gen < a.gen) continue;
          const teile = [e.hinweise?.basis, ...(erweiterungen.has(e.id) ? [e.hinweise?.dlc] : [])];
          const grund = teile.flatMap((t) => Object.entries(t || {}).filter(([, ids]) => ids.includes(a.art)).map(([k]) => k));
          if (!erweiterungen.has(e.id) && e.dlc && wege(e, true).has(a.art)) grund.push("Im DLC belegt");
          gruende.push(`<li>${livingDexEdName(e)} · ${esc([...new Set(grund)].join(", ") || "Kein eigener Weg im lokalen Bestand")}</li>`);
        }
      }
      return `<tr><td>${a.art}</td><td>${a.id ? `<a href="#pokemon/${a.id}">${esc(a.name)}</a>` : esc(a.name)}</td><td>${a.gen}</td>
        <td>${belege || gruende.length || planLi.length ? `<details><summary>${status}</summary><ul class="hint">${[...planLi, ...(belege || []), ...gruende].join("")}</ul></details>` : status}</td></tr>`;
    }).join("") || '<tr><td colspan="4">Keine Arten für diesen Filter.</td></tr>';
    zurueck.disabled = seite === 0;
    weiter.disabled = start + seitenlaenge >= zeilen.length;
    $("#ld-seitenstand", liste).textContent = zeilen.length ? `${start + 1}–${Math.min(start + seitenlaenge, zeilen.length)} von ${format.format(zeilen.length)}` : "0 Arten";
  }

  /* 0.99.46: Wie eine Art laut Durchgangsplan kommt: aus einer Wahl (Edition, Durchgang in Spielreihenfolge) oder als
     Entwicklung einer gewählten Art. Mit Zucht schlüpft die Vorstufe erneut aus dem Ei; ohne (Generation 1, XD) braucht jede
     Stufe ihren eigenen Durchgang, das rechnet der Plan schon. Leer, wenn die Art nicht an einer Wahl hängt. */
  function planHerkunft(art) {
    const dg = letzteDurchgaenge;
    if (!dg) return "";
    const wo = (a) => {
      for (const [k, z] of dg.zuteilung) if (k.split("+").map(Number).includes(a)) {
        const p = dg.plaene.find((q) => q.edition.id === z.edition);
        if (p) return {p, text: `${livingDexEdName(p.edition)}, Durchgang ${livingDexLaeufe(p).folge.indexOf(z.lauf - 1) + 1}`};
      }
      return null;
    };
    const direkt = wo(art);
    if (direkt) return `aus der Wahl in ${direkt.text}`;
    for (const p of dg.plaene) for (const g of p.gruppen) {
      const t = g.tauschware;
      if (!t) continue;
      const laeufe = livingDexLaeufe(p).folge.map((k, i) => g.plaetze[k] ? i + 1 : 0).filter(Boolean).join(", ");
      const nm = (arten) => arten.map((x) => esc(artenNachId.get(x)?.name || `#${x}`)).join(", ");
      if (t.biete.includes(art)) return `in ${livingDexEdName(p.edition)} fangen und behalten; weitere Exemplare aus Durchgang ${laeufe} tauschst du gegen ${nm(t.fuer)}`;
      if (t.fuer.includes(art)) return `per Tausch mit anderen gegen ${nm(t.biete)} aus ${livingDexEdName(p.edition)}, Durchgang ${laeufe}`;
    }
    let von = vorstufeVon.get(art), n = 0;
    while (von && n++ < 3) {
      const quelle = wo(von);
      if (quelle) {
        const vn = esc(artenNachId.get(von)?.name || `#${von}`);
        return PROFIL(quelle.p.edition.spiel).zucht === false
          ? `${vn} aus ${quelle.text} entwickeln (ohne Zucht in dieser Edition verbraucht das die Vorstufe)`
          : `${vn} aus ${quelle.text}: ein Ei züchten und das Junge entwickeln; ${vn} selbst behältst du`;
      }
      von = vorstufeVon.get(von);
    }
    return "";
  }

  /* 0.99.5: statt „ungeklärt“ sagt der Status, ob eine fehlende Art in einer anderen Edition erhältlich ist oder in keiner
     (dann nur über Events oder ohne Beleg). */
  const fehltText = (art) => (woErhaeltlich(art).length ? "Fehlt · in anderen Editionen" : "Fehlt · in keiner Edition belegt") +
    (goSet.has(art) && !goZaehlt() ? " · in GO" : "");
  function zeichneSummen(treffer, nenner, luecken, anzahl, spaeter, mitAltbestand) {
    $("#ld-balken", plan).innerHTML = anzahl && nenner ? pbar(treffer.size, nenner) : "";
    liste.hidden = nachGen.hidden = !anzahl || !nenner;
    $("#ld-zu-boxen", plan).hidden = liste.hidden;
    if (liste.hidden) {
      zahlen.textContent = nenner ? "Wähle mindestens eine Edition aus." : "Der lokale Import enthält keine Arten.";
      lueckenEl.textContent = "";
      return;
    }
    const danach = d.arten.filter(spaeter).length;
    const offen = nenner - treffer.size - danach;
    const status = istErhalt() ? mitAltbestand ? "im Plan" : "mit Erhaltsbeleg" : `im Dex${luecken.length ? "" : ` (${anteil(treffer.size, nenner)})`}`;
    const fehlen = istErhalt() ? d.arten.filter((a) => !treffer.has(a.art) && !spaeter(a)) : [];
    const anderswo = fehlen.filter((a) => woErhaeltlich(a.art).length).length;
    // 0.99.8: Zahlen farbig: grün vorhanden, gelb anderswo erhältlich, rot ohne Beleg, blau erst später
    // 0.99.11: nur die Zahlen farbig; die Aufteilung der fehlenden Arten steht ohne Klammern in einer eigenen Zeile
    const zahl = (n, art) => `<b class="ld-z-${art}">${format.format(n)}</b>`;
    const goFehlt = fehlen.filter((a) => goSet.has(a.art)).length;
    // 0.99.21: Tooltips zu den Zahlen der fehlenden Arten (Wunsch User): was die Zahl zählt und welche Arten es sind
    // Die Arten als Bildraster wie in den Bildgruppen (Bild und Name), mit mitWo darunter die Zahl der Editionen mit Weg
    const artenTip = (kopf, text, arten, mitWo = false) => {
      const felder = arten.slice(0, 25).map((a) => {
        const wo = mitWo ? woErhaeltlich(a.art) : [];
        return `<span class="hp">${a.id ? img(a.id) : ""}<span>${esc(a.name)}</span>${wo.length ?
          `<small>in ${wo.length} ${wo.length === 1 ? "Edition" : "Editionen"}</small>` : ""}</span>`;
      }).join("");
      return esc(`<div class="ld-tipkopf">${kopf}</div><div class="muted ld-tiptext">${text}</div>
        <div class="hgrid ld-raster ld-tipraster">${felder}</div>${arten.length > 25 ? `<div class="muted">und ${arten.length - 25} weitere</div>` : ""}`);
    };
    const fehlenAnders = fehlen.filter((a) => woErhaeltlich(a.art).length), fehlenKeine = fehlen.filter((a) => !woErhaeltlich(a.art).length);
    const offenText = istErhalt() ? `<span data-tip="Arten bis zur neuesten gewählten Generation, für die deine Auswahl mit den gewählten Zusatzwegen keinen Weg hat.">${zahl(offen, "offen")} fehlen in deiner Auswahl</span>` :
      `${zahl(offen, "offen")} ${luecken.length ? "ungeklärt" : "ohne Eintrag im Import"}`;
    const teile = istErhalt() && offen ? `<span class="ld-z-teile">davon <span data-tip-html="${artenTip(`${zahl(anderswo, "anders")} in anderen Editionen`,
        "Fehlen in deiner Auswahl, eine andere Edition hat einen Weg (ohne Events und Tausch). Die Kaufhilfe unten sucht die passende.", fehlenAnders, true)}">${zahl(anderswo, "anders")} in anderen Editionen</span>
      · <span data-tip-html="${artenTip(`${zahl(offen - anderswo, "keine")} in keiner Edition belegt`,
        "Keine Edition hat einen belegten Weg ohne Events; meist Event-Arten. Events und Boni lassen sich unter „Was zählt zur Auswahl?“ dazunehmen.", fehlenKeine)}">${zahl(offen - anderswo, "keine")} in keiner Edition belegt</span>${goFehlt && !goZaehlt() ?
      ` · <span data-tip-html="${artenTip(`${zahl(goFehlt, "go")} auch in GO`, esc(goTip(goFehlt, "der fehlenden Arten")), fehlen.filter((a) => goSet.has(a.art)))}">${zahl(goFehlt, "go")} auch in GO</span>` : ""}</span>` : "";
    zahlen.innerHTML = `<strong>${zahl(treffer.size, "hat")} von ${format.format(nenner)} Arten</strong> ${status} ·
      ${offenText}${danach ? ` · ${zahl(danach, "spaeter")} erst später eingeführt` : ""}${teile}`;
    lueckenEl.textContent = istErhalt() ? `${mitAltbestand ? "Der 3DS-Bestand zählt als vorhanden. Die Boxen zeigen auch die belegten Erhaltswege deiner Editionen." : "Die Boxen zeigen, für welche Arten ein Weg vorliegt."}${luecken.length ?
      ` Für ${luecken.join(", ")} fehlen Erhaltsbelege.` : ""}` :
      luecken.length ? `Dex-Daten fehlen ganz oder teilweise für ${luecken.join(", ")}.` : "";
    const offenGen = new Set($$("details[data-ld-gen][open]", nachGen).map((fach) => fach.dataset.ldGen));
    $("div", nachGen).innerHTML = `<div class="ld-gen ld-gesamt"><span>Insgesamt</span>${pbar(treffer.size, nenner)}<span>${treffer.size} / ${nenner}</span></div>` + zusammen.map(([gen, ids]) => {
      const fehlt = ids.filter((id) => !treffer.has(id));
      const n = ids.length - fehlt.length;
      const zeile = `<span>Generation ${gen}</span>${pbar(n, ids.length)}<span>${n} / ${ids.length}</span>`;
      const hinweis = fehlt.length ? `${fehlt.length} Arten fehlen in dieser Auswertung.` : "Alle Arten dieser Generation zählen zur Abdeckung.";
      return `<details data-ld-gen="${gen}"${offenGen.has(String(gen)) ? " open" : ""}>
        <summary class="ld-gen" data-tip="${hinweis}">${zeile}</summary>
        ${livingDexBildgruppe(fehlt) || `<p class="hint">${hinweis}</p>`}</details>`;
    }).join("");
  }

  function auswahlZeigen(knopf, an) {
    knopf.setAttribute("aria-pressed", an);
    const dlc = $("[data-ld-dlc]", knopf.parentElement);
    if (dlc) { dlc.disabled = !an; dlc.checked = an && erweiterungen.has(knopf.dataset.wahl); }
  }

  plan.addEventListener("click", (ev) => {
    if (ev.target.closest("#ld-zu-boxen")) {
      nachGen.open = liste.open = true;
      $("#ld-darstellung", liste).value = "box";
      zeichnen(false);
      $("summary", liste).focus();
      liste.scrollIntoView({block: "start"});
      return;
    }
    const alle = ev.target.closest("[data-ld-alle]");
    if (alle) {
      // Alle Unterpunkte eines Fachs auf- oder zuklappen; das Fach selbst öffnet mit, die Artenliste bleibt zu.
      ev.preventDefault();
      // 0.99.14: „Editionen“ ist eine Überschrift; ihre Generationen stehen im Block danach
      const fach = alle.closest(".ld-editionenkopf") ? $("[data-ld-fach]", alle.closest("section")) : alle.closest("details");
      // 0.99.92: Ist darin nichts mehr offen, klappt „alle zuklappen“ auch das Fach selbst zu (sonst änderte es nichts)
      const auf = alle.dataset.ldAlle === "auf", unter = $$("details", fach);
      if (fach.matches("details")) fach.open = auf || unter.some((x) => x.open && x.id !== "ld-liste");
      for (const x of unter) x.open = auf && x.id !== "ld-liste";
      bilderZeigen();
      return;
    }
    const sprung = ev.target.closest("[data-ld-springe]");
    if (sprung) {
      ev.preventDefault();
      const ziel = $(`.ld-durchgang[data-ld-edition="${CSS.escape(sprung.dataset.ldSpringe)}"]`, plan);
      if (ziel) {
        ziel.open = true;
        ziel.scrollIntoView({block: "start"});
      }
      return;
    }
    if (ev.target.closest("#ld-aktionen-zeigen")) {
      store.set("aktionenWeg", []);
      drawAktionen();
      ev.target.closest("p").remove();
      return;
    }
    if (ev.target.closest("#ld-zu-durchgaengen")) {
      const fach = $("#ld-durchgangsfach", plan);
      fach.open = true;
      $("summary", fach).focus();
      fach.scrollIntoView({block: "start"});
      return;
    }
    if (ev.target.closest("#ld-kombi")) {
      const wenigeSpiele = $("#ld-kaufziel", plan).value === "spiele";
      const r = livingDexEinkauf(angebote, wenigeSpiele);
      const schritte = livingDexKaufschritte(r.produkte);
      const max = Math.max(0, ...schritte.map((s) => s.neu.length));
      $("#ld-vorschlag", plan).innerHTML = `<p><strong>${r.zusaetzlich ? `+${r.zusaetzlich} belegte Arten mit ${r.spiele} zusätzlichen Editionen und ${r.anzahl - r.spiele} DLC-Käufen` : "Keine zusätzlich belegten Arten"}</strong></p>
        ${schritte.map(({produkt, neu, exklusiv}) => `<details class="ld-angebot"><summary>${livingDexZahl(neu.length, max)} ${esc(produkt.name)} <span class="hint">weitere Arten</span></summary>
          <p class="hint">${exklusiv.length} davon deckt in dieser Kombination nur dieser Kauf ab.</p>${livingDexBildgruppe(neu)}</details>`).join("")}<p class="hint">${r.minimum ? "Minimum für das gewählte Kaufziel und die belegten Arten." : "Beste gefundene Kombination im Suchzeitraum."}
        Basisspiel und DLC zählen je einmal. Die Rechnung gilt für den gewählten Ausgangspunkt und Plattformfilter.</p>
        <details><summary>${restarten.length} offene Arten nach diesen Käufen${goHinweis(restarten.filter((art) => goSet.has(art)).length, "davon")}</summary>
        ${livingDexBildgruppe(restarten) || "Für jede Art ist mindestens ein Weg belegt."}</details>`;
      return;
    }
    const knopf = ev.target.closest("button[data-wahl]");
    if (knopf) {
      const id = knopf.dataset.wahl, an = !wahl.has(id);
      if (an) wahl.add(id);
      else wahl.delete(id);
      if (erweiterungen.delete(id)) store.set("livingDexDlc", [...erweiterungen]);
      auswahlZeigen(knopf, an);
      store.set("livingDexWahl", [...wahl]);
      drawAktionen();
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

  plan.addEventListener("input", (ev) => {
    if (ev.target.id !== "ld-suche") return;
    seite = 0;
    zeichnen(false);
  });

  plan.addEventListener("change", (ev) => {
    const feld = ev.target;
    if (feld.id === "ld-suche" || feld.closest("#ld-editionsgenerationen")) return;
    if (feld === vergleichswahl || feld.closest("#ld-persoenlich, #ld-lager, #ld-sicherung, #ld-bedarf")) return;
    if (feld.matches("#ld-altbestand, #ld-tausch, #ld-sonder, #ld-events, #ld-go, #ld-durchgaenge, #ld-tauschware")) {
      store.set(`livingDexOption-${feld.id.slice(3)}`, feld.checked);
    }
    if (feld.id === "ld-ziel") store.set("livingDexZiel", feld.value);
    // 0.99.6: Durchgänge abhaken und Wahlen festlegen. Die Option steht in einem Durchgang je Wahl nur einmal.
    const festlegen = (auswahlFeld) => {
      const fest = store.get("livingDexDurchgangFest", {}) || {};
      const schluessel = `${auswahlFeld.dataset.ldFest}|${auswahlFeld.dataset.gruppe}`;
      const reihe = Object.fromEntries(Object.entries(fest[schluessel] || {}).filter(([, k]) => k !== auswahlFeld.value));
      reihe[auswahlFeld.dataset.lauf] = auswahlFeld.value;
      fest[schluessel] = reihe;
      store.set("livingDexDurchgangFest", fest);
    };
    if (feld.matches("select[data-ld-fest]")) {
      festlegen(feld);
      zeichnen(false);
      return;
    }
    if (feld.matches("input[data-ld-erledigt]")) {
      const erledigt = new Set(store.get("livingDexDurchgangErledigt", []) || []);
      if (feld.checked) {
        erledigt.add(feld.dataset.ldErledigt);
        for (const auswahlFeld of $$("select[data-ld-fest]", feld.closest("li"))) festlegen(auswahlFeld);
      } else erledigt.delete(feld.dataset.ldErledigt);
      store.set("livingDexDurchgangErledigt", [...erledigt]);
      zeichnen(false);
      return;
    }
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
