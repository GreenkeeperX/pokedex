/* Pokédex-Oberfläche, Teil 8 von 10: Vergleich, Initiative-Liste, Kampf (Champions, Einzel und Doppel), Schadensrechner.
   Die Teile lädt index.html der Reihe nach; sie teilen sich die globalen Namen (docs/oberflaeche.md). */
"use strict";
/* ------------------------------------------------------------------ Vergleich */
/* Zwei Pokémon nebeneinander (#vergleich/<A>/<B>): Werte mit Unterschied, Typwirkung, Fähigkeiten, Attacken. Das jeweils
   bessere ist grün; ein Feld ohne Pokémon bietet die Suche an */
/* ------------------------------------------------------------------ Initiative-Liste */
// Initiative-Wert ab Generation 3: ((2·Basis + DV + EV/4) · Level/100 + 5) · Wesen; bis Generation 2 mit DV (0–15) und Stat Exp
function speedStat(base, lv, iv, ev, nat, gen) {
  if (gen <= 2) return Math.floor(((base + iv) * 2 + Math.floor(Math.min(255, Math.ceil(Math.sqrt(ev))) / 4)) * lv / 100) + 5;
  return natAmp(Math.floor((2 * base + iv + Math.floor(ev / 4)) * lv / 100) + 5, nat);
}
// Wesen wie im Spiel und in app/schaden.py (nature_amp): ganzzahlig × 110 / 100 oder × 90 / 100, abgerundet
const natAmp = (x, nat) => nat > 1 ? Math.floor(110 * x / 100) : nat < 1 ? Math.floor(90 * x / 100) : x;
/* Legenden: Arceus: andere Formel, Effort Level 0–10 statt EVs und DVs (wie app/effort.py) */
const EL_FAKTOR = [0, 2, 3, 4, 7, 8, 9, 14, 15, 16, 25];
// 0.57.0: wie app/effort.py: das Spiel rechnet mit einfacher Genauigkeit (Math.fround), das Wesen wirkt auf den abgerundeten Grundwert
const laStat = (base, lv, el, nat = 1) => { const f = Math.fround;
  return natAmp(Math.trunc(f(f(f(f(lv / 50) + 1) * base) / 1.5)), nat) + Math.floor(f(f(f(Math.sqrt(base) * EL_FAKTOR[el]) + lv) / 2.5) + 0.5); };
const LA = () => PROFIL().werte === "el";      // Effort Levels statt EVs und DVs (Legenden: Arceus)
/* Champions: Statuspunkte 0–32 statt EVs, immer Level 50 mit IV 31 (Herleitung: docs/formeln.md; wie stat_view mit sp in app/schaden.py) */
const SP = () => PROFIL().werte === "sp";
const spStat = (base, sp, nat = 1) => natAmp(base + sp + 20, nat);
/* Rechenweg einer Zelle der Initiative-Liste (Spalte k: minimal, neutral, maximal, maximal +), Einstellungen aus SPO */
let SPO = {};
const SPEED_COLS = ["minimal", "neutral", "maximal", "maximal +"];
function speedListTip(base, k) {
  const {lv, gen, wind, schal} = SPO, mults = [wind ? ["Rückenwind", 2] : null, schal ? ["Wahlschal", 1.5] : null].filter(Boolean);
  const o = LA() ? {el: k >= 2 ? 10 : 0, nat: [0.9, 1, 1, 1.1][k]}
    : SP() ? {ev: k >= 2 ? 32 : 0, nat: [0.9, 1, 1, 1.1][k]}
    : gen <= 2 ? {iv: k >= 2 ? 15 : 0, ev: k >= 2 ? 65535 : 0}
    : {iv: k ? 31 : 0, ev: k >= 2 ? 252 : 0, nat: [0.9, 1, 1, 1.1][k]};
  return speedTip(gen <= 2 && !LA() ? (k >= 2 ? "voll" : "ohne") : SPEED_COLS[k], Object.assign({base, lv, gen, mults}, o));
}
function speedCols(base, lv, gen) {
  if (LA()) return [laStat(base, lv, 0, 0.9), laStat(base, lv, 0), laStat(base, lv, 10), laStat(base, lv, 10, 1.1)];
  if (SP()) return [spStat(base, 0, 0.9), spStat(base, 0), spStat(base, 32), spStat(base, 32, 1.1)];
  if (gen <= 2) return [speedStat(base, lv, 0, 0, 1, gen), null, speedStat(base, lv, 15, 65535, 1, gen), null];
  return [speedStat(base, lv, 0, 0, 0.9, gen), speedStat(base, lv, 31, 0, 1, gen), speedStat(base, lv, 31, 252, 1, gen), speedStat(base, lv, 31, 252, 1.1, gen)];
}
/* ------------------------------------------------------------------ Kampf: Bewertung für Einzel und Doppel (nur Champions) */
/* Gewählte Kampfart: steuert Bewertung, Kurzerklärung, häufige Gegner und Schadensrechner */
const EINZEL = () => store.get("kampfart", "einzel") !== "doppel";
/* Statusprobleme in Champions: data/mods/champions/conditions.ts von Showdown (docs/formeln.md) */
const STATUS_HILFE = `<li><b>Statusprobleme</b> sind milder als in den Hauptspielen: Paralyse verhindert den Zug in 1 von 8 Fällen (sonst 1 von 4) und halbiert die Initiative wie gewohnt.
            Schlaf kostet ein bis zwei Züge, meist zwei. Eis taut je Zug mit 25 % auf, spätestens im dritten.</li>`;
const KAMPF_HILFE = {
  einzel: `<li><b>Einzelkampf:</b> Du meldest sechs Pokémon an, siehst in der Teamvorschau die sechs des Gegners und wählst drei aus. Es steht je ein Pokémon im Feld; alle kämpfen auf Level 50. Keine Art und kein Item darf doppelt im Team sein.</li>
          <li><b>Rollen:</b> Eingangsfallen (Tarnsteine) schaden dem Gegner bei jedem Einwechseln. Aufbau (Schwerttanz, Drachentanz) macht ein Pokémon stark genug, um mehrere zu besiegen. Hovern über eine Rolle erklärt sie.</li>
          <li><b>Auswechseln:</b> Passt das Duell nicht, wechselst du. Auswechsel-Attacken wie Kehrtwende machen dabei noch Schaden.</li>
          <li><b>Tempo:</b> Wer zuerst angreift, gewinnt oft. Gegen schnellere Gegner helfen Erstschlag-Attacken wie Tiefschlag. Die Initiative-Liste zeigt, wer auf Level 50 schneller ist.</li>
          <li><b>Was fehlt</b> steht rot; darunter, wer im Team die passende Attacke lernen könnte. Nicht jedes Team braucht jede Rolle.</li>`,
  doppel: `<li><b>Doppelkampf:</b> In offiziellen Turnieren (VGC) stehen je zwei Pokémon gleichzeitig im Feld. Du meldest sechs an und wählst vor jedem Kampf vier aus; alle kämpfen auf Level 50.</li>
          <li><b>Rollen:</b> Ein gutes Doppel-Team hat Werkzeuge für bestimmte Aufgaben: sich schützen (Schutzschild), das Tempo bestimmen (Rückenwind, Bizarroraum),
            den Gegner stören (Mogelhieb, die Fähigkeit Bedroher), Angriffe auf sich ziehen (Spotlight, Wutpulver) oder den Partner stärken (Rechte Hand). Hovern über eine Rolle erklärt sie.</li>
          <li><b>Flächenattacken</b> treffen beide Gegner (mit 75 % Stärke). Manche wie Erdbeben treffen auch den eigenen Partner; dann passt ein Partner, der dagegen immun ist (etwa ein Flug-Pokémon).</li>
          <li><b>Tempo:</b> Wer zuerst angreift, gewinnt oft. Die Initiative-Liste zeigt, wer auf Level 50 schneller ist.</li>
          <li><b>Was fehlt</b> steht rot; darunter, wer im Team die passende Attacke lernen könnte.</li>`};
