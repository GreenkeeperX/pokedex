// Vergleichswerte für tests/schaden_referenz.json aus @smogon/calc (MIT). Nur ein Werkzeug für die Entwicklung: Der
// Pokédex braucht weder Node noch dieses Paket, die Tests lesen nur die erzeugte JSON-Datei.
//
//   mkdir /tmp/calc && cd /tmp/calc && npm install --ignore-scripts @smogon/calc@0.12.0
//   NODE_PATH=/tmp/calc/node_modules node tools/schaden_referenz.js > tests/schaden_referenz.json
//
// Die Fälle sind fest (eigener Zufallsgenerator mit festem Startwert), ein neuer Lauf ergibt dieselbe Datei.
const {calculate, Generations, Pokemon, Move, Field} = require("@smogon/calc");
const pkg = require("@smogon/calc/package.json");

const TYPE_ID = {Normal: 1, Fighting: 2, Flying: 3, Poison: 4, Ground: 5, Rock: 6, Bug: 7, Ghost: 8, Steel: 9, Fire: 10, Water: 11,
  Grass: 12, Electric: 13, Psychic: 14, Ice: 15, Dragon: 16, Dark: 17, Fairy: 18};
const MOVES = ["Return", "Earthquake", "Rock Slide", "Surf", "Flamethrower", "Ice Beam", "Thunderbolt", "Psychic", "Shadow Ball",
  "Aerial Ace", "Quick Attack", "Crunch", "Dragon Claw", "Sludge Bomb", "Hydro Pump", "Fire Blast", "Outrage", "Dragon Breath",
  "X-Scissor", "Energy Ball", "Dark Pulse", "Iron Head", "Moonblast", "Water Gun", "Ember", "Body Slam", "Blizzard", "Wing Attack",
  "Ice Punch", "Fire Punch", "Thunder Punch", "Bite", "Twister", "Mega Drain"];
const TYPE_ITEM = {Fire: "Charcoal", Water: "Mystic Water", Grass: "Miracle Seed", Electric: "Magnet", Ice: "Never-Melt Ice",
  Fighting: "Black Belt", Poison: "Poison Barb", Ground: "Soft Sand", Flying: "Sharp Beak", Psychic: "Twisted Spoon",
  Bug: "Silver Powder", Rock: "Hard Stone", Ghost: "Spell Tag", Dragon: "Dragon Fang", Dark: "Black Glasses", Steel: "Metal Coat",
  Normal: "Silk Scarf", Fairy: "Pixie Plate"};
const SKIP = /-|Arceus|Silvally|Shedinja|Ditto|Castform|Cherrim|Kecleon|Terapagos|Ogerpon|Pikachu|Clamperl|Cubone|Marowak|Latios|Latias|Smeargle|Unown|Wobbuffet|Wynaut/;
const id = (s) => s.toLowerCase().replace(/[^a-z0-9]/g, "");
const key = (s) => s.toLowerCase().replace(/ /g, "-").replace(/[^a-z0-9-]/g, "");

let seed = 20261113;
const rnd = () => { seed = (seed * 1103515245 + 12345) & 0x7fffffff; return seed / 0x7fffffff; };
const pick = (a) => a[Math.floor(rnd() * a.length)];
const stats6 = (b) => [b.hp, b.atk, b.def, b.spa, b.spd, b.spe];

