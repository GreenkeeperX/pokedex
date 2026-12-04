/* Optionale Sammelziele und die Belegung durch einzeln erfasste Pokémon. */
"use strict";

function livingDexPlatzbedarf(el, d) {
  const namen = {arten: "Eine Form je Art", regional: "Mit Regionalformen", sichtbar: "Mit Regionalformen und sichtbaren Geschlechtsvarianten",
    geschlechter: "Mit Regionalformen und beiden Geschlechtern, wo möglich", katalog: "Alle Varianten im Formenkatalog, auch Muster und Farben"};
  el.innerHTML = `<div class="bar ld-form"><label>Sammelziel <select name="varianten">${Object.keys(namen).filter((k) => k in d.platzbedarf)
    .map((k) => `<option value="${k}">${namen[k]}</option>`).join("")}</select></label>
    <label><input type="checkbox" name="shiny"> Zusätzlich schillernd</label>
    <label><input type="checkbox" name="level"> Je Variante auf Mindestlevel und Level 100</label></div>
    <p role="status"></p><p class="hint">Der Platzbedarf zählt Wunschplätze. Ob jede Farbe erhältlich ist und welches Mindestlevel
    eine Form erreichen kann, hängt vom Erhaltsweg ab. ${"katalog" in d.platzbedarf ? "" : "Weitere Sammelziele erscheinen nach dem Abgleich des Formenkatalogs."}</p>`;
  function zeichnen() {
    const anzahl = d.platzbedarf[$("select", el).value] * ($('[name="shiny"]', el).checked ? 2 : 1) * ($('[name="level"]', el).checked ? 2 : 1);
    const format = (n) => n.toLocaleString("de-DE");
    const rest = d.home.premium - anzahl;
    $("[role=status]", el).textContent = `${format(anzahl)} Plätze · ${format(Math.ceil(anzahl / 30))} Boxen. In einem leeren HOME-Premium-Lager ${rest >= 0
      ? `bleiben ${format(rest)} Plätze frei` : `fehlen ${format(-rest)} Plätze`}. HOME-Basis bietet ${d.home.basis} Plätze.`;
  }
  el.addEventListener("change", zeichnen);
  zeichnen();
}

function livingDexExemplare(el, staende, exemplare, formen, konto, regel, speichern) {
  const options = (werte) => werte.map(([k, name]) => `<option value="${esc(String(k))}">${esc(name)}</option>`).join("");
  el.innerHTML = `<p>Erfasse nur Pokémon, für die du einen neuen Platz suchst. Markiere die Spielstände, in die HOME
    genau dieses Exemplar übertragen kann. Der Vorschlag verwendet die eingetragenen freien Plätze und Reserven.</p>
    <form class="ld-form"><div class="bar"><label>Form <select name="form">${options([...formen.values()].map((f) => [f.id, f.name]))}</select></label>
    <label>Aktuell in <select name="von"></select></label><label>Level <input name="level" type="number" min="1" max="100" required></label>
    <label>Geschlecht <select name="geschlecht"><option value="">Keine Angabe</option><option>♀</option><option>♂</option><option>Geschlechtslos</option></select></label>
    <label><input name="shiny" type="checkbox"> Schillernd</label></div><fieldset><legend>In HOME geprüfte Ziele</legend><div data-ziele></div></fieldset>
    <button class="small">Exemplar eintragen</button></form><div data-verteilung></div>`;
  const form = $("form", el), f = form.elements;
  const name = (x) => [formen.get(x.form)?.name || `Form #${x.form}`, x.geschlecht, x.shiny ? "✦" : "", "Lv. " + x.level].filter(Boolean).join(" ");
  function ziele() {
    const von = staende.find((s) => s.key === f.von.value), artform = formen.get(Number(f.form.value));
    const erlaubt = staende.filter((s) => von && artform?.home === true && !regel(von, s, artform).grund);
    $("[data-ziele]", el).innerHTML = erlaubt.map((s) => `<label><input type="checkbox" name="ziel" value="${esc(s.key)}"> ${esc(konto(s))}</label>`).join(" ") ||
      '<span class="hint">Kein prüfbares Ziel. Lege die Spielstände und bei Wegen zwischen Spielen ein HOME-Lager mit Transitplatz an.</span>';
  }
  function zeichnen() {
    const alt = f.von.value;
    f.von.innerHTML = options(staende.map((s) => [s.key, konto(s)]));
    if (staende.some((s) => s.key === alt)) f.von.value = alt;
    $("button", form).disabled = !staende.length || !formen.size;
    ziele();
    const wege = new Map(exemplare.map((x, i) => {
      const von = staende.find((s) => s.key === x.von), artform = formen.get(x.form);
      return [i, staende.flatMap((s, j) => x.ziele.includes(s.key) && artform?.home === true && !regel(von, s, artform).grund ? [j] : [])];
    }));
    const plan = livingDexVerteilen(wege, staende.map((s) => s.frei - s.reserve));
    const nach = new Map(plan.plaetze.flatMap((ids, i) => ids.map((id) => [id, staende[i]])));
    // Erst Transit, zuletzt dauerhafte HOME-Zugänge. Bereits belegte Ursprungsplätze werden nicht erneut verplant.
    const reihen = exemplare.map((x, i) => ({x, i, ziel: nach.get(i)})).sort((a, b) =>
      Number(a.ziel?.edition === "home") - Number(b.ziel?.edition === "home"));
    $("[data-verteilung]", el).innerHTML = exemplare.length ? `<p><b>${nach.size} von ${exemplare.length}</b> mit neuem Platz.
      Weitere Exemplare bleiben im aktuellen Lager.</p><ol>${reihen.map(({x, i, ziel}) => {
        const von = staende.find((s) => s.key === x.von);
        const lager = von ? konto(von) : "Ursprung derzeit unbekannt";
        const text = ziel ? ` → ${von.edition !== "home" && ziel.edition !== "home" ? "HOME → " : ""}${konto(ziel)}` :
          wege.get(i).length ? " · kein freier Zielplatz" : " · kein geprüfter Weg";
        return `<li>${esc(name(x))} · ${esc(lager + text)} <button class="link" data-exemplar="${i}">entfernen</button></li>`;
      }).join("")}</ol>` : "";
  }
  form.addEventListener("change", (ev) => { if (ev.target.name !== "ziel") ziele(); });
  form.addEventListener("submit", (ev) => {
    ev.preventDefault();
    exemplare.push({form: Number(f.form.value), von: f.von.value, level: f.level.valueAsNumber, geschlecht: f.geschlecht.value,
      shiny: f.shiny.checked, ziele: [...form.querySelectorAll('[name="ziel"]:checked')].map((b) => b.value)});
    speichern(); zeichnen();
  });
  el.addEventListener("click", (ev) => {
    const knopf = ev.target.closest("[data-exemplar]");
    if (knopf) { exemplare.splice(Number(knopf.dataset.exemplar), 1); speichern(); zeichnen(); }
  });
  return zeichnen;
}
