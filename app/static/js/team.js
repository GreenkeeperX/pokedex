/* Pokédex-Oberfläche, Teil 5 von 10: Team, Gegner, Nuzlocke, Attacken.
   Die Teile lädt index.html der Reihe nach; sie teilen sich die globalen Namen (docs/oberflaeche.md). */
"use strict";
/* ------------------------------------------------------------------ Team */
function autocomplete(el, onPick) {
  const box = el.closest(".ac");
  const menu = document.createElement("div");
  menu.className = "menu";
  menu.hidden = true;
  box.appendChild(menu);
  let timer, rows = [];
  el.addEventListener("input", () => {
    clearTimeout(timer);
    timer = setTimeout(async () => {
      const q = el.value.trim();
      if (!q) { menu.hidden = true; return; }
      rows = (await api("/api/pokemon?" + qs({q, spiel: S.game, formen: "relevant", kampf: 1, limit: 12}))).rows;
      rows.forEach((r) => { ROWS[r.id] = r; });
      menu.innerHTML = rows.map((r, i) => `<button data-i="${i}" data-id="${r.id}" draggable="true" title="Klicken oder ziehen">${img(r.id)}${esc(r.name)} ${tchips(r.typen)}</button>`).join("") || `<div class="hint" style="padding:6px">Nichts gefunden</div>`;
      menu.hidden = false;
    }, 150);
  });
  menu.addEventListener("click", (e) => {
    const b = e.target.closest("button[data-i]");
    if (!b) return;
    e.stopPropagation();
    menu.hidden = true;
    el.value = "";
    onPick(rows[+b.dataset.i]);
  });
  el.addEventListener("keydown", (e) => { if (e.key === "Enter" && rows[0] && !menu.hidden) { menu.hidden = true; el.value = ""; onPick(rows[0]); } });
  document.addEventListener("click", (e) => { if (!box.contains(e.target)) menu.hidden = true; });
}
let TEAMS = [];
const TSORT = {nr: ["Nummer", (r) => (r.dex || 0) * 10000 + (r.nr ?? r.art)], level: ["Level", (r, d) => -(d.level || 0)], summe: ["Basiswerte", (r) => -r.summe],
  kp: ["KP", (r) => -r.werte[0]], ang: ["Angriff", (r) => -r.werte[1]], vert: ["Verteidigung", (r) => -r.werte[2]],
  spa: ["Sp.-Angriff", (r) => -r.werte[3]], spv: ["Sp.-Verteidigung", (r) => -r.werte[4]], init: ["Initiative", (r) => -r.werte[5]]};
