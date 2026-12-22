/* Baustein „QR“, Stand 1 (22.12.2026): QR-Codes für kurze Links, ohne fremde Bibliothek und ohne Netz. Dieselbe Datei liegt im
   Pokédex, im eShopKompass und im VR-Navigator; wer sie ändert, erhöht den Stand und zieht die anderen nach. */
"use strict";
/* Qr.svg(text)      das Bild als SVG-Text, mit weißem Rand (Kameras brauchen ihn, auch im dunklen Design); "" bei zu langem Text
   Qr.matrix(text)   dasselbe als Zeilen aus 0 und 1, für den Test
   Nach ISO/IEC 18004, Versionen 1 bis 6 mit Fehlerkorrektur M: höchstens 106 Byte (UTF-8), rund 15 % dürfen unlesbar sein. */
const Qr = (() => {
  // Je Version: [Korrekturbytes je Block, Blöcke, Datenbytes je Block]
  const BLOECKE = [null, [10, 1, 16], [16, 1, 28], [26, 1, 44], [18, 2, 32], [24, 2, 43], [16, 4, 27]];
  // Rechnen im Körper GF(256) mit dem Polynom 0x11d
  const EXP = [], LOG = [];
  for (let i = 0, x = 1; i < 255; i++) { EXP[i] = x; LOG[x] = i; x <<= 1; if (x > 255) x ^= 0x11d; }
  const mal = (a, b) => (a && b ? EXP[(LOG[a] + LOG[b]) % 255] : 0);
  function korrektur(daten, n) {                    // Rest der Division durch das Generatorpolynom (Reed-Solomon)
    let g = [1];
    for (let i = 0; i < n; i++) g = [...g, 0].map((x, k) => x ^ (k ? mal(g[k - 1], EXP[i]) : 0));
    const rest = Array(n).fill(0);
    for (const d of daten) {
      const f = d ^ rest.shift();
      rest.push(0);
      for (let k = 0; k < n; k++) rest[k] ^= mal(g[k + 1], f);
    }
    return rest;
  }
  function bits(bytes, [ec, bloecke, je]) {
    const platz = bloecke * je, b = [0, 1, 0, 0];   // Modus: Bytes
    const dazu = (wert, n) => { while (n--) b.push(wert >> n & 1); };
    dazu(bytes.length, 8);
    bytes.forEach((x) => dazu(x, 8));
    dazu(0, Math.min(4, platz * 8 - b.length));
    while (b.length % 8) b.push(0);
    const daten = [];
    for (let i = 0; i < b.length; i += 8) daten.push(parseInt(b.slice(i, i + 8).join(""), 2));
    for (let i = 0; daten.length < platz; i++) daten.push(i % 2 ? 0x11 : 0xec);
    const teile = Array.from({length: bloecke}, (_, i) => daten.slice(i * je, (i + 1) * je)), ecs = teile.map((t) => korrektur(t, ec));
    b.length = 0;                                   // die Blöcke verschränkt: erst alle Daten, dann alle Korrekturbytes
    for (let i = 0; i < je; i++) teile.forEach((t) => dazu(t[i], 8));
    for (let i = 0; i < ec; i++) ecs.forEach((t) => dazu(t[i], 8));
    return b;
  }
  const MASKEN = [(y, x) => (y + x) % 2, (y) => y % 2, (y, x) => x % 3, (y, x) => (y + x) % 3, (y, x) => ((y >> 1) + Math.floor(x / 3)) % 2,
    (y, x) => y * x % 2 + y * x % 3, (y, x) => (y * x % 2 + y * x % 3) % 2, (y, x) => ((y + x) % 2 + y * x % 3) % 2];
  function zeichne(b, version, maske) {
    const n = 17 + 4 * version, m = Array.from({length: n}, () => Array(n).fill(null));     // null: noch frei für Daten
    const setze = (y, x, v) => { if (y >= 0 && x >= 0 && y < n && x < n) m[y][x] = v ? 1 : 0; };
    const quadrat = (y, x, r, dunkel) => { for (let i = -r; i <= r; i++) for (let k = -r; k <= r; k++) setze(y + i, x + k, dunkel(Math.max(Math.abs(i), Math.abs(k)))); };
    for (const [y, x] of [[3, 3], [3, n - 4], [n - 4, 3]]) quadrat(y, x, 4, (d) => d !== 2 && d !== 4);
    if (version > 1) quadrat(n - 7, n - 7, 2, (d) => d !== 1);
    for (let i = 8; i < n - 8; i++) { setze(6, i, i % 2 === 0); setze(i, 6, i % 2 === 0); }
    let rest = maske;                               // Format: Stufe M (Bits 00) und Maske, mit eigener Korrektur (BCH) und festem Muster
    for (let i = 0; i < 10; i++) rest = rest << 1 ^ (rest >> 9 & 1 ? 0x537 : 0);
    const format = (maske << 10 | rest & 1023) ^ 0x5412;
    for (let i = 0; i < 15; i++) {
      const v = format >> i & 1;
      setze(i < 6 ? i : i < 8 ? i + 1 : n - 15 + i, 8, v);
      setze(8, i < 8 ? n - 1 - i : i < 9 ? 7 : 14 - i, v);
    }
    setze(n - 8, 8, 1);
    let i = 0, hoch = true;                         // Daten in Doppelspalten von rechts, abwechselnd hinauf und hinunter
    for (let sp = n - 1; sp > 0; sp -= 2, hoch = !hoch) {
      if (sp === 6) sp--;
      for (let z = 0; z < n; z++) {
        const y = hoch ? n - 1 - z : z;
        for (const x of [sp, sp - 1]) if (m[y][x] === null) m[y][x] = (b[i++] || 0) ^ (MASKEN[maske](y, x) ? 0 : 1);
      }
    }
    return m;
  }
  function strafe(m) {                              // wie schlecht lesbar? (vier Regeln der Norm)
    const n = m.length, quer = m[0].map((_, x) => m.map((z) => z[x]));
    let s = 0, dunkel = 0;
    for (const zeile of [...m, ...quer].map((z) => z.join(""))) {
      for (const lauf of zeile.match(/0{5,}|1{5,}/g) || []) s += lauf.length - 2;
      for (let i = 0; i + 11 <= n; i++) if (["10111010000", "00001011101"].includes(zeile.slice(i, i + 11))) s += 40;
    }
    for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) {
      dunkel += m[y][x];
      if (y && x && m[y][x] === m[y - 1][x] && m[y][x] === m[y][x - 1] && m[y][x] === m[y - 1][x - 1]) s += 3;
    }
    return s + 10 * Math.floor(Math.abs(dunkel * 20 - n * n * 10) / (n * n));
  }
  function matrix(text) {
    const bytes = [...new TextEncoder().encode(text)], version = BLOECKE.findIndex((x) => x && bytes.length + 2 <= x[1] * x[2]);
    if (version < 0) return null;
    const b = bits(bytes, BLOECKE[version]), alle = MASKEN.map((_, i) => zeichne(b, version, i)), punkte = alle.map(strafe);
    return alle[punkte.indexOf(Math.min(...punkte))];
  }
  function svg(text) {
    const m = matrix(text);
    if (!m) return "";
    const n = m.length + 8, d = m.map((z, y) => z.map((v, x) => (v ? `M${x + 4} ${y + 4}h1v1h-1z` : "")).join("")).join("");
    return `<svg class="qr" viewBox="0 0 ${n} ${n}" role="img" aria-label="QR-Code" shape-rendering="crispEdges"><path fill="#fff" d="M0 0h${n}v${n}H0z"/><path fill="#000" d="${d}"/></svg>`;
  }
  return {svg, matrix};
})();
