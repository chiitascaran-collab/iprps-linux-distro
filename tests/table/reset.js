#!/usr/bin/env node
// SPDX-License-Identifier: GPL-2.0-only
// Copyright (C) 2026 Mythical Legends Publishing, LLC
// IPRPS Table: what "New session" and "Reset everything" keep and clear, and who can join a locked table.
// Starts the real server in a temporary folder. Run from the repository:  node tests/table/reset.js
'use strict';
const { spawn } = require('child_process'), fs = require('fs'), os = require('os'), path = require('path');
const PORT = 17777 + Math.floor(Math.random() * 1000), URL_ = `http://127.0.0.1:${PORT}`;
const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'iprps-table-test-'));
const srv = spawn(process.execPath, [path.join(__dirname, '../../apps/table/server.js')], { env: { ...process.env, IPRPS_TABLE_PORT: String(PORT), IPRPS_TABLE_BIND: '127.0.0.1', IPRPS_TABLE_STATE: dir, STATE_DIRECTORY: '' }, stdio: 'ignore' });
let failed = 0;
const ok = (c, what) => { console.log((c ? '  ok   ' : '  FAIL ') + what); if (!c) failed++; };
const post = async (p, body, sm) => { const r = await fetch(URL_ + p, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-IPRPS': '1', ...(sm ? { 'X-IPRPS-SM': '1' } : {}) }, body: JSON.stringify(body) }); return { status: r.status, j: await r.json().catch(() => ({})) }; };
const sm = (p, body) => post('/api/sm/' + p, body, true);
const join = (name, code) => post('/api/join', { name, code });
(async () => {
  for (let i = 0; i < 50; i++) { try { await fetch(URL_ + '/'); break; } catch { await new Promise(r => setTimeout(r, 100)); } }
  let t = (await sm('table', { name: 'Iron City Blues', open: true })).j.table;
  ok((await join('Dana', t.code)).status === 200, 'a player joins an open table');
  await sm('table', { locked: true });
  ok((await join('Marcus', t.code)).status === 403, 'a locked table refuses new players');

  await sm('reset', {});
  let n = (await sm('table', {})).j.table;
  ok(n.locked === true && n.code === t.code, 'New session keeps the lock and the join code');
  ok((await join('Marcus', n.code)).status === 403, '  and still refuses new players');

  await sm('reset', { everything: true });
  n = (await sm('table', {})).j.table;
  ok(n.code !== t.code, 'Reset everything makes a new join code');
  ok(n.locked === false, 'Reset everything unlocks the table');
  ok(n.name === 'Iron City Blues', 'Reset everything keeps the table\'s name');
  ok((await join('Ben', t.code)).status !== 200, 'the old join code no longer works');
  ok((await join('Ben', n.code)).status === 200, 'the new group can join with the new code');
})().catch(e => { console.error(e); failed++; }).finally(() => { srv.kill(); console.log(failed ? `${failed} failed` : 'All passed'); process.exitCode = failed ? 1 : 0; });
