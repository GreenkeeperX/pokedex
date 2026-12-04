/* Zusätzliche Käufe werden immer gegen die gesamte Auswahl bewertet. */
"use strict";

function livingDexAngebote(editionen, wahl, dlcs, basis, wege, plattform) {
  const produkte = [];
  for (const e of editionen) {
    if (plattform && plattform !== e.plattform) continue;
    const vorhanden = wahl.has(e.id);
    for (const mitDlc of e.dlc ? [false, true] : [false]) {
      if (vorhanden && (!mitDlc || dlcs.has(e.id))) continue;
      const name = !mitDlc ? e.name : vorhanden ? `${e.dlc.name} für ${e.name}` : `${e.name} + ${e.dlc.name}`;
      const neu = [...wege(e, mitDlc).keys()].filter((id) => !basis.has(id));
      produkte.push({name, edition: e.id, dlc: mitDlc, spiele: vorhanden ? 0 : 1, kosten: mitDlc && !vorhanden ? 2 : 1, neu});
    }
  }
  return produkte.sort((a, b) => b.neu.length - a.neu.length || a.kosten - b.kosten || a.name.localeCompare(b.name, "de"));
}

function livingDexEinkauf(produkte, wenigeSpiele = false) {
  // Ein zusätzliches Basisspiel wiegt beim Editionsziel mehr als sämtliche möglichen DLC-Käufe zusammen.
  const gewicht = (p) => p.kosten + (wenigeSpiele ? p.spiele * (produkte.length + 1) : 0);
  // Jede Art hat eine Liste möglicher Käufe. Eine seltene Restart erzwingt oft schon die nächste Wahl.
  const optionen = new Map();
  const alle = produkte.filter((p) => p.neu.length);
  for (const p of alle) for (const art of p.neu) {
    if (!optionen.has(art)) optionen.set(art, []);
    optionen.get(art).push(p);
  }
  const rest = new Set([...optionen.keys()].sort((a, b) => optionen.get(a).length - optionen.get(b).length));
  const danach = (offen, p) => {
    const neu = new Set(offen);
    for (const art of p.neu) neu.delete(art);
    return neu;
  };
  let offen = rest, beste = [], kosten = 0;
  while (offen.size) {
    let wahl, nutzen = 0;
    for (const p of alle) {
      const plus = p.neu.reduce((n, id) => n + offen.has(id), 0) / gewicht(p);
      if (plus > nutzen) { nutzen = plus; wahl = p; }
    }
    beste.push(wahl);
    kosten += gewicht(wahl);
    offen = danach(offen, wahl);
  }
  const bis = performance.now() + 180;
  let begrenzt = false;
  function suche(fehlt, weg, preis) {
    if (preis >= kosten) return;
    if (!fehlt.size) { beste = weg; kosten = preis; return; }
    if (performance.now() >= bis) { begrenzt = true; return; }
    for (const p of optionen.get(fehlt.values().next().value)) {
      suche(danach(fehlt, p), [...weg, p], preis + gewicht(p));
      if (begrenzt) break;
    }
  }
  suche(rest, [], 0);
  // Ein Komplettpaket ersetzt ein im selben Vorschlag enthaltenes Basisspiel.
  const pakete = new Set(beste.filter((p) => p.dlc).map((p) => p.edition));
  beste = beste.filter((p) => p.dlc || !pakete.has(p.edition));
  return {produkte: beste, spiele: beste.reduce((n, p) => n + p.spiele, 0), anzahl: beste.reduce((n, p) => n + p.kosten, 0), zusaetzlich: rest.size, minimum: !begrenzt};
}

function livingDexKaufschritte(produkte) {
  const offen = [...produkte], gesehen = new Set(), schritte = [];
  const anzahl = new Map();
  for (const p of produkte) for (const id of p.neu) anzahl.set(id, (anzahl.get(id) || 0) + 1);
  while (offen.length) {
    const folge = offen.map((produkt) => ({produkt, neu: produkt.neu.filter((id) => !gesehen.has(id))}));
    folge.sort((a, b) => b.neu.length - a.neu.length || a.produkt.kosten - b.produkt.kosten);
    const {produkt, neu} = folge[0];
    for (const id of neu) gesehen.add(id);
    schritte.push({produkt, neu, exklusiv: neu.filter((id) => anzahl.get(id) === 1)});
    offen.splice(offen.indexOf(produkt), 1);
  }
  return schritte;
}