const out = {quelle: `@smogon/calc ${pkg.version} (MIT)`, erzeugt_mit: "tools/schaden_referenz.js", typen: TYPE_ID, tabellen: {}, faelle: []};
const WANT = {1: 30, 2: 60, 3: 80, 4: 100, 5: 60, 6: 40, 7: 40, 8: 40, 9: 100};
for (const g of [1, 2, 3, 4, 5, 6, 7, 8, 9]) {
  const gen = Generations.get(g);
  const chart = {};
  for (const t of gen.types) {
    if (!TYPE_ID[t.name]) continue;
    chart[TYPE_ID[t.name]] = {};
    for (const [d, f] of Object.entries(t.effectiveness)) if (TYPE_ID[d]) chart[TYPE_ID[t.name]][TYPE_ID[d]] = f;
  }
  out.tabellen[g] = chart;
  const species = [...gen.species].filter((s) => !SKIP.test(s.name) && s.baseStats.hp > 1).map((s) => s.name).sort();
  const moves = MOVES.filter((m) => { const x = gen.moves.get(id(m)); return x && x.basePower > 1; });
  let n = 0, tries = 0;
  while (n < WANT[g] && tries++ < 5000) {
    const an = pick(species), dn = pick(species), mn = pick(moves);
    const md = gen.moves.get(id(mn));
    const mtype = md.type;
    const special = g <= 3 ? !["Normal", "Fighting", "Flying", "Poison", "Ground", "Rock", "Bug", "Ghost", "Steel"].includes(mtype) : md.category === "Special";
    const natUp = special ? "Modest" : "Adamant", natDown = special ? "Adamant" : "Modest";
    const nature = g >= 3 ? pick([natUp, "Hardy", "Hardy", natDown]) : "Hardy";
    const level = pick([50, 50, 100, 100, 5 + Math.floor(rnd() * 96)]);
    const dLevel = pick([level, level, 5 + Math.floor(rnd() * 96)]);
    const aEv = g >= 3 ? pick([252, 252, 0, 4 * Math.floor(rnd() * 64)]) : 252;
    const inv = pick([[0, 0], [252, 0], [252, 252]]);
    // Fähigkeit und Item: nur was der Pokédex einrechnet, sonst etwas ohne Wirkung
    let ability = "Inner Focus", item = "", dAbility = "Inner Focus", weather = "", tera = "", dTera = "";
    const r = rnd();
    if (g >= 3 && r < 0.35) ability = pick(["Huge Power", "Hustle"].concat(g >= 4 ? ["Technician", "Adaptability", "Adaptability"] : []).concat(g >= 8 ? ["Gorilla Tactics"] : []));
    const r2 = rnd();
    if (g >= 2 && r2 < 0.55) {
      const cand = [TYPE_ITEM[mtype], TYPE_ITEM[mtype]];
      if (g === 2 && mtype === "Dragon") cand.push("Dragon Scale", "Dragon Scale");
      if (g === 3 && mtype === "Water") cand.push("Sea Incense");
      if (g >= 3) cand.push("Choice Band");
      if (g >= 4) cand.push("Choice Specs", "Life Orb", "Life Orb", "Expert Belt", "Expert Belt");
      item = pick(cand);
      if (!gen.items.get(id(item))) item = "";
    }
    if (g >= 3 && rnd() < 0.3) {
      const cand = ["Thick Fat", "Levitate"].concat(g >= 4 ? ["Heatproof", "Dry Skin"] : []).concat(g >= 9 ? ["Purifying Salt", "Water Bubble"] : []);
      dAbility = pick(cand);
      if (!gen.abilities.get(id(dAbility))) dAbility = "Inner Focus";
    }
    if (g >= 2 && rnd() < 0.3) weather = pick(["Sun", "Rain"]);
    if (g === 9 && rnd() < 0.5) tera = pick([mtype, mtype, pick(Object.keys(TYPE_ID))]);
    if (g === 9 && rnd() < 0.25) dTera = pick(Object.keys(TYPE_ID));
    const crit = rnd() < 0.2, doubles = g >= 3 && rnd() < 0.25;
    const aOpt = {level, nature, ability, item: item || undefined, evs: g >= 3 ? {[special ? "spa" : "atk"]: aEv} : undefined, teraType: tera || undefined};
    const dOpt = {level: dLevel, nature: "Hardy", ability: dAbility,
      evs: g >= 3 ? {hp: inv[0], [special ? "spd" : "def"]: inv[1]} : {hp: inv[0], def: inv[1], spa: inv[1], spd: inv[1], atk: 252, spe: 252}, teraType: dTera || undefined};
    if (g <= 2) { aOpt.evs = undefined; }
    let A, D, M, res;
    try {
      A = new Pokemon(gen, an, aOpt); D = new Pokemon(gen, dn, dOpt);
      M = new Move(gen, mn, {isCrit: crit});
      res = calculate(gen, A, D, M, new Field({weather: weather || undefined, gameType: doubles ? "Doubles" : "Singles"}));
    } catch (e) { continue; }
    let dmg = res.damage;
    if (!Array.isArray(dmg) || Array.isArray(dmg[0])) continue;
    if (g <= 2 && inv[0] !== inv[1] && inv[1]) continue;      // bis Generation 2 kennt der Pokédex nur „ohne“ oder „voll“
    const target = md.target || "normal";
    const spread = doubles && (g === 3 ? target === "allAdjacentFoes" : ["allAdjacent", "allAdjacentFoes"].includes(target));
    const sa = gen.species.get(id(an)), sd = gen.species.get(id(dn));
    out.faelle.push({gen: g, attacke: mn, level, level_vert: dLevel, staerke: md.basePower, klasse: special ? 3 : 2,
      typ: TYPE_ID[mtype], a_basis: stats6(sa.baseStats), a_typen: sa.types.map((t) => TYPE_ID[t]), d_basis: stats6(sd.baseStats),
      d_typen: sd.types.map((t) => TYPE_ID[t]), wesen: nature === "Hardy" ? 1.0 : nature === natUp ? 1.1 : 0.9, a_ev: aEv, d_ev: inv,
      krit: crit, flaeche: spread, wetter: weather === "Sun" ? "sonne" : weather === "Rain" ? "regen" : "",
      faehigkeit: ability === "Inner Focus" ? "" : key(ability), item: item ? key(item) : "", faehigkeit_vert: dAbility === "Inner Focus" ? "" : key(dAbility),
      tera: tera ? TYPE_ID[tera] : null, tera_vert: dTera ? TYPE_ID[dTera] : null, kp: D.maxHP(), werte: dmg});
    n++;
  }
}
// Fähigkeiten, die der Pokédex seit 0.99.106 einrechnet, und Champions (dort „Generation 0“: Statuspunkte statt EVs, eigene
// Rechnung in mechanics/champions). Eigener Block mit eigenem Startwert, damit die Fälle oben gleich bleiben.
seed = 20261229;
const FLAG = {contact: 1, punch: 1, bite: 1, sound: 1, pulse: 1, slicing: 1};
const ANGRIFF = {6: ["Pixilate", "Aerilate", "Refrigerate", "Tough Claws", "Strong Jaw", "Mega Launcher", "Iron Fist"],
  7: ["Galvanize", "Pixilate", "Steelworker", "Water Bubble", "Tough Claws"],
  8: ["Transistor", "Dragon's Maw", "Punk Rock", "Aerilate", "Steelworker"],
  9: ["Transistor", "Rocky Payload", "Sharpness", "Galvanize", "Punk Rock", "Aerilate"],
  0: ["Aerilate", "Pixilate", "Dragonize", "Refrigerate", "Fire Mane", "Mega Sol", "Tough Claws", "Sharpness", "Iron Fist", "Huge Power", "Adaptability"]};