async function battleView() {
  const rid = RID, t = S.team, ein = EINZEL();
  main.innerHTML = `<div class="box"><div class="bar"><b>Kampf in</b> <select class="gamesel"></select>
      <span class="seg"><button class="${ein ? "on" : ""}" data-kampfart="einzel" data-tip="Eins gegen eins, drei aus sechs">Einzel</button><button class="${ein ? "" : "on"}" data-kampfart="doppel" data-tip="Zwei gegen zwei, vier aus sechs (Turniere, VGC)">Doppel</button></span>
      <a class="btn" href="#team">Team bearbeiten</a><a class="btn" href="#initiative">Initiative-Liste</a></div>
      <div id="regel"></div>
      <p class="hint">${ein ? "Einzelkampf" : "Doppelkampf"}-Bewertung des aktuellen Teams (${t.ids.length} Pokémon) mit den gewählten Attacken: Rollen, ${ein ? "Angriffsarten" : "Flächenattacken"} und
        Tempo. Attacken wählst du je Platz auf der Detailseite oder übernimmst sie als Team-Text im Reiter Team.</p>
      <details class="dblhelp"${store.get("dblHelp", true) ? " open" : ""}><summary>Kurz erklärt: ${ein ? "Einzelkämpfe" : "Doppelkämpfe"} in Champions</summary>
        <ul>${KAMPF_HILFE[ein ? "einzel" : "doppel"]}${STATUS_HILFE}</ul></details>
      <div id="dbl"><p class="hint">Lädt …</p></div></div>
    <div class="box" id="calc"><h2>Schadensrechner</h2><p class="hint">Lädt …</p></div>
    <div class="box" id="vorschau"><h2>Teamvorschau</h2><p class="hint">Lädt …</p></div>
    <div class="box" id="log"><h2>Kampftagebuch</h2><p class="hint">Lädt …</p></div>
    <div class="box" id="usage"><h2>Häufige Gegner</h2><p class="hint">Lädt …</p></div>`;
  header();
  $$("[data-kampfart]").forEach((b) => b.addEventListener("click", () => { store.set("kampfart", b.dataset.kampfart); route(); }));
  regelBox();
  usageBox().then(() => { calcBox(); vorschauBox(); logBox(); });
  $("details.dblhelp").addEventListener("toggle", (e) => store.set("dblHelp", e.target.open));
  if (!t.ids.length) { $("#dbl").innerHTML = `<p class="hint">Das Team ist leer.</p>`; return; }
  const r = await api(ein ? "/api/team/einzel" : "/api/team/doppel", {spiel: S.game, ids: t.ids, details: t.details});
  if (rid !== RID) return;
  const who = (xs) => xs.map(([n, a]) => `<b>${esc(n)}</b> <span class="hint">(${esc(a)})</span>`).join(", ");
  const roles = r.rollen.map((x) => `<tr><th data-tip="${esc(x.tipp)}">${esc(x.name)}</th>
      <td>${x.wer.length ? `<span style="color:var(--go)">✓</span> ${who(x.wer)}` : `<span style="color:var(--stop)">fehlt</span>`}
      ${x.kann.length ? `<div class="hint">Könnten lernen: ${x.kann.map(([n, a]) => `${esc(n)} (${esc(a)})`).join(", ")}</div>` : ""}</td></tr>`).join("");
  const tempo = `<h3>Tempo</h3><p class="hint">Schnell (Basis ab 95): ${esc(r.tempo.schnell.join(", ") || "keiner")} · langsam (bis 60): ${esc(r.tempo.langsam.join(", ") || "keiner")}</p>
      ${r.tempo.rat ? `<div class="note info">${esc(r.tempo.rat)}</div>` : ""}`;
  if (ein) {
    const art = (name, xs) => `<p>${name}: ${xs.length ? xs.map((n) => `<b>${esc(n)}</b>`).join(", ") : `<span style="color:var(--stop)">niemand</span>`}</p>`;
    $("#dbl").innerHTML = `<div class="cols"><div><div class="score" data-tip="Rollen (70), physisch und speziell angreifen (15), schnelles Mitglied oder Erstschlag (15). Eine Faustregel, keine Siegchance">${r.wertung}<span class="hint"> / 100</span></div>
      <table class="rows dblroles"><tbody>${roles}</tbody></table></div>
    <div><h3 data-tip="Greift das Team nur auf eine Art an, kann ein einziger passender Verteidiger es aufhalten">Angriffsarten</h3>${art("Physisch", r.angriff.physisch)}${art("Speziell", r.angriff.speziell)}
      ${tempo}</div></div>`;
    return;
  }
  const spread = r.flaeche.length ? r.flaeche.map(([n, a, ally]) => `<b>${esc(n)}</b>: ${esc(a)}${ally ? ` <span class="hint">(trifft auch den Partner)</span>` : ""}`).join("<br>")
    : `<span class="hint">Keine Flächenattacke gewählt. Im Doppel treffen sie beide Gegner (mit 75 % Stärke).</span>`;
  const partner = r.partner.map((p) => `<div class="note ${p.trifft.some(([, f]) => f > 1) ? "warn" : "info"}">${tchip(p.typ)} <b>${esc(p.attacke)}</b> von ${esc(p.wer)}:
      ${p.immun.length ? `sicher neben ${p.immun.map(([n]) => esc(n)).join(", ")}` : "kein Partner ist immun"}${p.trifft.length ? `; trifft ${p.trifft.map(([n, f]) => `${esc(n)} ×${fl(f)}`).join(", ")}` : ""}</div>`).join("");
  $("#dbl").innerHTML = `<div class="cols"><div><div class="score" data-tip="Rollen (70), Flächenattacken (20), keine Gefahr für den Partner (10)">${r.wertung}<span class="hint"> / 100</span></div>
      <table class="rows dblroles"><tbody>${roles}</tbody></table></div>
    <div><h3>Flächenattacken</h3><p>${spread}</p>${partner}
      ${tempo}</div></div>`;
}
const tagDe = (t) => String(t || "").slice(0, 10).split("-").reverse().join(".");
/* Regelwerk und Saison mit Ablaufdatum (/api/regelwerk, gepflegt in extra/regelwerke.json) */
async function regelBox() {
  const rid = RID, r = await api("/api/regelwerk?" + qs({spiel: S.game})).catch(teil("Regelwerk", {}));
  const el = $("#regel");
  if (rid !== RID || !el || !r.name) return;
  const s = r.saison, tip = `Regelwerk ab ${tagDe(r.von)}, Wechsel um 2 Uhr UTC. Gepflegt am ${r.stand} nach Serebii und Bulbapedia`;
  el.innerHTML = r.abgelaufen ? `<div class="note warn" data-tip="${esc(tip)}">Regelwerk <b>${esc(r.name)}</b> endete am ${tagDe(r.bis)}. Das nächste kennt der Pokédex noch nicht; Pokémon und Items können sich geändert haben.</div>`
    : `<p class="hint" data-tip="${esc(tip)}">Regelwerk <b>${esc(r.name)}</b>, gültig bis ${tagDe(r.bis)} (${r.tage < 1 ? "endet heute" : r.tage === 1 ? "noch 1 Tag" : `noch ${r.tage} Tage`})${s ? ` · Saison <b>${esc(s.name)}</b>${s.angenommen ? ` seit ${tagDe(s.von)}, Ende noch nicht bekannt` : ` bis ${tagDe(s.bis)}`}` : ""}</p>`;
}
/* Häufige Gegner aus der Nutzungsstatistik von Smogon, je Kampfart (beim Abgleich geholt) */
async function usageBox() {
  const rid = RID, el = () => $("#usage");
  const u = await api("/api/smogon?" + qs({spiel: S.game, art: EINZEL() ? "einzel" : "doppel"})).catch(teil("Nutzungsstatistik", {rows: []}));
  if (rid !== RID || !el()) return;
  if (!u.rows.length) {
    S.usageTop = S.usageIds = [];          // nicht die Gegner der anderen Kampfart stehen lassen
    el().innerHTML = `<h2>Häufige Gegner</h2><p class="hint">Noch keine Nutzungsstatistik für ${EINZEL() ? "Einzel" : "Doppel"}. Der nächste Abgleich holt sie von Smogon (monatlich).</p>`;
    return;
  }
  u.rows.forEach((r) => { if (r.id) ROWS[r.id] = Object.assign(ROWS[r.id] || {}, {id: r.id, name: r.name, typen: r.typen, werte: r.werte}); });
  const team = S.team.ids.map((id) => ROWS[id]).filter((m) => m?.typen);
  const hitF = (atk, defT) => effMul(defT.map((d) => S.chart?.[atk]?.[d] ?? 1));
  // Gefahr: welche Mitglieder ein Eigentyp des Gegners sehr effektiv trifft; Antwort: wer ihn selbst mit einem Eigentyp sehr effektiv trifft
  // Mit Set zählen die Typen der Form, die er damit spielt (Mega-Form, wenn der Mega-Stein sein häufigstes Item ist)
  const typ = (r) => r.set?.typen || r.typen;
  const threat = (r) => team.filter((m) => typ(r).some((t) => hitF(String(t), m.typen.map(String)) > 1));
  const answer = (r) => team.filter((m) => m.typen.some((t) => hitF(String(t), typ(r).map(String)) > 1));
  const names = (xs) => xs.map((m) => esc(m.name)).join(", ");
  const top = (xs, n) => xs.slice(0, n).map(([k, p]) => `${esc(k)} <span class="hint">${String(p).replace(".", ",")} %</span>`).join(", ");
  const n = store.get("usageN", 20);
  el().innerHTML = `<div class="bar"><h2 style="margin:0">Häufige Gegner im ${EINZEL() ? "Einzel" : "Doppel"}</h2>
      <span class="hint grow" data-tip="Nutzungsstatistik von Smogon (Pokémon Showdown) für ${esc(u.format)}, Kämpfe ab Wertung ${u.grenze}">${esc(u.format)} · ${esc(u.monat)} · ${Number(u.kaempfe || 0).toLocaleString("de-DE")} Kämpfe</span>
      <button data-act="usagefoes" data-tip="Die sechs häufigsten als Gegner in „Gegen Gegner“ im Reiter Team">Top 6 als Gegner</button>
      <label class="hint">zeigen <select id="usagen">${[10, 20, 40, 60].map((v) => `<option${v === n ? " selected" : ""}>${v}</option>`).join("")}</select></label></div>
    ${u.aktuell ? `<div class="note info">Diese Zahlen stammen noch aus Regelwerk <b>${esc(u.regelwerk)}</b>. Für <b>${esc(u.aktuell)}</b> hat Smogon noch keine Statistik veröffentlicht; der Abgleich holt sie, sobald es sie gibt.</div>` : ""}
    <p class="hint">So spielen andere das Format: Anteil der Teams mit dem Pokémon, dazu die häufigsten Attacken, Items, Fähigkeiten und Tera-Typen.
      „Gefahr für“: Mitglieder, die ein Eigentyp des Gegners sehr effektiv trifft. „Antwort“: Mitglieder, die ihn selbst sehr effektiv treffen.</p>
    <div class="scroll sticky"><table class="rows sort usage"><thead><tr>${thc("#")}${th("Pokémon")}${thc("Anteil", "Anteil der Teams mit diesem Pokémon")}${th("Attacken", "", true)}${th("Item", "", true)}${th("Fähigkeit", "", true)}${team.length ? th("Gefahr für", "", true) + th("Antwort", "", true) : ""}</tr></thead>
    <tbody>${u.rows.slice(0, n).map((r, i) => { const th_ = r.typen.length ? threat(r) : [], an = r.typen.length ? answer(r) : [];
      return `<tr${r.id ? ` data-hc="${r.id}"` : ""}><td class="c num" data-s="${i + 1}">${i + 1}</td>
        <td data-s="${esc(r.name)}" class="nw">${r.id ? `${img(r.id, "sm")} <a href="#pokemon/${r.id}">${esc(r.name)}</a> ${tchips(r.typen)}` : esc(r.name)}${r.set ? `<div class="hint cset" data-tip="Häufigste Verteilung (${String(r.set.anteil.verteilung).replace(".", ",")} %) mit dem häufigsten Item (${String(r.set.anteil.item).replace(".", ",")} %)">${r.set.form !== r.id ? `<b>${esc(r.set.name)}</b> · ` : ""}${esc(r.set.text)}</div>` : ""}</td>
        <td class="c num ushare" data-s="${r.anteil}" style="--w:${Math.min(100, r.anteil / (u.rows[0].anteil || 1) * 100).toFixed(0)}%" data-tip="In ${String(r.anteil).replace(".", ",")} % der Teams; der Balken misst am häufigsten (${String(u.rows[0].anteil).replace(".", ",")} %)">${String(r.anteil).replace(".", ",")} %</td>
        <td>${top(r.attacken, 4)}</td><td>${top(r.items, 2)}</td><td>${top(r.faehigkeiten, 1)}${r.tera.length ? `<div class="hint">Tera: ${r.tera.slice(0, 2).map(([k]) => esc(k)).join(", ")}</div>` : ""}</td>
        ${team.length ? `<td class="${th_.length >= 3 ? "stop" : th_.length === 2 ? "warn" : ""}" data-tip="${th_.length} Mitglieder trifft ein Eigentyp des Gegners sehr effektiv">${names(th_) || "–"}</td><td class="${an.length ? "go" : "stop"}">${names(an) || "keiner"}</td>` : ""}</tr>`; }).join("")}</tbody></table></div>`;
  $("#usagen").addEventListener("change", (e) => { store.set("usageN", +e.target.value); usageBox(); });
  S.usageTop = u.rows.filter((r) => r.id).slice(0, 6).map((r) => r.id);
  S.usageIds = u.rows.filter((r) => r.id).map((r) => r.id);
}
/* Auswahlhilfe (/api/team/auswahl, app/auswahl.py): die sechs des Gegners antippen, der Server vergleicht jedes Duell und schlägt drei (Doppel:
   vier) vor. Die Gegner (LOGPICK) und die Auswahl (LOGTEAM) nimmt das Kampftagebuch danach mit; beide überstehen das Neuladen der Seite */
