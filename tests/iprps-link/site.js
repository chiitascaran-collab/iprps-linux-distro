#!/usr/bin/env node
// SPDX-License-Identifier: GPL-2.0-only
// End-to-end test of "your own website": the real IPRPS Table + IPRPS Link + the one file it makes, on a real web server.
//   node tests/iprps-link/site.js php|apache|nginx|nginx-hold
//   apache, nginx: need php8.x-fpm. nginx-hold is a host that holds responses back until they end.
// It does what a Session Master does: fills in two fields, downloads the file, puts it in a folder of a website, turns Link on.
'use strict';
const http = require('http'), fs = require('fs'), os = require('os'), path = require('path'), crypto = require('crypto'), { spawn, execSync } = require('child_process');
const kind = process.argv[2] || 'php', ROOT = path.join(__dirname, '..', '..');
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'iprps-site-')); fs.chmodSync(tmp, 0o755);
const P = { table: 18877, agent: 18878, web: 18887 };
const kids = [], sleep = ms => new Promise(r => setTimeout(r, ms));
let failed = 0;
const ok = (cond, msg, extra = '') => { console.log(`${cond ? '  ok ' : 'FAIL '} ${msg}${extra ? '  ' + extra : ''}`); if (!cond) failed++; };
function run(cmd, args, env, cwd) { const k = spawn(cmd, args, { env: { ...process.env, ...env }, cwd, stdio: ['ignore', 'pipe', 'pipe'] }); for (const o of [k.stdout, k.stderr]) o.on('data', d => process.env.VERBOSE && process.stdout.write(d)); kids.push(k); return k; }
function rq(method, url, { headers = {}, body = null, host } = {}) {
  return new Promise((resolve, reject) => {
    const u = new URL(url), h = { ...headers }; if (host) h.Host = host; if (body != null) h['Content-Length'] = Buffer.byteLength(body);
    const r = http.request({ host: '127.0.0.1', port: u.port, path: u.pathname + u.search, method, headers: h }, res => { const p = []; res.on('data', c => p.push(c)); res.on('end', () => { const buf = Buffer.concat(p); let json = null; try { json = JSON.parse(buf); } catch {} resolve({ status: res.statusCode, headers: res.headers, body: buf, text: buf.toString(), json }); }); });
    r.on('error', reject); r.end(body != null ? body : undefined);
  });
}
function eventSource(url, headers) {                                    // reconnects like a browser
  const es = { events: [], hellos: 0, connects: 0, closed: false, req: null, retry: 3000, lastId: null };
  const open = () => {
    if (es.closed) return; es.connects++; const u = new URL(url); let buf = '';
    es.req = http.request({ host: '127.0.0.1', port: u.port, path: u.pathname + u.search, headers: { Accept: 'text/event-stream', ...headers, ...(es.lastId ? { 'Last-Event-ID': es.lastId } : {}) } }, res => {
      res.on('data', c => { buf += c; let i; while ((i = buf.indexOf('\n\n')) >= 0) { const b = buf.slice(0, i); buf = buf.slice(i + 2); const g = re => (re.exec(b) || [])[1]; const ev = g(/^event: (.*)$/m); if (g(/^retry: (\d+)$/m)) es.retry = +g(/^retry: (\d+)$/m); if (g(/^id: (.*)$/m)) es.lastId = g(/^id: (.*)$/m); if (ev) { if (ev === 'hello') es.hellos++; es.events.push({ t: Date.now(), ev, data: g(/^data: (.*)$/m) || '' }); } } });
      res.on('close', () => { if (!es.closed) setTimeout(open, es.retry); }); res.on('error', () => {});
    });
    es.req.on('error', () => { if (!es.closed && !es.req.res) setTimeout(open, es.retry); }); es.req.end();
  };
  es.close = () => { es.closed = true; es.req && es.req.destroy(); }; es.drop = () => es.req && es.req.destroy(); open(); return es;
}
const waitFor = async (fn, ms = 9000) => { const t = Date.now(); while (Date.now() - t < ms) { const v = await fn(); if (v) return v; await sleep(40); } return null; };