function sortTeam(k) {
  const t = S.team, f = TSORT[k]?.[1];
  if (!f) return;
  const order = t.ids.map((id, i) => i).sort((a, b) => {
    const ra = ROWS[t.ids[a]], rb = ROWS[t.ids[b]];
    return ra && rb ? f(ra, t.details[a] || {}) - f(rb, t.details[b] || {}) || a - b : a - b;
  });
  t.ids = order.map((i) => t.ids[i]);
  t.details = order.map((i) => t.details[i]);
  S.tsort = k;
  teamChanged();
}
function teamNote() {
  const el = $("#tnote");
  if (!el) return;
  const w = mismatch(), t = S.team;
  el.innerHTML = w.map((x) => `<div class="note warn">${esc(x)}${t.spiel && t.spiel !== S.game && x.startsWith("Dieses Team") ? ` <button class="small" data-act="tgame">Zu ${esc(gameName(t.spiel))} wechseln</button>` : ""}</div>`).join("");
}
function teamBar() {
  const el = $("#tbar"), t = S.team;
  if (!el) return;
  el.innerHTML = `<button data-act="tnew">Neues Team</button>
    ${t.tid ? `<button class="${t.dirty ? "primary" : ""}" data-act="tsave"${t.dirty ? "" : " disabled"}>Speichern</button>${t.dirty ? `<button data-act="tundo">Verwerfen</button>` : ""}
      <button data-act="tsaveas">Speichern unter …</button><button data-act="trename">Umbenennen</button><button class="dangerline" data-act="tdel" data-tip="Gespeichertes Team löschen (mit Rückfrage)">Löschen</button>`
      : `<button class="primary" data-act="tsaveas">Speichern</button>`}
    <button data-act="tclear">Leeren</button>
    <span class="hint">${t.tid ? (t.dirty ? "Geändert, noch nicht gespeichert: die Änderungen bleiben im Browser, bis du speicherst oder verwirfst." : "Gespeichert.") : "Ein gespeichertes Team behält Level und Attacken je Platz."}</span>`;
  const o = $("#saved option");
  if (o && t.tid) o.textContent = `${t.name}${t.dirty ? " (geändert)" : ""}`;
}
function favBox() {
  const el = $("#favs");
  if (!el) return;
  $("#favn").textContent = S.favs.length ? `(${S.favs.length})` : "";
  el.innerHTML = S.favs.length ? `<div class="list favlist">${S.favs.map((r) => monCard(r)).join("")}</div>`
    : `<p class="hint">Markiere Pokémon mit dem Stern (in der Liste oder auf der Detailseite) oder ziehe sie hierher. Sie stehen dann hier und beim Klick auf einen leeren Platz bereit.</p>`;
}
/* Kampfspiel: das Pokémon liegt in HOME und ist im Spiel noch nicht markiert */
const HOMECHIP = `<span class="cls" data-tip="In Pokémon HOME gefangen und hier spielbar, aber noch nicht hierher geholt. Ob HOME genau diese Form zulässt, zeigt erst HOME">in HOME</span> `;
/* Gefangene: Empfehlungen daraus (bessere Alternative jetzt, langfristig mehr Potential nach der Entwicklung) */
async function caughtBox() {
  const el = $("#gef");
  if (!el) return;
  const rid = RID, t = S.team;
  if (!S.caught.size && !BATTLE()) {
    el.innerHTML = `<p class="hint">Markiere gefangene Pokémon mit dem Pokéball (in der Liste, auf der Detailseite oder hierher ziehen). Dann zeigt sich hier, wer dein Team jetzt verbessern würde und wer nach der Entwicklung.</p>`;
    return;
  }
  const r = await api("/api/team/gefangen", {spiel: S.game, ids: t.ids, details: t.details, gewichte: weights()});
  if (rid !== RID || !$("#gef")) return;
  if (!r.gefangen && !r.aus_home) {        // Kampfspiel: auch was in HOME liegt und hier spielbar ist, zählt (0.99.111)
    el.innerHTML = `<p class="hint">Markiere, was du in ${esc(gameName())} hast, mit dem Pokéball, oder in den HOME-Boxen, was in Pokémon HOME liegt. Dann zeigt sich hier, wer dein Team verbessern würde.</p>`;
    return;
  }
  [...r.alternativen, ...r.potential].forEach((x) => { ROWS[x.id] = Object.assign(ROWS[x.id] || {}, x); if (x.wird) ROWS[x.wird.id] = Object.assign(ROWS[x.wird.id] || {}, x.wird); });
  const where = (x) => x.slot === null || x.slot === undefined ? "auf einen freien Platz" : `statt ${esc(x.statt)} <span class="nw">(Platz ${x.slot + 1})</span>`;
  const line = (x, extra = x.aus_home ? HOMECHIP : "") => `<div class="imp diff" data-id="${x.id}" data-hc="${x.id}" draggable="true"><a href="#pokemon/${x.id}">${img(x.id)}</a><div class="grow"><b>${esc(x.name)}</b> ${favStar(x.id)}<button class="favstar teamck" data-act="${x.slot === null || x.slot === undefined ? "teamadd" : "altpick"}" data-id="${x.id}" data-slot="${x.slot ?? ""}"
      data-tip="${x.slot === null || x.slot === undefined ? "Ins Team (auf einen freien Platz)" : `Ins Team: fragt, wen es ersetzt (empfohlen: ${esc(x.statt)})`}">${icon("team")}</button><div class="tl">${tchips(x.typen)}</div>
    <div class="why">${extra}<b class="plus">+${x.plus}</b> Teamwertung ${where(x)}</div></div></div>`;   // 0.49: Häkchen hinter dem Stern statt „Tauschen“
  el.innerHTML = `<p class="hint">${r.gefangen} gefangen in ${esc(gameName())}${r.aus_home ? `, dazu ${r.aus_home} aus Pokémon HOME, die hier spielbar ${r.aus_home === 1 ? "ist" : "sind"}` : ""}.</p>
    <div class="fsec"><h3 data-fold="talt" data-tip="Ein Tausch mit einem Mitglied (oder ein freier Platz) hebt die Teamwertung jetzt">Bessere Alternative</h3>
    ${r.alternativen.map((x) => line(x)).join("") || `<p class="hint">Nichts aus deiner Sammlung hebt das Team im Moment.</p>`}</div>
    <div class="fsec"><h3 data-fold="tpot" data-tip="Noch nicht voll entwickelt (gefangen oder schon im Team): die Endstufe würde das Team deutlich mehr heben als das Pokémon heute. Je Endstufe zählt die weiteste Stufe, die du hast">Langfristig mehr Potential</h3>
    ${r.potential.map((x) => `<div class="imp diff" data-id="${x.id}" data-hc="${x.id}" draggable="true"><a href="#pokemon/${x.id}">${img(x.id)}</a><span class="arrow">→</span><a href="#pokemon/${x.wird.id}" data-hc="${x.wird.id}">${img(x.wird.id)}</a>
      <div class="grow"><b>${esc(x.name)}</b> → <b>${esc(x.wird.name)}</b> ${favStar(x.wird.id)}<div class="tl">${tchips(x.wird.typen)}</div><div class="why">als ${esc(x.wird.name)}: <b class="plus">+${x.plus}</b> Teamwertung
        ${x.im_team ? `auf seinem Platz (${x.slot + 1}), ${esc(x.name)} steht schon im Team` : where(x)}</div></div></div>`).join("")
      || `<p class="hint">Nichts aus deiner Sammlung, das entwickelt deutlich mehr bringt.</p>`}</div>
    <p class="hint">„Bestes Team suchen“ mit „nur aus deiner Sammlung“ im Filter baut ein Team nur aus Pokémon, die du als gefangen markiert hast${BATTLE() ? ", hier oder in Pokémon HOME" : ""}.</p>`;
}
async function teamView() {
  if (PROFIL().ligen) return goTeamView();
  if (PROFIL().dorf) return dorfView();          // 0.99.43: Pokopia: das Dorf mit den Habitaten (pokopia.js)
  const rid = RID;
  const t = S.team, w = weights();
  main.innerHTML = `
    <div class="box"><div class="bar"><b>Teams in</b> <select class="gamesel"></select>
      <select id="saved"><option value="">${t.tid ? "– anderes Team laden –" : "Aktuelles Team (nicht gespeichert)"}</option></select>
      <span id="tbar" class="bar" style="margin:0"></span>
      <label class="hint">Sortieren <select id="tsort"><option value="">eigene Reihenfolge</option>${Object.entries(TSORT).map(([k, [n]]) => `<option value="${k}"${S.tsort === k ? " selected" : ""}>${n}</option>`).join("")}</select></label>
      ${klappSymbole("main [data-fold], main details.box, #sdbox, main details.favd", {auf: "Alle Kästen aufklappen", zu: "Alle Kästen zuklappen"})}</div>
      <div id="tnote"></div>
      <div class="bar"><div class="ac grow"><input id="add" type="search" placeholder="Pokémon hinzufügen: Name oder Nummer" style="width:100%"></div>
        <a class="btn" href="#initiative" data-tip="Wer ist schneller: alle Pokémon des Spiels nach Initiative, mit deinem Team">Initiative-Liste</a></div>
      <div class="tslots" id="slots"><p class="hint">Lädt …</p></div>
      <details class="sdbox" id="sdbox"><summary>Team als Text <span class="hint" data-tip="Das übliche Format, um Teams weiterzugeben: Pokémon Showdown (Kampf-Simulator im Browser), PokePaste-Links, Smogon und Foren lesen es">zum Weitergeben oder Einlesen, im Format von Pokémon Showdown</span>
          <button class="small" data-act="sdcopy2" data-tip="Das aktuelle Team als Text in die Zwischenablage, etwa für Showdown, PokePaste oder eine Nachricht">Team kopieren</button></summary>
        <p class="hint">Pokémon Showdown ist der bekannte Kampf-Simulator im Browser. Sein Textformat ist der übliche Weg, Teams weiterzugeben:
          Smogon-Analysen, PokePaste-Links und Foren nutzen es, und Showdown liest es über „Import/Export“ ein. Hier holst du ein Team aus so einem Text
          (Pokémon, Item, Fähigkeit, Wesen, ${SP() ? "Punkte" : "EVs/IVs"}, Attacken; englisch oder deutsch) oder gibst deins als Text weiter.${SP() ? " Die Punkte aus Champions stehen im Text in der Zeile „EVs:“, höchstens 32 je Wert und 66 zusammen; EVs aus anderen Spielen werden umgerechnet." : ""}</p>
        <textarea id="sdtext" rows="12" spellcheck="false" placeholder="Garchomp @ Choice Scarf&#10;Ability: Rough Skin&#10;EVs: ${SP() ? "2 HP / 32 Atk / 32 Spe" : "252 Atk / 4 SpD / 252 Spe"}&#10;Jolly Nature&#10;- Earthquake"></textarea>
        <div class="bar"><button data-act="sdexp" data-tip="Das aktuelle Team als Text">Aus dem Team</button>
          <button class="primary" data-act="sdimp" data-tip="Ersetzt das aktuelle Team">Als Team übernehmen</button>
          <button data-act="sdcopy">Kopieren</button><span id="sdnote" class="hint"></span></div></details>
      <details class="favd dropmark" data-drop="fav" open><summary>${icon("fav")} Favoriten in ${esc(gameName())} <span id="favn"></span> <span class="hint">zum schnellen Tauschen auf einen Platz ziehen; hierher ziehen macht zum Favoriten</span></summary><div id="favs"></div></details></div>
    ${LA() && S.team.ids.length ? `<details class="box" id="elteam"${store.get("elTeamOpen", S.team.details.some((d) => d?.el)) ? " open" : ""}><summary><h2 style="display:inline">Effort Levels</h2>
        <span class="hint">Stand und Ziel je Mitglied, was dem Team fehlt</span></summary><div id="eltbody"><p class="hint">Lädt …</p></div></details>` : ""}
    <details class="box" id="findbox"${store.get("findOpen", true) ? " open" : ""}><summary><h2 style="display:inline">Passende Pokémon finden</h2>
      <span class="hint">bestes Team suchen, Vorschläge für den nächsten Platz</span></summary>
      <div class="cols"><div><h3>Ziel</h3>
        <div class="bar"><select id="preset">${Object.entries(PRESET_DE).map(([k, n]) => `<option value="${k}"${k === S.preset && !S.weights ? " selected" : ""}>${n}</option>`).join("")}
          <option value=""${S.weights ? " selected" : ""}>Eigene Gewichte</option></select>
          <label><input type="checkbox" id="tleg"${S.tleg ? " checked" : ""}> ohne Legendäre und Mysteriöse</label></div>
        <div class="weights">${Object.entries(CRIT).map(([k, n]) => `<span data-tip="${esc(CRIT_TIP[k])}">${n}</span><input type="range" min="0" max="10" step="1" data-w="${k}" value="${w[k]}"><span class="num">${w[k]}</span>`).join("")}</div>
        <div class="bar" style="margin-top:8px"><button class="primary" data-act="opt">Bestes Team suchen</button>
          <label data-tip="Wie „nur aus deiner Sammlung“ im Filter rechts${BATTLE() ? ". Zählt auch, was in Pokémon HOME gefangen und hier spielbar ist" : ""}"><input type="checkbox" id="tgef"${S.tfilter.nur === "gef" ? " checked" : ""}> nur aus deiner Sammlung</label>
          <span class="hint">Festgesetzte (📌) bleiben, der Rest wird aus den gefilterten Pokémon gefüllt.</span></div>
        <div id="opt"></div></div>
        <div><h3>Filter für Vorschläge und Suche</h3>${filterBar(S.tfilter, "tf", {sort: false})}</div></div>
      <h3>Vorschläge für den nächsten Platz</h3><div id="sug" class="sugs"><p class="hint">Mit mindestens einem Mitglied.</p></div>
    </details>
    <div class="cols tcols">
      <div class="box"><h2 data-fold="tev">Bewertung</h2><div id="ev"><p class="hint">Lädt …</p></div></div>
      <div class="box"><h2 data-fold="timp">Verbesserungen</h2><div id="imp"></div></div>
      <div class="box dropmark" data-drop="gef"><h2 data-fold="tgef">${icon("ball")} Aus deiner Sammlung</h2><div id="gef"><p class="hint">Lädt …</p></div></div>
    </div>
    <div class="box"><h2 data-fold="tmu">Gegen Gegner</h2>
      <div class="bar"><div class="ac grow"><input id="foe" type="search" placeholder="Gegner hinzufügen (bis zu 6, etwa die Pokémon eines Arenaleiters)" style="width:100%"></div>
        <button data-act="foeclear" id="foeclr"${S.foes.length ? "" : " hidden"}>Gegner leeren</button></div>
      <div id="trpick"></div>
      <div id="mu"><p class="hint">Wähle Gegner: das Tool zeigt, wer aus deinem Team gegen wen im Vorteil ist.</p></div>
      ${!BATTLE() && GEN() >= 3 ? `<details class="sub" id="calcbox"${store.get("calcOpen", false) ? " open" : ""}><summary><h3 style="margin:0">Schadensrechner</h3>
        <span class="hint">wie viel eine Attacke deines Teams den Gegnern abzieht</span></summary><div id="calc"><p class="hint">Lädt …</p></div></details>` : ""}</div>`;
  header();
  teamBar();
  favBox();
  teamNote();
  autocomplete($("#add"), (r) => addToTeam(r.id));
  $("#sdbox").open = store.get("sdOpen", false);
  $("#sdbox").addEventListener("toggle", (e) => { store.set("sdOpen", e.target.open); if (e.target.open && !$("#sdtext").value.trim()) sdExport(); });
  if ($("#sdbox").open) sdExport();
  autocomplete($("#foe"), (r) => { if (S.foes.length < 6 && !S.foes.includes(r.id)) { S.foes.push(r.id); store.set("foes", S.foes); } matchup(); });
  bindFilter(S.tfilter, "tf", () => teamRefresh(), () => store.set("tfilter", S.tfilter));
  $("#tleg").addEventListener("change", (e) => { S.tleg = e.target.checked; store.set("tleg", S.tleg); teamRefresh(); });
  $("#tsort").addEventListener("change", (e) => { if (e.target.value) sortTeam(e.target.value); else S.tsort = ""; });
  $("#tgef").addEventListener("change", (e) => { S.tfilter.nur = e.target.checked ? "gef" : ""; store.set("tfilter", S.tfilter); teamView(); });
  $("#saved").addEventListener("change", async (e) => {
    const tt = TEAMS.find((x) => x.id === +e.target.value);
    if (!tt) return;
    if (S.team.dirty && !await ask(S.team.name ? `„${S.team.name}“ hat ungespeicherte Änderungen.` : "Das Team hat ungespeicherte Änderungen.", `Verwerfen und „${tt.name}“ laden?`, "Verwerfen und laden")) { e.target.value = ""; return; }
    loadTeam(tt);
  });
  $("#preset").addEventListener("change", (e) => {
    if (e.target.value) { S.preset = e.target.value; S.weights = null; store.set("preset", S.preset); store.set("weights", null); }
    else S.weights = {...weights()};
    saveTeam();
    teamView();
  });
  $$("[data-w]").forEach((el) => el.addEventListener("change", () => {
    S.weights = {...weights(), [el.dataset.w]: +el.value};
    store.set("weights", S.weights);
    el.nextElementSibling.textContent = el.value;
    $("#preset").value = "";
    saveTeam();
    teamRefresh();
  }));
  // Gespeicherte Teams und Bewertung zugleich laden
  const teamsP = api("/api/teams").then((xs) => {
    TEAMS = xs;
    if (rid !== RID || !$("#saved")) return;
    const here = xs.filter((x) => x.spiel === S.game && x.id !== S.team.tid), other = xs.filter((x) => x.spiel !== S.game && x.id !== S.team.tid);
    $("#saved").insertAdjacentHTML("beforeend", here.map((x) => `<option value="${x.id}">${esc(x.name)} (${x.mitglieder.length})</option>`).join("")
      + (other.length ? `<optgroup label="Andere Spiele">${other.map((x) => `<option value="${x.id}">${esc(x.name)} · ${esc(gameName(x.spiel))}</option>`).join("")}</optgroup>` : ""));
    if (S.team.tid) $("#saved option").textContent = `${S.team.name}${S.team.dirty ? " (geändert)" : ""}`;
  });
  await Promise.all([teamsP, teamRefresh()]);
  if (S.foes.length) matchup();
  trainerPick();
  const cb = $("#calcbox");
  if (cb) { cb.addEventListener("toggle", () => { store.set("calcOpen", cb.open); if (cb.open) calcBox(); }); if (cb.open) calcBox(); }
  $("#findbox")?.addEventListener("toggle", (e) => store.set("findOpen", e.target.open));
  if ($("#elteam")) { $("#elteam").addEventListener("toggle", (e) => store.set("elTeamOpen", e.target.open)); elTeam(); }
}
function loadTeam(tt) {
  S.team = normTeam({ids: tt.mitglieder, fest: tt.fest, tid: tt.id, name: tt.name, spiel: tt.spiel, details: tt.details});
  if (Object.keys(tt.gewichte || {}).length) { S.weights = tt.gewichte; store.set("weights", S.weights); }
  store.set("team", S.team);
  if (tt.spiel && tt.spiel !== S.game) setGame(tt.spiel); else teamView();
}
async function teamRefresh() {
  const t = S.team, rid = RID;
  const ev = await api("/api/team/bewerten", {spiel: S.game, ids: t.ids, gewichte: weights(), details: t.details});
  if (rid !== RID || !$("#slots")) return;
  (ev.mitglieder || []).forEach((m) => { ROWS[m.id] = Object.assign(ROWS[m.id] || {}, m); });
  Object.entries(ev.attacken || {}).forEach(([k, m]) => { MOVES[k] = Object.assign(MOVES[k] || {}, m, {id: +k}); });
  CHECK = {key: "", nicht: ev.nicht_im_spiel || [], fremd: ev.fremde_attacken || {}};
  teamNote();
  teamBar();
  const bad = new Set(CHECK.nicht);
  $("#slots").innerHTML = [0, 1, 2, 3, 4, 5].map((i) => {
    const id = t.ids[i], m = ROWS[id];
    if (!id || !m) return `<div class="tslot empty" data-slot="${i}" data-act="pick" data-tip="Klicken: aus den Favoriten wählen">Platz ${i + 1}<br><span class="hint">hierher ziehen, oben suchen<br>oder klicken für die Favoriten</span></div>`;
    const fixed = t.fest.includes(id), det = t.details[i] || {};
    return `<div class="tslot${fixed ? " fixed" : ""}${bad.has(i) ? " warn" : ""}" data-slot="${i}" draggable="true" data-id="${id}" data-hc="${id}">
      <span class="grip" data-tip="Ziehen zum Umsortieren">⋮⋮</span>
      ${favStar(id)}
      <button class="small fixbtn${fixed ? " on" : ""}" data-act="pin" data-id="${id}" data-tip="Für die Teamsuche festsetzen">📌</button>
      <button class="small swap" data-act="pick" data-slot="${i}" data-tip="Gegen einen Favoriten tauschen">⇄</button>
      <button class="small x" data-act="teamdel" data-slot="${i}" data-tip="Entfernen">✕</button>
      <a href="#pokemon/${id}/${i}" draggable="false">${img(id, "mid", true)}<br><b>${esc(m.name)}</b></a>
      ${bad.has(i) ? `<div class="note warn small">Nicht in ${esc(gameName())}</div>` : ""}
      <div>${tchips(m.typen)}</div><div class="hint">${det.level ? "Level " + det.level + " · " : ""}Basiswerte <b style="color:${sumColor(m.summe)}">${m.summe}</b></div>
      ${slotExtra(ev.plaetze?.[i])}
      <div class="mvs">${(det.attacken || []).map((x) => MOVES[x] ? (CHECK.fremd?.[i] || []).includes(x)
        ? `<span class="mv off" data-tip="${esc(`Nicht in der Lernliste von ${gameName()}`)}">${tchip(MOVES[x].typ)} ${esc(MOVES[x].name)} <b class="wbadge">!</b></span>`
        : `<span class="mv">${tchip(MOVES[x].typ)} ${esc(MOVES[x].name)}</span>` : "").join("") || `<a class="hint" href="#pokemon/${id}/${i}">Attacken wählen</a>`}</div></div>`;
  }).join("");
  dock();
  t.ids.forEach((x, i) => fillStandard(i));
  caughtBox();
  if (!t.ids.length) { $("#ev").innerHTML = `<p class="hint">Füge Pokémon hinzu.</p>`; $("#sug").innerHTML = ""; $("#imp").innerHTML = ""; return; }
  const ms = ev.mitglieder;
  $("#ev").innerHTML = `<div class="score" data-tip="Gewichteter Schnitt der Kriterien (Gewichte unter „Ziel“)">${ev.wertung}<span class="hint"> / 100</span></div>
    <div class="crit">${Object.entries(CRIT).map(([k, n]) => `<span data-tip="${esc(CRIT_TIP[k])}">${n}</span><span class="sbar"><i style="width:${ev.kriterien[k] * 100}%"></i></span><span class="num">${Math.round(ev.kriterien[k] * 100)}</span>`).join("")}</div>
    ${ev.offen.length ? `<div class="note stop">Offene Schwächen (mehr Mitglieder schwach als resistent): ${tchips(ev.offen)}</div>` : `<div class="note go">Keine offene Schwäche.</div>`}
    ${ev.vierfach.length ? `<div class="note warn">4-fach-Schwächen: ${ev.vierfach.map(([a, n]) => `${esc(n)} gegen ${tchip(a)}`).join(", ")}</div>` : ""}
    ${ev.nicht_abgedeckt.length ? `<p class="hint">Nicht sehr effektiv getroffen (mit den gewählten Attacken, sonst Eigentypen): ${tchips(ev.nicht_abgedeckt)}</p>` : ""}
    ${(ev.tera || []).length ? `<div class="note tera" data-tip="Nur Verteidigung: der Tera-Typ ersetzt beim Terakristallisieren die eigenen Typen. Wählen auf der Detailseite.">${ev.tera.map((x) => `<div><b>${esc(x.name)}</b> mit Tera ${tchip(x.tera)}${x.eigentyp ? ` <span class="muted">(Eigentyp, stärkere Attacken)</span>` : ""}: ${x.weg.length ? `nimmt Schwächen gegen ${tchips(x.weg)}` : "nimmt keine Schwäche"}${x.neu.length ? `, neu schwach gegen ${tchips(x.neu)}` : ""}</div>`).join("")}</div>` : ""}
    <p class="hint">${ev.physisch} physisch, ${ev.speziell} speziell · schnell: ${esc(ev.schnell.join(", ") || "keiner")}</p>
    <details><summary>Typwirkung je Mitglied</summary><div class="scroll"><table class="matrix" id="matrix"><tr><th></th>${ms.map((m, i) => `<th data-hc="${m.id}" data-c="${i + 1}" data-pc="${i + 1}">${img(m.id)}</th>`).join("")}</tr>
      ${Object.keys(S.types).filter((a) => ev.matrix[ms[0].id]?.[a] !== undefined).map((a) => `<tr data-r="${a}"><th class="r" data-pr="${a}">${tchip(a)}</th>${ms.map((m, i) => { const f = ev.matrix[m.id][a]; return `<td data-c="${i + 1}" data-tip="${esc(`${tname(a)} gegen ${m.name}: ×${fl(f)}`)}"><span class="f ${fcls(f)}">${f === 1 ? "" : fl(f)}</span></td>`; }).join("")}</tr>`).join("")}</table></div>
      <p class="hint">Zeile: angreifender Typ, Spalte: Mitglied. Klick hält Zeile oder Spalte fest.</p></details>`;
  crossTable($("#matrix"), MPIN, null, false);      // 0.49: ohne Markier-Zeichen, Klick auf Kopf oder Zelle genügt
  $("#ev details").open = store.get("matrixOpen", false);
  $("#ev details").addEventListener("toggle", (e) => store.set("matrixOpen", e.target.open));
  // Wo ein Vorschlag vom Team abweicht, ist die Zeile dezent hinterlegt; „passt so“ bleibt blass
  $("#imp").innerHTML = (ev.verbesserungen || []).length ? ev.verbesserungen.map((v) => { const diff = v.hinweise.length || v.besser.length;
    const cur = (t.details[v.slot]?.attacken || []).map((x) => MOVES[x]).filter(Boolean);
    return `<div class="imp${diff ? " diff" : " same"}" data-hc="${v.id}" data-slot="${v.slot}"><a href="#pokemon/${v.id}/${v.slot}">${img(v.id)}</a><div><b>${esc(v.name)}</b> <span class="muted">Platz ${v.slot + 1}</span>
      ${v.hinweise.map((h) => `<div class="why">${esc(h)}</div>`).join("")}
      ${v.besser.length ? `<div class="why">Statt <b class="old">${esc(v.schwaechste)}</b> besser:</div><div class="alts">${v.besser.map((b) => `<span class="new">${tchip(b.typ)} <b>${esc(b.name)}</b> <span class="muted">Wertung ${b.wertung}</span></span>`).join("")}</div>
        <div class="why">Jetzt: ${cur.map((m) => `${esc(m.name)}`).join(", ")}</div>` : ""}
      ${!diff ? `<div class="why">Passt so.</div>` : ""}</div></div>`; }).join("")
    : `<p class="hint">Lege Level und Attacken in der Detailansicht eines Mitglieds fest (Klick auf das Bild), dann zeigt sich hier, was besser ginge.</p>`;
  if (t.ids.length < 6) {
    $("#sug").innerHTML = `<p class="hint">Rechnet …</p>`;
    const sg = await api("/api/team/vorschlag", {spiel: S.game, ids: t.ids, gewichte: weights(), details: t.details, filter: {...filterQuery(S.tfilter), ohne_leg: S.tleg || S.tfilter.ohne_leg ? 1 : ""}});
    if (rid !== RID || !$("#sug")) return;
    sg.rows.forEach((r) => { ROWS[r.id] = Object.assign(ROWS[r.id] || {}, r); });
    const already = sg.schon_im_team ? `<p class="hint">${sg.schon_im_team} passende ${sg.schon_im_team === 1 ? "Form gehört" : "Formen gehören"} zu Arten, die schon im Team sind, und fehlen deshalb hier. Doppelt aufnehmen geht trotzdem: über „+“ in der Liste oder die Suche oben.</p>` : "";
    $("#sug").innerHTML = (sg.rows.map((r) => `<div class="sugg" draggable="true" data-id="${r.id}">${monCard(r)}<div class="why">${r.aus_home ? HOMECHIP : ""}<b>${r.plus < 0 ? "−" + -r.plus : "+" + r.plus}</b> · ${esc(r.gruende.join(" · "))}</div></div>`).join("") || `<p class="hint">Keine Vorschläge mit diesen Filtern.</p>`) + already;
  } else $("#sug").innerHTML = `<p class="hint">Das Team ist voll. Entferne ein Mitglied, um Vorschläge zu sehen, oder nutze „Bestes Team suchen“.</p>`;
}
async function optimize() {
  $("#opt").innerHTML = `<p class="hint">Sucht … (einige Sekunden)</p>`;
  const r = await api("/api/team/optimieren", {spiel: S.game, fest: S.team.fest, gewichte: weights(), filter: {...filterQuery(S.tfilter), ohne_leg: S.tleg || S.tfilter.ohne_leg ? 1 : ""}});
  r.teams.forEach((t) => t.mitglieder.forEach((m) => { ROWS[m.id] = Object.assign(ROWS[m.id] || {}, m); }));
  // Mitglieder, die nicht im aktuellen Team sind, dezent markiert
  const now = new Set(S.team.ids);
  $("#opt").innerHTML = `<p class="hint">Aus ${r.pool} Pokémon (Filter rechts${S.tfilter.nur === "gef" ? `, nur aus deiner Sammlung${BATTLE() ? " hier und in HOME" : ""}` : ""}) in ${esc(gameName())}. Hinterlegt: nicht in deinem Team.</p>` + r.teams.map((t, i) => `<div class="optt">
    <div class="bar"><b class="score-s">${t.wertung}</b><span class="grow">${t.mitglieder.map((m) => `<a href="#pokemon/${m.id}" data-hc="${m.id}" class="${now.has(m.id) ? "" : "new"}">${img(m.id)}</a>`).join("")}</span>
    <button class="small" data-act="take" data-i="${i}">Übernehmen</button></div>
    <div class="why">${t.mitglieder.map((m) => (now.has(m.id) ? esc(m.name) : `<b>${esc(m.name)}</b>`) + (m.aus_home ? ` ${HOMECHIP.trim()}` : "")).join(", ")}${t.offen.length ? " · offen: " + t.offen.map(tname).join(", ") : ""}</div></div>`).join("");
  S.lastOpt = r.teams;
}
/* Trainer als Gegner: Arenaleiter, Top Vier, Champs und Rivalen des Spiels (PokéWiki). Damit die vielen Teams nicht
   erschlagen: eine Rolle zur Zeit, nach Level sortiert (etwa die Reihenfolge im Spiel), Rückkämpfe erst auf Wunsch;
   die Suche findet Trainer, Orte und Pokémon über alle Rollen. Gewählt: sein Team wird zu den Gegnern (mit Level und
   Attacken für die Rechnung) */
