// SPDX-License-Identifier: GPL-2.0-only
// Copyright (C) 2026 Mythical Legends Publishing, LLC
// The IPRPS dice rules against the First Edition rulebook's own Infinite Converge and Dual-Die examples and RPS damage rule.
// Runs the Table's dice.js (Node) and iprps-lib's dice.js (browser: Dice Roller, Combat Tracker) with set dice.
//   node tests/dice/test_dice.js
'use strict';
const fs = require('fs'), path = require('path'), vm = require('vm'), crypto = require('crypto');
const root = path.join(__dirname, '..', '..');
let queue = null, n = 0, bad = 0;
const real = crypto.randomInt;
crypto.randomInt = (lo, hi) => { if (!queue) return real(lo, hi); if (!queue.length) throw new Error('the test ran out of dice'); return queue.shift(); };
const table = require(path.join(root, 'apps/table/dice.js'));
const win = {};
vm.runInNewContext(fs.readFileSync(path.join(root, 'apps/iprps-lib/dice.js'), 'utf8'), { window: win, Uint32Array, Math, Number, String, Array, Set, Error, parseInt,
  crypto: { getRandomValues: a => { if (!queue) { a[0] = real(0, 4294967296 - 1); return; } if (!queue.length) throw new Error('the test ran out of dice'); a[0] = queue.shift() - 1; } } });
const ok = (name, got, want) => { n++; if (JSON.stringify(got) !== JSON.stringify(want)) { bad++; console.log(`FAIL ${name}: got ${JSON.stringify(got)}, want ${JSON.stringify(want)}`); } };
const line = (r, k) => (r.lines.find(l => l[0] === k) || [])[1];

for (const [where, D] of [['Table', table], ['browser', win.IPDice]]) {
  const roll = (dice, p) => { queue = dice.slice(); const r = D.rollPreset({ kind: 'convergence' }, p); const left = queue.length; queue = null; if (left) throw new Error('dice left over'); return r; };
  const ex = [ // name, dice in the order rolled (each die followed by its explosions), fields, total in the book
    ['1 Holloway', [17], { blur: 1, attr: 14, skill: 18 }, 49],
    ['1 Quill', [4, 3, 2, 4, 4, 2, 1, 3, 3], { blur: 6, attr: 13, skill: 6 }, 43],
    ['2 Kenji', [11], { blur: 2, attr: 13, skill: 22 }, 44],
    ['2 Ayame', [10, 6, 7], { blur: 3, attr: 15, skill: 17 }, 48],
    ['3 Nyx, Shift Up', [8, 5, 6, 3, 7], { blur: 5, attr: 12, skill: 10, shift: 1 }, 49],
    ['3 Kaelen, Shift Down', [12], { blur: 1, attr: 12, skill: 10, shift: -1 }, 34],
    ['4 Elara', [41], { blur: 0, attr: 16, skill: 20 }, 77],
    ['4 Sereth', [5, 8, 2, 6], { blur: 4, attr: 15, skill: 22 }, 44],
    ['5 Valerius', [30, 8], { blur: 1, attr: 14, skill: 10 }, 62],
    ['5 Black Knight', [6, 9], { blur: 3, attr: 15, skill: 17 }, 40],
    ['6 Rhee, space', [1, 3, 4, 2, 3, 2, 1, 4, 1, 2, 3], { blur: 6, attr: 15, skill: 18, space: 'yes' }, 45],
    ['6 Raider, space', [7, 4], { blur: 3, attr: 13, skill: 20, space: 'yes' }, 34],
  ];
  for (const [name, dice, p, want] of ex) ok(`${where}: example ${name}`, roll(dice, p).total, want);
  ok(`${where}: cap line`, line(roll([11], { blur: 2, attr: 13, skill: 22 }), 'Blur Cap'), 'Skill 22 counts as 20');
  ok(`${where}: shift line`, line(roll([8, 5, 6, 3, 7], { blur: 5, attr: 12, skill: 10, shift: 1 }), 'Shift Up'), '4d6 → 4d8');
  ok(`${where}: d4 is the lowest die`, roll([2, 2, 2, 2, 2, 2], { blur: 6, attr: 10, skill: 0, shift: -2 }).total, 22);
  ok(`${where}: d100 is the highest`, line(roll([70], { blur: 0, attr: 10, skill: 0, shift: 8 }), 'Shift Up'), '1d50 → 1d100');
  ok(`${where}: a 1 doesn't explode outside space`, roll([1], { blur: 2, attr: 10, skill: 0 }).total, 11);
  ok(`${where}: settings saved before this version still roll`, roll([5], { blur: '2', attr: '10', skill: '3' }).total, 18);
  const dual = (dice, p) => { queue = dice.slice(); const r = D.rollPreset({ kind: 'dual' }, p); queue = null; return r; };
  for (const [name, dice, p, want, hit] of [ // the rulebook's Dual-Die examples
    ['Kael', [15, 3], { attr: 14, skill: 4, guard: 12 }, 33, 'Hit'],
    ['Elara', [3, 6], { attr: 18, skill: 6, guard: 18 }, 27, 'Hit'],
    ['Morvan', [17, 2], { attr: 16, skill: 5, guard: 18 }, 38, 'Hit'],
    ['Gromm', [12, 5], { attr: 16, skill: 4, guard: 14 }, 32, 'Hit'],
    ['a miss', [2], { attr: 10, skill: 3, guard: 16 }, 15, 'Miss'],
  ]) { const r = dual(dice, p); ok(`${where}: Dual-Die ${name}`, [r.total, line(r, `vs Guard ${p.guard}`)], [want, hit]); }
  const rps = D.rollPreset({ kind: 'rps' }, { throw: 'rock' });
  ok(`${where}: Rock beats Scissors`, line(rps, 'Beats'), 'Scissors');
  ok(`${where}: RPS damage`, line(rps, 'Damage'), 'Winner × 1.5 − defense · Tie: both normal − defense · Loser: none');
  for (let i = 0; i < 20000; i++) { // real dice: always at least the lowest total
    const b = i % 7, r = D.rollPreset({ kind: 'convergence' }, { blur: b, attr: 10, skill: 100, shift: (i % 5) - 2, space: i % 2 ? 'yes' : 'no' });
    if (!(r.total >= 11 + 4)) { ok(`${where}: real dice`, r, 'a sensible total'); break; }
  }
}
const j = f => JSON.parse(fs.readFileSync(path.join(root, f), 'utf8'));
ok('both preset files are the same', j('apps/dice/dice-presets.json'), j('apps/table/dice-presets.json'));
ok('the browser dice rules match the Table\'s', ...['apps/iprps-lib/dice.js', 'apps/table/dice.js'].map(f => { const s = fs.readFileSync(path.join(root, f), 'utf8'); return s.slice(s.indexOf('const int ='), s.indexOf("throw new Error('Unknown roll')")); }));
console.log(bad ? `${bad} of ${n} checks failed` : `All ${n} checks passed`);
process.exit(bad ? 1 : 0);
