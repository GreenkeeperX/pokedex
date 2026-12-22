/* Eigene Stände für Gäste (Gast-Modus, seit 0.99.74; Regeln in app/bereich.py). Ein Gast sieht zuerst den fremden Stand. Will er
   etwas ändern, lehnt der Server ab, und die Seite fragt, ob er einen eigenen Pokédex anfangen will. */
"use strict";
/* Bereich.setze(b)      der Stand aus den Grunddaten ({moeglich, eigen, sicht, bis, …}; null am freigeschalteten Gerät): Zeile
                         unter der Kopfzeile, die immer sagt, wessen Stand zu sehen ist
   Bereich.frage(…)      nach einer abgelehnten Änderung (api): true, wenn die Seite gleich neu lädt
   Bereich.kasten(el)    Kasten „Dein Pokédex“ in den Einstellungen eines Gastes
   Bereich.verwaltung(el) Zeile „Stände für Gäste“ in den Einstellungen des Admins */
const Bereich = (() => {
  const WEG = "/api/bereich", TITEL = "Möchtest du einen eigenen Pokédex anfangen?";
  let stand = null, offen = null, wechselt = false;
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
  const anfangen = (path, body) => wechseln({aktion: "anfangen"}, path, body);
  function frage(path, body, d) {
    if (wechselt) return Promise.resolve(false);
    if (offen) return offen;                                // mehrere Änderungen auf einmal: eine Frage
    const b = d.bereich;
    if (!b.moeglich || (!b.eigen && sessionStorage.getItem("px.nurAnsehen"))) {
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
  const EXPORT = (cls) => `<a class="${cls}" href="/api/export" download>herunterladen</a>`;
  function setze(b) {
    stand = b || null;
    const el = $("#stand");
    if (!el) return;
    el.innerHTML = !stand ? "" : `<div class="stz${stand.sicht === "eigen" ? " eigen" : ""}">${stand.sicht === "eigen"
      ? `<b>Dein eigener Pokédex</b> <span class="hint">bleibt bis ${tag(stand.bis)}, ${stand.eintraege > stand.wenig ? "jeder Besuch verlängert" : `ab ${stand.wenig + 1} Einträgen ${stand.tage} Tage`}</span> ${EXPORT("stl")} ${knopf("fremd", "fremden Stand ansehen")}`
      : `<b>Du siehst einen fremden Stand</b> <span class="hint">nur zum Ansehen</span> ${stand.eigen ? knopf("eigen", "zu meinem Pokédex") : stand.moeglich ? knopf("anfangen", "Eigenen anfangen") : ""}`}</div>`;
  }
  const regeln = (b) => `<p class="hint">Dein Pokédex liegt auf dem Server und gehört zu diesem Browser. Ohne Besuch löscht ihn der Server nach ${b.tage || 30} Tagen,
    mit höchstens ${b.wenig || 3} Einträgen schon nach einem Tag. Auf ein anderes Gerät nimmst du ihn als Datei mit: hier herunterladen, dort einlesen.</p>`;
  const EINLESEN = `<label class="btn filebtn">Datei einlesen <input type="file" accept="application/json,.json" hidden></label>`;
  async function kasten(el) {
    if (!el) return;
    let b;
    try { b = await api(WEG); } catch (e) { el.innerHTML = `<p class="hint">Nicht lesbar (${esc(e.message)}).</p>`; return; }
    if (!b.moeglich) { el.innerHTML = `<p>Du siehst den Stand dieses Pokédex. Eigene Stände für Gäste sind ausgeschaltet.</p>`; return; }
    el.innerHTML = b.eigen ? `<p>${b.eintraege} ${b.eintraege === 1 ? "Eintrag" : "Einträge"}, angefangen am ${tag(b.seit)}, bleibt ohne weiteren Besuch bis ${tag(b.bis)}.
        ${b.sicht === "fremd" ? "Gerade siehst du den fremden Stand." : ""}</p>
      <div class="bar">${b.sicht === "fremd" ? knopf("eigen", "Zu meinem Pokédex", "primary") : knopf("fremd", "Fremden Stand ansehen", "")}${EXPORT("btn")}${EINLESEN}${knopf("loeschen", "löschen", "")}</div>${regeln(b)}`
      : `<p>Du siehst einen fremden Stand. Du kannst einen eigenen Pokédex anfangen; er beginnt leer, der fremde bleibt zum Ansehen.</p>
      <div class="bar">${knopf("anfangen", "Eigenen anfangen", "primary")}${EINLESEN}</div>${regeln(b)}`;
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
  async function verwaltung(el) {
    if (!el) return;
    let u;
    try { u = await api(WEG); } catch (e) { el.innerHTML = `<p class="hint">Stände für Gäste: nicht lesbar (${esc(e.message)}).</p>`; return; }
    el.innerHTML = `<h3>Stände für Gäste</h3><div class="bar"><label>höchstens <input type="number" min="0" max="${u.grenze}" value="${u.hoechstens}" style="width:64px"></label>
        <span class="hint">${u.anzahl} angelegt</span></div>
      <p class="hint">Im Gast-Modus kann sich jeder Gast einen eigenen Pokédex anlegen; deinen ändert er nie. Nach ${u.tage} Tagen ohne Besuch löscht der Server ihn,
        und ist kein Platz mehr, fällt der am längsten unbenutzte weg. 0 schaltet eigene Stände ab.</p>`;
    $("input", el).onchange = async (e) => {
      try { S.meta.einstellungen = await api("/api/einstellungen", {gaststaende: +e.target.value}); } catch (x) { hinweis(x.message); }
      verwaltung(el);
    };
  }
  document.addEventListener("click", async (e) => {
    const was = e.target.closest("[data-bereich]")?.dataset.bereich;
    if (!was) return;
    if (was === "anfangen") { if (await ask(TITEL, "Er beginnt leer. Der fremde Stand bleibt zum Ansehen, oben schaltest du um.", "Eigenen anfangen")) await anfangen(); }
    else if (was === "loeschen") { if (await ask("Deinen Pokédex löschen?", "Alle deine Einträge gehen verloren. Lade ihn vorher herunter, wenn du ihn behalten willst.", "Löschen", true)) await wechseln({aktion: "loeschen"}); }
    else await wechseln({aktion: "zeigen", sicht: was});
  });
  return {setze, frage, kasten, verwaltung};
})();