const TRAINERS = {};
const foeTrainer = () => { const t = store.get("foeTrainer:" + S.game, null); return t && S.foes.length && S.foes.every((id) => t.team.some((m) => m.id === id)) ? t : null; };
const foeMember = (id) => foeTrainer()?.team.find((m) => m.id === id) || null;
const trTip = (t) => [t.name + (t.titel ? " · " + t.titel : ""), t.hinweis, ...t.team.map((m) => `${m.name}${m.lvl ? " Lv " + m.lvl : ""}${m.item ? " · " + m.item : ""}${m.attacken.length ? "\n   " + m.attacken.join(", ") : ""}`)].filter(Boolean).join("\n");
async function trainerPick(keepOpen) {
  const el = $("#trpick"), g = S.game;
  if (!el) return;
  const d = TRAINERS[g] || (TRAINERS[g] = await api("/api/trainer?" + qs({spiel: g})).catch(teil("Trainer", {trainer: [], rollen: []})));
  if (!$("#trpick") || S.game !== g) return;
  if (!d.trainer.length) { el.innerHTML = ""; return; }
  const o = Object.assign({rolle: d.rollen[0], rk: false}, store.get("trOpt", {}));
  if (!d.rollen.includes(o.rolle)) o.rolle = d.rollen[0];
  const cur = foeTrainer(), wasOpen = keepOpen ?? el.querySelector("details")?.open ?? false;
  const q = (el.querySelector("#trq")?.value || "").trim().toLowerCase();
  const n = (r) => d.trainer.filter((t) => t.rolle === r && (o.rk || !t.rueckkampf)).length;
  el.innerHTML = `<details class="trp"${wasOpen ? " open" : ""}><summary>Trainer als Gegner: <b>${cur ? esc(cur.name) + (cur.titel ? ` <span class="hint">${esc(cur.titel)}</span>` : "") : "wählen"}</b>
      ${cur ? `<button class="small" data-trx="1" data-tip="Trainer und seine Pokémon als Gegner entfernen">✕ entfernen</button>
      <span class="hint">anderen Trainer: aufklappen und anklicken</span>` : ""}
      <span class="hint">${d.trainer.length} Teams aus Arenen, Top Vier, Champs, Rivalen und von Routen</span></summary>
    <div class="bar"><span class="seg">${d.rollen.map((r) => `<button class="${r === o.rolle && !q ? "on" : ""}" data-trrolle="${esc(r)}">${esc(r)} <span class="hint">${n(r)}</span></button>`).join("")}</span>
      <input id="trq" type="search" placeholder="Trainer, Ort oder Pokémon" value="${esc(q)}" style="width:200px">
      <label data-tip="Rückkämpfe und weitere Kämpfe derselben Trainer zeigen"><input type="checkbox" id="trrk"${o.rk ? " checked" : ""}> Rückkämpfe</label></div>
    <div class="trgrid" id="trgrid"></div></details>`;
  const grid = () => {
    const ql = ($("#trq")?.value || "").trim().toLowerCase();
    const xs = d.trainer.filter((t) => ql ? [t.name, t.titel, t.hinweis, ...t.team.map((m) => m.name)].join(" ").toLowerCase().includes(ql) && (o.rk || !t.rueckkampf)
      : t.rolle === o.rolle && (o.rk || !t.rueckkampf));
    $("#trgrid").innerHTML = xs.slice(0, 120).map((t) => `<button class="trc${cur && cur.id === t.id ? " on" : ""}" data-act="trpick" data-id="${t.id}" data-tip="${esc(trTip(t))}">
        <span class="trn"><b>${esc(t.name)}</b>${t.level ? `<span class="hint">Lv ${t.level}</span>` : ""}</span>
        <span class="hint trt">${esc(t.titel || t.rolle)}</span><span class="trm">${t.team.map((m) => img(m.id)).join("")}</span></button>`).join("")
      + (xs.length > 120 ? `<p class="hint">… und ${xs.length - 120} weitere: die Suche findet sie (Ort, Trainer oder Pokémon).</p>` : "")
      || `<p class="hint">Nichts gefunden.</p>`;
    $$("#trpick [data-trrolle]").forEach((b) => b.classList.toggle("on", !ql && b.dataset.trrolle === o.rolle));
  };
  grid();
  el.querySelector("[data-trx]")?.addEventListener("click", (e) => {
    e.preventDefault(); e.stopPropagation();
    S.foes = []; store.set("foes", S.foes); store.set("foeTrainer:" + S.game, null); VPIN.c = null; trainerPick(); matchup();
  });
  $("#trq").addEventListener("input", grid);
  $$("#trpick [data-trrolle]").forEach((b) => b.addEventListener("click", () => { o.rolle = b.dataset.trrolle; store.set("trOpt", o); $("#trq").value = ""; grid(); }));
  $("#trrk").addEventListener("change", (e) => { o.rk = e.target.checked; store.set("trOpt", o); trainerPick(true); });
}
function pickTrainer(id) {
  const t = (TRAINERS[S.game]?.trainer || []).find((x) => x.id === id);
  if (!t) return;
  S.foes = [...new Set(t.team.map((m) => m.id))].slice(0, 6);
  store.set("foes", S.foes);
  store.set("foeTrainer:" + S.game, {id: t.id, name: t.name, titel: t.titel, team: t.team});
  VPIN.c = null;
  trainerPick(false);
  matchup();
}

