/* Persönliche Marken sind Lesehilfe. Lagerinstanzen und einzeln geprüfte Wege gehören zum lokalen Plan. */
"use strict";

function livingDexSammlung(el, d, marken) {
  el.innerHTML = `<div class="bar"><label>Ziele <select data-ziel><option>Arten</option><option>HOME-Lagerformen</option></select></label>
    <label><input type="checkbox" data-home> Nur Marken in HOME</label></div><div data-bilanz></div><div data-shiny></div>`;
  const formen = new Map(d.formen.map((f) => [f.id, f]));
  let auswahl = new Set();
  function zeichnen() {
    const formModus = $("[data-ziel]", el).selectedIndex === 1;
    const ziel = new Set(formModus ? d.formen.filter((f) => f.home === true).map((f) => f.id) : d.arten.map((a) => a.art));
    const normal = new Set(), shiny = new Set();
    for (const m of marken || []) {
      const f = formen.get(m.form);
      if (!f || ($("[data-home]", el).checked && m.spiel !== "pokemon-home")) continue;
      const k = formModus ? f.id : f.art;
      if (ziel.has(k)) (m.shiny ? shiny : normal).add(k);
    }
    $("[data-bilanz]", el).innerHTML = marken === null ? '<p class="hint">Sammlungsmarken nicht verfügbar.</p>' :
      `<p><b>${normal.size} / ${ziel.size}</b> normal markiert · <b>${shiny.size} / ${ziel.size}</b> schillernd markiert.
        Bei ${[...normal].filter((k) => shiny.has(k)).length} Zielen sind beide Marken getrennt belegt.</p>
       <p class="hint">Eine Shiny-Marke zählt nur zum Shiny-Ziel. Marken je Spiel und Form geben keine Stückzahl an.
       <a href="#home">In den HOME-Boxen ansehen</a></p>`;
    const es = d.editionen.filter((e) => auswahl.has(e.id));
    $("[data-shiny]", el).innerHTML = es.map((e) => {
      const sperre = d.sperren[e.spiel] || {};
      const locks = Object.entries(sperre).flatMap(([stufe, ids]) => ids.filter((id) => formen.has(id)).map((id) =>
        `${esc(formen.get(id).name)} (${stufe === "tausch" ? "nur per Tausch" : "nie schillernd"})`));
      const positiv = d.regeln.shiny.filter((b) => b.editionen.includes(e.id) && formen.has(b.form));
      return `<details><summary>${esc(e.name)} · ${positiv.length} geprüfte Shiny-Wege · ${locks.length} Formsperren</summary>
        ${positiv.map((b) => `<p>${esc(b.weg)} · <a href="${esc(b.quelle)}" target="_blank" rel="noopener">Beleg</a></p>`).join("")}
        <p class="hint">${e.gen === 1 ? "Generation I zeigt keine schillernden Pokémon. " : ""}${locks.join(", ") || "Keine Formsperre im Import."}
          Weitere Shiny-Wege sind ungeklärt.</p></details>`;
    }).join("");
  }
  el.addEventListener("change", zeichnen);
  return (wahl) => { auswahl = wahl; zeichnen(); };
}

// Kapazitiertes bipartites Matching. Ein belegter Platz kann entlang eines Wechselpfads frei werden.
function livingDexVerteilen(wege, kapazitaet) {
  const plaetze = kapazitaet.map(() => []);
  function platzieren(art, besucht) {
    for (const ziel of wege.get(art)) {
      if (besucht.has(ziel) || !kapazitaet[ziel]) continue;
      besucht.add(ziel);
      const box = plaetze[ziel];
      if (box.length < kapazitaet[ziel]) { box.push(art); return true; }
      for (let i = 0; i < box.length; i++) {
        if (platzieren(box[i], besucht)) { box[i] = art; return true; }
      }
    }
    return false;
  }
  const fehlt = [];
  for (const art of wege.keys()) if (!platzieren(art, new Set())) fehlt.push(art);
  return {plaetze, fehlt};
}