const www = tmp + '/www', games = www + '/games';
function webServer() {
  fs.mkdirSync(games, { recursive: true }); fs.writeFileSync(www + '/index.html', '<h1>My own home page</h1>');
  if (kind === 'php') return run('php', ['-S', `127.0.0.1:${P.web}`, '-t', www], { PHP_CLI_SERVER_WORKERS: '32' }, www);
  const user = process.getuid() === 0 ? 'www-data' : os.userInfo().username, sock = tmp + '/fpm.sock';
  if (user === 'www-data') execSync(`chown -R www-data ${www}`);
  fs.writeFileSync(tmp + '/fpm.conf', `[global]\npid=${tmp}/fpm.pid\nerror_log=${tmp}/fpm.log\n[www]\nuser=${user}\ngroup=${user}\nlisten=${sock}\nlisten.mode=0666\npm=static\npm.max_children=20\n`);
  const fpm = execSync('ls /usr/sbin/php-fpm* | tail -1').toString().trim();
  run(fpm, ['-F', '-y', tmp + '/fpm.conf']);
  if (kind === 'apache') {                                               // AllowOverride None: the host ignores .htaccess
    const M = '/usr/lib/apache2/modules/mod_';
    fs.writeFileSync(tmp + '/a.conf', `ServerRoot ${tmp}\nServerName localhost\nPidFile ${tmp}/a.pid\nListen 127.0.0.1:${P.web}\nErrorLog ${tmp}/a.log\nUser ${user}\nGroup ${user}\n` +
      ['mpm_event', 'authz_core', 'dir', 'mime', 'filter', 'deflate', 'proxy', 'proxy_fcgi'].map(m => `LoadModule ${m}_module ${M}${m}.so\n`).join('') +
      `TypesConfig /etc/mime.types\nAddOutputFilterByType DEFLATE text/html application/json text/css application/javascript\nDocumentRoot ${www}\n<Directory ${www}>\nAllowOverride None\nRequire all granted\nDirectoryIndex index.html\n</Directory>\n<FilesMatch \\.php$>\nSetHandler "proxy:unix:${sock}|fcgi://localhost"\n</FilesMatch>\n`);
    return run('apache2', ['-X', '-f', tmp + '/a.conf'].filter(x => x !== '-X').concat('-DFOREGROUND'));
  }
  fs.writeFileSync(tmp + '/n.conf', `user ${user};\ndaemon off;\npid ${tmp}/n.pid;\nerror_log ${tmp}/n.log;\nevents {}\nhttp {\naccess_log off;\nclient_max_body_size 30m;\nclient_body_temp_path ${tmp}/nb;\nfastcgi_temp_path ${tmp}/nf;\nproxy_temp_path ${tmp}/np;\nuwsgi_temp_path ${tmp}/nu;\nscgi_temp_path ${tmp}/ns;\nserver {\nlisten 127.0.0.1:${P.web};\nroot ${www};\nindex index.html;\nlocation / { try_files $uri $uri/ =404; }\nlocation ~ \\.php$ {\ninclude /etc/nginx/fastcgi_params;\nfastcgi_param SCRIPT_FILENAME $document_root$fastcgi_script_name;\nfastcgi_pass unix:${sock};\n${kind === 'nginx-hold' ? 'fastcgi_ignore_headers X-Accel-Buffering;\nfastcgi_buffers 256 16k;' : ''}\n}\n}\n}\n`);
  return run('nginx', ['-c', tmp + '/n.conf']);
}