async function matchup() {
  const box = $("#mu");
  if (!box) return;
  $("#foeclr")?.toggleAttribute("hidden", !S.foes.length);    // auch nach der Wahl eines Trainers (ohne neuen Aufbau)
  if (!S.foes.length) { box.innerHTML = `<p class="hint">Wähle Gegner: das Tool zeigt, wer aus deinem Team gegen wen im Vorteil ist.</p>`; return; }
  const foeCard = (id, r) => { const fm = foeMember(id);
    return `<div class="foe" draggable="true" data-foe="${id}" data-hc="${id}">${img(id, "", true)}<b>${esc(r?.name || "#" + id)}</b>${fm?.lvl ? ` <span class="hint">Lv ${fm.lvl}</span>` : ""}<div>${tchips(r?.typen || [])}</div>
    ${fm?.attacken?.length ? `<div class="hint foeatk">${esc(fm.attacken.join(", "))}</div>` : ""}
    <button class="small x" data-act="foedel" data-id="${id}" data-tip="Gegner entfernen">✕</button></div>`; };
  if (!S.team.ids.length) { box.innerHTML = `<div class="foes">${S.foes.map((id) => foeCard(id, ROWS[id])).join("")}</div><p class="hint">Erst ein Team zusammenstellen.</p>`; return; }
  const miss = S.foes.filter((id) => !ROWS[id]?.werte);
  const [r, extra] = await Promise.all([api("/api/team/gegner", {spiel: S.game, ids: S.team.ids, gegner: S.foes, details: S.team.details,
      gegner_attacken: Object.fromEntries((foeTrainer()?.team || []).map((m) => [m.id, m.attacken]))}),
    miss.length ? api("/api/team/bewerten", {spiel: S.game, ids: miss, kurz: 1}) : null]);
  (extra?.mitglieder || []).forEach((m) => { ROWS[m.id] = Object.assign(ROWS[m.id] || {}, m); });
  if (!$("#mu")) return;
  r.einzeln.forEach((x) => { if (x.gegner.id) ROWS[x.gegner.id] = Object.assign(ROWS[x.gegner.id] || {}, {id: x.gegner.id, name: x.gegner.name, typen: x.gegner.typen}); });
  const verdict = Object.fromEntries(r.einzeln.flatMap((x) => x.rows.map((row) => [`${row.id}:${x.gegner.id}`, row])));
  const seen = new Set();
  box.innerHTML = `<div class="foes">${r.einzeln.map((x) => foeCard(x.gegner.id, ROWS[x.gegner.id])).join("")}</div>
    ${r.ohne_antwort.length ? `<div class="note warn">Niemand im Team ist klar im Vorteil gegen: ${esc(r.ohne_antwort.join(", "))}</div>` : `<div class="note go">Gegen jeden Gegner hast du mindestens einen guten Kandidaten.</div>`}
    <div class="scroll"><table class="vs" id="vs" data-rowpin="0"><thead><tr><th class="corner vsteam" data-c="0" data-pc="0" data-tip="Spalte deines Teams markieren">Dein Team</th>${r.einzeln.map((x, i) => `<th class="foeh" data-c="${i + 1}" data-pc="${i + 1}" data-hc="${x.gegner.id}">${img(x.gegner.id)}<div>${esc(x.gegner.name)}</div></th>`).join("")}</tr></thead><tbody>
      ${r.uebersicht.filter((m) => !seen.has(m.id) && seen.add(m.id)).map((m, k) => `<tr data-r="${k}"><th class="r" data-pr="${k}" data-c="0" data-hc="${m.id}">${img(m.id)} ${esc(m.name)}</th>${r.einzeln.map((x, i) => { const v = verdict[`${m.id}:${x.gegner.id}`], u = VERDICT[v.urteil];
        return `<td data-c="${i + 1}" class="v-${v.urteil}" data-tip="${esc(`${m.name} gegen ${x.gegner.name}: ${u[1]}\n${v.gruende.map((g) => "· " + g).join("\n")}`)}">${u[0]}</td>`; }).join("")}</tr>`).join("")}</tbody></table></div>
    <p class="hint">Vorteil: teilt mehr aus, als es einsteckt (Typen und Initiative). Nachteil: steckt mehr ein, als es austeilt. Die Attacken des Gegners zählen über seine Typen (beim Team eines Trainers über seine echten Attacken), deine über die gewählten Attacken; eine Attacke ohne Eigentyp-Bonus (×1,5) zählt dabei ein Drittel weniger. Zelle hovern für die Rechnung; Klick hält Zeile oder Spalte fest. Gegner lassen sich oben per Ziehen umsortieren.</p>`;
  crossTable($("#vs"), VPIN);
  foeDrag(box);
}
// Gegner per Ziehen umsortieren (einmal je Kasten anmelden; der Inhalt wird neu gezeichnet)
function foeDrag(box) {
  if (box.dataset.dnd) return;
  box.dataset.dnd = "1";
  box.addEventListener("dragstart", (e) => { const f = e.target.closest(".foe"); if (!f) return; e.dataTransfer.setData("text/x-foe", f.dataset.foe); e.dataTransfer.effectAllowed = "move"; card.hidden = true; });
  box.addEventListener("dragover", (e) => {
    const f = e.target.closest(".foe");
    if (!f || !e.dataTransfer.types.includes("text/x-foe")) return;
    e.preventDefault();
    $$(".foe.over", box).forEach((x) => x !== f && x.classList.remove("over"));
    f.classList.add("over");
  });
  box.addEventListener("dragleave", (e) => { const f = e.target.closest(".foe"); if (f && !f.contains(e.relatedTarget)) f.classList.remove("over"); });
  box.addEventListener("drop", (e) => {
    const f = e.target.closest(".foe"), from = +e.dataTransfer.getData("text/x-foe");
    if (!f || !from) return;
    e.preventDefault();
    const to = +f.dataset.foe, a = S.foes.indexOf(from), b = S.foes.indexOf(to);
    if (a < 0 || b < 0 || a === b) return;
    S.foes.splice(a, 1); S.foes.splice(b, 0, from);
    store.set("foes", S.foes); VPIN.c = null;
    matchup();
  });
}

