// SPDX-License-Identifier: GPL-2.0-only
// Copyright (C) 2026 Mythical Legends Publishing, LLC
(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  let last = null, editing = false, errTimer = null, remaking = false, filled = false;
  const showErr = m => { $('err').textContent = m || ''; clearTimeout(errTimer); if (m) errTimer = setTimeout(() => { $('err').textContent = ''; }, 8000); };
  async function post(path, body) {
    const r = await fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-IPRPS-Link': '1' }, body: JSON.stringify(body || {}) });
    const j = await r.json(); if (!j.ok) throw new Error(j.error || 'That did not work'); return j;
  }
  const mb = n => n > 1e9 ? (n / 1e9).toFixed(2) + ' GB' : (n / 1e6).toFixed(1) + ' MB';
  const TITLES = { off: 'Remote play is off', connecting: 'Connecting…', online: 'Remote play is on', error: 'Can\'t connect yet' };

  function draw(s) {
    last = s;
    $('power').className = 'card ' + s.status;
    $('status-title').textContent = TITLES[s.status] || s.status;
    const site = s.mode === 'site', ready = site ? !!s.site : s.user && s.relay;
    $('status-text').textContent = s.status === 'error' ? s.error + ' Trying again by itself.'
      : s.status === 'online' ? 'Remote players reach your IPRPS Table. Your console stays on this computer only.'
      : s.status === 'connecting' ? '' : !ready ? (site ? 'Make your file below first.' : 'Finish steps 1 and 2 below first.')
      : site && !s.site.worked ? 'Upload your file (step 2), then turn it on.' : 'Turn it on when you want remote players at the table.';
    const t = $('toggle'); t.textContent = s.enabled ? 'Turn off' : 'Turn on'; t.className = 'big' + (s.enabled ? ' on' : ''); t.disabled = !s.enabled && !ready;
    $('share').hidden = s.status !== 'online';
    if (s.status === 'online') {
      const t = s.table;
      $('table-text').innerHTML = ''; const name = document.createElement('b'); name.textContent = t.name || 'Your campaign';
      $('table-text').append(...(!t.up ? ['The IPRPS Table isn\'t running on this computer.'] : [name, t.open ? ' is open for players.' : ' is closed. Players wait until you open the table.']));
      $('table-open').hidden = !t.up || t.open; $('invite').disabled = !t.open;
      $('code-text').textContent = t.open ? `Join code: ${t.code}. The invitation and the QR code fill it in.` : 'The join code appears when the table is open.';
      $('remote').textContent = t.remote.length ? 'Remote players at the table: ' + t.remote.join(', ') : 'No remote players at the table yet.';
      $('url').value = s.url;
      if (window.IPQR && $('qr').dataset.link !== s.link) try { $('qr').src = 'data:image/svg+xml,' + encodeURIComponent(window.IPQR.svg(s.link, { size: 180 })); $('qr').dataset.link = s.link; $('qr').hidden = false; } catch { $('qr').hidden = true; }
    }
    $('site-mode').hidden = !site; $('relay-mode').hidden = site;
    const making = !s.site || remaking;
    $('make').hidden = !making; $('upload').hidden = making; $('make-cancel').hidden = !s.site;
    if (making && !filled) {
      const c = $('campaign'), a = $('address');
      if (document.activeElement !== c) c.value = s.table.name || (s.site ? s.site.campaign : '');
      if (s.site && document.activeElement !== a && !a.value) a.value = s.site.url.replace(/^https:\/\//, '').replace(/\/?[^/]*$/, '');
      if (s.table.up) filled = true;
    }
    if (s.site) {
      const u = new URL(s.site.url), dir = decodeURIComponent(u.pathname.replace(/[^/]+$/, ''));
      $('file-name').textContent = s.site.file; $('file-url').textContent = s.site.url;
      $('file-folder').textContent = dir === '/' ? `the main folder of ${u.host} (often called public_html)` : `the ${dir.replace(/^\/|\/$/g, '')} folder of ${u.host}`;
      $('upload-title').textContent = s.site.worked ? 'Your website' : '2. Upload it'; $('upload-steps').hidden = s.site.worked; $('outdated').hidden = !s.site.outdated;
      $('download').textContent = s.site.worked ? 'Download it again' : 'Download my file';
      $('download').className = s.site.worked && !s.site.outdated ? 'button ghost' : 'button';
    }
    $('counts').textContent = `${s.remotePlayers} remote device${s.remotePlayers === 1 ? '' : 's'} in the last minute · ${s.requests} requests · ${mb(s.bytesOut)} sent`;
    $('signed-in').hidden = !s.user; $('signed-out').hidden = !!s.user;
    if (s.user) $('who').textContent = s.user.username || s.user.email || 'your account';
    if (!editing) { $('relay').value = s.relay || ''; $('auth').value = s.auth || ''; }
    $('relay-info').textContent = s.status === 'online' ? `Connected to your ${s.relayKind === 'site' ? 'website' : s.relayKind === 'php' ? 'web-hosting (PHP) relay' : 'Node.js relay'}.${s.burst ? ' This host holds responses back, so chat arrives about half a second later.' : ''}${s.separateAddresses ? '' : ' Remote players all show the same address in the Table console.'}` : '';
    const log = $('log'); log.replaceChildren(...s.log.slice().reverse().map(l => { const li = document.createElement('li'), tm = document.createElement('time'); tm.textContent = new Date(l.t).toLocaleTimeString(); li.append(tm, l.msg); return li; }));
    if (!s.log.length) { const li = document.createElement('li'); li.className = 'muted'; li.textContent = 'Nothing yet.'; log.append(li); }
  }
  async function refresh() { try { draw(await (await fetch('/api/state', { cache: 'no-store' })).json()); } catch { showErr('IPRPS Link is not answering. Is the service running?'); } }

  $('toggle').onclick = async () => { try { draw(await post('/api/enable', { on: !last.enabled })); } catch (e) { showErr(e.message); } };
  $('copy').onclick = async () => { try { await navigator.clipboard.writeText($('url').value); } catch { $('url').select(); document.execCommand('copy'); } $('copy').textContent = 'Copied'; setTimeout(() => { $('copy').textContent = 'Copy'; }, 1500); };
  const button = (id, path, body, then) => { $(id).onclick = async () => { try { const s = await post(path, body && body()); if (then) then(s); draw(s); if (s.note) showErr(s.note); } catch (e) { showErr(e.message); } }; };
  $('invite').onclick = async () => {
    const t = `You're invited to ${last.table.name}, an Infinite Plane Role-Playing System (IPRPS) game.\n\nOpen this link in any browser, type your name and join:\n${last.link}\n\nJoin code: ${last.table.code}`;
    try { await navigator.clipboard.writeText(t); $('invite').textContent = 'Copied'; } catch { showErr('The invitation could not be copied. Copy the link instead.'); }
    setTimeout(() => { $('invite').textContent = 'Copy invitation'; }, 1500);
  };
  button('make-btn', '/api/site', () => ({ campaign: $('campaign').value, address: $('address').value }), () => { remaking = false; });
  button('table-open', '/api/table', () => ({ open: true }));
  button('to-relay', '/api/mode', () => ({ mode: 'relay' }));
  button('to-site', '/api/mode', () => ({ mode: 'site' }));
  $('change').onclick = () => { remaking = true; filled = false; draw(last); $('campaign').focus(); };
  $('make-cancel').onclick = () => { remaking = false; draw(last); };
  $('campaign').oninput = $('address').oninput = () => { filled = true; };
  $('address').onkeydown = e => { if (e.key === 'Enter') $('make-btn').click(); };
  $('save').onclick = async () => { try { editing = false; draw(await post('/api/settings', { relay: $('relay').value, auth: $('auth').value })); } catch (e) { showErr(e.message); } };
  for (const id of ['relay', 'auth']) { $(id).oninput = () => { editing = true; }; $(id).onkeydown = e => { if (e.key === 'Enter') $('save').click(); }; }
  $('signout').onclick = async () => { try { draw(await post('/api/signout')); } catch (e) { showErr(e.message); } };
  $('use-token').onclick = async () => { try { draw(await post('/api/token', { token: $('token').value })); $('token').value = ''; } catch (e) { showErr(e.message); } };

  // Coming back from the Infinite Plane sign-in page: it hands the session over in the address fragment.
  (async () => {
    if (location.pathname === '/auth/callback') {
      const f = new URLSearchParams(location.hash.slice(1));
      history.replaceState(null, '', '/');
      if (f.get('token')) { try { draw(await post('/api/token', { token: f.get('token'), state: f.get('state') || '' })); } catch (e) { showErr(e.message); } }
      else showErr('The sign-in was cancelled.');
    }
    await refresh();
    setInterval(refresh, 3000);
  })();
})();