const kampfWahl = () => { store.set("kampfwahl", [LOGPICK, LOGTEAM]); return Promise.all([logBox(), vorschauBox()]); };
const duellTip = (m, g, z) => {
  const seite = (wer, x) => `<div>${esc(wer)}: ${x ? `<b>${esc(x.attacke)}</b> ${String(x.min_pct).replace(".", ",")}–${String(x.max_pct).replace(".", ",")} %, ${x.treffer ? `K.O. nach etwa ${x.treffer} ${x.treffer === 1 ? "Treffer" : "Treffern"}` : "kein K.O. in 6 Treffern"}` : "keine wirksame Attacke"}</div>`;
  return `<div class="tt">${esc(m.name)} gegen ${esc(g.name)}</div>${seite(m.name, z.ich)}${seite(g.name, z.er)}<div class="muted">Initiative ${m.init} zu ${g.init}${g.set ? ` · ${esc(g.set)}` : ""}</div>`;
};
async function vorschauBox() {
  const rid = RID, el = () => $("#vorschau"), t = S.team, max = LOGMAX();
  if (!el()) return;
  const need = LOGPICK.filter((id) => !ROWS[id]?.name);
  if (need.length) (await Promise.all(need.map((id) => api(`/api/pokemon/${id}?` + qs({spiel: S.game})).catch(teil("Namen der Gegner", null)))))
    .forEach((d) => { if (d) ROWS[d.id] = Object.assign(ROWS[d.id] || {}, {id: d.id, name: d.name, typen: d.typen}); });
  LOGTEAM = LOGTEAM.filter((id) => t.ids.includes(id)).slice(0, max);
  const wahl = [...LOGPICK, 0, ...LOGTEAM].join(), r = LOGPICK.length && t.ids.length
    ? await api("/api/team/auswahl", {spiel: S.game, art: EINZEL() ? "einzel" : "doppel", ids: t.ids, details: t.details, gegner: LOGPICK, eingesetzt: LOGTEAM}).catch(teil("Auswahlhilfe", null)) : null;
  if (rid !== RID || !el() || wahl !== [...LOGPICK, 0, ...LOGTEAM].join()) return;       // inzwischen weiter getippt: die neuere Antwort zählt
  const nm = (id) => esc(ROWS[id]?.name || "#" + id), quick = (S.usageIds || []).slice(0, 30).filter((id) => !LOGPICK.includes(id));
  const zelle = (m, g, z) => { const ton = z.wert > 0 ? "go" : z.wert < 0 ? "stop" : "warn";
    return `<td class="c ${ton}" ${tipRef(duellTip(m, g, z))}><b>${z.ich?.treffer || "–"} : ${z.er?.treffer || "–"}</b><div class="hint">${z.tempo > 0 ? "schneller" : z.tempo < 0 ? "langsamer" : "gleich schnell"}</div></td>`; };
  const gegen = (v) => [...new Set(v.antworten)].map((n) => `${esc(n)} gegen ${r.gegner.filter((g, k) => v.antworten[k] === n && !v.offen.includes(g.name)).map((g) => esc(g.name)).join(", ")}`).filter((x) => !x.endsWith("gegen ")).join(" · ");
  const annahme = (r?.team || []).filter((m) => m.angenommen.length), fremd = (r?.gegner || []).filter((g) => g.angenommen);
  el().innerHTML = `<div class="bar"><h2 style="margin:0">Teamvorschau</h2><span class="hint grow">Tippe die sechs des Gegners an: Welche ${max} von deinen passen am besten dagegen?</span>
      ${LOGPICK.length ? `<button data-act="logleer">Gegner leeren</button>` : ""}</div>
    <div class="logpick">${LOGPICK.length ? LOGPICK.map((id) => `<span class="chip on" data-act="logpick" data-id="${id}" data-hc="${id}" aria-label="Entfernen">${img(id, "sm")}${nm(id)} ✕</span>`).join("") : `<span class="hint">Gegner: noch keiner gewählt</span>`}</div>
    ${LOGPICK.length < 6 ? `${quick.length ? `<div class="logquick">${quick.map((id) => `<span class="chip" data-act="logpick" data-id="${id}" data-hc="${id}" aria-label="${nm(id)}">${img(id, "sm")}</span>`).join("")}</div>` : ""}
    <div class="bar"><div class="ac"><input id="logq" type="search" placeholder="Anderen Gegner suchen" style="width:200px"></div></div>` : ""}
    ${!t.ids.length ? `<p class="hint">Dein Team ist leer.</p>` : r?.vorschlaege.length ? `<div class="vorschlaege">${r.vorschlaege.map((v, i) => `<div class="vs${i ? "" : " best"}"><div class="bar"><b class="num" data-tip="0 bis 100: wie gut die Gruppe die Duelle gewinnt. 50 ist ausgeglichen. Eine Faustregel, keine Siegchance">${v.wertung}</b>
        ${v.ids.map((id) => `<span data-hc="${id}">${img(id, "sm")}</span>`).join("")}<span class="grow">${v.namen.map(esc).join(", ")}</span><button class="small${i ? "" : " primary"}" data-act="logwahl" data-ids="${v.ids.join()}">übernehmen</button></div>
        <div class="hint">${gegen(v)}${v.offen.length ? `${gegen(v) ? " · " : ""}<b>ohne gute Antwort auf ${v.offen.map(esc).join(", ")}</b>` : ""}</div></div>`).join("")}</div>
      ${r.eigene ? `<p>Deine Auswahl: <b class="num">${r.eigene.wertung}</b>${r.eigene.offen.length ? ` <span class="hint">ohne gute Antwort auf ${r.eigene.offen.map(esc).join(", ")}</span>` : ""}</p>` : ""}
      <div class="scroll"><table class="rows dmgx" id="duelle" data-rowpin="0"><thead><tr><th></th>${r.gegner.map((g, k) => `<th class="c" data-c="${k + 1}" data-pc="${k + 1}" data-hc="${g.id}">${img(g.id, "sm")}<div>${esc(g.name)}</div></th>`).join("")}</tr></thead>
      <tbody>${r.team.map((m, i) => `<tr data-r="${i}"><th class="nw r" data-pr="${i}" data-c="0" data-hc="${m.id}">${img(m.id, "sm")} ${esc(m.name)}</th>${m.zellen.map((z, k) => zelle(m, r.gegner[k], z).replace("<td ", `<td data-c="${k + 1}" `)).join("")}</tr>`).join("")}</tbody></table></div>
      <p class="hint">Je Zelle: Treffer, die dein Pokémon braucht, zu Treffern, die der Gegner braucht („–“: mehr als sechs). Grün: Duell gewonnen, rot: verloren. Höchstens eine Mega-Entwicklung je Vorschlag.
        ${annahme.length ? `Nicht alles eingetragen bei ${annahme.map((m) => esc(m.name)).join(", ")}: dort zählen das häufigste Set oder empfohlene Attacken.` : ""}
        ${fremd.length ? `Kein Set bekannt für ${fremd.map((g) => esc(g.name)).join(", ")}: ohne Punkte, mit empfohlenen Attacken.` : ""}
        Statusattacken, Aufbau, Prioritätsattacken und Auswechseln zählen nicht.</p>` : ""}`;
  if ($("#logq")) autocomplete($("#logq"), (x) => { if (LOGPICK.length < 6 && !LOGPICK.includes(x.id)) LOGPICK.push(x.id); kampfWahl(); });
  if ($("#duelle")) crossTable($("#duelle"), DPIN);
}
/* Taugt die Faustregel der Teamvorschau? (auswahl.pruefe): Siege bei hoher und niedriger Wertung, mit und ohne Vorschlag */
const URTEIL = {hilft: "Die Wertung hilft: Mit höherer Wertung hast du deutlich öfter gewonnen.", schadet: "Die Wertung führt in die Irre: Mit höherer Wertung hast du seltener gewonnen.",
  offen: "Noch kein klarer Unterschied: Das kann Zufall sein."};