const VERDICT = {schicken: ["Vorteil", "im Vorteil, gut einzusetzen"], geht: ["ausgeglichen", "ausgeglichen, weder klar besser noch schlechter"],
  schonen: ["Nachteil", "im Nachteil, besser nicht gegen diesen Gegner"]};

/* ------------------------------------------------------------------ Attacken */
// Zahl am Knopf „Filter“: wirkende Filter ohne Suche; „im Spiel erlernbar“ zählt nur, wenn es aus ist (Vorgabe an)
const mCount = (f) => f.typen.length + (f.klasse ? 1 : 0) + (f.lernbar ? 0 : 1) + (f.team ? 1 : 0) + (f.prio ? 1 : 0)
  + (f.kontakt !== "" ? 1 : 0) + (f.gen ? 1 : 0) + (+f.min ? 1 : 0);
async function movesView() {
  if (GO()) return goMovesView();
  if (PROFIL().ditto) return dittoView();       // 0.99.40: Pokopia: Attacken, die Ditto von Pokémon lernt (pokopia.js)
  const f = Object.assign({q: "", typen: [], klasse: "", lernbar: true, min: "", prio: false, kontakt: "", gen: "", genmodus: "bis", team: false}, store.get("mfilter2", {}));
  // Attacken des aktuellen Teams: Attacke → Mitglieder, die sie haben
  const teamMoves = {};
  S.team.ids.forEach((id, i) => (S.team.details[i]?.attacken || []).forEach((m) => { (teamMoves[m] = teamMoves[m] || []).push(ROWS[id]?.name || `#${id}`); }));
  const rid = RID;
  // 0.99.90: Knopf „Filter“ wie in der Pokémon-Liste: Typ-Knöpfe und die Filter der Zeile darunter klappen weg,
  // Spiel, Suche, „Zurücksetzen“ und die Trefferzahl bleiben; am Handy zu, am PC offen, gemerkt als px.mfold
  const open = pfOpen("mfold");
  main.innerHTML = `<div id="mf"><div class="bar"><span class="hint">Spiel</span><select class="gamesel"></select>
    <input id="mq" class="grow" type="search" placeholder="Attacke suchen" value="${esc(f.q)}">${pfKnopf(mCount(f), open, "mfold")}<button data-act="mreset">Zurücksetzen</button></div>
    <div id="mfold"${open ? "" : " hidden"}><div class="bubbles">${Object.entries(S.types).map(([t, n]) => `<button class="tb t t${t}${f.typen.includes(t) ? " in" : ""}" data-mt="${t}">${esc(n)}</button>`).join("")}</div></div>
    <div class="bar"><span class="pfin"${open ? "" : " hidden"}><span class="seg">${[["", "Alle"], ["2", "Physisch"], ["3", "Speziell"], ["1", "Status"]].map(([k, n]) => `<button data-mk="${k}" class="${f.klasse === k ? "on" : ""}">${n}</button>`).join("")}</span>
      <label data-tip="Nur Attacken, die im gewählten Spiel mindestens ein Pokémon lernen kann"><input type="checkbox" id="mlern"${f.lernbar ? " checked" : ""}> im Spiel erlernbar</label>
      <label data-tip="Nur die Attacken, die die Mitglieder des aktuellen Teams haben"><input type="checkbox" id="mteam"${f.team ? " checked" : ""}> Team-Attacken</label>
      <label data-tip="Vorrang (Priorität): die Attacke kommt vor normalen Attacken dran, egal wie schnell der Gegner ist (etwa Ruckzuckhieb). Höhere Zahl = noch früher"><input type="checkbox" id="mprio"${f.prio ? " checked" : ""}> nur mit Vorrang</label>
      <label data-tip="Kontakt: der Angreifer berührt das Ziel. Das löst Fähigkeiten wie Rauhaut, Statik oder Flammkörper aus; Attacken ohne Kontakt umgehen sie">Kontakt <select id="mkon"><option value="">egal</option><option value="1"${f.kontakt === "1" ? " selected" : ""}>mit</option><option value="0"${f.kontakt === "0" ? " selected" : ""}>ohne</option></select></label>
      <label data-tip="„bis“: Attacken bis zu dieser Generation; „nur“: Attacken, die in dieser Generation neu kamen"><select id="mgm"><option value="bis">bis</option><option value="nur"${f.genmodus === "nur" ? " selected" : ""}>nur</option></select>
        Gen <select id="mgen"><option value="">alle</option>${[1, 2, 3, 4, 5, 6, 7, 8, 9].map((g) => `<option${+f.gen === g ? " selected" : ""}>${g}</option>`).join("")}</select></label>
      <label>Stärke ab <input id="mmin" type="number" min="0" max="250" step="10" style="width:70px" value="${esc(f.min)}"></label>
      </span><span class="hint grow" id="mcnt"></span></div></div>
    <div id="mv"><p class="hint">Lädt …</p></div>`;
  header();
  let rows = [];
  const draw = () => {
    store.set("mfilter2", f);
    const c = $("#mf .pfbtn .cnt"), n = mCount(f);
    if (c) { c.textContent = n; c.hidden = !n; }
    const q = f.q.trim().toLowerCase();
    const xs = rows.filter((m) => (!f.typen.length || f.typen.includes(String(m.typ))) && (!f.klasse || String(m.klasse) === f.klasse) &&
      (!q || m.name.toLowerCase().includes(q)) && (!f.min || (m.staerke || 0) >= +f.min) && (!f.prio || m.prio > 0) &&
      (f.kontakt === "" || m.merkmale.includes("contact") === (f.kontakt === "1")) &&
      (!f.gen || (f.genmodus === "nur" ? m.gen === +f.gen : m.gen <= +f.gen)) && (!f.team || teamMoves[m.id]));
    $("#mcnt").textContent = f.team && !Object.keys(teamMoves).length ? "Im Team sind noch keine Attacken gewählt"
      : `${xs.length} von ${rows.length} Attacken in ${gameName()}`;
    $("#mv").innerHTML = `<div class="box scroll sticky"><table class="sort fixed lines" style="min-width:1100px"><colgroup><col style="width:21%"><col style="width:84px"><col style="width:88px"><col style="width:84px"><col style="width:68px"><col style="width:58px"><col style="width:90px"><col style="width:90px"><col style="width:82px"><col style="width:60px"><col></colgroup><thead><tr>${th("Attacke")}${thc("Typ")}${thc("Klasse")}${thc("Stärke")}${thc("Gen.", "Genauigkeit in Prozent; – trifft immer")}${thc("AP", "Angriffspunkte: so oft lässt sich die Attacke einsetzen")}
      ${thc("Vorrang", "Vorrang (Priorität): positive Werte kommen vor normalen Attacken dran, negative danach")}${thc("Wertung", "Stärke × Genauigkeit mit Zu- und Abschlägen, ohne Eigentyp-Bonus")}${thc("Lernen", "So viele Pokémon (und Formen) lernen sie im Spiel")}${thc("Gen", "Generation, seit der es die Attacke gibt")}${th("Wirkung", "Kurz-Info aus den Spieldaten; die ganze Beschreibung beim Hovern über die Zeile", true)}</tr></thead><tbody>
      ${xs.map((m) => `<tr data-r="${m.id}"><td data-s="${esc(m.name)}"><b${m.text ? ` data-tip="${esc(m.text)}"` : ""}>${wikiLink(m.name)}</b>${m.geaendert ? ' <span class="cls" data-tip="Werte in diesem Spiel anders als heute">Spielwert</span>' : ""}${m.merkmale.includes("contact") ? ' <span class="cls" data-tip="Kontakt: berührt das Ziel (löst etwa Rauhaut oder Statik aus)">Kontakt</span>' : ""}${teamMoves[m.id] ? ` <span class="cls tm" data-tip="${esc("Im Team: " + teamMoves[m.id].join(", "))}">Team${teamMoves[m.id].length > 1 ? " ×" + teamMoves[m.id].length : ""}</span>` : ""}</td><td class="c" data-s="${tname(m.typ)}">${tchip(m.typ)}</td>
        <td class="c"><span class="cls">${CLS[m.klasse]}</span></td><td class="c num" data-s="${m.staerke || 0}">${powStil(m)}</td><td class="c num" data-s="${m.genauigkeit ?? 101}">${accCell(m.genauigkeit)}</td>
        <td class="c num">${m.ap ?? ""}</td><td class="c num">${m.prio ? `<span data-tip="${m.prio > 0 ? `Vorrang +${m.prio}: kommt vor normalen Attacken` : `Vorrang ${m.prio}: kommt nach normalen Attacken`}">${m.prio > 0 ? "+" : ""}${m.prio}</span>` : ""}</td>
        <td class="c num" data-s="${m.wertung}"${m.gruende.length ? ` data-tip="${esc(m.gruende.join("\n"))}"` : ""}>${m.wertung ? `<b style="color:${scoreColor(m.wertung)}">${m.wertung}</b>` : ""}</td>
        <td class="c num">${m.lernen || ""}</td><td class="c num">${m.gen || ""}</td><td class="kurz">${kurzHtml(m.kurz || (m.klasse === 1 ? m.text || "" : ""))}</td></tr>`).join("")}</tbody></table></div>`;
    const tb = $("#mv table");
    // Name: Zeilenkopf (markiert nur die Zeile), die übrigen Zellen markieren Zeile und Spalte
    // Wirkung: Hovern und Klick markieren nur die Zeile; das Zeichen im Kopf hält die Spalte trotzdem fest
    $$("tbody tr", tb).forEach((tr) => [...tr.cells].forEach((td, i) => { td.dataset.c = i; if (td.classList.contains("kurz")) td.classList.add("nohc"); if (!i) td.dataset.pr = tr.dataset.r; }));
    crossTable(tb, APIN);
  };
  const load = async () => {
    const d = await api("/api/attacken?" + qs({spiel: S.game, lernbar: f.lernbar ? 1 : 0}));
    if (rid !== RID) return;
    rows = d.rows;
    draw();
  };
  $("#mq").addEventListener("input", (e) => { f.q = e.target.value; draw(); });
  $$("[data-mt]").forEach((b) => b.addEventListener("click", () => {
    const t = b.dataset.mt;
    f.typen = f.typen.includes(t) ? f.typen.filter((x) => x !== t) : [...f.typen, t];
    b.classList.toggle("in");
    draw();
  }));
  $$("[data-mk]").forEach((b) => b.addEventListener("click", () => { f.klasse = b.dataset.mk; $$("[data-mk]").forEach((x) => x.classList.toggle("on", x === b)); draw(); }));
  $("#mlern").addEventListener("change", (e) => { f.lernbar = e.target.checked; load(); });
  $("#mprio").addEventListener("change", (e) => { f.prio = e.target.checked; draw(); });
  $("#mteam").addEventListener("change", (e) => { f.team = e.target.checked; draw(); });
  $("#mkon").addEventListener("change", (e) => { f.kontakt = e.target.value; draw(); });
  $("#mmin").addEventListener("input", (e) => { f.min = e.target.value; draw(); });
  $("#mgen").addEventListener("change", (e) => { f.gen = e.target.value; draw(); });
  $("#mgm").addEventListener("change", (e) => { f.genmodus = e.target.value; draw(); });
  await load();
}

