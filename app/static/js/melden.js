/* Pokédex-Oberfläche: Einstellungen, Kasten „Benachrichtigungen“ über einen eigenen ntfy-Server (0.99.102). Was gemeldet wird,
   steht in app/melden.py. */
"use strict";
const MELDEN_ARTEN = [["sicherung", "Sicherung: seit drei Tagen keine neue oder Wiederherstellungstest gescheitert"],
  ["speicher", "Speicher: weniger als 1 GB frei; liegen mehrere Tools auf derselben Platte, reicht der Haken in einem"], ["abgleich", "Abgleich: seit zwei Tagen kein gelungener, obwohl einer fällig ist"],
  ["quellen", "Quelle: liefert seit einer Woche nichts mehr, davor schon"], ["fehler", "Pokédex: derselbe eigene Fehler an mehr als einem Tag"]];
function meldenBox(m) {
  const kopf = (info) => `<div class="bar"><h2>Benachrichtigungen</h2> ${info}</div>`;
  if (!m) return `<div class="box">${kopf(marke("warn", "nicht lesbar"))}<p class="hint">Der Server hat die Einstellungen dazu nicht geliefert.</p></div>`;
  const l = m.letzte;
  const haken = (k, text) => `<label class="md-h"><input type="checkbox" name="${k}"${m[k] ? " checked" : ""}> <span>${text}</span></label>`;
  const feld = (k, titel, wert, mehr = "") => `<label>${titel}<input name="${k}" value="${esc(wert)}" autocapitalize="none" autocomplete="off" spellcheck="false"${mehr}></label>`;
  return `<div class="box">${kopf(m.an ? (l?.fehler ? marke("bad", "kommen nicht an") : marke("ok", "an")) : `<span class="kinfo">aus</span>`)}
    <p class="hint">Meldet Störungen aufs Handy, über deinen eigenen ntfy-Server, jede einmal. Die Nachrichten gehen nur an die Adresse, die hier steht;
      wie du ntfy einrichtest, steht in der <a href="https://github.com/GreenkeeperX/pokedex/blob/main/docs/benachrichtigungen.md" target="_blank" rel="noopener noreferrer">Anleitung</a>.</p>
    <form id="meldform" class="md-form">
      ${haken("an", "<b>Benachrichtigungen einschalten</b>")}
      ${feld("server", "Adresse von ntfy", m.server, ` placeholder="https://ntfy.beispiel.de" inputmode="url"`)}
      ${feld("kanal", "Kanal", m.kanal || "pokedex", ` maxlength="64"`)}
      ${feld("token", "Token", "", ` type="password" placeholder="${m.token ? "gespeichert, zum Ändern neu eintragen" : "tk_…"}"`)}
      ${m.gemeinsam ? haken("eigen", `Eigene Adresse und eigenes Token nur für den Pokédex. ${m.eigen ? "Ohne Haken gilt der gemeinsame Zugang aller Tools" : "Ohne Haken gelten beide für alle Tools"}${
        S.meta?.zugang?.gemeinsam ? "" : "; ändern lassen sie sich dann nur an einem freigeschalteten Gerät"}.`) : ""}
      ${feld("adresse", "Adresse des Pokédex", m.adresse || location.origin, ` inputmode="url" data-tip="Öffnet sich, wenn du eine Nachricht antippst"`)}
      <div class="md-h md-arten" role="group" aria-label="Was gemeldet wird"><b>Was gemeldet wird</b>${MELDEN_ARTEN.map(([k, text]) => haken(k, text)).join("")}</div>
      ${haken("nacht", "Nachts still, 22 bis 8 Uhr; was ansteht, kommt am Morgen")}
      <div class="bar md-h"><button class="primary">Speichern</button> <button data-test="1">Speichern und Testnachricht senden</button>
        ${m.token ? `<button type="button" class="link" id="meldtoken">Token löschen</button>` : ""}</div>
    </form>
    <div id="meldmsg"></div>
    ${l ? `<p class="hint">Zuletzt ${esc(deTime(l.am))}: „${esc(l.titel)}“ ${l.fehler ? `<b class="errc">nicht angekommen.</b> ${esc(l.fehler)}` : "an ntfy übergeben"}</p>` : ""}</div>`;
}
/* nach dem Zeichnen der Einstellungen */
function meldenKlicks(m) {
  const form = $("#meldform");
  if (!form) return;
  const zeige = (art, text) => { const el = $("#meldmsg"); if (el) el.innerHTML = `<div class="note ${art}">${esc(text)}</div>`; };
  const los = async (body, test, fertig) => {
    const knoepfe = $$("button", form);
    knoepfe.forEach((b) => { b.disabled = true; });
    try { await api("/api/melden/einstellen", body); }
    catch (e) { knoepfe.forEach((b) => { b.disabled = false; }); zeige("stop", `Nicht gespeichert: ${e.message}`); return; }
    let art = "go", text = fertig;
    if (test) try { await api("/api/melden/test", {}); } catch (e) { art = "stop"; text = `Gespeichert, aber die Testnachricht kam nicht an: ${e.message}`; }
    await settingsView();
    zeige(art, text);
  };
  form.addEventListener("submit", (e) => {
    e.preventDefault();
    const f = form.elements, body = {zone: Intl.DateTimeFormat().resolvedOptions().timeZone || ""}, test = !!e.submitter?.dataset.test;
    for (const k of ["an", ...MELDEN_ARTEN.map(([k]) => k), "nacht"]) body[k] = f.namedItem(k).checked;
    if (f.namedItem("eigen")) body.eigen = f.namedItem("eigen").checked;
    for (const k of ["server", "kanal", "token", "adresse"]) body[k] = f.namedItem(k).value.trim();
    los(body, test, test ? "Gespeichert, Testnachricht an ntfy übergeben." : "Gespeichert.");
  });
  $("#meldtoken")?.addEventListener("click", async () => {
    if (!m?.gemeinsam || m.eigen || await ask("Token für alle Tools löschen?", "Es gilt auch für die anderen Tools. Verlangt dein ntfy-Server eines, kommen dort dann auch keine Nachrichten mehr an.", "Löschen", true))
      los({token_weg: true}, false, "Token gelöscht.");
  });
}