function regelProbe(f) {
  if (!f) return "";
  const q = (x) => x.kaempfe ? `<b>${x.siege} von ${x.kaempfe}</b> gewonnen (${Math.round(x.siege / x.kaempfe * 100)} %)` : "noch kein Kampf";
  return `<h3 data-tip="Jeder Kampf mit vollzähliger Auswahl speichert, wie die Teamvorschau sie bewertet hätte">Taugt die Wertung der Teamvorschau?</h3>
    <p>${f.urteil === "wenig" ? `Noch zu früh für ein Urteil: ${f.kaempfe} von ${f.noetig} Kämpfen.` : URTEIL[f.urteil]}</p>
    <table class="rows logprobe"><tbody><tr><th>Wertung über ${f.grenze}</th><td>${q(f.oben)}</td></tr><tr><th>Wertung bis ${f.grenze}</th><td>${q(f.unten)}</td></tr>
      <tr><th>besten Vorschlag gespielt</th><td>${q(f.gefolgt)}</td></tr><tr><th>anders gewählt</th><td>${q(f.anders)}</td></tr></tbody></table>`;
}
/* Kampftagebuch: Ergebnis, Gegner, eingesetzte Pokémon und Notiz je Kampf, mit Bilanz je Kampfart und Saison */
let [LOGPICK, LOGTEAM] = store.get("kampfwahl", [[], []]);
const LOGMAX = () => EINZEL() ? 3 : 4;            // so viele kämpfen von den sechs
async function logBox() {
  const rid = RID, el = () => $("#log");
  const art = EINZEL() ? "einzel" : "doppel", alle = store.get("logAlle", false), saison = store.get("logSaison", "");
  const L = await api("/api/kampftagebuch?" + qs({spiel: S.game, kampfart: alle ? "" : art, saison}));
  LOGTEAM = LOGTEAM.filter((id) => S.team.ids.includes(id)).slice(0, LOGMAX());
  if (rid !== RID || !el()) return;
  const need = [...new Set([...L.rows.flatMap((r) => [...r.gegner, ...r.eingesetzt]), ...L.eigene.map((x) => x.id), ...LOGPICK, ...S.team.ids])].filter((id) => !ROWS[id]?.name);
  if (need.length) (await Promise.all(need.slice(0, 40).map((id) => api(`/api/pokemon/${id}?` + qs({spiel: S.game})).catch(teil("Namen im Kampftagebuch", null)))))
    .forEach((d) => { if (d) ROWS[d.id] = Object.assign(ROWS[d.id] || {}, {id: d.id, name: d.name, typen: d.typen}); });
  if (rid !== RID || !el()) return;
  const nm = (id) => esc(ROWS[id]?.name || "#" + id);
  const zahl = (g) => `${g.kaempfe} ${g.kaempfe === 1 ? "Kampf" : "Kämpfe"}, ${g.siege} ${g.siege === 1 ? "Sieg" : "Siege"}`, ton = (g) => g.siege * 2 < g.kaempfe ? "stop" : "go";
  const mon = (g) => `<span class="lf ${ton(g)}" data-hc="${g.id}">${img(g.id, "sm")}<span>${nm(g.id)}<br><span class="hint">${zahl(g)}</span></span></span>`;
  const notiz = $("#lognote")?.value || "";         // bleibt beim Antippen stehen
  const pct = L.kaempfe ? Math.round(L.siege / L.kaempfe * 100) : 0;
  el().innerHTML = `<div class="bar"><h2 style="margin:0">Kampftagebuch</h2>
      ${L.kaempfe ? `<span class="hint grow">${L.kaempfe} ${L.kaempfe === 1 ? "Kampf" : "Kämpfe"} · ${L.siege} ${L.siege === 1 ? "Sieg" : "Siege"}, ${L.kaempfe - L.siege} ${L.kaempfe - L.siege === 1 ? "Niederlage" : "Niederlagen"} (${pct} % gewonnen)</span>` : `<span class="hint grow">${L.saisons.length || L.ohne_kampfart ? "Kein Kampf in dieser Auswahl." : "Noch kein Kampf eingetragen."}</span>`}
      <select id="logart" aria-label="Kampfart"><option value="">${EINZEL() ? "Einzel" : "Doppel"}</option><option value="alle"${alle ? " selected" : ""}>Einzel und Doppel</option></select>
      <select id="logsaison" aria-label="Saison"><option value="">alle Saisons</option>${[...new Set([...L.saisons, saison])].filter(Boolean).map((x) => `<option value="${esc(x)}"${x === saison ? " selected" : ""}>Saison ${esc(x)}</option>`).join("")}</select></div>
    ${!alle && L.ohne_kampfart ? `<p class="hint">${L.ohne_kampfart} ${L.ohne_kampfart === 1 ? "älterer Eintrag" : "ältere Einträge"} ohne Kampfart: zu sehen unter „Einzel und Doppel“.</p>` : ""}
    <p class="hint">Nach jedem Kampf: die Gegner aus der Teamvorschau (bis sechs), die ${LOGMAX()} eigenen, die gekämpft haben, dann das Ergebnis. So zeigt sich mit der Zeit, gegen wen es schwer wird und welche Auswahl gewinnt.</p>
    <div class="logpick">${LOGPICK.length ? LOGPICK.map((id) => `<span class="chip on" data-act="logpick" data-id="${id}" data-hc="${id}" aria-label="Entfernen">${img(id, "sm")}${nm(id)} ✕</span>`).join("") : `<span class="hint">Gegner: oben in der Teamvorschau antippen</span>`}</div>
    ${S.team.ids.length ? `<div class="logpick"><span class="hint">Eingesetzt (${LOGTEAM.length} von ${LOGMAX()}):</span>${S.team.ids.map((id) => `<span class="chip${LOGTEAM.includes(id) ? " on" : ""}" data-act="logteam" data-id="${id}" data-hc="${id}" role="button" aria-pressed="${LOGTEAM.includes(id)}">${img(id, "sm")}${nm(id)}</span>`).join("")}</div>` : ""}
    <div class="bar"><input id="lognote" type="text" placeholder="Notiz (optional)" class="grow" maxlength="500" value="${esc(notiz)}">
      <button class="primary" data-act="logadd" data-res="sieg"${LOGPICK.length ? "" : " disabled"}>Sieg</button>
      <button data-act="logadd" data-res="niederlage"${LOGPICK.length ? "" : " disabled"}>Niederlage</button></div>
    ${L.auswahl.length ? `<h3>Deine Auswahl</h3><div class="logfoes">${L.auswahl.map((g) => `<span class="lf ${ton(g)}">${g.ids.map((id) => `<span data-hc="${id}">${img(id, "sm")}</span>`).join("")}<span class="hint">${zahl(g)}</span></span>`).join("")}</div>` : ""}
    ${L.eigene.length ? `<h3>Eingesetzte Pokémon</h3><div class="logfoes">${L.eigene.map(mon).join("")}</div>` : ""}
    ${L.gegner.length ? `<h3>Häufigste Gegner</h3><div class="logfoes">${L.gegner.map(mon).join("")}</div>` : ""}
    ${regelProbe(L.faustregel)}
    ${L.rows.length ? `<details${store.get("logOpen", false) ? " open" : ""} id="logall"><summary>Alle Kämpfe</summary><table class="rows logrows"><tbody>${L.rows.map((r) => `<tr>
      <td class="nw hint">${esc(tagDe(r.at))}${r.saison ? `<br>${esc(r.saison)}${r.kampfart ? ` · ${r.kampfart === "einzel" ? "Einzel" : "Doppel"}` : ""}` : ""}</td><td class="${r.ergebnis === "sieg" ? "go" : "stop"}">${r.ergebnis === "sieg" ? "Sieg" : "Niederlage"}</td>
      <td class="nw">${r.eingesetzt.map((id) => `<span data-hc="${id}">${img(id, "sm")}</span>`).join("")}</td><td class="hint">gegen</td>
      <td>${r.gegner.map((id) => `<span data-hc="${id}">${img(id, "sm")}</span>`).join("")}</td><td class="nw hint">${r.vorschlag ? `<span data-tip="Wertung deiner Auswahl; der beste Vorschlag hatte ${r.vorschlag.beste}">Wertung ${r.vorschlag.wertung}${r.vorschlag.gefolgt ? ", wie vorgeschlagen" : ""}</span>` : ""}</td><td class="hint">${esc(r.notiz || "")}</td>
      <td><button class="small x" data-act="logdel" data-id="${r.id}" data-tip="Eintrag löschen">✕</button></td></tr>`).join("")}</tbody></table></details>` : ""}`;
  $("#logart").addEventListener("change", (e) => { store.set("logAlle", e.target.value === "alle"); logBox(); });
  $("#logsaison").addEventListener("change", (e) => { store.set("logSaison", e.target.value); logBox(); });
  $("#logall")?.addEventListener("toggle", (e) => store.set("logOpen", e.target.open));
}
/* Schadensrechner: eine gewählte Attacke eines Team-Platzes gegen Gegner. Champions (Reiter Kampf, Level 50): die
   häufigsten aus der Nutzungsstatistik; sonst (Reiter Team, alle Generationen): die Gegner aus „Gegen Gegner“ mit Level.
   Dazu immer das eigene Team oder eine eigene Auswahl */
/* Schadensrechner (0.99.113): Statusstufen −6 bis +6 beider Seiten, je sechs Zahlen in der Folge der Statuswerte; KP und Initiative zählen nicht.
   Gespeichert nach Seite (ich, er), geschickt nach Rolle (a greift an, v verteidigt). */
const STUFE = (n) => n > 0 ? "+" + n : n < 0 ? "−" + -n : "0";
const STUFENTIP = {1: "Zum Beispiel Schwerttanz +2, Drachentanz +1; Bedroher senkt den Angriff des Gegners um 1", 2: "Zum Beispiel Eisenabwehr +2, Protzer +1; Nahkampf senkt die eigene um 1",
  3: "Zum Beispiel Ränkeschmied +2, Gedankengut +1; Draco Meteor senkt den eigenen um 2", 4: "Zum Beispiel Amnesie +2, Gedankengut +1; Nahkampf senkt die eigene um 1"};