function livingDexLager(el, d, solo) {
  const editionen = new Map(d.editionen.map((e) => [e.id, e]));
  const formen = new Map(d.formen.map((f) => [f.id, f]));
  const geladen = store.get("livingDexLager", {});
  const staende = (Array.isArray(geladen?.staende) ? geladen.staende : []).filter((s) => editionen.has(s?.edition) || s?.edition === "home");
  const routen = (Array.isArray(geladen?.routen) ? geladen.routen : []).filter((r) => formen.has(r?.form));
  const speichern = () => store.set("livingDexLager", {staende, routen});
  let wahl = new Set(), dlcs = new Set();
  const optionen = (xs) => xs.map(([v, n]) => `<option value="${esc(String(v))}">${esc(n)}</option>`).join("");
  const standname = (s) => s.edition === "home" ? "HOME" : editionen.get(s.edition).name;
  const konto = (s) => [standname(s), s.profil].filter(Boolean).join(" · ");
  el.innerHTML = `<p>Plane einen Platz pro zusätzlich zu beschaffender Art. Trage die heute freien Plätze je Spielstand ein.
    Im Ursprungsspiel zählt der eigene Erhaltsweg. Für andere Lagerziele braucht es einen geprüften Transfer.</p>
    <form class="bar ld-form" data-stand><label>Lager <select name="edition"></select></label>
      <label>Profil <input name="profil" maxlength="32" placeholder="optional"></label>
      <label>Freie Plätze <input name="frei" type="number" min="0" max="9999" required></label>
      <label>Davon reserviert <input name="reserve" type="number" min="0" max="9999" value="0" required></label>
      <button class="small">Lager hinzufügen</button></form>
    <div data-staende></div><details class="sub"><summary>Einzelnen HOME-Weg prüfen</summary>
      <p class="hint">Wähle die konkrete Form und Richtung. Bestätige den Weg nur, wenn HOME ihn für dieses Exemplar,
        seine Herkunft und den gewählten Spielstand zulässt. Zwischen zwei Spielen müssen beide Schritte über HOME möglich sein.</p>
      <form class="bar ld-form" data-route><label>Form <select name="form">${optionen(d.formen.filter((f) => f.home === true).map((f) => [f.id, f.name]))}</select></label>
        <label>Aus <select name="von"></select></label><label>Nach <select name="nach"></select></label>
        <label><input type="checkbox" name="shiny"> Schillerndes Exemplar</label>
        <label><input type="checkbox" name="bestaetigt" required> In HOME geprüft</label>
        <button class="small">Weg merken</button></form><p data-regel></p><div data-routen></div></details>
    <label>Planungsziel <select data-lagerziel><option value="art">Je Art ein Platz</option><option value="shiny">Je Art ein Shiny</option><option value="beide">Normal und Shiny separat</option></select></label>
    <div data-boxplan></div>`;
  const stand = $("[data-stand]", el), route = $("[data-route]", el);
  const feld = (f, key) => f.elements.namedItem(key);
  function auswerten() {
    const modus = $("[data-lagerziel]", el).value;
    const varianten = modus === "beide" ? ["normal", "shiny"] : [modus];
    const wege = new Map(), schritte = new Map(), namenZiel = new Map();
    for (const a of d.arten) for (const v of varianten) {
      const ziel = a.art + "/" + v;
      wege.set(ziel, []);
      namenZiel.set(ziel, a.name + (v === "art" ? "" : v === "shiny" ? " ✦" : " (normal)"));
    }
    for (const [i, s] of staende.entries()) {
      if (s.edition !== "home" && !wahl.has(s.edition)) continue;
      const e = editionen.get(s.edition);
      if (e) {
        if (modus === "art") {
          for (const art of solo(e, !!e.dlc && dlcs.has(e.id)).keys()) wege.get(art + "/art")?.push(i);
        } else {
          for (const b of d.regeln.shiny.filter((b) => b.editionen.includes(e.id))) {
            const ziel = wege.get(formen.get(b.form)?.art + "/shiny");
            if (ziel && !ziel.includes(i)) ziel.push(i);
          }
        }
      }
      for (const r of routen.filter((r) => r.nach === s.key)) {
        const von = staende.find((x) => x.key === r.von);
        const f = formen.get(r.form);
        if (!von || (von.edition !== "home" && !wahl.has(von.edition)) || regel(von, s, f).grund) continue;
        const ziel = f.art + "/" + (modus === "art" ? "art" : r.shiny ? "shiny" : "normal");
        if (!wege.has(ziel) || wege.get(ziel).includes(i)) continue;
        wege.get(ziel).push(i);
        const via = von.edition !== "home" && s.edition !== "home";
        schritte.set(ziel + "/" + i, {via, nachHome: s.edition === "home", text:
          `${f.name}${r.shiny ? " ✦" : ""} · ${konto(von)} → ${via ? "HOME → " : ""}${konto(s)}`});
      }
    }
    const r = livingDexVerteilen(wege, staende.map((s) => Math.max(0, s.frei - s.reserve)));
    const eng = r.fehlt.filter((id) => wege.get(id).length);
    const offen = r.fehlt.filter((id) => !wege.get(id).length);
    const liste = (ids) => ids.map((id) => esc(namenZiel.get(id))).join(", ");
    const transfer = r.plaetze.flatMap((ids, i) => ids.map((id) => schritte.get(id + "/" + i)).filter(Boolean))
      .sort((a, b) => a.nachHome - b.nachHome);
    $("[data-boxplan]", el).innerHTML = staende.length ? `<p><b>${wege.size - r.fehlt.length} von ${wege.size}</b> Zielen zugeordnet.</p>
      ${modus === "beide" ? '<p class="hint">Für das normale Exemplar zählt ein farblich bestätigter Weg. Ein allgemeiner Artbeleg lässt die Farbe offen.</p>' : ""}
      ${r.plaetze.map((ids, i) => `<details><summary>${esc(konto(staende[i]))} · ${ids.length} Plätze</summary><p>${liste(ids) || "Keine Zuweisung."}</p></details>`).join("")}
      ${transfer.length ? `<details><summary>Transferschritte (${transfer.length})</summary><ol>${transfer.map((t) => `<li>${esc(t.text)}</li>`).join("")}</ol></details>` : ""}
      <details><summary>${eng.length} wegen Platzmangel</summary><p>${liste(eng) || "Kein Engpass."}</p></details>
      <details><summary>${offen.length} ohne belegten Lagerweg</summary><p>${liste(offen) || "Alle Ziele haben einen Weg."}</p></details>` : "";
  }
  function regel(von, nach, form) {
    if (!von || !nach || !form || von === nach) return {grund: "Wähle zwei unterschiedliche Lager."};
    if ([von, nach].some((s) => s.edition !== "home" && editionen.get(s.edition)?.plattform !== "Nintendo Switch"))
      return {grund: "Für ältere Titel fehlen der konkrete Port und der bestätigte Dienstweg."};
    const via = von.edition !== "home" && nach.edition !== "home";
    const kanten = via ? [[von.edition, "home"], ["home", nach.edition]] : [[von.edition, nach.edition]];
    kanten.unshift([von.edition, nach.edition]);
    const passend = d.regeln.transfer.filter((r) => (!r.art || r.art === form.art) &&
      kanten.some(([v, n]) => r.von.includes(v) && r.nach.includes(n)));
    const sperre = passend.find((r) => r.grund);
    if (sperre) return sperre;
    if (via && !staende.some((s) => s.edition === "home" && s.frei > s.reserve))
      return {grund: "Für den Zwischenstopp in HOME fehlt ein freier Platz außerhalb der Reserve."};
    return passend[0] || {};
  }
  function gewaehlteRegel() {
    return regel(staende.find((s) => s.key === feld(route, "von").value), staende.find((s) => s.key === feld(route, "nach").value),
      formen.get(Number(feld(route, "form").value)));
  }
  function regelZeigen() {
    const r = gewaehlteRegel();
    $("[data-regel]", el).innerHTML = esc(r.grund || r.hinweis || "Prüfe in HOME die kompatiblen Spiele und die Herkunft.") +
      ` · <a href="${esc(r.quelle || "https://support.pokemon.com/hc/en-us/articles/360039592832")}" target="_blank" rel="noopener">Quelle</a>`;
    $("button", route).disabled = !!r.grund;
  }
  function zeichnen() {
    const ewahl = d.editionen.filter((e) => wahl.has(e.id));
    const bisher = feld(stand, "edition").value;
    feld(stand, "edition").innerHTML = optionen([["home", "HOME (Basis)"], ...ewahl.map((e) => [e.id, e.name])]);
    if ([...feld(stand, "edition").options].some((o) => o.value === bisher)) feld(stand, "edition").value = bisher;
    $("[data-staende]", el).innerHTML = staende.map((s, i) => `<p>${esc(konto(s))} · ${s.frei} frei · ${s.reserve} reserviert
        <button class="link" data-entferne="${i}">entfernen</button></p>`).join("");
    for (const k of ["von", "nach"]) {
      const f = feld(route, k), alt = f.value;
      f.innerHTML = optionen(staende.map((s) => [s.key, konto(s)]));
      if (staende.some((s) => s.key === alt)) f.value = alt;
    }
    $("[data-routen]", el).innerHTML = routen.map((r, i) => {
      const von = staende.find((s) => s.key === r.von), nach = staende.find((s) => s.key === r.nach);
      return von && nach ? `<p>${esc(formen.get(r.form).name)}${r.shiny ? " · Shiny" : ""} · ${esc(konto(von))} → ${esc(konto(nach))}
        <button class="link" data-weg-entfernen="${i}">entfernen</button></p>` : "";
    }).join("");
    regelZeigen(); auswerten();
  }
  stand.addEventListener("submit", (ev) => {
    ev.preventDefault();
    const edition = feld(stand, "edition").value, frei = feld(stand, "frei"), reserve = feld(stand, "reserve");
    if (edition === "home" && (frei.valueAsNumber > d.home.basis || staende.some((s) => s.edition === "home"))) {
      frei.setCustomValidity(`Ein HOME-Basislager mit höchstens ${d.home.basis} freien Plätzen.`); frei.reportValidity(); return;
    }
    if (reserve.valueAsNumber > frei.valueAsNumber) {
      reserve.setCustomValidity("Die Reserve überschreitet die freien Plätze."); reserve.reportValidity(); return;
    }
    staende.push({key: String(Date.now()), edition, profil: feld(stand, "profil").value.trim(), frei: frei.valueAsNumber, reserve: reserve.valueAsNumber});
    speichern(); stand.reset(); zeichnen();
  });
  stand.addEventListener("input", () => { for (const k of ["frei", "reserve"]) feld(stand, k).setCustomValidity(""); });
  route.addEventListener("change", (ev) => { if (ev.target.name !== "bestaetigt") feld(route,"bestaetigt").checked = false; regelZeigen(); });
  route.addEventListener("submit", (ev) => {
    ev.preventDefault();
    if (gewaehlteRegel().grund) return;
    const weg = {von: feld(route, "von").value, nach: feld(route, "nach").value, form: Number(feld(route, "form").value), shiny: feld(route, "shiny").checked};
    if (!routen.some((r) => Object.keys(weg).every((k) => r[k] === weg[k]))) routen.push(weg);
    feld(route,"bestaetigt").checked = false;
    speichern(); zeichnen();
  });
  el.addEventListener("click", (ev) => {
    const b = ev.target.closest("[data-entferne],[data-weg-entfernen]");
    if (!b) return;
    if (b.hasAttribute("data-entferne")) {
      const [s] = staende.splice(+b.dataset.entferne, 1);
      for (let i = routen.length - 1; i >= 0; i--) if (routen[i].von === s.key || routen[i].nach === s.key) routen.splice(i, 1);
    } else routen.splice(+b.dataset.wegEntfernen, 1);
    speichern(); zeichnen();
  });
  $("[data-lagerziel]", el).addEventListener("change", () => { feld(route, "bestaetigt").checked = false; auswerten(); });
  return (w, erweiterungen) => { wahl = w; dlcs = erweiterungen; zeichnen(); };
}

