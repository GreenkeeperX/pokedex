/* Baustein „Zugang“, Stand 11 (23.12.2026): Gast-Modus in der Oberfläche. Dieselbe Datei liegt im Pokédex, im eShopKompass und
   im VR-Navigator (Gegenstücke: app/zugang.py, dort stehen die Regeln, und app/anmelden.html). Sie braucht vom Tool nur api(Weg, Rumpf), js/qr.js und
   die Klassen .note, .hint, .bar, .rows; alles Eigene heißt .zg-… */
"use strict";
/* Zugang.setze(z)     der Stand aus der ersten Antwort des Servers ({an, admin}): Marke „Gast“ in der Kopfzeile, Klasse
                       „gast“ am <html>, damit das Tool Knöpfe ausblenden kann. An derselben Stelle steht am freigeschalteten Gerät
                       der Schalter für die Gast-Ansicht ({probe}): Der Server antwortet dann wirklich wie einem Gast
   Zugang.gast()       darf dieser Browser nur ansehen?
   Zugang.abgelehnt(t) kurze Meldung, wenn der Server eine Änderung abgelehnt hat
   Zugang.kasten(el)   Inhalt des Kastens „Gast-Modus“ (Einschalten, Geräte, Kurzcode) oder „Gerät freischalten“
   Zugang.ausLink(n)   der Code aus einem geöffneten Link …#n=CODE oder ""; beim Laden der Datei aufrufen, er verschwindet dabei
                       aus der Adresszeile
   Zugang.teilen(c, n) zeigt einen Code zum Abtippen, als QR-Code und als Link …#n=CODE */