const stufenVon = (o, seite) => [0, 1, 2, 3, 4, 5].map((i) => +((o.stufen || {})[seite] || [])[i] || 0);
function stufenBox(o) {
  const werte = [1, 2, 3, 4];
  const aktiv = (s) => { const st = stufenVon(o, s); return werte.filter((i) => st[i]).map((i) => `${STAT[i]} ${STUFE(st[i])}`).join(", "); };
  const text = [["ich", "dein Team"], ["er", "Gegner"]].filter(([s]) => aktiv(s)).map(([s, n]) => `${n}: ${aktiv(s)}`).join(" · ");
  const zeile = (s, n) => `<div class="bar cstufen"><b>${n}</b>${werte.map((i) => `<label data-tip="${STUFENTIP[i]}">${STAT[i]} <select data-stufe="${s}" data-i="${i}" aria-label="${n}, ${STAT[i]}">${[6, 5, 4, 3, 2, 1, 0, -1, -2, -3, -4, -5, -6].map((v) =>
    `<option value="${v}"${stufenVon(o, s)[i] === v ? " selected" : ""}>${STUFE(v)}</option>`).join("")}</select></label>`).join("")}</div>`;
  return `<details id="cstufen"${o.stufenAuf ? " open" : ""}><summary>Statusstufen <span class="hint">${text ? esc(text) : "keine"}</span></summary>${zeile("ich", "Dein Team")}${zeile("er", "Gegner")}
    ${text ? `<button id="cstufenweg">alle auf 0</button>` : ""}</details>`;
}
async function calcBox() {
  const CH = () => BATTLE() ? "<h2>Schadensrechner</h2>" : "";
  const rid = RID, el = () => $("#calc"), t = S.team;
  if (!el()) return;
  if (!t.ids.length) { el().innerHTML = `${CH()}<p class="hint">Das Team ist leer.</p>`; return; }
  const ev = await api("/api/team/bewerten", {spiel: S.game, ids: t.ids, details: t.details, kurz: 1});
  if (rid !== RID || !el()) return;
  (ev.mitglieder || []).forEach((m) => { ROWS[m.id] = Object.assign(ROWS[m.id] || {}, m); });
  const A = ev.attacken || {};
  const dmg = (i) => (t.details[i]?.attacken || []).filter((x) => A[x] && A[x].klasse !== 1 && A[x].staerke);
  const champ = BATTLE(), doppel = champ && !EINZEL(), tera = TERA(), ck = champ ? "calc" : "calcT";
  const o = Object.assign({slot: 0, move: null, gegen: champ ? "smogon" : "foes", vert: "0", krit: false, flaeche: "auto", tera: "", level: "", lvv: ""}, store.get(ck, {}));
  if (!champ && o.gegen === "smogon") o.gegen = "foes";
  if (champ && !o.sets) o.vert = "set";          // seit 0.99.107 Vorgabe, bis eine andere Wahl getroffen ist
  if (!dmg(o.slot)?.length) o.slot = t.ids.findIndex((_, i) => dmg(i).length);
  if (o.slot < 0) {
    el().innerHTML = `${CH()}<p class="hint">Wähle auf der Detailseite eines Mitglieds Schadens-Attacken, dann rechnet das hier den Schaden gegen deine Gegner aus.</p>`;
    return;
  }
  if (!dmg(o.slot).includes(o.move)) o.move = dmg(o.slot)[0];
  // Gegner: die 30 häufigsten aus der Nutzungsstatistik, das eigene Team oder eine eigene Auswahl (gemerkt je Spiel)
  const ownKey = "calcFoes:" + S.game, own = store.get(ownKey, []);
  if (o.gegen === "smogon" && !(S.usageIds || []).length) o.gegen = "team";
  if (o.gegen === "foes" && !S.foes.length) o.gegen = "team";
  const favIds = S.favs.map((f) => f.id);
  if (o.gegen === "favs" && !favIds.length) o.gegen = "team";
  const foes = o.gegen === "eigene" ? own : o.gegen === "team" ? t.ids : o.gegen === "favs" ? favIds : o.gegen === "foes" ? S.foes : S.usageIds.slice(0, 30);
  if (!foes.length) {
    // zurück zur vorigen Wahl (Gegner von oben, Favoriten …), sonst zu häufigen Gegnern oder dem Team
    const ok = {smogon: champ && (S.usageIds || []).length, foes: !champ && S.foes.length, favs: favIds.length, team: true};
    const back = ok[o.vorher] ? o.vorher : champ && (S.usageIds || []).length ? "smogon" : "team";
    const NAMEN = {smogon: "häufigen Gegnern", foes: "den Gegnern von oben", favs: "den Favoriten", team: "meinem Team"};
    el().innerHTML = `${CH()}<p class="hint">Noch keine eigenen Gegner gewählt.</p><div class="bar"><div class="ac"><input id="cfoeq" type="search" placeholder="Gegner hinzufügen" style="width:220px"></div>
      <button data-act="calcgegen" data-v="${back}">zurück zu ${NAMEN[back]}</button></div>`;
    autocomplete($("#cfoeq"), (x) => { store.set(ownKey, [x.id]); calcBox(); });
    return;
  }
  const body = {spiel: S.game, art: EINZEL() ? "einzel" : "doppel", ids: t.ids, details: t.details, verteidiger: foes, verteidiger_details: o.gegen === "team" ? t.details : o.gegen === "foes" && foeTrainer() ? foes.map((id) => ({level: foeMember(id)?.lvl || ""})) : null,
    vert: o.vert, krit: o.krit ? 1 : "", flaeche: doppel ? (o.flaeche === "auto" ? null : o.flaeche === "ja") : false, tera_vert: o.tera && tera ? +o.tera : null,
    level: champ ? "" : o.level, level_vert: champ ? "" : o.lvv, wetter: o.wetter || "",
    stufen: {a: stufenVon(o, o.ansicht === "gegen" ? "er" : "ich"), v: stufenVon(o, o.ansicht === "gegen" ? "ich" : "er")}};
  const r = await api("/api/schaden", {...body, slot: o.slot, attacke: o.move});
  if (rid !== RID || !el()) return;
  if (r.hinweis) { el().innerHTML = `${CH()}<p class="hint">${esc(r.hinweis)}</p>`; return; }
  // Übersicht: je Mitglied gegen jeden Gegner die stärkste seiner gewählten Attacken
  // gegen: dieselbe Tabelle in der Gegenrichtung, jeder Gegner mit den häufigsten Attacken seines Sets gegen das Team
  const gegen = o.ansicht === "gegen", tabelle = gegen || o.ansicht === "alle";
  const all = tabelle ? await api(gegen ? "/api/schaden/gegen" : "/api/schaden/uebersicht", body) : null;
  if (rid !== RID || !el()) return;
  const pct = (x) => String(x).replace(".", ",");
  const toneOf = (x) => x.min_pct >= 100 ? (gegen ? "stop" : "go") : x.max_pct >= 100 ? "warn" : x.max_pct >= 50 ? "mid" : "low";
  const ko = (x) => !x.sicher ? "keine Wirkung" : x.sicher === 1 ? "sicher K.O." : x.moeglich === 1 ? `K.O. mit Glück, sonst ${x.sicher} Treffer` : x.sicher === x.moeglich ? `${x.sicher} Treffer` : `${x.moeglich}–${x.sicher} Treffer`;
  const cls = (x) => x.sicher === 1 ? "go" : x.moeglich === 1 ? "warn" : x.sicher === 0 || !x.sicher ? "stop" : "";
  const old = r.gen <= 2, inc = !gegen && (r.eingerechnet || []).length ? `Eingerechnet: ${esc(r.eingerechnet.join(", "))}. ` : "";
  const rest = old ? `${inc}Bis Generation 2: volle DVs und Stat Exp, Zufall 217 bis 255 von 255${r.gen === 1 ? ", ein Spezial-Wert für Angriff und Verteidigung" : ""}.`
    : r.art === "la" ? `Werte nach Effort Levels (deine von der Detailseite); ohne Kraft- und Tempostil; Zufall 85 bis 100 %.`
    : r.art === "lgpe" ? `Werte mit IV 31 und AVs (deine von der Detailseite), ohne Freundschafts-Bonus; Zufall 85 bis 100 %.`
    : `${inc}Ohne Felder und Fähigkeiten mit Bedingung (wenig KP, Statusproblem …); Zufall 85 bis 100 %.`;
  el().innerHTML = `${CH()}
    <div class="bar"><span class="seg"><button class="${tabelle ? "" : "on"}" data-cv="eins" data-tip="Eine Attacke eines Mitglieds gegen alle Gegner, mit Balken und Treffern bis K.O.">eine Attacke</button><button class="${o.ansicht === "alle" ? "on" : ""}" data-cv="alle" data-tip="Jedes Mitglied gegen jeden Gegner mit seiner stärksten gewählten Attacke">Übersicht</button>${champ ? `<button class="${gegen ? "on" : ""}" data-cv="gegen" data-tip="Umgekehrt: jeder Gegner mit den häufigsten Attacken seines Sets gegen dein Team">Gegner greifen an</button>` : ""}</span>
      ${tabelle ? "" : `<span class="hint">Angreifer</span><span class="seg cslots">${t.ids.map((id, i) => dmg(i).length ? `<button class="${i === o.slot ? "on" : ""}" data-cslot="${i}" data-hc="${id}" data-slot="${i}" aria-label="${esc(ROWS[id]?.name || id)}">${img(id, "sm")}<span>${esc(ROWS[id]?.name || id)}</span></button>` : "").join("")}</span>
      <label>Attacke <select id="cmove">${dmg(o.slot).map((x) => `<option value="${x}"${x === o.move ? " selected" : ""}>${esc(A[x].name)} (${A[x].staerke})</option>`).join("")}</select></label>`}
      </div><div class="bar">
      <label data-tip="${champ ? "Häufige Gegner: die 30 meistgenutzten Pokémon der Nutzungsstatistik von Smogon (unten unter „Häufige Gegner“)." : "Gegner von oben: die aus „Gegen Gegner“."} Mein Team: deine eigenen sechs. Favoriten: deine Favoriten in diesem Spiel. Eigene Auswahl: wen du selbst hinzufügst">${gegen ? "Angreifer" : "gegen"} <select id="cgegen">${champ && (S.usageIds || []).length ? `<option value="smogon"${o.gegen === "smogon" ? " selected" : ""}>häufige Gegner (Top 30)</option>` : ""}
        ${!champ && S.foes.length ? `<option value="foes"${o.gegen === "foes" ? " selected" : ""}>Gegner von oben (${S.foes.length})</option>` : ""}
        <option value="team"${o.gegen === "team" ? " selected" : ""}>mein Team</option>${favIds.length ? `<option value="favs"${o.gegen === "favs" ? " selected" : ""}>Favoriten (${favIds.length})</option>` : ""}<option value="eigene"${o.gegen === "eigene" ? " selected" : ""}>eigene Auswahl (${own.length})</option></select></label>
      ${gegen ? "" : `<label data-tip="${old ? "Ob die Verteidiger volle Stat Exp in KP und der passenden Verteidigung haben (DVs immer 15)" : "Wie viel die Verteidiger in KP und die passende Verteidigung stecken (" + (SP() ? "32 Punkte" : "252 EVs") + ")" + (champ ? ". Häufigstes Set: Wesen, Punkte, Item, Fähigkeit und Mega-Form aus der Nutzungsstatistik; bei deinem Team die eingetragenen Werte" : "")}">Gegner <select id="cvert">${[...(champ ? [["set", "häufigstes Set"]] : []), ["0", "nicht investiert"], ["kp", "volle KP"], ["kp_vert", "volle KP und Verteidigung"]].map(([k, n]) => [k, r.art === "la" && k !== "0" ? n + " (Effort Level 10)" : r.art === "lgpe" && k !== "0" ? n + " (200 AVs)" : n]).map(([k, n]) => `<option value="${k}"${o.vert === k ? " selected" : ""}>${n}</option>`).join("")}</select></label>`}
      ${champ ? "" : `<label data-tip="Level deines Pokémon; leer: wie auf seiner Detailseite eingetragen, sonst 50">Level <input type="number" id="clv" min="1" max="100" value="${esc(o.level)}" placeholder="${r.level}" style="width:64px"></label>
        <label data-tip="Level der Gegner; leer: wie dein Pokémon">Level Gegner <input type="number" id="clvv" min="1" max="100" value="${esc(o.lvv)}" placeholder="${r.level_vert}" style="width:64px"></label>`}
      ${tera ? `<label data-tip="Tera-Typ aller Verteidiger (ersetzt ihre Typen)">Tera Gegner <select id="ctera"><option value="">–</option>${Object.entries(S.types).map(([k, n]) => `<option value="${k}"${o.tera === k ? " selected" : ""}>${esc(n)}</option>`).join("")}</select></label>` : ""}
      ${doppel ? `<label data-tip="Flächenattacken treffen im Doppel beide Gegner mit 75 % Stärke">Fläche <select id="cfl">${[["auto", "nach Attacke"], ["ja", "ja"], ["nein", "nein"]].map(([k, n]) => `<option value="${k}"${o.flaeche === k ? " selected" : ""}>${n}</option>`).join("")}</select></label>` : ""}
      ${r.gen >= 2 ? `<label data-tip="Sonne: Feuer ×1,5, Wasser ×0,5; Regen umgekehrt">Wetter <select id="cwet">${[["", "keins"], ["sonne", "Sonne"], ["regen", "Regen"]].map(([k, n]) => `<option value="${k}"${(o.wetter || "") === k ? " selected" : ""}>${n}</option>`).join("")}</select></label>` : ""}
      <label data-tip="Volltreffer: ${r.gen === 1 ? "das Level zählt doppelt" : r.krit === 2 ? "× 2 (bis Generation 5)" : "× 1,5"}"><input type="checkbox" id="ckrit"${o.krit ? " checked" : ""}> Volltreffer</label></div>
    ${r.art === "la" ? "" : stufenBox(o)}
    ${gegen ? `<p class="hint">Je Zelle die stärkste der häufigsten Attacken des Gegners gegen dein Mitglied, Schaden in Prozent seiner KP (größter Wurf); rot: sicher K.O., gelb: K.O. mit Glück. Gegner mit ihrem häufigsten Set, dein Team mit eingetragenen Punkten und Wesen (sonst ohne). ${rest}</p>` : all ? `<p class="hint">Je Zelle die stärkste gewählte Attacke des Mitglieds gegen den Gegner, Schaden in Prozent seiner KP (größter Wurf, Einzelheiten beim Darüberfahren); grün: sicher K.O., gelb: K.O. mit Glück. Level ${r.level}${r.level_vert !== r.level ? `, Gegner Level ${r.level_vert}` : ""}. ${rest}</p>` : `<p class="hint">${esc(r.angreifer)}: ${esc(r.attacke)} ${tchip(r.typ)} ${r.klasse === 2 ? "physisch" : "speziell"}, Stärke ${r.staerke}${r.stab > 1 ? `, <span data-tip="Eigentyp-Bonus: Attacke vom eigenen Typ ×1,5${r.stab === 2 ? "; Tera-Typ gleich eigenem Typ: ×2" : ""}">Eigentyp ×${fl(r.stab)}</span>` : `, <span data-tip="Kein eigener Typ: ohne Eigentyp-Bonus (sonst ×1,5)">ohne Eigentyp-Bonus</span>`}, Level ${r.level},
      ${r.angriff_aus === "ziel" ? "mit dem Angriff des Ziels" : old ? "volle DVs und Stat Exp" : r.art === "la" ? `Effort Level ${r.el}` : r.art === "lgpe" ? `${r.av} AVs` : SP() ? (r.sp == null ? `${r.angriff_aus ? "Verteidigung" : "Angriff"} voll investiert (32 Punkte)` : `${r.sp} Punkte`) : r.ev == null ? `${r.angriff_aus ? "Verteidigung" : "Angriff"} voll investiert (252 EVs)` : `${r.ev} EVs`}${r.angriff_aus === "ziel" ? "" : r.wesen > 1 ? ", Wesen +10 %" : r.wesen < 1 ? ", Wesen −10 %" : ""}${r.tera ? `, Tera ${tname(r.tera)}` : ""}${r.flaeche ? ", als Flächenattacke (× 0,75)" : ""}${r.level_vert !== r.level ? `; Gegner Level ${r.level_vert}` : ""}.
      ${rest}</p>`}
    ${o.gegen === "eigene" ? `<div class="bar logpick">${own.map((id) => `<span class="chip on" data-act="calcfoe" data-id="${id}" data-tip="Entfernen">${img(id, "sm")}${esc(ROWS[id]?.name || "#" + id)} ✕</span>`).join("")}
      <div class="ac"><input id="cfoeq" type="search" placeholder="Gegner hinzufügen" style="width:200px"></div></div>` : ""}
    ${all ? `<div class="scroll"><table class="rows dmgx" id="dmgx" data-rowpin="0"><thead><tr><th></th>${all.gegner.map((g, k) => `<th class="c" data-c="${k + 1}" data-pc="${k + 1}" data-hc="${g.id}">${img(g.id, "sm")}<div>${esc(g.name)}</div>${g.set ? `<div class="hint">${esc(g.set)}</div>` : ""}</th>`).join("")}</tr></thead>
      <tbody>${all.rows.map((m, i) => `<tr data-r="${i}"><th class="nw r" data-pr="${i}" data-c="0" data-hc="${m.id}">${img(m.id, "sm")} ${esc(m.name)}</th>${m.zellen.map((x, k) => !x ? `<td class="c hint" data-c="${k + 1}">–</td>`
        : `<td class="c ${toneOf(x)}" data-c="${k + 1}" ${tipRef(dmgTip({angreifer: gegen ? all.gegner[k].name : m.name, attacke: x.attacke, level: x.level ?? r.level, gen: r.gen}, Object.assign({}, x, {name: gegen ? m.name : x.set != null ? x.name : all.gegner[k].name})) + `<div class="muted">${esc(ko(x))}</div>`)}><b style="color:${ramp(gegen ? 1 - x.max_pct / 100 : x.max_pct / 100)}">${pct(x.max_pct)} %</b><div class="hint">${esc(x.attacke)}</div></td>`).join("")}</tr>`).join("")}</tbody></table></div>` : `<div class="scroll sticky"><table class="rows sort dmg fixed"><colgroup><col style="width:26%"><col style="width:84px"><col style="width:180px"><col style="width:110px"><col style="width:120px"><col></colgroup>
      <thead><tr>${th("Verteidiger")}${thc("Wirkung")}${thc("Schaden", "Balken: kräftig der kleinste Wurf, blass bis zum größten; ein voller Balken ist 100 % der KP")}${thc("in %", "Prozent der KP, kleinster bis größter Wurf")}${thc("KP")}${th("Treffer bis K.O.", "", true)}</tr></thead>
      <tbody>${r.rows.map((x) => { const tone = x.min_pct >= 100 ? "go" : x.max_pct >= 100 ? "warn" : x.max_pct >= 50 ? "mid" : "low";
        return `<tr data-hc="${x.id}"><td class="nw" data-s="${esc(x.name)}">${img(x.id, "sm")} <a href="#pokemon/${x.id}">${esc(x.name)}</a>${x.faehigkeit_vert ? ` <span class="cls" data-tip="Fähigkeit des Verteidigers ändert die Wirkung dieser Attacke (${o.vert === "set" ? "die häufigste seines Sets" : "gerechnet mit seiner ersten Fähigkeit"})">${esc(x.faehigkeit_vert)}</span>` : ""}${x.item_vert ? ` <span class="cls" data-tip="${esc("Item des Verteidigers: " + x.item_vert)}">Item</span>` : ""}${o.vert === "set" ? `<div class="hint cset">${x.set ? esc(x.set) : "kein Set bekannt: ohne Punkte"}</div>` : ""}</td>
        <td class="c" data-s="${x.eff}">${x.eff === 1 ? `<span class="hint">×1</span>` : `<span class="f ${fcls(x.eff)}">×${fl(x.eff)}</span>`}</td>
        <td data-s="${x.max_pct}" ${tipRef(dmgTip(r, x))}><span class="dbar ${tone}"><i class="mx" style="width:${Math.min(100, x.max_pct)}%"></i><i class="mn" style="width:${Math.min(100, x.min_pct)}%"></i></span></td>
        <td class="c num ${tone}" data-s="${x.max_pct}" ${tipRef(dmgTip(r, x))}>${pct(x.min_pct)}–${pct(x.max_pct)} %</td>
        <td class="c num hint" data-s="${x.kp}" ${tipRef(dmgTip(r, x))}>${x.min}–${x.max} / ${x.kp}</td><td class="${cls(x)}">${ko(x)}</td></tr>`; }).join("")}</tbody></table></div>`}`;
  if ($("#dmgx")) crossTable($("#dmgx"), XPIN);     // 0.48.6: Übersicht wie „Gegen Gegner“ markierbar
  $$("[data-cv]", el()).forEach((b) => b.addEventListener("click", () => set("ansicht", b.dataset.cv)));
  if ($("#cfoeq")) autocomplete($("#cfoeq"), (x) => { if (!own.includes(x.id)) store.set(ownKey, [...own, x.id].slice(0, 30)); calcBox(); });
  const set = (k, v) => { o[k] = v; store.set(ck, o); calcBox(); };
  $$("[data-cslot]", el()).forEach((b) => b.addEventListener("click", () => set("slot", +b.dataset.cslot)));
  $("#cmove")?.addEventListener("change", (e) => set("move", +e.target.value));
  $("#cgegen").addEventListener("change", (e) => { if (o.gegen !== "eigene") o.vorher = o.gegen; set("gegen", e.target.value); });
  $("#cvert")?.addEventListener("change", (e) => { o.sets = 1; set("vert", e.target.value); });
  $("#ctera")?.addEventListener("change", (e) => set("tera", e.target.value));
  $("#cfl")?.addEventListener("change", (e) => set("flaeche", e.target.value));
  $("#clv")?.addEventListener("change", (e) => set("level", e.target.value));
  $("#clvv")?.addEventListener("change", (e) => set("lvv", e.target.value));
  $("#ckrit").addEventListener("change", (e) => set("krit", e.target.checked));
  $("#cstufen")?.addEventListener("toggle", (e) => { if (!!o.stufenAuf !== e.target.open) { o.stufenAuf = e.target.open; store.set(ck, o); } });
  $$("[data-stufe]", el()).forEach((s) => s.addEventListener("change", () => {
    const st = {ich: stufenVon(o, "ich"), er: stufenVon(o, "er")};
    st[s.dataset.stufe][+s.dataset.i] = +s.value;
    set("stufen", st);
  }));
  $("#cstufenweg")?.addEventListener("click", () => set("stufen", null));
  $("#cwet")?.addEventListener("change", (e) => set("wetter", e.target.value));
}
async function speedView() {
  const rid = RID, gen = S.meta?.spiele?.find((g) => g.kennung === S.game)?.gen || 9;
  const sp = SP(), o = Object.assign({level: 50, wind: false, schal: false, q: "", team: false}, store.get("speed", {}));
  main.innerHTML = `<div class="box"><div class="bar"><b>Initiative in</b> <select class="gamesel"></select>
      ${sp ? "" : `<label>Level <select id="splv">${[50, 100].map((v) => `<option${v === o.level ? " selected" : ""}>${v}</option>`).join("")}</select></label>`}
      <label data-tip="Verdoppelt die Initiative (vier Runden)"><input type="checkbox" id="spwind"${o.wind ? " checked" : ""}> Rückenwind</label>
      <label data-tip="Wahlschal: Initiative ×1,5"><input type="checkbox" id="spschal"${o.schal ? " checked" : ""}> Wahlschal</label>
      <label><input type="checkbox" id="spteam"${o.team ? " checked" : ""}> nur mein Team</label>
      <input id="spq" type="search" placeholder="Pokémon suchen" value="${esc(o.q)}" class="grow"></div>
      <p class="hint">${LA() ? "Legenden: Arceus rechnet mit Effort Levels statt EVs und DVs. Spalten: Effort Level 0 mit senkendem Wesen, 0 neutral, 10 neutral, 10 mit Wesen (+10 %). Dein Team mit seinen eingetragenen Stufen (Detailseite), sonst Stufe 0." : sp ? "Alle auf Level 50. Spalten: minimal (0 Punkte, senkendes Wesen), neutral (0 Punkte), maximal (32 Punkte), maximal mit Wesen (+10 %)." : gen <= 2 ? "Bis Generation 2: ohne und mit vollen DVs und Stat Exp." : "Spalten: minimal (0 IV, 0 EV, senkendes Wesen), neutral (31 IV, 0 EV), maximal (31 IV, 252 EV), maximal mit Wesen (+10 %)."}
        Dein Team ist hervorgehoben, mit dem Wert aus ${sp ? "Punkten" : "Level, EVs, IVs"} und Wesen, soweit eingetragen (sonst neutral). Unter Bizarroraum gilt die Liste umgekehrt.</p>
      <div id="splist"><p class="hint">Lädt …</p></div></div>`;
  header();
  const d = await api("/api/pokemon?" + qs({spiel: S.game, formen: "relevant", kampf: 1, sort: "init", limit: 2000}));
  if (rid !== RID) return;
  d.rows.forEach((r) => { ROWS[r.id] = Object.assign(ROWS[r.id] || {}, r); });
  const ev = S.team.ids.length ? await api("/api/team/bewerten", {spiel: S.game, ids: S.team.ids, details: S.team.details, kurz: 1}) : {mitglieder: [], plaetze: []};
  if (rid !== RID) return;
  (ev.mitglieder || []).forEach((m) => { ROWS[m.id] = Object.assign(ROWS[m.id] || {}, m); });
  const draw = () => {
    const mult = (o.wind ? 2 : 1) * (o.schal ? 1.5 : 1), lv = sp ? 50 : o.level, q = o.q.trim().toLowerCase();
    SPO = {lv, gen, wind: o.wind, schal: o.schal};
    const mine = S.team.ids.map((id, i) => {
      const r = ROWS[id], det = S.team.details[i] || {}, x = ev.plaetze?.[i] || {};
      if (!r) return null;
      const iv = det.ivs ? det.ivs[5] : (gen <= 2 ? 15 : 31), evv = (sp ? det.sp : det.evs)?.[5] || 0, mlv = sp ? 50 : det.level || lv;
      const nat = x.wesen_mod ? (x.wesen_mod[0] === 5 ? 1.1 : x.wesen_mod[1] === 5 ? 0.9 : 1) : 1;
      const own = (LA() ? laStat(r.werte[5], mlv, det.el?.[5] || 0, nat) : sp ? spStat(r.werte[5], evv, nat) : speedStat(r.werte[5], mlv, iv, evv, nat, gen)) * (x.item === "Wahlschal" && !o.schal ? 1.5 : 1);
      const mults = [x.item === "Wahlschal" && !o.schal ? ["Wahlschal (Item)", 1.5] : null, o.wind ? ["Rückenwind", 2] : null, o.schal ? ["Wahlschal", 1.5] : null].filter(Boolean);
      const tipH = speedTip(`${r.name}, dein Team`, {base: r.werte[5], lv: mlv, gen, iv, ev: evv, nat, el: det.el?.[5] || 0, mults});
      return {r, own: Math.floor(own * (o.wind ? 2 : 1) * (o.schal ? 1.5 : 1)), det, x, slot: i, tipH};
    }).filter(Boolean);
    let rows = d.rows.map((r) => ({r, cols: speedCols(r.werte[5], lv, gen).map((v) => v == null ? null : Math.floor(v * mult))}));
    if (q) rows = rows.filter(({r}) => r.name.toLowerCase().includes(q));
    if (o.team) rows = [];
    const mrow = (m) => `<tr class="mine" data-hc="${m.r.id}"><td>${img(m.r.id)} <a href="#pokemon/${m.r.id}/${m.slot}">${esc(m.r.name)}</a> <span class="hint">dein Team${m.det.level && !sp ? ", Level " + m.det.level : ""}${LA() ? (m.det.el ? ", Effort Level " + m.det.el[5] : ", Effort Level nicht eingetragen (0)") : ""}${m.x.wesen ? ", " + esc(m.x.wesen) : ""}${m.x.item ? ", " + esc(m.x.item) : ""}</span></td>
      <td class="num">${m.r.werte[5]}</td><td class="num" colspan="4" ${tipRef(m.tipH)}><b>${m.own}</b></td></tr>`;
    // Team-Zeilen stehen dort, wo ihr eigener Wert in die Liste fällt
    const out = [], todo = [...mine].sort((a, b) => b.own - a.own);
    rows.forEach(({r, cols}) => {
      const top = cols[3] ?? cols[2];
      while (todo.length && todo[0].own >= top) out.push(mrow(todo.shift()));
      out.push(`<tr data-hc="${r.id}"><td>${img(r.id)} <a href="#pokemon/${r.id}">${esc(r.name)}</a></td><td class="num">${r.werte[5]}</td>${cols.map((v, k) => v == null ? `<td class="num"></td>` : `<td class="num" data-tip-speed="${r.werte[5]}:${k}">${v}</td>`).join("")}</tr>`);
    });
    todo.forEach((m) => out.push(mrow(m)));
    $("#splist").innerHTML = `<div class="scroll"><table class="speed"><thead><tr><th>Pokémon</th><th class="num">Basis</th>${gen <= 2 ? "<th class=\"num\">ohne</th><th></th><th class=\"num\">voll</th><th></th>" : "<th class=\"num\">minimal</th><th class=\"num\">neutral</th><th class=\"num\">maximal</th><th class=\"num\">maximal +</th>"}</tr></thead>
      <tbody>${out.join("") || `<tr><td colspan="6" class="hint">Nichts gefunden.</td></tr>`}</tbody></table></div>`;
  };
  const set = (k, v) => { o[k] = v; store.set("speed", o); draw(); };
  $("#splv")?.addEventListener("change", (e) => set("level", +e.target.value));
  $("#spwind").addEventListener("change", (e) => set("wind", e.target.checked));
  $("#spschal").addEventListener("change", (e) => set("schal", e.target.checked));
  $("#spteam").addEventListener("change", (e) => set("team", e.target.checked));
  $("#spq").addEventListener("input", (e) => set("q", e.target.value));
  draw();
}
const CMPC = new Map();
async function compareView(a, b) {
  const rid = RID;
  const ids = [a, b].map((x) => (x && !isNaN(+x) ? +x : null));
  // Merken und Schnellwahl zeichnen sofort neu: schon geladene Pokémon kommen aus dem Zwischenspeicher
  const ck = (id) => id + "|" + S.game;
  const ds = await Promise.all(ids.map((id) => id == null ? null : CMPC.get(ck(id)) || api(`/api/pokemon/${id}?` + qs({spiel: S.game})).then((d) => { CMPC.set(ck(id), d); return d; }).catch(teil("Pokémon im Vergleich", null))));
  if (rid !== RID) return;
  ds.forEach((d) => { if (d) { ROWS[d.id] = Object.assign(ROWS[d.id] || {}, d); } });
  const [A, B] = ds;
  const go = (x, y) => { location.hash = `vergleich/${x ?? "-"}/${y ?? "-"}`; };
  // Schnellwahl unter dem Vergleich: zuerst die gemerkten (mit „alle entfernen“), darunter die Favoriten, ohne die schon gewählten
  const marked = cmpList(), favs = S.favs.map((f) => f.id).filter((id) => !marked.includes(id));
  const qbtn = (k, id, tip) => `<button class="cq" data-cq="${k}" data-id="${id}" data-hc="${id}" aria-label="${tip}: hierher stellen">${img(id)}</button>`;
  const qrow = (k) => {
    const m = marked.filter((id) => id !== ids[k]), f = favs.filter((id) => id !== ids[k]).slice(0, 12);
    return `<div class="cmppick">${m.length ? `<div class="cqh"><b>Zum Vergleich gemerkt</b>${k === 0 ? `<button class="small" data-act="cmpclear" data-tip="Alle gemerkten Pokémon aus der Merkliste nehmen">alle entfernen</button>` : ""}</div>
        <div class="cmpquick">${m.map((id) => qbtn(k, id, "Gemerkt")).join("")}</div>` : ""}
      ${f.length ? `<div class="cqh"><b>Favoriten</b></div><div class="cmpquick fav">${f.map((id) => qbtn(k, id, "Favorit")).join("")}</div>` : ""}
      ${!m.length && !f.length ? `<p class="hint small">Tipp: Auf der Detailseite „Zum Vergleich merken“ oder Favoriten setzen, dann stehen sie hier zur Wahl.</p>` : ""}</div>`;
  };
  const pick = (d, k) => `<div class="box cmphead cmpsel"><div class="ac"><input type="search" id="cmpq${k}" placeholder="${d ? `statt ${esc(d.name)} ein anderes Pokémon` : "Pokémon suchen"}" aria-label="Pokémon suchen"></div>${qrow(k)}</div>`;
  const head = (d, k) => `<div class="box cmphead">
    ${d ? `<a class="cmpmon" href="#pokemon/${d.id}" data-tip="Zur Detailseite">${img(d.id, "big", true)}<b>${esc(d.name)}</b></a><div>${tchips(d.typen)}</div>
      ${d.im_spiel === false ? `<div class="note warn small">In ${esc(gameName())} nicht enthalten</div>` : ""}
      <span class="cmpradar" data-tip-stats="${d.werte.join(",")}">${radar(d.werte, 200, true)}</span>
      <button class="mark small${cmpMarked(d.id) ? " on" : ""}" data-act="cmpmark" data-id="${d.id}" data-markbtn="cmp">${markLabel("cmp", cmpMarked(d.id))}</button>`
      : `<p class="hint">Noch kein Pokémon gewählt. Suche oder wähle unten eines aus.</p><div class="ac"><input type="search" id="cmpe${k}" placeholder="Pokémon suchen"></div>`}</div>`;
  const better = (x, y) => x > y ? " win" : "";
  const statRows = A && B ? [...STAT.map((n, i) => [n, A.werte[i], B.werte[i], i]), ["Summe", A.summe, B.summe, "summe"]].map(([n, x, y, i]) => {
    const w = (v) => Math.min(100, v / (i === "summe" ? 780 : statMax(i)) * 100);
    const diff = x - y;
    return `<tr><td class="num${better(x, y)}">${x}</td><td><span class="sbar rev"><i style="width:${w(x)}%;background:${i === "summe" ? sumColor(x) : statColor(x)}"></i></span></td>
      <th data-tip="${esc(i === "summe" ? "Summe aller Basiswerte" : STAT[i] + ": Basiswert. Grün ist der höhere; darunter der Unterschied aus Sicht von " + A.name)}">${n}<div class="hint">${diff ? (diff > 0 ? "+" : "") + diff : "gleich"}</div></th>
      <td><span class="sbar"><i style="width:${w(y)}%;background:${i === "summe" ? sumColor(y) : statColor(y)}"></i></span></td><td class="num${better(y, x)}">${y}</td></tr>`;
  }).join("") : "";
  const ts = Object.keys(S.chart || {});
  // Verteidigung: je Angriffstyp der Faktor beider; wer weniger einsteckt, bekommt die Zelle grün hinterlegt und ein ✓
  const fword = (f) => f === 0 ? "keine Wirkung" : f > 2 ? "doppelt schwach" : f > 1 ? "schwach" : f < 0.5 ? "doppelt resistent" : f < 1 ? "resistent" : "neutral";
  const dcell = (d, f, other, t) => `<td class="c${f < other ? " better" : f > other ? " worse" : ""}" data-tip="${esc(`${tname(t)}-Attacken gegen ${d.name}: ×${fl(f)} (${fword(f)})${f < other ? `; steckt weniger ein als ${(d === A ? B : A).name}` : f > other ? `; steckt mehr ein als ${(d === A ? B : A).name}` : ""}`)}">${f === 1 ? `<span class="hint">1</span>` : `<span class="f ${fcls(f)}">${fl(f)}</span>`}${f < other ? ` <span class="ok">✓</span>` : ""}</td>`;
  const defRow = A && B ? ts.map((t) => { const x = A.wirkung[t] ?? 1, y = B.wirkung[t] ?? 1;
    return `<tr data-r="${t}">${dcell(A, x, y, t)}<th class="c" data-tip="${esc(`${tname(t)}-Attacken: links gegen ${A.name}, rechts gegen ${B.name}. Grün = steckt weniger ein, rot = mehr`)}">${tchip(t)}</th>${dcell(B, y, x, t)}</tr>`; }).join("") : "";
  const sum = (d) => { const v = Object.values(d.wirkung); return {s: v.filter((f) => f > 1).length, r: v.filter((f) => f < 1 && f > 0).length, i: v.filter((f) => f === 0).length}; };
  const mv = (d) => new Map([...d.attacken.attacken, ...d.attacken.status].map((m) => [m.id, m]));
  let moves = "";
  if (A && B) {
    const ma = mv(A), mb = mv(B);
    const only = (x, y) => [...x.values()].filter((m) => !y.has(m.id)).sort((p, q) => p.name.localeCompare(q.name, "de"));
    const both = [...ma.values()].filter((m) => mb.has(m.id)).sort((p, q) => p.name.localeCompare(q.name, "de"));
    const list = (xs) => xs.length ? `<div class="cmpmoves">${xs.map((m) => `<span>${tchip(m.typ)} ${esc(m.name)}</span>`).join("")}</div>` : `<p class="hint">keine</p>`;
    moves = `<div class="box"><h2>Attacken im Spiel</h2>
      <details><summary>Nur ${esc(A.name)} <span class="hint">${only(ma, mb).length}</span></summary>${list(only(ma, mb))}</details>
      <details><summary>Beide <span class="hint">${both.length}</span></summary>${list(both)}</details>
      <details><summary>Nur ${esc(B.name)} <span class="hint">${only(mb, ma).length}</span></summary>${list(only(mb, ma))}</details></div>`;
  }
  // Kurz gesagt: wer schneller ist (Level 50, volle Initiative), wer wen mit Eigentyp-Attacken härter trifft
  let fazit = "";
  if (A && B) {
    const gen = S.meta?.spiele?.find((g) => g.kennung === S.game)?.gen || 9;
    const sp = (d) => speedCols(d.werte[5], 50, gen)[2];
    const fac = (t, y) => effMul(y.typen.map((d) => S.chart?.[t]?.[d] ?? 1));
    const best = (x, y) => x.typen.reduce((b, t) => fac(t, y) > fac(b, y) ? t : b, x.typen[0]);
    const ta = best(A, B), tb = best(B, A), ha = fac(ta, B), hb = fac(tb, A), sa = sp(A), sb = sp(B);
    const win = (v, o, low) => (low ? v < o : v > o) ? `<b class="fz-g">${v}</b>` : (low ? v > o : v < o) ? `<b class="fz-r">${v}</b>` : `<b>${v}</b>`;
    const line = (txt, tip) => `<li data-tip="${esc(tip)}">${txt}</li>`;
    fazit = `<div class="box"><h2>Kurz gesagt</h2><ul class="fazit">
      ${line(sa === sb ? `Gleich schnell (${sa} auf Level 50)` : `<b>${esc(sa > sb ? A.name : B.name)}</b> ist schneller: <b class="fz-g">${Math.max(sa, sb)}</b> gegen <b class="fz-r">${Math.min(sa, sb)}</b> auf Level 50`,
        `Initiative auf Level 50 mit ${SP() ? "32 Punkten" : "31 IV und 252 EV"}, neutrales Wesen. Mehr dazu in der Initiative-Liste`)}
      ${line(`${esc(A.name)} trifft ${esc(B.name)} mit ${tchip(ta)} <span class="f ${fcls(1 / (ha || 0.001))}">×${fl(ha)}</span>, umgekehrt ${esc(B.name)} mit ${tchip(tb)} <span class="f ${fcls(1 / (hb || 0.001))}">×${fl(hb)}</span>`,
        "Bester Faktor einer Attacke von einem eigenen Typ (genannt ist der Typ); mit Eigentyp-Bonus kommt noch ×1,5 dazu")}
      ${line(`Physisch oder speziell: ${esc(A.name)} ${A.werte[1] >= A.werte[3] ? "eher physisch" : "eher speziell"}, ${esc(B.name)} ${B.werte[1] >= B.werte[3] ? "eher physisch" : "eher speziell"}`,
        "Aus dem höheren der Werte Angriff und Spezial-Angriff")}
      ${line(`Schwächen: ${esc(A.name)} ${win(sum(A).s, sum(B).s, true)}, ${esc(B.name)} ${win(sum(B).s, sum(A).s, true)}; Resistenzen und Immunitäten: ${win(sum(A).r + sum(A).i, sum(B).r + sum(B).i)} gegen ${win(sum(B).r + sum(B).i, sum(A).r + sum(A).i)}`, "Aus der Typwirkung unten; grün ist besser (weniger Schwächen, mehr Resistenzen)")}
    </ul></div>`;
  }
  const abil = (d) => d.faehigkeiten.length ? d.faehigkeiten.map((x) => `<div><b>${wikiLink(x.name)}</b>${x.versteckt ? " <span class='cls'>versteckt</span>" : ""}<div class="why">${esc(x.text)}</div></div>`).join("") : `<p class="hint">keine</p>`;
  main.innerHTML = `<div class="bar">${backLink()}<h2 style="margin:0">Vergleich</h2><label class="game2">Spiel <select class="gamesel"></select></label>
      ${A || B ? `<button id="cmpswap" data-tip="Seiten tauschen">⇄ tauschen</button>` : ""}</div>
    <div class="cmpgrid">${head(A, 0)}<div class="box cmpmid">${A && B ? `<table class="cmpst">${statRows}</table>` : `<p class="hint">Wähle zwei Pokémon, dann stehen hier die Werte nebeneinander.</p>`}</div>${head(B, 1)}</div>
    <div class="cmpgrid sel">${pick(A, 0)}<div></div>${pick(B, 1)}</div>
    ${fazit}
    ${A && B ? `<div class="cols"><div class="box"><h2 data-tip="So stark treffen Attacken eines Typs; grün = steckt weniger ein">Verteidigung</h2>
        <p class="hint">${esc(A.name)}: ${sum(A).s} Schwächen, ${sum(A).r} Resistenzen, ${sum(A).i} Immunitäten · ${esc(B.name)}: ${sum(B).s}, ${sum(B).r}, ${sum(B).i}</p>
        <table class="cmpdef"><thead><tr><th class="c">${esc(A.name)}</th><th class="c">Angriffstyp</th><th class="c">${esc(B.name)}</th></tr></thead><tbody>${defRow}</tbody></table></div>
      <div class="stack"><div class="box"><h2>Fähigkeiten</h2><div class="cols2"><div><h3>${esc(A.name)}</h3>${abil(A)}</div><div><h3>${esc(B.name)}</h3>${abil(B)}</div></div></div>${moves}</div></div>` : ""}`;
  header();
  autocomplete($("#cmpq0"), (r) => go(r.id, B?.id));
  autocomplete($("#cmpq1"), (r) => go(A?.id, r.id));
  if ($("#cmpe0")) autocomplete($("#cmpe0"), (r) => go(r.id, B?.id));
  if ($("#cmpe1")) autocomplete($("#cmpe1"), (r) => go(A?.id, r.id));
  $("#cmpswap")?.addEventListener("click", () => go(B?.id, A?.id));
  $$("[data-cq]").forEach((b) => b.addEventListener("click", () => { const id = +b.dataset.id; b.dataset.cq === "0" ? go(id, B?.id) : go(A?.id, id); }));
  if (!A) $("#cmpe0")?.focus(); else if (!B) $("#cmpe1")?.focus();
}