(async () => {
  console.log(`\n== your own website on ${kind}`);
  webServer();
  const SITE = `http://localhost:${P.web}/games`;
  const sheet = path.join(ROOT, 'apps/character-creator/index.html');
  run('node', [path.join(ROOT, 'apps/table/server.js')], { IPRPS_TABLE_PORT: P.table, IPRPS_TABLE_STATE: tmp + '/table', STATE_DIRECTORY: '', IPRPS_TABLE_SHEET: sheet });
  run('node', [path.join(ROOT, 'apps/link/agent.js')], { IPRPS_LINK_PORT: P.agent, IPRPS_LINK_TABLE: `http://127.0.0.1:${P.table}`, IPRPS_LINK_STATE: tmp + '/agent', STATE_DIRECTORY: '' });
  await sleep(1500);
  const A = `http://127.0.0.1:${P.agent}`, lhost = 'localhost:' + P.agent, thost = 'localhost:' + P.table, TB = `http://127.0.0.1:${P.table}`;
  const apost = (p, b) => rq('POST', A + p, { headers: { 'Content-Type': 'application/json', 'X-IPRPS-Link': '1' }, body: JSON.stringify(b || {}), host: lhost });
  const state = async () => (await rq('GET', A + '/api/state', { host: lhost })).json;
  const SMH = { 'Content-Type': 'application/json', 'x-iprps-sm': '1' };
  const smpost = (p, b) => rq('POST', TB + p, { headers: SMH, body: JSON.stringify(b), host: thost });

  // ---- step 1: the campaign's name comes from the Table; the Session Master types the website
  await smpost('/api/sm/table', { name: "Fog on Pier Nine: O'Malley's \\ Night" });
  ok(!!(await waitFor(async () => (await state()).table.name.startsWith('Fog on Pier'))), 'the campaign name is read from the IPRPS Table');
  let r = await apost('/api/enable', { on: true }); ok(r.status === 400, 'cannot turn on before the file is made');
  for (const bad of ['', 'not a site', 'ftp://x.com', 'mysite']) { r = await apost('/api/site', { address: bad, campaign: 'x' }); ok(r.status === 400, `refuses the address "${bad}"`, r.json?.error); }
  for (const [typed, want] of [['mysite.com', 'https://mysite.com/x.php'], ['http://mysite.com/games/', 'https://mysite.com/games/x.php'], ['https://mysite.com/index.html', 'https://mysite.com/x.php'], ['www.mysite.com/a/table.php?z=1', 'https://www.mysite.com/a/table.php']]) { r = await apost('/api/site', { address: typed, campaign: 'x' }); ok(r.json?.site?.url === want, `understands "${typed}"`, r.json?.site?.url); }
  const NAME = "Fog on Pier Nine: O'Malley's \\ Night";
  r = await apost('/api/site', { address: SITE, campaign: NAME });
  const U = r.json?.site?.url, file = r.json?.site?.file;
  ok(file === 'fog-on-pier-nine-omalleys-night.php', 'the file is named after the campaign', file);
  // ---- step 2: turn on before uploading, then upload
  await apost('/api/enable', { on: true });
  let s = await waitFor(async () => { const x = await state(); return x.status === 'error' ? x : null; });
  ok(/isn't there yet/.test(s?.error || ''), 'says the file is not on the website yet', s?.error);
  r = await rq('GET', A + '/file', { host: lhost });
  ok(r.status === 200 && r.headers['content-disposition'].includes(file) && !r.text.includes('__KEY'), 'one file to download', r.body.length + ' bytes');
  const key = JSON.parse(fs.readFileSync(tmp + '/agent/config.json')).site.key;
  ok(!r.text.includes(key) && r.text.includes(crypto.createHash('sha256').update(key).digest('hex')), 'the file holds only a fingerprint of the key');
  fs.writeFileSync(path.join(games, file), r.body);
  s = await waitFor(async () => { const x = await state(); return x.status === 'online' ? x : null; }, 25000);
  ok(!!s, 'connects by itself after the upload', s ? `${s.url}${s.burst ? ' (host holds responses back)' : ''}` : (await state()).error);
  if (!s) throw new Error('not online');
  if (kind.startsWith('nginx')) ok(s.burst === (kind === 'nginx-hold'), 'notices whether the host holds responses back');
  const hid = fs.readdirSync(games).find(f => f.startsWith('.iprps-link-')); ok(!!hid, 'the waiting room has an unguessable name', hid);
  r = await rq('GET', U + '?link=poll&s=x', { headers: { 'X-Link-Key': 'nope' } }); ok(r.status === 401, 'nobody else can connect a table to the file');
  r = await rq('POST', U + '?link=open', { headers: { 'X-Link-Key': '' }, body: '{}' }); ok(r.status === 401, '... or take it over');
  r = await rq('GET', U + '?link=poll&s=', { headers: { 'X-Link-Key': key } }); ok(r.status === 401, 'the session is needed too');

  // ---- the player
  const g = p => U + '?p=' + p, base = new URL(U).pathname;
  r = await rq('GET', U, { headers: { Accept: 'text/html' } });
  ok(r.status === 200 && r.text.includes(`"${base}?p=/assets/join.js"`) && !/["']\/(assets|api)\//.test(r.text), 'the sign-in page opens at the file\'s address');
  r = await rq('GET', g('/api/info')); ok(r.json?.open === false, 'the table is still closed');
  r = await apost('/api/table', { open: true }); ok(r.json?.table?.open === true && r.json.table.code.length === 6, 'the table can be opened from IPRPS Link', r.json?.table?.code);
  const code = r.json.table.code;
  s = await state(); ok(s.link === `${U}?code=${code}`, 'the invitation link carries the join code', s.link);
  r = await rq('GET', s.link, { headers: { Accept: 'text/html' } }); ok(r.status === 200 && /id="join"/.test(r.text), '... and opens the sign-in');
  r = await rq('GET', g('/api/info')); ok(r.json?.open && r.json.name === NAME, 'players see the campaign', r.json?.name);
  for (const p of ['/sm/', '/api/sm/events', '/%73m/', '/x/../sm/', '//sm/', '%2Fsm%2F', 'sm/', '/api/sm/table&x=1']) { r = await rq('GET', g(p), { headers: { 'x-iprps-sm': '1' } }); ok([403, 404].includes(r.status), `console is unreachable: ${p}`, 'HTTP ' + r.status); }
  const PH = { 'Content-Type': 'application/json', 'X-IPRPS': '1' };
  r = await rq('POST', g('/api/join'), { headers: PH, body: JSON.stringify({ code: 'ZZZZZZ', name: 'Riley' }) }); ok(r.status === 403, 'wrong join code refused', r.json?.error);
  r = await rq('POST', g('/api/join'), { headers: PH, body: JSON.stringify({ code, name: 'Riley', character: 'Vex' }) });
  const setc = (r.headers['set-cookie'] || [''])[0], cookie = setc.split(';')[0];
  ok(r.status === 200 && setc.includes(`Path=${base};`), 'logged in to the campaign; the cookie belongs to this file only');
  const ck = { Cookie: `wordpress_logged_in=secret; ${cookie}` };
  const es = eventSource(g('/api/p/events'), ck); ok(!!(await waitFor(() => es.hellos === 1)), 'live events open');
  s = await waitFor(async () => { const x = await state(); return x.table.remote.length ? x : null; }); ok(s?.table.remote[0] === 'Riley (Vex)', 'IPRPS Link shows who is at the table', String(s?.table.remote));
  let t0 = Date.now(); await rq('POST', g('/api/p/send'), { headers: { ...PH, ...ck }, body: JSON.stringify({ text: 'hello from another city' }) });
  let got = await waitFor(() => es.events.find(e => e.data.includes('hello from another city'))); ok(!!got, 'chat from the player', got ? `${got.t - t0} ms` : '');
  t0 = Date.now(); await smpost('/api/sm/send', { text: 'the fog rolls in', to: 'all' });
  got = await waitFor(() => es.events.find(e => e.data.includes('the fog rolls in'))); ok(!!got, 'chat from the Session Master', got ? `${got.t - t0} ms` : '');
  r = await rq('POST', g('/api/p/roll'), { headers: { ...PH, ...ck }, body: JSON.stringify({ expr: '2d6+3', vis: 'all' }) }); ok(r.status === 200 && !!(await waitFor(() => es.events.find(e => /"kind":"roll"/.test(e.data)))), 'dice');
  es.drop(); await sleep(300); await smpost('/api/sm/send', { text: 'said while offline', to: 'all' });
  got = await waitFor(() => es.events.find(e => e.data.includes('said while offline'))); ok(!!got && es.hellos === 1, 'a dropped connection resumes with nothing lost');

  // ---- pages that used to break behind a relay
  r = await rq('GET', g('/assets/player.js')); ok(!/location\.replace\('\/'\)/.test(r.text) && r.text.includes(`location.replace('${base}?p=/')`), 'Leave goes back to this campaign, not the website\'s front page');
  r = await rq('GET', g('/sheet/'), { headers: { Accept: 'text/html' } }); ok(r.status === 200 && r.text.includes("&& true) return 'table'") && r.text.includes(`fetch('${base}?p=/api/p/sheet'`), 'the character sheet knows it is at the Table');
  r = await rq('POST', g('/api/p/sheet'), { headers: { ...PH, ...ck }, body: JSON.stringify({ sheet: { characterName: 'Vex', stats: {}, avatar: 'x'.repeat(900000) } }) }); ok(r.status === 200, 'a character sheet is sent to the Session Master');

  // ---- files
  const small = crypto.randomBytes(300000), big = crypto.randomBytes(13 << 20);
  r = await rq('POST', g('/api/p/upload'), { headers: { 'X-IPRPS': '1', ...ck, 'Content-Type': 'image/png', 'X-Filename': 'map.png' }, body: small }); const mid = r.json?.media?.id;
  r = await rq('GET', g('/media/' + mid), { headers: ck }); ok(!!mid && r.body.equals(small), 'a picture goes up and comes back intact');
  r = await rq('GET', g('/media/' + mid), { headers: { ...ck, Range: 'bytes=1000-1999' } }); ok(r.status === 206 && r.body.equals(small.subarray(1000, 2000)), 'video seeking (range requests)');
  r = await rq('GET', g('/media/' + mid)); ok(r.status === 404, 'files stay private to the table');
  t0 = Date.now(); r = await rq('POST', g('/api/p/upload'), { headers: { 'X-IPRPS': '1', ...ck, 'Content-Type': 'audio/mpeg', 'X-Filename': 'theme.mp3' }, body: big }); const bid = r.json?.media?.id;
  r = bid ? await rq('GET', g('/media/' + bid), { headers: ck }) : { body: Buffer.alloc(0) }; ok(r.body.equals(big), 'a 13 MB file goes up and comes back intact', `${Date.now() - t0} ms`);
  // six players at once
  const more = []; for (let i = 0; i < 5; i++) { r = await rq('POST', g('/api/join'), { headers: { ...PH, 'User-Agent': 'phone ' + i }, body: JSON.stringify({ code, name: 'P' + i }) }); more.push(eventSource(g('/api/p/events'), { Cookie: (r.headers['set-cookie'] || [''])[0].split(';')[0] })); }
  await waitFor(() => more.every(e => e.hellos)); await smpost('/api/sm/send', { text: 'all six of you', to: 'all' });
  ok(!!(await waitFor(() => more.concat(es).every(e => e.events.some(x => x.data.includes('all six of you'))))), 'six remote players at once');

  // ---- rename, turn off, the wrong file
  await smpost('/api/sm/table', { name: 'Chapter Two' }); await sleep(400);
  await apost('/api/enable', { on: false }); await sleep(1500);
  r = await rq('GET', U, { headers: { Accept: 'text/html' } }); ok(/isn't connected yet/.test(r.text) && r.text.includes('Chapter Two'), 'turned off: a waiting page with the campaign\'s present name');
  await sleep(3000); r = await rq('GET', U, { headers: { Accept: 'text/html' } }); ok(/isn't connected yet/.test(r.text), '... and it stays off');
  const mark = es.hellos; await apost('/api/enable', { on: true });
  ok(!!(await waitFor(() => es.hellos > mark, 15000)), 'turned on again: players are back without logging in');
  await apost('/api/enable', { on: false });
  fs.writeFileSync(path.join(games, file), fs.readFileSync(path.join(games, file), 'utf8').replace(/KEY_HASH = '[^']+'/, `KEY_HASH = '${'0'.repeat(64)}'`)); await sleep(2500);
  await apost('/api/enable', { on: true }); s = await waitFor(async () => { const x = await state(); return x.status === 'error' ? x : null; }); ok(/another IPRPS Link/.test(s?.error || ''), 'someone else\'s file is recognised', s?.error);
  es.close(); more.forEach(e => e.close());
  console.log(failed ? `\n${failed} FAILED` : '\nall passed');
})().catch(e => { console.error(e); failed++; }).finally(async () => { for (const k of kids) k.kill(); await sleep(400); fs.rmSync(tmp, { recursive: true, force: true }); process.exit(failed ? 1 : 0); });