const Zugang = (() => {
  const WEG = "/api/zugang";
  let stand = {an: false, admin: true}, wartet = 0;
  const h = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
  // Die Tools heißen in Listen wie in ihrer eigenen Kopfzeile (farbiger Teil, Rest, Farbe hell und dunkel); ebenso in app/anmelden.html
  const MARKEN = {"Pokédex": ["Poké", "dex", "#e60012", "#ff2d3f"], "eShop-Kompass": ["eShop", "Kompass", "#e60012", "#ff3d48"], "VR-Navigator": ["VR", "-Navigator", "#1c7c8c", "#4fc3d4"]};
  const toolname = (t) => { const m = MARKEN[t]; return m ? `<b class="zg-tool"><span style="color:light-dark(${m[2]},${m[3]})">${m[0]}</span>${m[1]}</b>` : `<b class="zg-tool">${h(t)}</b>`; };
  const gast = () => stand.an && !stand.admin;
  function ausLink(name) {
    const m = () => location.hash.match(new RegExp(`^#${name}=([A-Za-z0-9-]{4,12})$`));
    // Link in einen offenen Tab eingefügt: Der Browser ändert dann nur den Teil hinter #, deshalb neu laden
    window.addEventListener("hashchange", (e) => { if (m()) { e.stopImmediatePropagation(); location.reload(); } });
    const code = m()?.[1] || "";
    if (code) history.replaceState(null, "", location.pathname + location.search);
    return code;
  }
  let link = ausLink("freischalten");
  function teilen(code, name) {
    // „localhost“ meint auf jedem Gerät sich selbst: dann nur der Code
    const url = /^(localhost|127\.|\[::1\])/.test(location.hostname) ? "" : `${location.origin}${location.pathname}#${name}=${code}`;
    return `<div class="zg-teilen">${url ? Qr.svg(url) : ""}<div><b class="zg-gross">${h(code)}</b>${url ? `<a class="zg-link" href="${h(url)}">${h(url)}</a>` : ""}</div></div>`;
  }
  const tag = (iso) => { const d = new Date(iso); return isNaN(d) ? "" : d.toLocaleDateString("de-DE", {day: "2-digit", month: "2-digit", year: "numeric"}); };
  // Vorschlag für den Namen, änderbar: Browser und System, damit die Liste der Geräte lesbar bleibt
  const vorschlag = () => {
    const u = navigator.userAgent, nimm = (xs) => (xs.find(([m]) => u.includes(m)) || ["", ""])[1];
    const b = nimm([["Firefox", "Firefox"], ["Edg", "Edge"], ["OPR", "Opera"], ["Chrome", "Chrome"], ["Safari", "Safari"]]) || "Browser";
    const s = nimm([["Android", "Android"], ["iPhone", "iPhone"], ["iPad", "iPad"], ["Windows", "Windows"], ["Mac OS", "macOS"], ["Linux", "Linux"]]);
    return s ? `${b} auf ${s}` : b;
  };
  // je Tab einmal; ohne Speicher (privates Fenster) eben öfter
  function gemerkt(k, v) { try { if (v) sessionStorage.setItem(k, v); return sessionStorage.getItem(k); } catch (e) { return null; } }
  // Mit gemeinsamer Liste geht es nach dem Freischalten gleich durch die übrigen Tools (Seite /anmelden)
  const nachher = (d) => { if (d && d.gemeinsam) location.href = "/anmelden#start"; else location.reload(); };
  function setze(z) {
    stand = z || {an: false, admin: true};
    document.documentElement.classList.toggle("gast", gast());
    // Gemeinsame Geräteliste: Hier war dieses Gerät. Unter der Adresse melden sich später auch andere Geräte mit an
    if (stand.gemeinsam && !gemerkt("zg.hier")) api(WEG, {aktion: "hier", adresse: location.origin}).then(() => gemerkt("zg.hier", 1), () => {});
    if (link) { const code = link; link = ""; geoeffnet(code); }
    schalterAnsicht();
    let m = document.getElementById("zg-marke");
    if (!gast() || stand.probe) { m?.remove(); return; }
    if (m) return;
    m = document.createElement("a");
    m.id = "zg-marke"; m.className = "zg-marke"; m.href = "#einstellungen"; m.textContent = "Gast";
    m.title = "Du kannst alles ansehen, suchen und filtern, aber nichts ändern. Klick: Gerät freischalten";
    document.querySelector("button.ver")?.after(m);
  }
  // Gast-Ansicht: rundes Auge in der Kopfzeile, eingeschaltet die Marke „Gast“, die auch Gäste sehen, mit dem Auge davor
  const AUGE = `<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/></svg>`;
  async function ansicht(an) {
    try { await api(WEG, {aktion: "ansicht", an}); } catch (e) { abgelehnt(e.message); return; }
    gemerkt("zg.erklaert", an ? "nein" : "ja");
    try { localStorage.setItem("zg.ansicht", `${an} ${Date.now()}`); } catch (e) { /* ohne Speicher laden andere Tabs nicht von selbst neu */ }
    location.reload();                                    // alles neu holen: Der Server schickt Gästen weniger
  }
  // Der Cookie gilt für alle Tabs dieses Tools: Die anderen ziehen nach
  window.addEventListener("storage", (e) => { if (e.key === "zg.ansicht") location.reload(); });
  function schalterAnsicht() {
    let b = document.getElementById("zg-ansicht");
    if (!stand.an || !(stand.admin || stand.probe)) { b?.remove(); return; }
    if (!b) {
      b = document.createElement("button");
      b.id = "zg-ansicht"; b.type = "button";
      b.onclick = () => ansicht(!stand.probe);
      document.querySelector("button.ver")?.after(b);
    }
    const an = !!stand.probe;
    b.className = an ? "zg-ansicht zg-marke" : "zg-ansicht";
    b.innerHTML = AUGE + (an ? "Gast" : "");
    b.title = an ? "Du siehst das Tool wie ein Gast. Klick: zurück zu deiner Ansicht" : "Als Gast anzeigen: das Tool so sehen, wie Gäste es sehen";
    b.setAttribute("aria-label", an ? "Gast-Ansicht beenden" : "Als Gast anzeigen");
    if (an && gemerkt("zg.erklaert") === "nein") { gemerkt("zg.erklaert", "ja"); abgelehnt("So sehen Gäste dieses Tool. Zurück geht es mit einem Klick auf „Gast“ in der Kopfzeile."); }
  }
  function abgelehnt(text) {
    let el = document.getElementById("zg-meldung");
    if (!el) { el = document.createElement("div"); el.id = "zg-meldung"; el.className = "zg-meldung"; el.setAttribute("role", "status"); document.body.append(el); }
    el.textContent = text || "Als Gast kannst du alles ansehen, aber nichts ändern.";
    el.hidden = false;
    clearTimeout(wartet);
    wartet = setTimeout(() => { el.hidden = true; }, 6000);
  }
  const formular = (knopf, code = "") => `<form class="zg-form"><label>Code <input name="code" autocomplete="off" autocapitalize="characters" spellcheck="false" maxlength="12" placeholder="XXXX-XXXX" value="${h(code)}" required></label>
    <label>Name des Geräts <input name="name" maxlength="40" value="${h(vorschlag())}"></label><button class="primary" type="submit">${knopf}</button></form>`;
  // Der Link vom freigeschalteten Gerät ist offen: nachfragen, statt sofort freizuschalten
  function geoeffnet(code) {
    if (!gast() || stand.probe) { abgelehnt(stand.an ? "Dieses Gerät ist schon freigeschaltet." : "Der Gast-Modus ist aus, jedes Gerät darf ändern."); return; }
    const d = document.createElement("dialog");
    d.className = "zg-dialog";
    d.innerHTML = `<h3>Dieses Gerät freischalten?</h3><p>Danach darf dieser Browser alles ändern.</p>${formular("Freischalten", code)}
      <div class="zg-fehler" role="alert"></div><button type="button" data-zu>Nur ansehen</button>`;
    d.addEventListener("close", () => d.remove());
    d.querySelector("[data-zu]").onclick = () => d.close();
    d.querySelector("form").onsubmit = async (e) => {
      e.preventDefault();
      const f = e.target.elements;
      try { nachher(await api(WEG, {aktion: "freischalten", code: f.code.value, name: f.name.value})); }
      catch (x) { d.querySelector(".zg-fehler").innerHTML = `<div class="note stop">${h(x.message)}</div>`; }
    };
    document.body.append(d);
    d.showModal();
  }
  const geraete = (d) => `<div class="scroll"><table class="rows"><tr><th>Gerät</th><th>Seit</th><th>Zuletzt</th><th></th></tr>${d.geraete.map((g) => `<tr>
    <td>${h(g.name)}${g.id === d.geraet ? ` <span class="hint">dieses Gerät</span>` : ""}</td><td>${tag(g.seit)}</td><td>${tag(g.zuletzt)}</td>
    <td><button type="button" class="small" data-zg="entfernen" data-id="${h(g.id)}" data-sicher="${g.id === d.geraet ? "wirklich? Danach bist du hier Gast" : "wirklich entfernen?"}">entfernen</button></td></tr>`).join("")}</table></div>`;
  // Gemeinsame Geräteliste: An und Aus je Tool, von jedem Tool aus
  const schalter = (tools, hier) => `<div class="scroll"><table class="rows"><tr><th>Tool</th><th>Gast-Modus</th><th></th></tr>${tools.map((t) => `<tr>
    <td>${toolname(t.app)}${t.app === hier ? ` <span class="hint">dieses Tool</span>` : ""}</td><td>${t.an ? "<b>an</b>" : "aus"}</td>
    <td><button type="button" class="small" data-zg="${t.an ? "ausschalten" : "einschalten"}" data-app="${h(t.app)}"${t.an ? ` data-sicher="wirklich? Dann darf dort jedes Gerät alles ändern"` : ""}>${t.an ? "ausschalten" : "einschalten"}</button></td></tr>`).join("")}</table></div>`;
  // Zum Nachschlagen, wenn die Einrichtung lange her ist
  const hilfe = (gemeinsam) => `<details class="zg-hilfe"><summary>Wie ging das noch mal?</summary><dl>
    <dt>Neues Gerät</dt><dd>„Weiteres Gerät freischalten“ anklicken und am neuen Gerät den QR-Code öffnen oder den Code eingeben.${gemeinsam ? " In den übrigen Tools meldet es sich danach von selbst an." : ""}</dd>
    ${gemeinsam ? `<dt>Irgendwo steht doch „Gast“</dt><dd>Das passiert, wenn du ein Tool zum ersten Mal unter einer anderen Adresse öffnest, etwa über die IP statt über den Namen. Klicke dort auf „Gast“, dann auf „In einem anderen Tool schon freigeschaltet“, und bestätige. Ein Code ist nicht nötig, und die Adresse ist danach für alle Geräte bekannt.</dd>
    <dt>Neues Tool</dt><dd>In seinem Stack das Volume der Geräteliste unter <code>/geraete</code> einhängen, wie bei den anderen Tools. Es einmal öffnen, dann weiter wie bei „Gast“.</dd>` : ""}
    <dt>Was sehen Gäste?</dt><dd>Das Auge in der Kopfzeile zeigt dieses Tool so, wie Gäste es sehen. Ein Klick auf „Gast“ an derselben Stelle beendet das. Es gilt nur für diesen Browser und dieses Tool.</dd>
    <dt>Gerät verkauft oder verloren</dt><dd>In der Liste „entfernen“ anklicken${gemeinsam ? ", das gilt in allen Tools" : ""}.</dd>
    <dt>Kein Gerät mehr freigeschaltet</dt><dd>Den Container neu starten. In seinem Protokoll steht ein neuer Startcode, den gibst du nach einem Klick auf „Gast“ ein.</dd></dl></details>`;
  function inhalt(d) {
    const ueberall = "gemeinsam" in d, tools = d.tools || [], fehlt = (d.adressen || []).some((a) => !a.da);
    const alle = !d.gemeinsam ? "" : `<p class="hint">Die Geräte gelten in allen Tools. ${fehlt ? "" : `<a href="/anmelden">Wo ist dieses Gerät angemeldet?</a>`}</p>
      ${fehlt ? `<div class="bar"><a class="btn" href="/anmelden#start">Dieses Gerät überall anmelden</a></div>` : ""}`;
    // Geräte und Tools nebeneinander, wo Platz ist; am Handy untereinander
    const listen = () => `<div class="zg-spalten">${geraete(d)}${d.gemeinsam ? schalter(tools, d.app) : ""}</div>`;
    const warnung = d.fehler ? `<div class="note stop">${h(d.fehler)}</div>` : "";
    if (d.an && !d.admin) return `${d.probe ? `<div class="note info zg-probe"><p>Du befindest dich in der Gast-Ansicht. Dieses Gerät bleibt freigeschaltet.</p><button type="button" data-zg="ansicht">Gast-Ansicht beenden</button></div>` : ""}<p>Als Gast kannst du alles ansehen, suchen, filtern und rechnen. Ändern können nur freigeschaltete Geräte.</p>
      <p class="hint">Den Code zeigt ein schon freigeschaltetes Gerät in seinen Einstellungen, Kasten „Gast-Modus“. Er gilt zehn Minuten. Den QR-Code daneben öffnet die Kamera direkt.</p>${formular("Gerät freischalten")}${
      ueberall ? `<div class="bar"><a class="btn" href="/anmelden#fragen">In einem anderen Tool schon freigeschaltet</a></div>` : ""}`;
    if (!d.an) return `${warnung}<p>Der Gast-Modus ist <b>aus</b>: Jedes Gerät im Heimnetz darf alles ändern. Eingeschaltet können andere Geräte nur noch ansehen, suchen, filtern und rechnen.</p>
      ${d.geraet ? `${d.gemeinsam ? "" : `<div class="bar"><button type="button" class="primary" data-zg="einschalten">Gast-Modus einschalten</button></div>`}${listen()}${alle}${
        tools.some((t) => t.an) ? `<p class="hint">Ein weiteres Gerät schaltest du in einem Tool frei, in dem der Gast-Modus an ist.</p>` : ""}${hilfe(d.gemeinsam)}`
        : `<p class="hint">Der Startcode steht im Protokoll des Containers, in der Zeile „Gast-Modus: Startcode …“. Er gilt einmal und bei jedem Start neu. Dieser Browser ist danach das erste freigeschaltete Gerät.</p>${formular("Gast-Modus einschalten")}${ueberall ? `<div class="bar"><a class="btn" href="/anmelden#fragen">In einem anderen Tool schon freigeschaltet</a></div>` : ""}`}`;
    return `${warnung}<p>Der Gast-Modus ist <b>an</b>: Ändern können nur diese Geräte, alle anderen sehen nur.</p>${listen()}${alle}
      <div class="bar"><button type="button" data-zg="code">Weiteres Gerät freischalten</button>${d.gemeinsam ? "" : `<button type="button" data-zg="ausschalten" data-sicher="wirklich? Dann darf jedes Gerät alles ändern">Gast-Modus ausschalten</button>`}</div>
      <div class="zg-code" aria-live="polite"></div>
      <p class="hint">Freigeschaltet ist der Browser, nicht das Netz. Jeder Besuch verlängert um ein Jahr.</p>${hilfe(d.gemeinsam)}`;
  }
  async function kasten(el) {
    if (!el) return;
    let d;
    try { d = await api(WEG); } catch (e) { el.innerHTML = `<p class="hint">Nicht lesbar (${h(e.message)}).</p>`; return; }
    const zeichne = () => { el.innerHTML = `<div class="zg">${inhalt(d)}<div class="zg-fehler" role="alert"></div></div>`; };
    const sende = async (rumpf) => {
      const f = el.querySelector(".zg-fehler");
      f.innerHTML = "";
      try { return await api(WEG, rumpf); } catch (e) { f.innerHTML = `<div class="note stop">${h(e.message)}</div>`; return null; }
    };
    // Wer darf was, hat sich geändert: alles neu laden, auch was der Server Gästen nicht geschickt hat
    const fertig = (neu) => { if (neu.gemeinsam && !stand.gemeinsam) nachher(neu); else if (neu.an !== stand.an || neu.admin !== stand.admin) location.reload(); else { d = neu; zeichne(); } };
    zeichne();
    el.onsubmit = async (e) => {
      e.preventDefault();
      const f = e.target, neu = await sende({aktion: d.an ? "freischalten" : "einschalten", code: f.elements.code.value, name: f.elements.name.value});
      if (neu) fertig(neu);
    };
    el.onclick = async (e) => {
      const b = e.target.closest("[data-zg]");
      if (!b) return;
      if (b.dataset.zg === "ansicht") { ansicht(false); return; }
      if (b.dataset.sicher && !b.dataset.gefragt) { b.dataset.gefragt = "1"; b.textContent = b.dataset.sicher; return; }     // zweiter Klick bestätigt
      const neu = await sende({aktion: b.dataset.zg, id: b.dataset.id, app: b.dataset.app});
      if (!neu) return;
      if (b.dataset.zg === "code") el.querySelector(".zg-code").innerHTML = `${teilen(neu.code, "freischalten")}<p class="hint">Am neuen Gerät: QR-Code mit der Kamera öffnen, oder auf „Gast“ in der Kopfzeile klicken und den Code eingeben. Er gilt einmal, ${neu.minuten} Minuten lang.</p>`;
      else fertig(neu);
    };
  }
  return {setze, gast, abgelehnt, kasten, ausLink, teilen};
})();