/* Alle Typkombinationen (Verteidigung): je Kombination die Wirkung jedes Angriffstyps, dazu Schwächen, 4-fach,
   Resistenzen und Immunitäten zum Sortieren; Filter auf einen enthaltenen Typ */
function combosHtml(ch) {
  const ts = Object.keys(ch), att = store.get("combosSicht", "def") === "att", pick = typePick("combosPick", ts);
  const combos = [];
  ts.forEach((x, i) => { combos.push([x]); ts.slice(i + 1).forEach((y) => combos.push([x, y])); });
  const shown = combos.filter((c) => [...pick].every((t) => c.includes(t)));
  const rows = shown.map((c) => {
    // Verteidiger: Spalte greift an, Faktoren multiplizieren sich. Angreifer: Spalte verteidigt, es zählt der bessere Eigentyp
    const fs = ts.map((t) => att ? Math.max(...c.map((a) => ch[a]?.[t] ?? 1)) : effMul(c.map((d) => ch[t]?.[d] ?? 1)));
    const cnt = att ? attCnt(fs) : defCnt(fs);
    // als Verteidiger ist ½ gut (grün), als Angreifer ist 2 gut: dann Farben umdrehen
    return `<tr data-r="${c.join(",")}"><th class="r" data-pr="${c.join(",")}" data-s="${esc(c.map(tname).join(" "))}">${tchips(c)}</th>
      ${fs.map((f, j) => `<td class="c" data-c="${j + 1}" data-s="${f}">${f === 1 ? "" : `<span class="f ${att && f ? fcls(1 / f) : fcls(f)}">${fl(f)}</span>`}</td>`).join("")}
      ${cntCells(att ? ATTC : DEFC, cnt, ts.length + 1)}</tr>`;
  }).join("");
  const heads = (att ? ATTC : DEFC).map(([n, tip]) => thc(n, tip)).join("");
  return `<details class="box combos"${store.get("combosOpen", false) ? " open" : ""}><summary><h2 style="display:inline">Alle Typkombinationen</h2> <span class="hint">${shown.length} von ${combos.length} Kombinationen</span></summary>
    <div class="bar"><label data-tip="Verteidiger: so viel steckt ein Pokémon mit diesen Typen ein. Angreifer: so gut treffen Attacken seiner beiden Eigentypen zusammen">Sicht
        <select id="cbsicht"><option value="def"${att ? "" : " selected"}>als Verteidiger</option><option value="att"${att ? " selected" : ""}>als Angreifer</option></select></label>
      <span class="hint">${att ? "Spalte: verteidigender Typ, es zählt der bessere der beiden Eigentypen (wie die Typtabelle oben, nur je Kombination)." : "Spalte: angreifender Typ, so stark trifft er ein Pokémon mit diesen Typen."}
        Klick auf eine Überschrift sortiert, das Zeichen davor markiert die Spalte; Klick auf die Typen markiert die Zeile. Zählung rechts: grün hilft, rot schadet.</span></div>
    ${typeFilter("combosPick", ts, pick, "Typen wählen: nur Kombinationen, die alle gewählten Typen enthalten")}
    <div class="scroll sticky"><table class="chart sort cbt"><thead><tr>${th("Typen")}
      ${ts.map((t) => `<th class="v c" data-sort><span>${tchip(t)}</span></th>`).join("")}${heads}</tr></thead><tbody>${rows}</tbody></table></div></details>`;
}

