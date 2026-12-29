/* Baustein „Benachrichtigungen“, Stand 1 (29.12.2026): das Formular der Karte in den Einstellungen. Dieselbe Datei liegt in Pokédex, eShopKompass,
   VR-Navigator und Kaufzentrale; wer sie ändert, erhöht den Stand und zieht die anderen nach. Aufbau und Maße stehen nur hier, was gemeldet wird,
   bleibt je Tool. Sie braucht die Farben --ink, --muted, --line, --card, --go und --stop und den Knopf „button.primary“; alles Eigene heißt .mf-… */
"use strict";
/* Meldeform.html(m, o)   Inhalt der Karte. m: Antwort von app/melden.py (zeigen). o: {
                            was       was das Tool meldet, etwa „Störungen“
                            hilfe     Adresse der Anleitung
                            kanal     Vorgabe für den Kanal
                            fuer      „den Pokédex“, von: „des Pokédex“
                            darf      false: Dieses Gerät ist nicht freigeschaltet und kann den gemeinsamen Zugang nicht ändern
                            arten     [[Überschrift, [[Feld, Text], …]], …] unter „Was gemeldet wird“; die Überschriften erscheinen erst ab zwei Gruppen
                            mehr      [[Feld, Text], …] weitere Haken darunter, vor „Nachts still“
                            zeit      Funktion: Zeitpunkt der letzten Nachricht als Text
                            fuss      letzter Hinweis (freiwillig) }
   Meldeform.marke(m)     ["ok" | "bad" | "", Text] für die Kopfzeile der Karte
   Meldeform.senden(form, test, api, weg)
                          speichert, auf Wunsch mit Testnachricht. Antwort: null, wenn der Server die Eingabe ablehnt (der Grund steht dann im
                          Formular, das Getippte bleibt), sonst {m, text, fehler}; danach zeichnet das Tool die Karte neu */
