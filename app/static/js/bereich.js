/* Konten der Gäste (Gast-Modus, seit 0.99.74; Regeln in app/bereich.py). Ein Gast sieht zuerst den fremden Stand. Will er etwas
   ändern, lehnt der Server ab, und die Seite fragt, ob er einen eigenen Pokédex anfangen will. Seit 0.99.85 ist jeder eigene Pokédex
   gleich ein Konto mit Namen, auf mehreren Geräten nutzbar. Dazu die Liste aller Konten für den Admin. */
"use strict";
/* Bereich.setze(b)      der Stand aus den Grunddaten ({moeglich, eigen, sicht, bis, …}; null am freigeschalteten Gerät): Zeile
                         unter der Kopfzeile, die immer sagt, wessen Stand zu sehen ist
   Bereich.frage(…)      nach einer abgelehnten Änderung (api): true, wenn die Seite gleich neu lädt
   Bereich.kasten(el)    Kasten „Dein Pokédex“ in den Einstellungen eines Gastes
   Bereich.verwaltung(el) „Konten“ in den Einstellungen des Admins: Obergrenze, alle Konten, Sicherungen */
const Bereich = (() => {
  const WEG = "/api/bereich", TITEL = "Möchtest du einen eigenen Pokédex anfangen?", NAME = "Name, zum Beispiel dein Vorname",
    VOLL = "Alle Plätze für eigene Pokédexe sind gerade belegt.";
  let stand = null, offen = null, wechselt = false, link = Zugang.ausLink("konto");
  const tag = (t) => String(t || "").split("-").reverse().join(".");
  /* Welche abgelehnte Änderung gilt nach dem Anfangen gleich mit? Nur was etwas hinzufügt und nicht an einem Eintrag des
     fremden Stands hängt (Nummern von Teams, Jagden und Läufen gibt es im eigenen nicht) */
  function uebernehmen(path, body) {
    const p = path.replace("/api/", "");
    if (["gefangen", "schillernd", "alpha", "favoriten", "gefunden"].includes(p)) return body.an === false ? null : body;
    if (p === "teams") return Object.assign({}, body, {id: null});
    if (["jagd", "nuzlocke"].includes(p)) return body.id ? null : body;
    return p === "kampftagebuch" ? body : null;
  }
  // Das Team im Browser gehört zu keinem gespeicherten Team des anderen Stands mehr
  function neuLaden() {
    if (S.team.tid) { S.team.tid = null; S.team.dirty = false; store.set("team", S.team); }
    location.reload();
  }
  // Nach dem Namen fragen und das Konto anlegen; ist der Name vergeben, noch einmal mit der Meldung. null: abgebrochen
  async function neuesKonto(titel, text, nein) {
    for (let name = "", grund = ""; ;) {
      name = await dialogBox(titel, grund || text, "Eigenen anfangen", false, {label: NAME, value: name, max: 40}, nein);
      if (!name) return null;
      try { return await api(WEG, {aktion: "anfangen", name}); } catch (e) {
        if (!/gibt es schon/.test(e.message)) throw e;
        grund = `${e.message} Bitte einen anderen Namen nehmen.`;
      }
    }
  }
  // tun: Anfrage an den Server; danach gilt die abgelehnte Änderung (path, body) gleich mit, und die Seite lädt neu
  async function wechseln(tun, path, body) {
    try { if (!await (typeof tun === "function" ? tun() : api(WEG, tun))) return null; } catch (e) { Zugang.abgelehnt(e.message); return false; }
    wechselt = true;                                        // ab hier fragt niemand mehr nach, die Seite lädt gleich neu
    const mit = path && uebernehmen(path, body || {});
    if (mit) await api(path, mit).catch((e) => alert(`Der eigene Pokédex ist angelegt, aber diese Änderung ist nicht gespeichert: ${e.message}`));
    neuLaden();
    return true;
  }
  // Code eines Kontos, eingetippt oder aus dem geöffneten Link
  async function einloesen(code) {
    if (!stand) { Zugang.abgelehnt("Dieser Link ist für Gäste. An diesem Gerät änderst du den Stand des Pokédex selbst."); return; }
    const alt = stand.eigen ? ` Das Konto „${stand.name}“ (${stand.eintraege === 1 ? "1 Eintrag" : `${stand.eintraege} Einträge`}) ist hier danach abgemeldet.${letztes(stand)}` : "";
    if (await ask("Konto auf diesem Gerät nutzen?", `Du siehst dann hier denselben Pokédex wie auf den anderen Geräten des Kontos.${alt}`, "Konto nutzen", stand.eigen && stand.geraete < 2)) await wechseln({aktion: "einloesen", code});
  }
  // Meldet sich das einzige Gerät ab, kommt niemand mehr von selbst in das Konto
  const letztes = (b) => (b.geraete > 1 ? "" : " Es ist das einzige Gerät dieses Kontos: Zurück kommst du dann nur mit einem Code von dem, der diesen Pokédex betreibt.");
  function frage(path, body, d) {
    if (wechselt) return Promise.resolve(false);
    if (offen) return offen;                                // mehrere Änderungen auf einmal: eine Frage
    const b = d.bereich;
    if (b.voll) { Zugang.abgelehnt(`${d.error} ${VOLL}`); return Promise.resolve(false); }
    if ((!b.moeglich && !b.eigen) || (!b.eigen && sessionStorage.getItem("px.nurAnsehen"))) {
      Zugang.abgelehnt(b.moeglich ? `${d.error} „Eigenen anfangen“ steht oben auf der Seite.` : d.error);
      return Promise.resolve(false);
    }
    offen = (b.eigen
      ? ask("Zu deinem eigenen Pokédex wechseln?", "Du siehst gerade den fremden Stand, den du nicht ändern kannst.", "Zu meinem wechseln", false, "Weiter ansehen")
        .then((ja) => ja && wechseln({aktion: "zeigen", sicht: "eigen"}, path, body))
      : wechseln(() => neuesKonto(TITEL, "Du siehst gerade einen fremden Stand, den du nicht ändern kannst. Dein eigener beginnt leer.", "Nur weiter ansehen"), path, body))
      .then((ja) => {
        if (ja === null) sessionStorage.setItem("px.nurAnsehen", "1");   // bis der Tab zugeht nicht noch einmal fragen
        return !!ja;
      }).finally(() => { offen = null; });
    return offen;
  }
  const knopf = (was, text, cls = "link") => `<button type="button" class="${cls}" data-bereich="${was}">${text}</button>`;
  const EXPORT = (cls, id = "") => `<a class="${cls}" href="/api/export${id && `?stand=${id}`}" download>herunterladen</a>`;
  function setze(b) {
    stand = b || null;
    if (link) { const code = link; link = ""; einloesen(code); }
    const el = $("#stand");
    if (!el) return;
    el.innerHTML = !stand ? "" : `<div class="stz${stand.sicht === "eigen" ? " eigen" : ""}">${stand.sicht === "eigen"
      ? `<b>Dein eigener Pokédex</b> <span class="hint">Konto „${esc(stand.name)}“${stand.bis ? `, noch fast leer: bleibt erst ab ${stand.wenig + 1} Einträgen oder einem Team dauerhaft` : ""}</span> ${EXPORT("stl")} ${knopf("fremd", "fremden Stand ansehen")}`
      : `<b>Du siehst einen fremden Stand</b> <span class="hint">nur zum Ansehen</span> ${stand.eigen ? knopf("eigen", "zu meinem Pokédex") : stand.voll ? `<span class="hint">${VOLL}</span>` : stand.moeglich ? knopf("anfangen", "Eigenen anfangen") : ""}`}</div>`;
  }
  const regeln = (b) => `<p class="hint">Dein Pokédex liegt als Konto auf dem Server, ${b.eigen ? "„Weiteres Gerät“ öffnet ihn" : "du öffnest ihn später"} auch auf dem Handy oder einem anderen PC. „Abmelden“ löst nur
    diesen Browser davon. ${!b.eigen || b.selbst ? `Mit höchstens ${b.wenig || 3} Einträgen und ohne Team, Shiny-Jagd oder Nuzlocke-Lauf löscht der Server das Konto nach einem Tag ohne
    Besuch, sonst bleibt es. Ein Eintrag ist zum Beispiel ein gefangenes Pokémon oder ein Favorit.` : "Es verfällt nicht."} Der Server sichert Konten täglich und hebt jeden Stand 14 Tage auf. Wer diesen Pokédex betreibt, kann dein Konto ansehen und löschen.</p>`;
  const KONTO = `<details class="sub"><summary>Ich habe einen Code für ein Konto</summary><form class="zg-form"><label>Code <input name="code" autocomplete="off" autocapitalize="characters"
    spellcheck="false" maxlength="12" placeholder="XXXX-XXXX" required></label><button class="primary" type="submit">Konto nutzen</button></form></details>`;
  const teilen = (d, wo) => `${Zugang.teilen(d.code, "konto")}<p class="hint">${wo} den QR-Code mit der Kamera oder den Link öffnen, oder den Code in den Einstellungen unter „Dein Pokédex“ eingeben. Er gilt einmal, ${d.stunden} Stunden lang.</p>`;
  const EINLESEN = `<label class="btn filebtn">Datei einlesen <input type="file" accept="application/json,.json" hidden></label>`;
  async function kasten(el) {
    if (!el) return;
    let b;
    try { b = await api(WEG); } catch (e) { el.innerHTML = `<p class="hint">Nicht lesbar (${esc(e.message)}).</p>`; return; }
    el.onsubmit = (e) => { e.preventDefault(); einloesen(e.target.elements.code.value); };
    const info = $("#bereichinfo");
    if (info) info.textContent = !b.eigen ? (b.voll ? "alle Plätze belegt" : b.moeglich ? "noch kein eigener" : "ausgeschaltet") : [`Konto „${b.name}“`, b.eintraege === 1 ? "1 Eintrag" : `${b.eintraege} Einträge`,
      b.sicht === "fremd" && "gerade fremder Stand"].filter(Boolean).join(" · ");
    if (!b.moeglich && !b.eigen) { el.innerHTML = `<p>Du siehst den Stand dieses Pokédex. Eigene Konten für Gäste sind ausgeschaltet.</p>${KONTO}`; return; }
    if (b.voll) { el.innerHTML = `<p>Du siehst einen fremden Stand. ${VOLL} Wer diesen Pokédex betreibt, kann Platz schaffen.</p>${KONTO}`; return; }
    el.innerHTML = b.eigen ? `<p>Konto <b>„${esc(b.name)}“</b>: ${b.eintraege} ${b.eintraege === 1 ? "Eintrag" : "Einträge"}, angefangen am ${tag(b.seit)}, auf ${b.geraete === 1 ? "einem Gerät" : `${b.geraete} Geräten`}.
        ${b.bis ? `Ohne weiteren Besuch bleibt es nur bis ${tag(b.bis)}, weil es fast leer ist.` : ""}
        ${b.sicht === "fremd" ? "Gerade siehst du den fremden Stand." : ""}</p>
      <div class="bar">${b.sicht === "fremd" ? knopf("eigen", "Zu meinem Pokédex", "primary") : knopf("fremd", "Fremden Stand ansehen", "")}${EXPORT("btn")}${EINLESEN}${knopf("code", "Weiteres Gerät", "")}${knopf("abmelden", "abmelden", "")}${
        b.selbst ? knopf("loeschen", "löschen", "") : ""}</div><div class="b-code" aria-live="polite"></div>${regeln(b)}${KONTO}`
      : `<p>Du siehst einen fremden Stand. Du kannst einen eigenen Pokédex anfangen; er beginnt leer, der fremde bleibt zum Ansehen.</p>
      <div class="bar">${knopf("anfangen", "Eigenen anfangen", "primary")}${EINLESEN}</div>${regeln(b)}${KONTO}`;
    $("input[type=file]", el).onchange = async (e) => {
      const file = e.target.files[0];
      e.target.value = "";
      if (!file) return;
      if (file.size > 2e6) { Zugang.abgelehnt("Die Datei ist zu groß: Ein eigener Pokédex fasst höchstens 1 MB."); return; }     // server.GAST_RUMPF_MAX
      let body;
      try { body = JSON.parse(await file.text()); } catch (x) { Zugang.abgelehnt("Keine lesbare JSON-Datei."); return; }
      const n = (k) => (Array.isArray(body?.[k]) ? body[k].length : 0);
      if (body?.app !== "pokedex") { Zugang.abgelehnt("Das ist keine Datei aus dem Pokédex."); return; }
      if (!await ask("Datei in deinen Pokédex einlesen?", `${n("teams")} Teams, ${n("favoriten")} Favoriten, ${n("gefangen")} in der Sammlung.${b.eigen ? " Das ersetzt, was in deinem Pokédex steht." : ""}`, "Einlesen", b.eigen)) return;
      try {
        if (b.eigen) await api(WEG, {aktion: "zeigen", sicht: "eigen"});
        else if (!await neuesKonto("Konto für die Datei anlegen", "Der Inhalt der Datei kommt in dein neues Konto.")) return;
        await api("/api/restore", body);
        neuLaden();
      } catch (x) { Zugang.abgelehnt(x.message); }
    };
  }
  async function verwaltung(el, u) {
    if (!el) return;
    try { u = u || await api(WEG); } catch (e) { el.innerHTML = `<p class="hint">Konten: nicht lesbar (${esc(e.message)}).</p>`; return; }
    const kb = (n) => `${Math.max(1, Math.round(n / 1024)).toLocaleString("de-DE")} KB`;
    const eintr = (n) => (n === null ? "nicht lesbar" : n === 1 ? "1 Eintrag" : `${n.toLocaleString("de-DE")} Einträge`);
    const zeile = (x) => `<div class="b-st" data-id="${x.id}"><div><b>${esc(x.name)}</b> <span class="hint">${[
      x.gast && "von einem Gast angefangen", x.geraete === 1 ? "1 Gerät" : `${x.geraete} Geräte`, eintr(x.eintraege), kb(x.bytes), `zuletzt da ${tag(x.zuletzt)}`, x.bis && `verfällt nach dem ${tag(x.bis)}`].filter(Boolean).join(" · ")}</span></div>
      <div class="bar"><button type="button" class="small" data-tun="umbenennen">umbenennen</button><button type="button" class="small" data-tun="code">Gerät koppeln</button>${
      EXPORT("btn small", x.id)}<button type="button" class="small" data-tun="loeschen">löschen</button></div></div>`;
    // Sicherungen der Konten (app/kontensicherung.py), auch die gelöschter Konten
    const kopien = (s) => `<div class="b-st" data-id="${s.id}"><div><b>${esc(s.name)}</b>${s.geloescht ? ` <span class="hint">gelöscht</span>` : ""}</div>
      <div class="bar"><select aria-label="Sicherung von ${esc(s.name)}">${s.kopien.map((k) => `<option value="${k.kopie}">${esc(deTime(k.zeit))}${k.kopie.length > 8 ? " (vor Änderung)" : ""}</option>`).join("")}</select>
      <button type="button" class="small" data-tun="zurueckholen">zurückholen</button></div></div>`;
    const offen = $("details.b-sich", el)?.open;
    el.innerHTML = `<h3>Konten <span class="hint">${u.staende.length}${u.hoechstens ? ` von ${u.hoechstens}` : ""}</span></h3><div class="bar"><label>höchstens <input type="number" min="0" max="${u.grenze}" value="${u.hoechstens}" style="width:64px"></label>
        <button type="button" data-tun="anlegen" data-tip="Legt einen eigenen, leeren Pokédex mit einem Namen an, etwa für jemanden aus der Familie, und zeigt dafür einen QR-Code zum Einladen. Deiner bleibt, wie er ist.">Konto anlegen</button></div>
      ${u.hoechstens && u.staende.length >= u.hoechstens ? `<div class="note warn">Alle ${u.hoechstens} Plätze sind belegt, neue Konten gehen gerade nicht. Lösche eines oder erlaube mehr.</div>` : ""}
      ${u.staende.length ? u.staende.map(zeile).join("") : `<p class="hint">Noch gibt es keine Konten.</p>`}
      <div class="b-code" aria-live="polite"></div>
      ${u.sicherungen.length ? `<details class="sub b-sich"${offen ? " open" : ""}><summary>Sicherungen der Konten</summary>${u.sicherungen.map(kopien).join("")}
        <p class="hint">Täglich eine je Konto, dazu eine vor dem Löschen und vor dem Zurückholen. Die Sicherungen eines gelöschten Kontos bleiben 14 Tage.</p></details>` : ""}
      <p class="hint">Im Gast-Modus kann jeder Gast selbst ein Konto mit eigenem Pokédex anfangen; deinen ändert er nie. Ein neues Konto
        verdrängt nie ein vorhandenes: Sind alle Plätze belegt, löschst du eines oder erlaubst mehr. Das Konto eines Gastes mit höchstens ${u.wenig} Einträgen verfällt nach einem Tag ohne
        Besuch, außer es enthält ein Team, eine Shiny-Jagd oder einen Nuzlocke-Lauf. Ein Eintrag ist zum Beispiel ein gefangenes Pokémon, ein Favorit oder ein Kartenfund.
        Bei 0 können Gäste keine Konten anfangen, und ihre vorhandenen ruhen.</p>`;
    const sende = async (rumpf) => { try { return await api(WEG, rumpf); } catch (x) { Zugang.abgelehnt(x.message); return null; } };
    $("input", el).onchange = async (e) => {
      try { S.meta.einstellungen = await api("/api/einstellungen", {gaststaende: +e.target.value}); } catch (x) { hinweis(x.message); }
      verwaltung(el);
    };
    el.onclick = async (e) => {
      const was = e.target.closest("[data-tun]")?.dataset.tun;
      if (!was) return;
      const zeile = e.target.closest(".b-st"), id = zeile?.dataset.id, x = u.staende.find((s) => s.id === id), wer = x?.name;
      let name, kopie;
      if (was === "zurueckholen") {
        const s = u.sicherungen.find((s) => s.id === id), feld = $("select", zeile);
        kopie = feld.value;
        if (!await ask(`„${s.name}“ zurückholen?`, `Stand der Sicherung vom ${feld.selectedOptions[0].textContent}. ${s.geloescht ? "Das Konto entsteht neu; seine Geräte brauchen eine neue Einladung."
          : "Das ersetzt, was jetzt in diesem Konto steht. Der jetzige Stand wird vorher gesichert."}`, "Zurückholen", !s.geloescht)) return;
        name = s.name;
      }
      if (was === "anlegen" || was === "umbenennen") {
        name = await askText(was === "anlegen" ? "Konto anlegen" : "Konto umbenennen", "Name des Kontos", x?.name || "", was === "anlegen" ? "Anlegen" : "Speichern");
        if (!name) return;
      }
      if (was === "loeschen" && !await ask(`„${wer}“ löschen?`, `${eintr(x.eintraege)}. ${x.bis ? "Das Konto ist fast leer und wird vorher nicht gesichert." : "14 Tage lang lässt sich das Konto unter „Sicherungen der Konten“ zurückholen."} Deiner bleibt, wie er ist.`, "Löschen", true)) return;
      const neu = await sende({aktion: was, id, name, kopie});
      if (!neu) return;
      await verwaltung(el, neu);
      if (neu.code) $(".b-code", el).innerHTML = `<p><b>Einladung für „${esc(name || wer)}“</b></p>${teilen(neu, "Am anderen Gerät")}${S.meta?.zugang?.an ? "" : `<p class="hint">Einladungen wirken erst, wenn der Gast-Modus eingeschaltet ist.</p>`}`;
    };
  }
  document.addEventListener("click", async (e) => {
    const was = e.target.closest("[data-bereich]")?.dataset.bereich;
    if (!was) return;
    if (was === "anfangen") { await wechseln(() => neuesKonto(TITEL, "Er beginnt leer. Der fremde Stand bleibt zum Ansehen, oben schaltest du um.")); }
    else if (was === "loeschen") { if (await ask("Deinen Pokédex löschen?", "Er verschwindet auf allen Geräten des Kontos. Lade ihn vorher herunter, wenn du ihn behalten willst.", "Löschen", true)) await wechseln({aktion: "loeschen"}); }
    else if (was === "abmelden") { if (await ask("Dieses Gerät abmelden?", `Das Konto und seine Einträge bleiben.${letztes(stand) || " Zurück kommst du mit einem neuen Code von einem anderen Gerät des Kontos."}`, "Abmelden")) await wechseln({aktion: "abmelden"}); }
    else if (was === "code") {
      try { $("#bereich .b-code").innerHTML = teilen(await api(WEG, {aktion: "code"}), "Am neuen Gerät"); } catch (x) { Zugang.abgelehnt(x.message); }
    } else await wechseln({aktion: "zeigen", sicht: was});
  });
  return {setze, frage, kasten, verwaltung};
})();