/* 0.99.27: Team für die Ligen in Pokémon GO (Spielprofil `ligen`): drei Plätze je Liga, Werte und Rang aus der Rangliste
   von PvPoke, gemeinsame Schwächen, Lücken (Konter ohne sehr effektive Antwort im Team), Vorschläge für den freien Platz.
   Gespeichert in diesem Browser je Liga („184“, „105c“ für die Crypto-Form). */
async function goTeamView() {
  const rid = RID;
  const zustand = Object.assign({liga: 1500, teams: {}}, store.get("goTeam", {}));
  const team = () => zustand.teams[zustand.liga] || [];
  const speichern = () => store.set("goTeam", zustand);
  const komma = (x) => Number(x).toLocaleString("de-DE");
  const schluessel = (m) => `${m.id}${m.crypto ? "c" : ""}`;
  main.innerHTML = `<div id="goteam"><div class="box"><div class="bar"><b>Team in</b> <select class="gamesel"></select><span class="seg" id="goliga"></span>
      <span class="grow"></span><button data-go="voll" data-tip="Füllt freie Plätze nacheinander mit dem Vorschlag, der die meisten Lücken schließt">Team vervollständigen</button>
      <button data-go="leer">Leeren</button></div>
    <div class="bar"><input id="goadd" class="grow" type="search" placeholder="Pokémon hinzufügen: Name (sortiert nach Platz in der Rangliste)"></div>
    <div id="gotreffer" class="bar"></div>
    <div class="tslots goslots" id="goslots"><p class="hint">Lädt …</p></div></div>
    <div class="cols tcols"><div class="box"><h2>Gemeinsame Schwächen</h2><div id="goschwach"></div></div>
      <div class="box"><h2>Lücken</h2><div id="goluecken"></div></div>
      <div class="box"><h2>Vorschläge für den freien Platz</h2><div id="govor"></div></div></div>
    <p class="hint" id="gostand"></p></div>`;
  header();
  let d = null;
  const zeichnen = () => {
    $("#goliga").innerHTML = d.ligen.map((l) => `<button data-liga="${l.grenze}" class="${l.grenze === d.liga.grenze ? "on" : ""}"
      data-tip="${l.grenze < 10000 ? `bis ${deZahl(l.grenze)} WP` : "ohne WP-Grenze"}">${esc(l.name)}</button>`).join("");
    const karten = d.mitglieder.map((m) => {
      const r = m.rang, w = m.werte;
      return `<div class="tslot gokarte"><button class="small goweg" data-weg="${schluessel(m)}" aria-label="Entfernen" data-tip="Aus dem Team nehmen">✕</button>
        <a href="#pokemon/${m.id}" data-hc="${m.id}">${img(m.id)}</a><div><b>${esc(m.name)}</b></div><div>${tchips(m.typen)}</div>
        ${r ? `<div><b>Platz ${deZahl(r.rang)}</b> <span class="hint">· Wertung ${komma(r.wertung)}</span></div>
          <div class="gomoves">${r.moveset.map((a) => `${a.typ ? `<span class="t t${a.typ} tdot"></span>` : ""}${esc(a.name)}`).join("<br>")}</div>
          <div class="hint" data-tip="${esc(r.rollen.map((x) => `${x.name}: ${komma(x.wertung)}`).join("\n"))}">Stark als ${r.rollen.slice().sort((a, b) => b.wertung - a.wertung).slice(0, 2).map((x) => esc(x.name)).join(", ")}</div>` :
          '<div class="hint">nicht in der Rangliste dieser Liga</div>'}
        ${w ? `<div class="hint" data-tip="Werte mit dem höchsten Wertprodukt unter der Grenze">${w.beste.iv.join("/")} · Level ${komma(w.beste.level)} · WP ${deZahl(w.beste.wp)}</div>` :
          '<div class="hint">schon auf Level 1 über der Grenze</div>'}</div>`;
    });
    for (let i = d.mitglieder.length; i < d.plaetze; i++) karten.push('<div class="tslot gokarte leer"><span class="hint">frei</span></div>');
    $("#goslots").innerHTML = karten.join("");
    $("#goschwach").innerHTML = d.mitglieder.length < 2 ? '<p class="hint">Ab zwei Mitgliedern.</p>' : d.schwaechen.length ?
      `<ul>${d.schwaechen.map((s) => `<li>${tchip(s.typ)} trifft ${s.mitglieder.map(esc).join(" und ")} sehr effektiv; niemand widersteht.</li>`).join("")}</ul>` :
      '<p class="hint">Keine: Gegen jeden Typ, der zwei Mitglieder sehr effektiv trifft, widersteht ein anderes.</p>';
    $("#goluecken").innerHTML = !d.mitglieder.some((m) => m.rang) ? '<p class="hint">Mit Mitgliedern aus der Rangliste.</p>' : d.luecken.length ?
      `<ul>${d.luecken.map((l) => `<li>${l.id ? `<a href="#pokemon/${l.id}" data-hc="${l.id}">${esc(l.name)}</a>` : esc(l.name)} <span class="hint">kontert ${l.gegen.map(esc).join(", ")}</span></li>`).join("")}</ul>
        <p class="hint">Konter laut Rangliste, gegen die keine empfohlene Attacke des Teams sehr effektiv ist.</p>` :
      '<p class="hint">Keine: Gegen jeden Konter hat das Team eine sehr effektive Attacke.</p>';
    $("#govor").innerHTML = d.mitglieder.length >= d.plaetze ? '<p class="hint">Das Team ist voll.</p>' : d.vorschlaege.length ?
      `<ul>${d.vorschlaege.map((v) => `<li><button class="link" data-add="${schluessel(v)}">${esc(v.name)}</button> <span class="hint">Platz ${deZahl(v.rang)}${d.luecken.length ? ` · schließt ${v.deckt} von ${d.luecken.length} Lücken` : ""}</span></li>`).join("")}</ul>` :
      '<p class="hint">Keine Rangliste für diese Liga.</p>';
    $("#gostand").innerHTML = d.stand ? `Rangliste von <a href="https://pvpoke.com/" target="_blank" rel="noopener">PvPoke</a>, Stand ${esc(deTime(d.stand))}. Wirkung der Typen nach Pokémon GO (×1,6 sehr effektiv, ×0,625 nicht sehr effektiv).` :
      "Die Ranglisten erscheinen nach dem nächsten Abgleich.";
  };
  const laden = async () => {
    const neu = await api("/api/go/team?" + qs({spiel: S.game, liga: zustand.liga, m: team().join(",")})).catch(teil("Team in GO", null));
    if (rid !== RID || !neu) return null;
    d = neu;
    zeichnen();
    return d;
  };
  const setzen = (liste) => { zustand.teams[zustand.liga] = liste.slice(0, d?.plaetze || 3); speichern(); return laden(); };
  const treffer = () => {
    const q = $("#goadd").value.trim().toLowerCase();
    const xs = q && d ? d.kandidaten.filter((k) => k.name.toLowerCase().includes(q) && !team().includes(schluessel(k))).slice(0, 8) : [];
    $("#gotreffer").innerHTML = xs.map((k) => `<button class="small" data-add="${schluessel(k)}">${esc(k.name)} <span class="hint">Platz ${deZahl(k.rang)}</span></button>`).join("");
  };
  $("#goteam").addEventListener("click", async (e) => {
    const b = e.target.closest("[data-liga],[data-add],[data-weg],[data-go]");
    if (!b || rid !== RID) return;
    if (b.dataset.liga) { zustand.liga = +b.dataset.liga; speichern(); laden(); }
    else if (b.dataset.add) { if (team().length < (d?.plaetze || 3)) { $("#goadd").value = ""; treffer(); setzen([...team(), b.dataset.add]); } }
    else if (b.dataset.weg) setzen(team().filter((k) => k !== b.dataset.weg));
    else if (b.dataset.go === "leer") setzen([]);
    else if (b.dataset.go === "voll") {
      while (d && d.mitglieder.length < d.plaetze && d.vorschlaege.length) {
        if (!await setzen([...team(), schluessel(d.vorschlaege[0])])) break;
      }
    }
  });
  $("#goadd").addEventListener("input", treffer);
  await laden();
}

/* 0.99.25: Attacken in Pokémon GO (Kampf gegen Trainer, Werte von PvPoke): Sofort-Attacken mit Schaden und Energie je Runde,
   Lade-Attacken mit Schaden je Energie (docs/formeln.md, „Pokémon GO“). Lernen: Formen, die sie haben; Top-TM getrennt. */
