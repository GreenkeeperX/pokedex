/* Pokédex-Oberfläche: Einstellungen, Kasten „Benachrichtigungen“ über einen eigenen ntfy-Server (0.99.102). Was gemeldet wird,
   steht in app/melden.py, der Aufbau des Formulars in js/meldeform.js (gemeinsamer Baustein, 0.99.117). */
"use strict";
const MELDEN_ARTEN = [["Störungen", [["sicherung", "Sicherung: seit drei Tagen keine neue oder Wiederherstellungstest fehlgeschlagen"],
  ["speicher", "Speicher: weniger als 1 GB frei; liegen mehrere Tools auf derselben Platte, reicht der Haken in einem"], ["abgleich", "Abgleich: seit zwei Tagen kein gelungener, obwohl einer fällig ist"],
  ["quellen", "Quelle: liefert seit einer Woche nichts mehr, davor schon"], ["fehler", "Pokédex: derselbe eigene Fehler an mehr als einem Tag"]]]];
function meldenBox(m) {
  const kopf = (info) => `<div class="bar"><h2>Benachrichtigungen</h2> ${info}</div>`;
  if (!m) return `<div class="box">${kopf(marke("warn", "nicht lesbar"))}<p class="hint">Der Server hat die Einstellungen dazu nicht geliefert.</p></div>`;
  const [art, text] = Meldeform.marke(m);
  return `<div class="box">${kopf(art ? marke(art, text) : `<span class="kinfo">${text}</span>`)}<div id="meldform">${Meldeform.html(m, {was: "Störungen",
    hilfe: "https://github.com/GreenkeeperX/pokedex/blob/main/docs/benachrichtigungen.md", kanal: "pokedex", fuer: "den Pokédex", von: "des Pokédex",
    darf: S.meta?.zugang?.gemeinsam, arten: MELDEN_ARTEN, zeit: deTime})}</div><div id="meldmsg"></div></div>`;
}
/* nach dem Zeichnen der Einstellungen */
function meldenKlicks() {
  $("#meldform form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const r = await Meldeform.senden(e.target, !!e.submitter?.dataset.test, api);
    if (!r) return;
    await settingsView();
    const el = $("#meldmsg");
    if (el) el.innerHTML = `<div class="note ${r.fehler ? "stop" : "go"}">${esc(r.text)}</div>`;
  });
}