const ABWEHR = {6: ["Filter", "Solid Rock"], 7: ["Fluffy", "Prism Armor"], 8: ["Fluffy", "Filter"], 9: ["Fluffy", "Solid Rock"], 0: ["Aura Guard", "Filter", "Solid Rock", "Thick Fat"]};
const MEHR = MOVES.concat(["Freeze-Dry", "Freeze-Dry", "Hyper Voice", "Double-Edge", "Thunder Fang", "Fire Fang", "Ice Fang", "Bullet Punch", "Mach Punch", "Aura Sphere",
  "Night Slash", "Leaf Blade", "Boomburst", "Overdrive", "Stone Edge", "Flash Cannon", "Heat Wave", "Tackle"]);
const NORMAL = ["Normal"], GEZIELT = {Pixilate: NORMAL, Aerilate: NORMAL, Refrigerate: NORMAL, Galvanize: NORMAL, Dragonize: NORMAL, Steelworker: ["Steel"],
  "Fire Mane": ["Fire"], "Mega Sol": ["Fire", "Water"], "Water Bubble": ["Water"], Transistor: ["Electric"], "Dragon's Maw": ["Dragon"], "Rocky Payload": ["Rock"]};
out.faehigkeiten = [];
for (const g of [6, 7, 8, 9, 0]) {
  const gen = Generations.get(g), champ = g === 0;
  const species = [...gen.species].filter((s) => !SKIP.test(s.name) && s.baseStats.hp > 1).map((s) => s.name).sort();
  const moves = MEHR.filter((m) => { const x = gen.moves.get(id(m)); return x && x.basePower > 1; });
  let n = 0, tries = 0;
  while (n < (champ ? 80 : 30) && tries++ < 8000) {
    const ability = pick(ANGRIFF[g]), dAbility = rnd() < 0.35 ? pick(ABWEHR[g]) : "Inner Focus";
    const passend = moves.filter((m) => (GEZIELT[ability] || [gen.moves.get(id(m)).type]).includes(gen.moves.get(id(m)).type));
    const an = pick(species), dn = pick(species), mn = pick(passend), md = gen.moves.get(id(mn));
    const special = md.category === "Special";
    const nature = pick([special ? "Modest" : "Adamant", "Hardy"]), level = champ ? 50 : pick([50, 100]);
    const aEv = champ ? pick([32, 0, Math.floor(rnd() * 33)]) : pick([252, 0]);
    const inv = pick([[0, 0], [champ ? 32 : 252, 0], [champ ? 32 : 252, champ ? 32 : 252]]);
    const item = rnd() < 0.3 ? pick(["Life Orb", "Expert Belt", "Choice Band", "Choice Specs"]) : "";
    if ((item && !gen.items.get(id(item))) || !gen.abilities.get(id(ability))) continue;
    const weather = rnd() < 0.3 ? pick(["Sun", "Rain"]) : "", crit = rnd() < 0.15;
    let A, D, res;
    const wirkt = (ab) => { try { return calculate(gen, new Pokemon(gen, an, {level, nature, ability: ab, item: item || undefined, evs: {[special ? "spa" : "atk"]: aEv}}),
      new Pokemon(gen, dn, {level, nature: "Hardy", ability: dAbility, evs: {hp: inv[0], [special ? "spd" : "def"]: inv[1]}}), new Move(gen, mn, {isCrit: crit}), new Field({weather: weather || undefined})); } catch (e) { return null; } };
    res = wirkt(ability);
    const ohne = wirkt("Inner Focus");
    if (!res || !ohne || !Array.isArray(res.damage) || Array.isArray(res.damage[0])) continue;
    // wirkt weder die eine noch die andere Fähigkeit, sagt der Fall nichts; nur wenige davon behalten
    if (String(res.damage) === String(ohne.damage) && dAbility === "Inner Focus" && mn !== "Freeze-Dry" && rnd() < 0.8) continue;
    const sa = gen.species.get(id(an)), sd = gen.species.get(id(dn));
    out.faehigkeiten.push({gen: g || 9, champions: champ, attacke: key(mn), merkmale: Object.keys(md.flags || {}).filter((f) => FLAG[f]), level, staerke: md.basePower, klasse: special ? 3 : 2,
      typ: TYPE_ID[md.type], a_basis: stats6(sa.baseStats), a_typen: sa.types.map((t) => TYPE_ID[t]), d_basis: stats6(sd.baseStats),
      d_typen: sd.types.map((t) => TYPE_ID[t]), wesen: nature === "Hardy" ? 1.0 : 1.1, a_ev: aEv, d_ev: inv, krit: crit,
      wetter: weather === "Sun" ? "sonne" : weather === "Rain" ? "regen" : "", faehigkeit: key(ability).replace("dragon's", "dragons"), item: item ? key(item) : "",
      faehigkeit_vert: dAbility === "Inner Focus" ? "" : key(dAbility), kp: res.defender.maxHP(), werte: res.damage});
    n++;
  }
}
// Block „sets“ (0.99.107): Champions, Angreifer und Verteidiger mit ganzer Punkteverteilung und Wesen, auch in den Verteidigungen
out.sets = [];
{
  const gen = Generations.get(0), W = ["hp", "atk", "def", "spa", "spd", "spe"];
  const species = [...gen.species].filter((s) => !SKIP.test(s.name) && s.baseStats.hp > 1).map((s) => s.name).sort();
  const moves = MOVES.filter((m) => { const x = gen.moves.get(id(m)); return x && x.basePower > 1; });
  const WESEN = {Adamant: [1, 3], Modest: [3, 1], Impish: [2, 3], Calm: [4, 1], Lonely: [1, 2], Hasty: [5, 2], Naive: [5, 4], Jolly: [5, 3]};
  const punkte = () => { const p = [0, 0, 0, 0, 0, 0]; let rest = 66; while (rest > 0) { const i = Math.floor(rnd() * 6), n = Math.min(rest, 32 - p[i], 1 + Math.floor(rnd() * 32)); p[i] += n; rest -= n; } return p; };
  const evs = (p) => Object.fromEntries(W.map((k, i) => [k, p[i]]));
  let tries = 0;
  while (out.sets.length < 60 && tries++ < 4000) {
    const an = pick(species), dn = pick(species), mn = pick(moves), md = gen.moves.get(id(mn)), aw = pick(Object.keys(WESEN)), dw = pick(Object.keys(WESEN));
    const ap = punkte(), dp = punkte();
    let res;
    try { res = calculate(gen, new Pokemon(gen, an, {nature: aw, ability: "Inner Focus", evs: evs(ap)}), new Pokemon(gen, dn, {nature: dw, ability: "Inner Focus", evs: evs(dp)}), new Move(gen, mn)); } catch (e) { continue; }
    if (!Array.isArray(res.damage) || Array.isArray(res.damage[0])) continue;
    const sa = gen.species.get(id(an)), sd = gen.species.get(id(dn));
    out.sets.push({gen: 9, typ: TYPE_ID[md.type], staerke: md.basePower, klasse: md.category === "Special" ? 3 : 2, a_basis: stats6(sa.baseStats), a_typen: sa.types.map((t) => TYPE_ID[t]),
      d_basis: stats6(sd.baseStats), d_typen: sd.types.map((t) => TYPE_ID[t]), a_sp: ap, a_wesen: WESEN[aw], d_sp: dp, d_wesen: WESEN[dw], kp: res.defender.maxHP(), werte: res.damage});
  }
}
// Block „stufen“ (0.99.113): Statusstufen auf beiden Seiten, dazu Attacken mit anderen Werten (Body Press, Schmarotzer, Psychoschock …),
// Unkenntnis und Volltreffer. Eigener Startwert, damit die Blöcke oben gleich bleiben.
seed = 20261230;
out.stufen = [];
{
  const W = ["hp", "atk", "def", "spa", "spd", "spe"], WESEN = {Hardy: [0, 0], Adamant: [1, 3], Modest: [3, 1], Impish: [2, 3], Calm: [4, 1], Lonely: [1, 2], Hasty: [5, 2]};
  const BESONDERS = ["Body Press", "Foul Play", "Psyshock", "Psystrike", "Secret Sword", "Sacred Sword", "Chip Away", "Darkest Lariat", "Nihil Light"];
  const evs = (p) => Object.fromEntries(W.map((k, i) => [k, p[i]]));
  for (const g of [1, 2, 3, 4, 5, 6, 7, 8, 9, 0]) {
    const gen = Generations.get(g), champ = g === 0, alt = g === 1 || g === 2;
    const species = [...gen.species].filter((s) => !SKIP.test(s.name) && s.baseStats.hp > 1).map((s) => s.name).sort();
    const gut = (m) => { const x = gen.moves.get(id(m)); return x && x.basePower > 1; };
    const moves = MOVES.filter(gut), besonders = BESONDERS.filter(gut);
    const invest = () => W.map(() => champ ? pick([0, 32, Math.floor(rnd() * 33)]) : pick([0, 252, 4 * Math.floor(rnd() * 64)]));
    const hoch = () => pick([-6, -5, -4, -3, -2, -1, -1, 0, 1, 1, 2, 2, 3, 4, 5, 6]);
    let n = 0, tries = 0;
    while (n < (champ ? 60 : 30) && tries++ < 6000) {
      const an = pick(species), dn = pick(species), mn = besonders.length && rnd() < 0.5 ? pick(besonders) : pick(moves), md = gen.moves.get(id(mn));
      const aw = alt ? "Hardy" : pick(Object.keys(WESEN)), dw = alt ? "Hardy" : pick(Object.keys(WESEN)), level = champ ? 50 : pick([50, 100]);
      const ap = alt ? null : invest(), dp = alt ? null : invest();
      const ast = W.map((_, i) => i && i < 5 ? hoch() : 0), dst = W.map((_, i) => i && i < 5 ? hoch() : 0);
      if (g === 1) { ast[4] = ast[3]; dst[3] = dst[4]; }               // ein Spezial-Wert
      const aAb = g >= 4 && rnd() < 0.12 ? "Unaware" : "Inner Focus", dAb = g >= 4 && rnd() < 0.12 ? "Unaware" : "Inner Focus", crit = rnd() < 0.3;
      const special = md.category === "Special" || (g >= 1 && g <= 3 && ["Fire", "Water", "Grass", "Electric", "Psychic", "Ice", "Dragon", "Dark"].includes(md.type));
      const item = g >= 3 && !special && rnd() < 0.2 ? "Choice Band" : "";
      if ((aAb !== "Inner Focus" || dAb !== "Inner Focus") && !gen.abilities.get(id("Unaware"))) continue;
      let res;
      try {
        res = calculate(gen, new Pokemon(gen, an, {level, nature: aw, ability: aAb, item: item || undefined, evs: ap ? evs(ap) : undefined, boosts: evs(ast)}),
          new Pokemon(gen, dn, {level, nature: dw, ability: dAb, evs: dp ? evs(dp) : undefined, boosts: evs(dst)}), new Move(gen, mn, {isCrit: crit}));
      } catch (e) { continue; }
      if (!Array.isArray(res.damage) || Array.isArray(res.damage[0]) || res.damage[0] === 0) continue;
      const sa = gen.species.get(id(an)), sd = gen.species.get(id(dn));
      out.stufen.push({gen: g || 9, champions: champ, attacke: key(mn), typ: TYPE_ID[md.type], staerke: md.basePower, klasse: special ? 3 : 2, level, a_basis: stats6(sa.baseStats),
        a_typen: sa.types.map((t) => TYPE_ID[t]), d_basis: stats6(sd.baseStats), d_typen: sd.types.map((t) => TYPE_ID[t]), a_inv: ap, d_inv: dp, a_wesen: WESEN[aw], d_wesen: WESEN[dw],
        a_stufen: ast, d_stufen: dst, faehigkeit: aAb === "Unaware" ? "unaware" : "", faehigkeit_vert: dAb === "Unaware" ? "unaware" : "", item: item ? key(item) : "", krit: crit,
        kp: res.defender.maxHP(), werte: res.damage});
      n++;
    }
  }
}
process.stdout.write(JSON.stringify(out).replace(/\{"gen"/g, "\n{\"gen\"") + "\n");