const Meldeform = (() => {
  const h = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
  // Als eigenes Stylesheet, damit die Regeln in keinem Tool abweichen. Vier Felder in einer Reihe, sonst zwei und zwei, am Handy untereinander
  const css = new CSSStyleSheet();
  css.replaceSync(`
    .mf{container-type:inline-size}
    .mf-form{display:grid;gap:12px;margin:10px 0 8px;font-size:14px;line-height:1.45}
    .mf-felder{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px 12px}
    @container (max-width:900px){.mf-felder{grid-template-columns:repeat(2,minmax(0,1fr))}}
    @container (max-width:520px){.mf-felder{grid-template-columns:minmax(0,1fr)}}
    .mf .mf-felder label{display:grid;gap:4px;align-content:start;font-size:13px;font-weight:400;color:var(--muted)}
    .mf .mf-felder input{box-sizing:border-box;width:100%;max-width:none;margin:0;padding:6px 10px;font:inherit;font-size:14px;color:var(--ink);background:var(--card);border:1px solid var(--line);border-radius:8px}
    .mf-gruppe{display:grid;gap:8px}
    .mf .mf-gruppe>b{font-size:15px;color:var(--ink)}
    .mf-unter{font-size:13px;font-weight:600;color:var(--muted)}.mf-haken+.mf-unter{margin-top:4px}
    .mf .mf-haken{display:flex;flex-direction:row;gap:8px;align-items:baseline;justify-self:start;margin:0;font-size:14px;font-weight:400;color:var(--ink)}
    .mf .mf-haken input{flex:none;width:auto;margin:0;position:relative;top:2px}
    .mf .mf-text{margin:0;font-size:13px;color:var(--muted);overflow-wrap:anywhere}
    .mf .mf-text a{color:inherit;text-decoration:underline}
    .mf .mf-haken+.mf-text{margin:-4px 0 0 21px}
    .mf-form~.mf-text{margin-top:6px}
    .mf-knoepfe{display:flex;flex-wrap:wrap;gap:8px;align-items:center}
    .mf .mf-knoepfe button{font-size:14px;padding:6px 12px}
    .mf-err,.mf-bad{color:var(--stop)}.mf-ok{color:var(--go)}`);
  document.adoptedStyleSheets = [...document.adoptedStyleSheets, css];

  const haken = (k, an, text) => `<label class="mf-haken"><input type="checkbox" name="${k}"${an ? " checked" : ""}> <span>${text}</span></label>`;
  const feld = (k, titel, wert, mehr) => `<label>${titel}<input name="${k}" value="${h(wert)}" autocapitalize="none" autocomplete="off" spellcheck="false" ${mehr}></label>`;

  function html(m, o) {
    const l = m.letzte?.titel ? m.letzte : null, alle = m.gemeinsam && !m.eigen;
    return `<div class="mf"><p class="mf-text">Meldet ${o.was} über deinen eigenen ntfy-Server aufs Handy. Wie du ntfy und das Handy einrichtest, steht in der
        <a href="${h(o.hilfe)}" target="_blank" rel="noopener noreferrer">Anleitung</a>.</p>
      <form class="mf-form" data-form="melden">
        ${haken("an", m.an, "<b>Benachrichtigungen einschalten</b>")}
        <div class="mf-felder">
          ${feld("server", "Adresse von ntfy", m.server, `type="text" inputmode="url" placeholder="https://ntfy.beispiel.de"`)}
          ${feld("kanal", "Kanal", m.kanal || o.kanal, `type="text" maxlength="64"`)}
          ${feld("token", "Token", "", `type="password" placeholder="${m.token ? "gespeichert, zum Ändern neu eintragen" : "tk_…"}"`)}
          ${feld("adresse", `Adresse ${o.von}`, m.adresse || location.origin, `type="text" inputmode="url" title="Öffnet sich, wenn du eine Nachricht antippst"`)}
        </div>
        ${m.gemeinsam || m.token ? `<div class="mf-gruppe">
          ${m.gemeinsam ? `${haken("eigen", m.eigen, `Eigene Adresse und eigenes Token nur für ${o.fuer}`)}
          <p class="mf-text">${m.eigen ? "Ohne Haken gilt der gemeinsame Zugang aller Tools." : "Ohne Haken gelten beide für alle Tools mit der gemeinsamen Geräteliste."}${
            o.darf === false ? " Ändern lassen sie sich dann nur an einem freigeschalteten Gerät (Karte „Gast-Modus“)." : ""}</p>` : ""}
          ${m.token ? haken("token_weg", false, `Token löschen${alle ? ", für alle Tools" : ""}`) : ""}</div>` : ""}
        <div class="mf-gruppe" role="group" aria-label="Was gemeldet wird"><b>Was gemeldet wird</b>
          ${o.arten.map(([titel, liste]) => (o.arten.length > 1 ? `<span class="mf-unter">${titel}</span>` : "") + liste.map(([k, t]) => haken(k, m[k] !== false, t)).join("")).join("")}</div>
        <div class="mf-gruppe">${(o.mehr || []).map(([k, t]) => haken(k, m[k] !== false, t)).join("")}
          ${haken("nacht", m.nacht, "Nachts still, 22 bis 8 Uhr; was dann noch ansteht, kommt am Morgen")}</div>
        <div class="mf-knoepfe"><button class="primary">Speichern</button><button data-test="1">Speichern und Testnachricht senden</button>
          <span class="mf-err" role="alert"></span></div>
      </form>
      ${l ? `<p class="mf-text">Zuletzt ${h(o.zeit(l.at || l.am))}: „${h(l.titel)}“ ${l.fehler ? `<span class="mf-bad">nicht angekommen. ${h(l.fehler)}</span>` : `<span class="mf-ok">an ntfy übergeben</span>`}</p>` : ""}
      ${o.fuss ? `<p class="mf-text">${o.fuss}</p>` : ""}</div>`;
  }

  const marke = (m) => !m.an ? ["", "aus"] : m.letzte?.fehler ? ["bad", "kommen nicht an"] : ["ok", "an"];

  async function senden(form, test, api, weg = "/api/melden/einstellen") {
    const body = {zone: Intl.DateTimeFormat().resolvedOptions().timeZone || ""};
    for (const x of form.elements) if (x.name) body[x.name] = x.type === "checkbox" ? x.checked : x.value.trim();
    if (!body.token_weg || body.token) delete body.token_weg;     // ein neues Token ersetzt das alte ohnehin
    const knoepfe = [...form.querySelectorAll("button")], err = form.querySelector(".mf-err");
    knoepfe.forEach((b) => { b.disabled = true; });
    err.textContent = "";
    let m;
    try { m = await api(weg, body); }
    catch (e) {
      knoepfe.forEach((b) => { b.disabled = false; });
      err.textContent = e.message;
      return null;
    }
    if (test) try { m = await api("/api/melden/test", {}); }
    catch (e) { return {m: null, text: `Gespeichert, aber die Testnachricht kam nicht an: ${e.message}`, fehler: true}; }
    return {m, text: test ? "Testnachricht an ntfy übergeben" : "Gespeichert", fehler: false};
  }
  return {html, marke, senden};
})();