function livingDexSicherung(el, d) {
  const schluessel = ["Wahl", "Dlc", "Besitz", "DlcBesitz", "Lager"];
  const lesen = () => Object.fromEntries(schluessel.map((k) => [k, store.get("livingDex" + k,
    k === "Lager" ? {staende: [], routen: []} : k === "Besitz" ? {} : [])]));
  const editionen = new Set(d.editionen.map((e) => e.id)), formen = new Set(d.formen.map((f) => f.id));
  function gueltig(p) {
    if (!p || !["Wahl", "Dlc", "DlcBesitz"].every((k) => Array.isArray(p[k]) && p[k].every((id) => editionen.has(id)))) return false;
    if (!p.Besitz || typeof p.Besitz !== "object" || Array.isArray(p.Besitz) ||
        !Object.entries(p.Besitz).every(([id, s]) => editionen.has(id) && ["Offen", "Besessen", "Geplant"].includes(s))) return false;
    const {staende, routen} = p.Lager || {};
    if (!Array.isArray(staende) || !Array.isArray(routen)) return false;
    const ids = new Set(staende.map((s) => s?.key));
    return ids.size === staende.length && staende.filter((s) => s?.edition === "home").length <= 1 &&
      staende.every((s) => s && typeof s.key === "string" && s.key && typeof s.profil === "string" && s.profil.length <= 32 &&
      (s.edition === "home" || editionen.has(s.edition)) && Number.isInteger(s.frei) && Number.isInteger(s.reserve) &&
      s.reserve >= 0 && s.frei >= s.reserve && s.frei <= (s.edition === "home" ? d.home.basis : 9999)) &&
      routen.every((r) => r && ids.has(r.von) && ids.has(r.nach) && r.von !== r.nach && formen.has(r.form) && typeof r.shiny === "boolean");
  }
  el.innerHTML = `<p class="hint">Diese Datei sichert die Auswahl, Besitzschalter und Lagerplanung dieses Browsers.</p>
    <button class="small" data-export>Plan herunterladen</button> <label>Plan einlesen <input type="file" accept=".json" data-import></label>
    <p class="hint" role="status"></p>`;
  $("[data-export]", el).onclick = () => download("living-dex-plan.json", JSON.stringify({livingdex: 1, plan: lesen()}, null, 2), "application/json");
  $("[data-import]", el).onchange = async (ev) => {
    const file = ev.target.files[0];
    if (!file) return;
    try {
      if (file.size > 2_000_000) throw new Error("Die Datei ist zu groß.");
      const neu = JSON.parse(await file.text());
      if (neu.livingdex !== 1 || !gueltig(neu.plan)) throw new Error("Die Datei passt nicht zu diesem Editions- und Formenkatalog.");
      if (!await ask("Lokalen Plan ersetzen?", "Auswahl, Besitz und Lagerplanung werden aus der Datei übernommen.", "Plan einlesen")) return;
      const alt = lesen(), geschrieben = [];
      try {
        for (const k of schluessel) {
          localStorage.setItem("px.livingDex" + k, JSON.stringify(neu.plan[k]));
          geschrieben.push(k);
        }
      } catch (e) {
        for (const k of geschrieben) localStorage.setItem("px.livingDex" + k, JSON.stringify(alt[k]));
        throw e;
      }
      await livingDexView();
    } catch (e) { $("[role=status]", el).textContent = "Plan nicht eingelesen. " + e.message; }
    finally { ev.target.value = ""; }
  };
}
