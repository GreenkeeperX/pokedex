/* Eigene Stände für Gäste (Gast-Modus, seit 0.99.74; Regeln in app/bereich.py). Ein Gast sieht zuerst den fremden Stand. Will er
   etwas ändern, lehnt der Server ab, und die Seite fragt, ob er einen eigenen Pokédex anfangen will. Seit 0.99.75 dazu Konten
   (Stände mit Namen auf mehreren Geräten) und die Liste aller Stände für den Admin. */
"use strict";
/* Bereich.setze(b)      der Stand aus den Grunddaten ({moeglich, eigen, sicht, bis, …}; null am freigeschalteten Gerät): Zeile
                         unter der Kopfzeile, die immer sagt, wessen Stand zu sehen ist
   Bereich.frage(…)      nach einer abgelehnten Änderung (api): true, wenn die Seite gleich neu lädt
   Bereich.kasten(el)    Kasten „Dein Pokédex“ in den Einstellungen eines Gastes
   Bereich.verwaltung(el) „Stände für Gäste“ in den Einstellungen des Admins: Obergrenze, alle Stände, Konten */
const Bereich = (() => {
  const WEG = "/api/bereich", TITEL = "Möchtest du einen eigenen Pokédex anfangen?";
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
  async function wechseln(rumpf, path, body) {
    try { await api(WEG, rumpf); } catch (e) { Zugang.abgelehnt(e.message); return false; }
    wechselt = true;                                        // ab hier fragt niemand mehr nach, die Seite lädt gleich neu
    const mit = path && uebernehmen(path, body || {});
    if (mit) await api(path, mit).catch((e) => alert(`Der eigene Pokédex ist angelegt, aber diese Änderung ist nicht gespeichert: ${e.message}`));
    neuLaden();
    return true;
  }
  // Code eines Kontos, eingetippt oder aus dem geöffneten Link
  async function einloesen(code) {
    if (!stand) { Zugang.abgelehnt("Dieser Link ist für Gäste. An diesem Gerät änderst du den Stand des Pokédex selbst."); return; }
    const alt = !stand.eigen ? "" : stand.name ? ` Das Konto „${stand.name}“ ist hier danach abgemeldet.`
      : ` Dein bisheriger eigener Pokédex (${stand.eintraege === 1 ? "1 Eintrag" : `${stand.eintraege} Einträge`}) ist hier danach nicht mehr zu erreichen. Lade ihn vorher herunter, wenn du ihn behalten willst.`;
    if (await ask("Konto auf diesem Gerät nutzen?", `Du siehst dann hier denselben Pokédex wie auf den anderen Geräten des Kontos.${alt}`, "Konto nutzen", !!alt && !stand.name)) await wechseln({aktion: "einloesen", code});
  }
  const anfangen = (path, body) => wechseln({aktion: "anfangen"}, path, body);
  function frage(path, body, d) {
    if (wechselt) return Promise.resolve(false);
    if (offen) return offen;                                // mehrere Änderungen auf einmal: eine Frage
    const b = d.bereich;
    if ((!b.moeglich && !b.eigen) || (!b.eigen && sessionStorage.getItem("px.nurAnsehen"))) {
      Zugang.abgelehnt(b.moeglich ? `${d.error} „Eigenen anfangen“ steht oben auf der Seite.` : d.error);
      return Promise.resolve(false);
    }
    offen = (b.eigen
      ? ask("Zu deinem eigenen Pokédex wechseln?", "Du siehst gerade den fremden Stand, den du nicht ändern kannst.", "Zu meinem wechseln", false, "Weiter ansehen")
      : ask(TITEL, "Du siehst gerade einen fremden Stand, den du nicht ändern kannst. Dein eigener beginnt leer.", "Eigenen anfangen", false, "Nur weiter ansehen"))
      .then((ja) => {
        if (ja) return anfangen(path, body);
        if (!b.eigen) sessionStorage.setItem("px.nurAnsehen", "1");      // bis der Tab zugeht nicht noch einmal fragen
        return false;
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
      ? `<b>Dein eigener Pokédex</b> <span class="hint">${stand.name ? `Konto „${esc(stand.name)}“` : `bleibt bis ${tag(stand.bis)}, ${stand.eintraege > stand.wenig ? "jeder Besuch verlängert" : `ab ${stand.wenig + 1} Einträgen ${stand.tage} Tage`}`}</span> ${EXPORT("stl")} ${knopf("fremd", "fremden Stand ansehen")}`
      : `<b>Du siehst einen fremden Stand</b> <span class="hint">nur zum Ansehen</span> ${stand.eigen ? knopf("eigen", "zu meinem Pokédex") : stand.moeglich ? knopf("anfangen", "Eigenen anfangen") : ""}`}</div>`;
  }
  const regeln = (b) => b.name ? `<p class="hint">Das Konto liegt auf dem Server und verfällt nicht. „Abmelden“ löst nur diesen Browser davon, der Pokédex bleibt.
    Der Server sichert es täglich und hebt die Sicherungen 14 Tage auf. Wer diesen Pokédex betreibt, kann ihn ansehen und löschen.</p>` : `<p class="hint">Dein Pokédex liegt auf dem Server und gehört zu diesem Browser. Ohne Besuch löscht ihn der Server nach ${b.tage || 30} Tagen,
    mit höchstens ${b.wenig || 3} Einträgen schon nach einem Tag. Auf ein anderes Gerät nimmst du ihn als Datei mit: hier herunterladen, dort einlesen.
    Wer diesen Pokédex betreibt, kann ihn ansehen und löschen.</p>`;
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
    if (info) info.textContent = !b.eigen ? (b.moeglich ? "noch kein eigener" : "ausgeschaltet") : [b.name && `Konto „${b.name}“`, b.eintraege === 1 ? "1 Eintrag" : `${b.eintraege} Einträge`,
      !b.name && `bleibt bis ${tag(b.bis)}`, b.sicht === "fremd" && "gerade fremder Stand"].filter(Boolean).join(" · ");
    if (!b.moeglich && !b.eigen) { el.innerHTML = `<p>Du siehst den Stand dieses Pokédex. Eigene Stände für Gäste sind ausgeschaltet.</p>${KONTO}`; return; }
    el.innerHTML = b.eigen ? `<p>${b.name ? `Konto <b>„${esc(b.name)}“</b>: ` : ""}${b.eintraege} ${b.eintraege === 1 ? "Eintrag" : "Einträge"}, angefangen am ${tag(b.seit)}, ${b.name
        ? `auf ${b.geraete === 1 ? "einem Gerät" : `${b.geraete} Geräten`}.` : `bleibt ohne weiteren Besuch bis ${tag(b.bis)}.`}
        ${b.sicht === "fremd" ? "Gerade siehst du den fremden Stand." : ""}</p>
      <div class="bar">${b.sicht === "fremd" ? knopf("eigen", "Zu meinem Pokédex", "primary") : knopf("fremd", "Fremden Stand ansehen", "")}${EXPORT("btn")}${EINLESEN}${b.name
        ? knopf("code", "Weiteres Gerät", "") + knopf("abmelden", "abmelden", "") : knopf("loeschen", "löschen", "")}</div><div class="b-code" aria-live="polite"></div>${regeln(b)}${b.name ? "" : KONTO}`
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
        await api(WEG, {aktion: "anfangen"});               // ohne eigenen Stand legt das einen an, sonst zeigt es ihn
        await api("/api/restore", body);
        neuLaden();
      } catch (x) { Zugang.abgelehnt(x.message); }
    };
  }
  async function verwaltung(el, u) {
    if (!el) return;
    try { u = u || await api(WEG); } catch (e) { el.innerHTML = `<p class="hint">Stände für Gäste: nicht lesbar (${esc(e.message)}).</p>`; return; }
    const kb = (n) => `${Math.max(1, Math.round(n / 1024)).toLocaleString("de-DE")} KB`;
    const eintr = (n) => (n === null ? "nicht lesbar" : n === 1 ? "1 Eintrag" : `${n.toLocaleString("de-DE")} Einträge`);
    const zeile = (x) => `<div class="b-st" data-id="${x.id}"><div><b>${x.name ? esc(x.name) : `Gast ${x.id.slice(0, 4)}`}</b> <span class="hint">${[
      x.name && `Konto, ${x.geraete === 1 ? "1 Gerät" : `${x.geraete} Geräte`}`, eintr(x.eintraege), kb(x.bytes), `zuletzt da ${tag(x.zuletzt)}`, x.bis && `bleibt bis ${tag(x.bis)}`].filter(Boolean).join(" · ")}</span></div>
      <div class="bar"><button type="button" class="small" data-tun="behalten">${x.name ? "umbenennen" : "behalten"}</button><button type="button" class="small" data-tun="code">Gerät koppeln</button>${
      EXPORT("btn small", x.id)}<button type="button" class="small" data-tun="loeschen">löschen</button></div></div>`;
    // Sicherungen der Konten (app/kontensicherung.py), auch die gelöschter Konten
    const kopien = (s) => `<div class="b-st" data-id="${s.id}"><div><b>${esc(s.name)}</b>${s.geloescht ? ` <span class="hint">gelöscht</span>` : ""}</div>
      <div class="bar"><select aria-label="Sicherung von ${esc(s.name)}">${s.kopien.map((k) => `<option value="${k.kopie}">${esc(deTime(k.zeit))}${k.kopie.length > 8 ? " (vor Änderung)" : ""}</option>`).join("")}</select>
      <button type="button" class="small" data-tun="zurueckholen">zurückholen</button></div></div>`;
    const offen = $("details.b-sich", el)?.open;
    el.innerHTML = `<h3>Stände für Gäste</h3><div class="bar"><label>höchstens <input type="number" min="0" max="${u.grenze}" value="${u.hoechstens}" style="width:64px"></label>
        <button type="button" data-tun="anlegen" data-tip="Legt einen eigenen, leeren Pokédex mit einem Namen an, etwa für jemanden aus der Familie, und zeigt dafür einen QR-Code zum Einladen. Deiner bleibt, wie er ist.">Konto anlegen</button></div>
      ${u.staende.length ? u.staende.map(zeile).join("") : `<p class="hint">Noch hat niemand einen eigenen Pokédex angefangen.</p>`}
      <div class="b-code" aria-live="polite"></div>
      ${u.sicherungen.length ? `<details class="sub b-sich"${offen ? " open" : ""}><summary>Sicherungen der Konten</summary>${u.sicherungen.map(kopien).join("")}
        <p class="hint">Täglich eine je Konto, dazu eine vor dem Löschen und vor dem Zurückholen. Die Sicherungen eines gelöschten Kontos bleiben 14 Tage.</p></details>` : ""}
      <p class="hint">Im Gast-Modus kann sich jeder Gast einen eigenen Pokédex anlegen; deinen ändert er nie. Nach ${u.tage} Tagen ohne Besuch löscht der Server ihn,
        und ist kein Platz mehr, fällt der am längsten unbenutzte weg. 0 schaltet eigene Stände ab.
        Ein Konto hat einen Namen, verfällt nicht, zählt nicht mit und gilt auf mehreren Geräten. „Behalten“ macht aus dem Stand eines Gastes ein Konto.</p>`;
    const sende = async (rumpf) => { try { return await api(WEG, rumpf); } catch (x) { Zugang.abgelehnt(x.message); return null; } };
    $("input", el).onchange = async (e) => {
      try { S.meta.einstellungen = await api("/api/einstellungen", {gaststaende: +e.target.value}); } catch (x) { hinweis(x.message); }
      verwaltung(el);
    };
    el.onclick = async (e) => {
      const was = e.target.closest("[data-tun]")?.dataset.tun;
      if (!was) return;
      const zeile = e.target.closest(".b-st"), id = zeile?.dataset.id, x = u.staende.find((s) => s.id === id), wer = x && (x.name || `Gast ${id.slice(0, 4)}`);
      let name, kopie;
      if (was === "zurueckholen") {
        const s = u.sicherungen.find((s) => s.id === id), feld = $("select", zeile);
        kopie = feld.value;
        if (!await ask(`„${s.name}“ zurückholen?`, `Stand der Sicherung vom ${feld.selectedOptions[0].textContent}. ${s.geloescht ? "Das Konto entsteht neu; seine Geräte brauchen eine neue Einladung."
          : "Das ersetzt, was jetzt in diesem Konto steht. Der jetzige Stand wird vorher gesichert."}`, "Zurückholen", !s.geloescht)) return;
        name = s.name;
      }
      if (was === "anlegen" || was === "behalten") {
        name = await askText(was === "anlegen" ? "Konto anlegen" : x.name ? "Konto umbenennen" : `„${wer}“ behalten`, "Name des Kontos", x?.name || "", was === "anlegen" ? "Anlegen" : "Speichern");
        if (!name) return;
      }
      if (was === "loeschen" && !await ask(`„${wer}“ löschen?`, `${x.name ? `${eintr(x.eintraege)}. 14 Tage lang lässt sich das Konto unter „Sicherungen der Konten“ zurückholen.`
        : `Alles in diesem Pokédex geht verloren (${eintr(x.eintraege)}).`} Deiner bleibt, wie er ist.`, "Löschen", true)) return;
      const neu = await sende({aktion: was, id, name, kopie});
      if (!neu) return;
      await verwaltung(el, neu);
      if (neu.code) $(".b-code", el).innerHTML = `<p><b>Einladung für „${esc(name || wer)}“</b></p>${teilen(neu, "Am anderen Gerät")}${S.meta?.zugang?.an ? "" : `<p class="hint">Einladungen wirken erst, wenn der Gast-Modus eingeschaltet ist.</p>`}`;
    };
  }
  document.addEventListener("click", async (e) => {
    const was = e.target.closest("[data-bereich]")?.dataset.bereich;
    if (!was) return;
    if (was === "anfangen") { if (await ask(TITEL, "Er beginnt leer. Der fremde Stand bleibt zum Ansehen, oben schaltest du um.", "Eigenen anfangen")) await anfangen(); }
    else if (was === "loeschen") { if (await ask("Deinen Pokédex löschen?", "Alle deine Einträge gehen verloren. Lade ihn vorher herunter, wenn du ihn behalten willst.", "Löschen", true)) await wechseln({aktion: "loeschen"}); }
    else if (was === "abmelden") { if (await ask("Dieses Gerät abmelden?", "Das Konto und seine Einträge bleiben. Zurück kommst du mit einem neuen Code von einem anderen Gerät des Kontos.", "Abmelden")) await wechseln({aktion: "abmelden"}); }
    else if (was === "code") {
      try { $("#bereich .b-code").innerHTML = teilen(await api(WEG, {aktion: "code"}), "Am neuen Gerät"); } catch (x) { Zugang.abgelehnt(x.message); }
    } else await wechseln({aktion: "zeigen", sicht: was});
  });
  return {setze, frage, kasten, verwaltung};
})();