async function goMovesView() {
  const f = Object.assign({q: "", typen: [], art: "", top: false}, store.get("goMfilter", {}));
  const rid = RID;
  main.innerHTML = `<div class="bar"><span class="hint">Spiel</span><select class="gamesel"></select>
    <input id="mq" class="grow" type="search" placeholder="Attacke suchen" value="${esc(f.q)}"></div>
    <div class="bubbles">${Object.entries(S.types).map(([t, n]) => `<button class="tb t t${t}${f.typen.includes(t) ? " in" : ""}" data-mt="${t}">${esc(n)}</button>`).join("")}</div>
    <div class="bar"><span class="seg">${[["", "Alle"], ["schnell", "Sofort-Attacken"], ["lade", "Lade-Attacken"]].map(([k, n]) => `<button data-ma="${k}" class="${f.art === k ? "on" : ""}">${n}</button>`).join("")}</span>
      <label data-tip="Nur Attacken, die mindestens ein Pokémon nur per Top-TM oder aus Events lernt (Elite-Attacken)"><input type="checkbox" id="mtop"${f.top ? " checked" : ""}> mit Top-TM</label>
      <button data-act="goreset">Zurücksetzen</button><span class="hint grow" id="mcnt"></span></div>
    <div id="mv"><p class="hint">Lädt …</p></div>
    <p class="hint">Werte im Kampf gegen Trainer laut <a href="https://github.com/pvpoke/pvpoke" target="_blank" rel="noopener">PvPoke</a>. Eine Runde dauert 0,5 Sekunden.
      Die Kennzahlen gelten ohne Eigentyp-Bonus (×1,2) und Typwirkung; Raids und Arenen rechnen mit anderen Werten.</p>`;
  header();
  const d = await api("/api/go/attacken?" + qs({spiel: S.game})).catch(teil("Attacken in GO", {attacken: []}));
  if (rid !== RID) return;
  const rows = d.attacken || [];
  const zahl = (x) => x == null ? "" : Number(x).toLocaleString("de-DE");
  const namen = (ids) => ids.slice(0, 30).map((id) => ROWS[id]?.name || `#${id}`).join(", ") + (ids.length > 30 ? ` und ${ids.length - 30} weitere` : "");
  const wirkung = (e) => `${e.ziel === "self" ? "Eigene" : "Gegnerische"} Werte: Angriff ${e.werte[0] > 0 ? "+" : ""}${e.werte[0]}, Verteidigung ${e.werte[1] > 0 ? "+" : ""}${e.werte[1]} (${Math.round((+e.chance || 0) * 100)} %)`;
  const draw = () => {
    store.set("goMfilter", f);
    const q = f.q.trim().toLowerCase();
    const xs = rows.filter((m) => (!f.typen.length || f.typen.includes(String(m.typ))) && (!q || m.name.toLowerCase().includes(q)) &&
      (!f.art || (f.art === "schnell") === m.schnell) && (!f.top || m.top.length));
    $("#mcnt").textContent = `${xs.length} von ${rows.length} Attacken in Pokémon GO`;
    $("#mv").innerHTML = xs.length ? `<div class="box scroll sticky"><table class="sort fixed lines goattliste" style="min-width:980px"><colgroup><col style="width:24%"><col style="width:84px"><col style="width:84px"><col style="width:70px"><col style="width:74px"><col style="width:64px"><col style="width:64px"><col style="width:64px"><col style="width:64px"><col style="width:74px"><col></colgroup>
      <thead><tr>${th("Attacke")}${thc("Typ")}${thc("Art", "Sofort-Attacken laden Energie auf, Lade-Attacken verbrauchen sie")}${thc("Stärke", "Stärke im Kampf gegen Trainer")}
      ${thc("Energie", "Sofort-Attacke: Energie, die sie auflädt (+); Lade-Attacke: Energie, die sie kostet")}${thc("Runden", "Dauer einer Sofort-Attacke in Runden zu 0,5 Sekunden")}
      ${thc("DPT", "Schaden je Runde (Stärke ÷ Runden), nur Sofort-Attacken")}${thc("EPT", "Energie je Runde (Energie ÷ Runden), nur Sofort-Attacken")}
      ${thc("DPE", "Schaden je Energie (Stärke ÷ Energie), nur Lade-Attacken")}${thc("Lernen", "So viele Pokémon (und Formen) haben die Attacke in GO")}${th("Wirkung", "Änderung der Werte (Angriff, Verteidigung) mit Wahrscheinlichkeit", true)}</tr></thead><tbody>
      ${xs.map((m) => `<tr data-r="${esc(m.id)}"><td data-s="${esc(m.name)}"><b>${esc(m.name)}</b>${m.top.length ? ` <span class="cls" data-tip="${esc("Nur per Top-TM oder aus Events: " + namen(m.top))}">Top-TM${m.top.length > 1 ? " ×" + m.top.length : ""}</span>` : ""}${m.mega ? ` <span class="cls" data-tip="Mega-Attacke: zusätzliche Lade-Attacke nur in der Mega-Entwicklung (stärker mit der Mega-Stufe; in der GO Battle League ja, in Arenen nicht)">Mega</span>` : ""}</td>
        <td class="c" data-s="${m.typ ? esc(tname(m.typ)) : ""}">${m.typ ? tchip(m.typ) : ""}</td><td class="c" data-s="${m.schnell ? 0 : 1}"><span class="cls">${m.schnell ? "Sofort" : "Lade"}</span></td>
        <td class="c num" data-s="${m.staerke ?? 0}">${zahl(m.staerke)}</td><td class="c num" data-s="${m.schnell ? m.gewinn : -m.energie}">${m.schnell ? "+" + m.gewinn : m.energie}</td>
        <td class="c num" data-s="${m.schnell ? m.runden : 0}">${m.schnell ? m.runden : ""}</td>
        <td class="c num" data-s="${m.dpt ?? -1}">${zahl(m.dpt)}</td><td class="c num" data-s="${m.ept ?? -1}">${zahl(m.ept)}</td><td class="c num" data-s="${m.dpe ?? -1}">${zahl(m.dpe)}</td>
        <td class="c num" data-s="${m.formen.length}"${m.formen.length ? ` data-tip="${esc(namen(m.formen))}"` : ""}>${m.formen.length || ""}</td>
        <td class="kurz">${m.effekt ? esc(wirkung(m.effekt)) : ""}</td></tr>`).join("")}</tbody></table></div>` :
      `<p class="hint">${rows.length ? "Keine Attacke passt zum Filter." : "Die Attacken erscheinen nach dem nächsten Abgleich (Quelle PvPoke)."}</p>`;
  };
  $("#mq").addEventListener("input", (e) => { f.q = e.target.value; draw(); });
  $$("[data-mt]").forEach((b) => b.addEventListener("click", () => {
    const t = b.dataset.mt;
    f.typen = f.typen.includes(t) ? f.typen.filter((x) => x !== t) : [...f.typen, t];
    b.classList.toggle("in");
    draw();
  }));
  $$("[data-ma]").forEach((b) => b.addEventListener("click", () => { f.art = b.dataset.ma; $$("[data-ma]").forEach((x) => x.classList.toggle("on", x === b)); draw(); }));
  $("#mtop").addEventListener("change", (e) => { f.top = e.target.checked; draw(); });
  draw();
}

/* ------------------------------------------------------------------ Nuzlocke */
/* 0.73.0: Nuzlocke-Läufe (/api/nuzlocke, app/nuzlocke.py): erste Begegnung je Gebiet, Team, Box, Friedhof, Regeln und
   Levelgrenze; 0.74.0 Soul-Link mit zwei Spielern (je Gebiet eine Spalte je Spieler, der Server koppelt die Partner).
   Der Server prüft und schreibt die Hinweise; jede Änderung schickt die ganze Ansicht zurück. */
let NUZ = null;
const NUZ_STATUS = [["team", "Team"], ["box", "Box"], ["tot", "Tot"], ["verpasst", "Verpasst"], ["ausgelassen", "Ausgelassen"]];
const NUZ_LAUF = [["laeuft", "läuft"], ["geschafft", "geschafft"], ["gescheitert", "gescheitert"]];
async function nuzView(lauf) {
  const rid = RID;
  const d = await api("/api/nuzlocke?" + qs({spiel: S.game, lauf: +lauf || ""}));
  if (rid !== RID) return;
  nuzRender(d);
}
function nuzRender(d) {
  NUZ = d;
  const L = d.lauf, soul = L?.modus === "soullink", opt = (xs, v) => xs.map(([k, t]) => `<option value="${esc(k)}"${k === v ? " selected" : ""}>${esc(t)}</option>`).join("");
  const wer = (b) => `${img(b.form, "sm")}<span><a href="#pokemon/${b.form}">${esc(b.spitzname || b.name)}</a>${b.spitzname ? ` <span class="hint">${esc(b.name)}</span>` : ""}</span>`;
  const status = (b) => `<select data-nzf="status" data-tip="${soul && b.partner ? "Status; Tod, Team und Box gelten auch für den Partner" : "Status"}">${opt(NUZ_STATUS, b.status)}</select>`;
  const felder = (b) => `<input data-nzf="spitzname" value="${esc(b.spitzname)}" placeholder="Spitzname" maxlength="30" style="width:110px">
    <input data-nzf="level" type="number" min="1" max="100" value="${b.level ?? ""}" placeholder="Lv." style="width:58px"
      data-tip="Level, für die Levelgrenze">`;
  const alle = L ? Object.fromEntries([...L.team, ...L.box, ...L.friedhof, ...L.verpasst].map((b) => [b.n, b])) : {};
  const ueber = new Set(L?.grenze?.ueber || []);
  const pname = (b) => { const p = alle[b.partner]; return p ? (p.spitzname || p.name) : ""; };
  const karte = (b) => `<div class="nzk${b.status === "tot" ? " tot" : ""}${ueber.has(b.n) ? " ueber" : ""}" data-n="${b.n}">${wer(b)}
    <span class="hint">${esc(b.ort || (b.extra === "shiny" ? "Shiny" : "Geschenk"))}${b.level ? ` · Lv. ${b.level}` : ""}${soul && b.partner ? ` · ⛓ ${esc(pname(b))}` : ""}</span>${tchips(b.typen)}
    <span class="nw">${b.status !== "team" ? `<button class="small" data-nzact="team">Ins Team</button>` : `<button class="small" data-nzact="box">In die Box</button>`}
    ${b.status !== "tot" ? `<button class="small x" data-nzact="tot" data-tip="${soul && b.partner ? "Besiegt: auf den Friedhof, der Partner mit" : "Besiegt: auf den Friedhof"}">✝</button>` : ""}</span></div>`;
  const zelle = (g, b, i) => b ? `<td class="nzw" data-n="${b.n}">${wer(b)} <span class="nw">${felder(b)} ${status(b)}
      <button class="small x" data-nzact="weg" data-tip="Eintrag löschen">✕</button></span></td>`
    : `<td><select data-nzneu data-sp="${i + 1}"><option value="">Erste Begegnung …</option>${g.mons.map((m) =>
      `<option value="${m.id}"${m.gesperrt[i] ? ` disabled` : ""}>${esc(m.name)}${m.level ? ` (Lv. ${esc(m.level)})` : ""}${m.gesperrt[i] ? ` · ${esc(m.gesperrt[i])}` : ""}</option>`).join("")}</select></td>`;
  const gebiet = (g) => `<tr data-ort="${esc(g.ort)}"><td>${esc(g.ort)}</td>${g.erste.map((b, i) => zelle(g, b, i)).join("")}</tr>`;
  // Team, Box, Friedhof: im Soul-Link je Spieler eine Zeile
  const gruppe = (titel, xs, leer) => {
    const zeilen = soul ? L.spieler.map((n, i) => [n, xs.filter((b) => b.spieler === i + 1)]) : [["", xs]];
    if (!xs.length && !leer) return "";
    return `<h3>${titel}</h3>${zeilen.map(([n, ys]) => `<div class="nzks">${soul ? `<b class="nzsp">${esc(n)}</b>` : ""}${ys.map(karte).join("") || `<span class="hint">${esc(leer || "–")}</span>`}</div>`).join("")}`;
  };
  const kopf = `<div class="box" id="nuz">${unterseiten("nuzlocke")}<div class="bar"><h2 style="margin:0">Nuzlocke</h2><span class="hint">Spiel</span><select class="gamesel"></select>
      ${d.laeufe.length ? `<select data-nzlauf data-tip="Lauf">${d.laeufe.map((x) => `<option value="${x.id}"${L && x.id === L.id ? " selected" : ""}>${esc(x.name)} (${esc(NUZ_LAUF.find(([k]) => k === x.status)[1])})</option>`).join("")}</select>` : ""}
      <button class="small" data-nzact="neu" data-modus="solo">Neuer Lauf</button>
      <button class="small" data-nzact="neu" data-modus="soullink" data-tip="Zwei Spieler: die ersten Begegnungen eines Gebiets sind gekoppelt">Neuer Soul-Link</button>
      <span class="grow"></span></div>`;
  if (!L) {
    main.innerHTML = `${kopf}<p class="hint">Noch kein Lauf in ${esc(gameName())}. Ein Lauf merkt sich die erste Begegnung je Gebiet, dein Team, die Box und den Friedhof
      und prüft die Regeln, die du wählst; im Soul-Link für zwei Spieler mit gekoppelten Begegnungen.</p>${nuzQuellen(d)}</div>`;
    header();
    return;
  }
  const G = L.grenze;
  main.innerHTML = `${kopf}
    <div class="bar"><input data-nzname value="${esc(L.name)}" maxlength="60" style="width:200px" data-tip="Name des Laufs">
      <select data-nzstatus data-tip="Stand des Laufs">${opt(NUZ_LAUF, L.status)}</select>
      ${soul ? L.spieler.map((n, i) => `<input data-nzspieler="${i}" value="${esc(n)}" maxlength="30" style="width:120px" data-tip="Name von Spieler ${i + 1}">`).join("") : ""}
      <span class="hint grow">${L.team.length} im Team · ${L.box.length} in der Box · ${L.friedhof.length} tot</span>
      <button class="small x" data-nzact="loeschen" data-tip="Lauf löschen">Lauf löschen</button></div>
    ${L.hinweise.map((h) => `<div class="note warn">${esc(h)}</div>`).join("")}
    ${G ? `<div class="note info">Levelgrenze <b>${G.level}</b>: ${esc(G.boss.name)} <span class="hint">(${esc(G.boss.rolle)}${G.boss.titel ? `, ${esc(G.boss.titel)}` : ""})</span></div>` : ""}
    <details class="sub"${store.get("nuzRegeln", false) ? " open" : ""} data-nzauf="nuzRegeln"><summary>Regeln</summary>
      <div class="nzr">${d.regeln_liste.filter((r) => soul || r.id !== "typen").map((r) => `<label>${esc(r.name)} <select data-nzregel="${esc(r.id)}">${opt(r.werte, r.wert)}</select></label>`).join("")}</div>
      <p class="hint">Immer: je Gebiet nur die erste wilde Begegnung, besiegt heißt tot.${soul ? " Soul-Link: die ersten Begegnungen eines Gebiets sind gekoppelt; Tod, Team und Box gelten für beide, ein verpasster Fang schickt den Partner in die Box." : ""}
        Was der Pokédex nicht sehen kann (Items im Kampf, Kampfstil „Folge“), gilt, wie ihr es abmacht. Verstöße sind Hinweise, keine Sperre.</p></details>
    ${L.bosse.length ? `<details class="sub"${store.get("nuzBosse", false) ? " open" : ""} data-nzauf="nuzBosse"><summary>Bosse (${L.bosse.filter((b) => b.besiegt).length} von ${L.bosse.length} besiegt)</summary>
      <div class="nzr">${L.bosse.map((b) => `<label><input type="checkbox" data-nzboss="${b.id}"${b.besiegt ? " checked" : ""}> ${esc(b.name)} <span class="hint">${esc(b.titel || b.rolle)}, Lv. ${b.level}</span></label>`).join("")}</div></details>` : ""}
    ${gruppe("Team", L.team, "Noch niemand im Team.")}${gruppe("Box", L.box)}${gruppe("Friedhof", L.friedhof)}
    <h3>Gebiete</h3><table class="rows nzg">${soul ? `<thead><tr><th></th>${L.spieler.map((n) => `<th>${esc(n)}</th>`).join("")}</tr></thead>` : ""}<tbody>${L.gebiete.map(gebiet).join("")}</tbody></table>
    <div class="bar"><span class="hint">Von Hand:</span>${soul ? `<select data-nzsp>${L.spieler.map((n, i) => `<option value="${i + 1}">${esc(n)}</option>`).join("")}</select>` : ""}
      <input data-nzort placeholder="Gebiet (bei Shiny und Geschenk frei)" maxlength="80" style="width:220px">
      <select data-nzextra><option value="">erste Begegnung</option><option value="shiny">Shiny (extra)</option><option value="geschenk">Geschenk oder fest</option></select>
      <div class="ac"><input id="nzq" type="search" placeholder="Pokémon suchen" style="width:200px"></div></div>
    ${L.extras.length ? `<h3>Shiny und Geschenke</h3><table class="rows nzg"><tbody>${L.extras.map((b) => `<tr><td>${soul ? `${esc(L.spieler[b.spieler - 1])} · ` : ""}${esc(b.extra === "shiny" ? "Shiny" : "Geschenk")}${b.ort ? ` · ${esc(b.ort)}` : ""}</td>
      ${zelle(null, b, 0)}</tr>`).join("")}</tbody></table>` : ""}
    ${nuzQuellen(d)}</div>`;
  header();
  autocomplete($("#nzq"), (r) => {
    const sp = soul ? +$("[data-nzsp]").value : 1;
    nuzSend("/api/nuzlocke/begegnung", {lauf: L.id, spieler: sp, form: r.id, ort: $("[data-nzort]").value, extra: $("[data-nzextra]").value,
      status: L.team.filter((b) => b.spieler === sp).length < 6 ? "team" : "box"});
  });
}
const nuzQuellen = (d) => `<p class="hint">Regeln nach ${d.quellen.map(([n, u]) => `<a href="${esc(u)}" target="_blank" rel="noopener noreferrer">${esc(n)} ↗</a>`).join(" und ")}.</p>`;
// Änderung schicken; die Antwort ist die ganze Ansicht. Bei einem Fehler die alte Ansicht wieder zeichnen
function nuzSend(weg, body) {
  return api(weg, body).then((d) => { if (location.hash.startsWith("#nuzlocke")) nuzRender(d); }).catch(ungespeichert(() => nuzRender(NUZ)));
}
const nuzEintrag = (el, body) => nuzSend("/api/nuzlocke/begegnung", Object.assign({lauf: NUZ.lauf.id, n: +el.closest("[data-n]").dataset.n}, body));
main.addEventListener("click", async (e) => {
  const b = e.target.closest("#nuz [data-nzact]");
  if (!b || !NUZ) return;
  const act = b.dataset.nzact, L = NUZ.lauf;
  if (act === "neu") nuzSend("/api/nuzlocke", {spiel: S.game, modus: b.dataset.modus, name: `${b.dataset.modus === "soullink" ? "Soul-Link" : "Nuzlocke"} ${NUZ.laeufe.length + 1}`}).then(() => { if (NUZ.lauf) location.replace(`#nuzlocke/${NUZ.lauf.id}`); });
  else if (act === "loeschen" && await ask(`Lauf „${L.name}“ löschen?`, `${L.begegnungen.length} Begegnungen gehen verloren.`, "Löschen", true))
    api("/api/nuzlocke/loeschen", {id: L.id}).then(() => { location.replace("#nuzlocke"); nuzView(); }).catch(ungespeichert());
  else if (act === "weg") nuzEintrag(b, {loeschen: true});
  else if (["team", "box", "tot"].includes(act)) nuzEintrag(b, {status: act});
});
main.addEventListener("change", (e) => {
  const t = e.target;
  if (!NUZ || !t.closest("#nuz")) return;
  const L = NUZ.lauf;
  if (t.matches("[data-nzlauf]")) location.hash = `#nuzlocke/${t.value}`;
  else if (t.matches("[data-nzname]")) nuzSend("/api/nuzlocke", {id: L.id, name: t.value});
  else if (t.matches("[data-nzstatus]")) nuzSend("/api/nuzlocke", {id: L.id, status: t.value});
  else if (t.matches("[data-nzregel]")) nuzSend("/api/nuzlocke", {id: L.id, regeln: {[t.dataset.nzregel]: t.value}});
  else if (t.matches("[data-nzboss]")) nuzSend("/api/nuzlocke", {id: L.id, besiegt: {trainer: +t.dataset.nzboss, ja: t.checked}});
  else if (t.matches("[data-nzspieler]")) nuzSend("/api/nuzlocke", {id: L.id, spieler: L.spieler.map((n, i) => i === +t.dataset.nzspieler ? t.value : n)});
  else if (t.matches("[data-nzneu]") && t.value) {
    const sp = +t.dataset.sp;
    nuzSend("/api/nuzlocke/begegnung", {lauf: L.id, spieler: sp, ort: t.closest("[data-ort]").dataset.ort, form: +t.value,
      status: L.team.filter((b) => b.spieler === sp).length < 6 ? "team" : "box"});
  }
  else if (t.matches("[data-nzf]")) nuzEintrag(t, {[t.dataset.nzf]: t.dataset.nzf === "level" ? (t.value === "" ? null : +t.value) : t.value});
});
main.addEventListener("toggle", (e) => { const el = e.target; if (el.dataset?.nzauf) store.set(el.dataset.nzauf, el.open); }, true);

/* ------------------------------------------------------------------ Typtabelle */
const PIN = {r: null, c: null}, MPIN = {r: null, c: null}, VPIN = {r: null, c: null}, APIN = {r: null, c: null}, IPIN = {r: null, c: null}, XPIN = {r: null, c: null}, DPIN = {r: null, c: null};
let MSORT = {k: "", dir: ""};
