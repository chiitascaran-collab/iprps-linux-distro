// SPDX-License-Identifier: GPL-2.0-only
// Copyright (C) 2026 Mythical Legends Publishing, LLC
// IPRPS AI Session Master - front end. Talks only to api.php (same origin; auth-client.js adds the Universal Login token).
// With ?embed=table it runs inside the IPRPS Table console's drawer and tells the console when the Table's run changes.
(() => {
  'use strict';
  const API = 'api.php';
  const $ = id => document.getElementById(id);
  const EMBED = new URLSearchParams(location.search).get('embed') === 'table';
  if (EMBED) document.body.classList.add('embed');
  const store = {
    get(k, d) { try { return localStorage.getItem('aism.' + k) ?? d; } catch { return d; } },
    set(k, v) { try { localStorage.setItem('aism.' + k, v); } catch {} },
  };
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const h = (tag, attrs = {}, ...kids) => {
    const el = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (v === undefined || v === null || v === false) continue;
      if (k === 'class') el.className = v; else if (k === 'text') el.textContent = v; else if (k === 'html') el.innerHTML = v;
      else if (k.startsWith('on')) el.addEventListener(k.slice(2), v); else el.setAttribute(k, v === true ? '' : v);
    }
    for (const c of kids.flat()) if (c !== null && c !== undefined && c !== false) el.append(c.nodeType ? c : String(c));
    return el;
  };
  const isClaude = v => (v || '').startsWith('claude:');
  const MODE_NAMES = { assistant: 'Assistant', tool: 'Tool', autonomous: 'Autonomous Session Master', auto: 'Automatic' };
  const kb = n => (n < 1024 ? `${n} B` : n < 1048576 ? `${Math.round(n / 1024)} KB` : `${(n / 1048576).toFixed(1)} MB`);

  let S = null;            // status
  let R = null;            // the open run (api run)
  let files = [];          // the CEREBRUM index
  let folder = store.get('folder', 'profiles');
  let openFile = null;     // {file, content, digest}
  let busy = null;         // AbortController while the AI answers

  // ---------------------------------------------------------------- helpers
  async function api(action, body, params = '') {
    const opt = body ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) } : {};
    const r = await fetch(`${API}?action=${action}${params}`, opt);
    let j; try { j = await r.json(); } catch { throw new Error(`Server error (HTTP ${r.status})`); }
    if (!j.ok) { const e = new Error(j.error || 'That did not work'); e.data = j; throw e; }
    return j;
  }
  // POST that answers with one JSON object per line
  async function stream(action, body, onLine, signal) {
    const r = await fetch(`${API}?action=${action}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body), signal });
    if (!r.ok || !(r.headers.get('content-type') || '').includes('ndjson')) {
      let j = null; try { j = await r.json(); } catch {}
      throw new Error((j && j.error) || `Server error (HTTP ${r.status})`);
    }
    const rd = r.body.getReader(), dec = new TextDecoder();
    let buf = '';
    for (;;) {
      const { value, done } = await rd.read();
      if (done) break;
      buf += dec.decode(value, { stream: true });
      let i;
      while ((i = buf.indexOf('\n')) >= 0) { const line = buf.slice(0, i).trim(); buf = buf.slice(i + 1); if (line) onLine(JSON.parse(line)); }
    }
  }
  function toast(msg, bad = false) {
    const t = $('toast'); t.textContent = msg; t.className = 'toast' + (bad ? ' bad' : ''); t.hidden = false;
    clearTimeout(toast.t); toast.t = setTimeout(() => { t.hidden = true; }, 3800);
  }
  const act = fn => async (...a) => { try { await fn(...a); } catch (e) { toast(e.message, true); } };
  function banner(html) { $('banner').innerHTML = html || ''; $('banner').hidden = !html; }
  const tellTable = () => { if (EMBED && parent !== window) parent.postMessage({ type: 'iprps-aism-changed' }, '*'); };

  // ---------------------------------------------------------------- tabs
  function tab(name) {
    document.querySelectorAll('.tab').forEach(b => b.classList.toggle('on', b.dataset.tab === name));
    for (const t of ['play', 'cerebrum', 'setup']) $('tab-' + t).hidden = t !== name;
    store.set('tab', name);
    if (name === 'cerebrum' && !files.length) loadFiles().catch(e => toast(e.message, true));
  }
  document.querySelectorAll('.tab').forEach(b => { b.onclick = () => tab(b.dataset.tab); });
  $('toSetup').onclick = e => { e.preventDefault(); tab('setup'); };
  $('toCb').onclick = e => { e.preventDefault(); tab('cerebrum'); };

  // ---------------------------------------------------------------- status and models
  function modelOptions(sel, withDefault) {
    const keep = sel.value; sel.textContent = '';
    if (withDefault) sel.append(h('option', { value: '', text: `Default (${labelOf(S.chosen)})` }));
    const loc = h('optgroup', { label: S.local_ok ? 'On this computer' : 'On this computer (Ollama is not running)' });
    (S.local.length ? S.local : [S.default_model]).forEach(m => loc.append(h('option', { value: m, text: labelOf(m) })));
    sel.append(loc);
    const cl = h('optgroup', { label: S.claude_key ? 'Claude, online (your API key)' : 'Claude, online (add your key in the IPRPS Oracle → Online AI…)' });
    S.claude.forEach(m => cl.append(h('option', { value: m.value, text: `${m.label} · ${m.what}`, disabled: !S.claude_key })));
    sel.append(cl);
    if ([...sel.options].some(o => o.value === keep)) sel.value = keep;
  }
  function labelOf(m) {
    if (!m) return '';
    if (isClaude(m)) { const c = S.claude.find(x => x.value === m); return c ? c.label : m.slice(7); }
    return m.replace(/:latest$/, '') === 'iprps-storyteller' ? 'IPRPS Storyteller (Llama 3.2 3B, local)' : m.replace(/:latest$/, '');
  }
  async function loadStatus() {
    S = await api('status');
    $('who').textContent = S.user || '';
    const sel = $('runSel'), keep = store.get('run', '');
    sel.textContent = '';
    if (!S.runs.length) sel.append(h('option', { value: '', text: 'No runs yet' }));
    S.runs.forEach(r => sel.append(h('option', { value: r.id, text: `${r.name} · ${r.venue === 'table' ? 'Table' : 'Solo'}${S.table && S.table.run_id === r.id ? ' ⚑' : ''}` })));
    if (S.runs.some(r => String(r.id) === keep)) sel.value = keep;
    modelOptions($('sModel'), true);
    modelOptions($('condenseModel'), false);
    $('condenseModel').value = S.claude_key ? (S.claude.find(c => c.family === 'haiku') || S.claude[0]).value : (S.chosen && !isClaude(S.chosen) ? S.chosen : (S.local[0] || S.default_model));
    const camp = $('sCampaign'), ck = camp.value; camp.textContent = ''; camp.append(h('option', { value: '', text: 'No campaign' }));
    S.campaigns.forEach(c => camp.append(h('option', { value: c.id, text: c.name + (c.status === 'active' ? '' : ` (${c.status})`) })));
    camp.value = ck;
    renderFolders();
    $('syncInfo').textContent = S.synced ? `Last synced ${new Date(S.synced * 1000).toLocaleString()}.` : `Not synced yet. Sync downloads the CEREBRUM from ${S.sync_url}`;
    const addF = $('addFolder'); addF.textContent = '';
    S.folders.forEach(f => addF.append(h('option', { value: f.key, text: `${f.label} (${f.count})` })));
  }

  // ---------------------------------------------------------------- runs
  $('runSel').onchange = act(async () => { store.set('run', $('runSel').value); await openRun(+$('runSel').value); });
  $('runNew').onclick = () => { R = null; store.set('run', ''); $('runSel').value = ''; fillSetup(null); renderPlay(); tab('setup'); $('sName').focus(); };

  async function openRun(id) {
    if (!id) { R = null; fillSetup(null); renderPlay(); return; }
    R = await api('run', null, `&id=${id}`);
    fillSetup(R.run); renderPlay();
  }
  function renderPills() {
    const run = R && R.run;
    $('modePill').hidden = $('modelPill').hidden = !run;
    $('tablePill').hidden = !(R && R.at_table);
    if (!run) return;
    $('modePill').textContent = MODE_NAMES[run.effective_mode] + (run.mode === 'auto' ? ' (auto)' : '');
    $('modePill').className = 'pill mode-' + run.effective_mode;
    $('modelPill').textContent = R.info.label + (R.info.local ? '' : ' · online');
    $('modelPill').className = 'pill' + (R.info.local ? '' : ' online');
  }

  // ---------------------------------------------------------------- play
  function renderPlay() {
    renderPills();
    const run = R && R.run;
    $('runSummary').innerHTML = run
      ? `<b>${esc(run.name)}</b> · ${run.venue === 'table' ? 'at the IPRPS Table' : 'solo here'}<br>${esc(MODE_NAMES[run.effective_mode])} · ${esc(R.info.label)}`
      + `<br><span class="dim">About ${R.info.tokens.toLocaleString()} tokens of profile, files and memory per reply.</span>`
      : 'Make a run first: <b>＋ New run</b>.';
    const ul = $('stackMini'); ul.textContent = '';
    if (run) {
      if (!run.files.length) ul.append(h('li', { class: 'dim', text: 'No files loaded: the AI plays as a general IPRPS Session Master.' }));
      const used = Object.fromEntries((R.info.used || []).map(u => [u.id, u.how]));
      run.files.forEach(f => ul.append(h('li', {}, h('span', { class: 'fold', text: folderLabel(f.folder) }), h('span', { text: f.name }),
        used[f.id] === 'digest' ? h('span', { class: 'tag', text: 'digest' }) : used[f.id] === 'cut' ? h('span', { class: 'tag bad', text: 'cut short' }) : null)));
    }
    const w = (R && R.info.warnings) || [];
    $('warnBox').hidden = !w.length;
    $('warnBox').innerHTML = w.length ? '<b>Heads up</b><ul>' + w.map(x => `<li>${esc(x)}</li>`).join('') + '</ul>'
      + (R.info.local ? '<p>Open the file in the CEREBRUM DATABASE and use <b>Condense</b>, so the local model reads its rules instead of a cut-short copy.</p>' : '') : '';
    // memory
    const ml = $('memList'); ml.textContent = '';
    ((R && R.memory) || []).forEach(m => ml.append(h('li', {}, m.text, h('button', { class: 'x', title: 'Forget', text: '×', onclick: act(async () => { await api('memory_delete', { id: m.id }); await openRun(R.run.id); }) }))));
    if (R && !R.memory.length) ml.append(h('li', { class: 'empty', text: 'Nothing yet.' }));
    $('memClear').hidden = !(R && R.memory.length);
    // table
    if (run) {
      const t = S.table;
      $('tableText').innerHTML = R.at_table ? 'This run answers at the <b>IPRPS Table</b>. In the Table console, switch on <b>AI at the table</b>.'
        : t ? 'Another run sits at the IPRPS Table now. Choose this to put this run there instead.' : 'No run sits at the IPRPS Table. Put this one there for group play.';
      $('tableBind').textContent = R.at_table ? 'Take it off the Table' : 'Run at the IPRPS Table';
      $('tableBind').className = R.at_table ? 'ghost' : '';
    }
    $('tableBox').hidden = !run;
    // log
    const log = $('log');
    log.querySelectorAll('.msg').forEach(m => m.remove());
    log.querySelector('.welcome').hidden = !!(R && R.messages.length);
    if (R) R.messages.forEach(m => addMsg(m));
    $('input').placeholder = run && run.venue === 'table' ? 'Try the run out here. At the IPRPS Table it answers the table\'s messages.'
      : run && run.effective_mode === 'autonomous' ? 'What do you do?' : 'Ask, or give a command…';
    $('speaker').value = run && run.effective_mode !== 'autonomous' ? 'sm' : 'player';
    log.scrollTop = log.scrollHeight;
  }
  const folderLabel = f => ((S && S.folders.find(x => x.key === f)) || { label: f }).label;

  function stripTags(t) {
    return t.replace(/\[WRITE_FILE:[^\]]*\][\s\S]*?(\[\/WRITE_FILE\]|$)/g, '')
      .replace(/\[(MEMORY|ROLL|ASK_ROLL|READ_FILE|DELETE_FILE|RENAME_FILE|LIST_FILES[A-Z_]*)(:[^\]]*)?\]?/g, '')
      .replace(/\[\/?(PRIVATE|TO_SM|SHOW)[^\]]*\]/g, '');
  }
  function rollCard(r) {
    return h('div', { class: 'rollcard' + (r.error ? ' bad' : '') },
      h('b', { class: 'total', text: r.error ? '!' : String(r.total) }),
      h('div', {}, h('div', { class: 'rl', text: (r.by ? r.by + ': ' : '') + (r.label || r.expr) }), h('div', { class: 'rd', text: r.error ? r.error : `${r.expr} · ${r.detail}` })));
  }
  function addMsg(m) {
    const log = $('log');
    log.querySelector('.welcome').hidden = true;
    const ex = m.extra || {};
    const who = m.role === 'user' ? (m.speaker === 'SM' ? 'Session Master' : m.speaker || 'Player') : '✦ AI Session Master';
    const el = h('div', { class: `msg ${m.role}${m.speaker === 'SM' ? ' sm' : ''}${ex.roll ? ' rollmsg' : ''}`, 'data-id': m.id || '' }, h('div', { class: 'who', text: who }));
    if (ex.roll) el.append(rollCard(ex.roll));
    else el.append(h('div', { class: 'prose' }));
    log.append(el);
    if (!ex.roll) setBody(el, m.content, ex);
    return el;
  }
  function setBody(el, text, ex = {}) {
    const p = el.querySelector('.prose');
    if (el.classList.contains('user')) p.textContent = text;
    else {
      const parts = ex.parts && ex.rolls && ex.rolls.length ? ex.parts : null;
      p.innerHTML = '';
      if (parts) {          // part one, the AI's dice, part two
        p.insertAdjacentHTML('beforeend', IPMarkdown.render(parts[0] || ''));
        ex.rolls.forEach(r => p.append(rollCard(r)));
        p.insertAdjacentHTML('beforeend', IPMarkdown.render(parts.slice(1).join('\n\n') + tail(text, parts)));
      } else p.innerHTML = IPMarkdown.render(text);
    }
    el.querySelector('.extras')?.remove();
    const box = h('div', { class: 'extras' });
    if (!ex.parts && ex.rolls) ex.rolls.forEach(r => box.append(rollCard(r)));
    (ex.asks || []).forEach(a => box.append(h('button', { class: 'askroll', title: a.why || '', text: `🎲 Roll ${a.expr}${a.why ? ' · ' + a.why : ''}`,
      onclick: e => { e.target.disabled = true; sendRoll(a.expr, a.why); } })));
    (ex.files || []).forEach(f => box.append(h('span', { class: 'chip' + (f.ok ? '' : ' bad'), text: '🗎 ' + f.summary })));
    if (ex.memory) box.append(h('span', { class: 'chip', text: `🧠 remembered ${ex.memory} fact${ex.memory > 1 ? 's' : ''}` }));
    if (box.childNodes.length) el.append(box);
  }
  // Private notes and cards that the server appended after the parts
  const tail = (text, parts) => { const joined = parts.join('\n\n'); return text.startsWith(joined) ? text.slice(joined.length) : ''; };

  async function chat(body) {
    if (!R) { toast('Make or choose a run first', true); tab('setup'); return; }
    if (busy) return;
    busy = new AbortController();
    $('send').disabled = true; $('stop').hidden = false;
    let el = null, raw = '', rollsShown = [];
    const render = () => { const p = el.querySelector('.prose'); p.innerHTML = IPMarkdown.render(stripTags(raw)); rollsShown.forEach(r => p.append(rollCard(r))); };
    try {
      await stream('chat', { run: R.run.id, ...body }, o => {
        if (o.start) {
          addMsg(o.user);
          el = addMsg({ role: 'assistant', content: '' }); el.classList.add('streaming');
          el.querySelector('.who').textContent = `✦ AI Session Master · ${o.label}`;
        } else if (o.ev === 'text') { raw += o.text; render(); }
        else if (o.ev === 'roll') { rollsShown.push(o); render(); }
        else if (o.ev === 'part') { raw = stripTags(raw); }
        else if (o.done) {
          el.classList.remove('streaming'); el.dataset.id = o.message.id; setBody(el, o.message.content, o.message.extra);
          R.messages.push(o.message);
          if ((o.message.extra || {}).memory) openRun(R.run.id).catch(() => {});
        } else if (o.error) {
          if (el) { el.classList.remove('streaming'); el.classList.add('failed'); el.querySelector('.prose').textContent = o.error; }
          if (o.removed) $('log').querySelector(`.msg.user[data-id="${o.removed}"]`)?.classList.add('failed');
          toast(o.error, true);
        }
        $('log').scrollTop = $('log').scrollHeight;
      }, busy.signal);
    } catch (e) { if (e.name !== 'AbortError') toast(e.message, true); if (el) el.classList.remove('streaming'); }
    finally { busy = null; $('send').disabled = false; $('stop').hidden = true; }
  }
  function sendText() {
    const t = $('input').value.trim(); if (!t) return;
    $('input').value = '';
    chat({ text: t, as: $('speaker').value });
  }
  function sendRoll(expr, label) { chat({ roll: { expr, label: label || '' } }); }
  $('send').onclick = sendText;
  $('stop').onclick = () => busy && busy.abort();
  $('input').addEventListener('keydown', e => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); sendText(); } });
  $('rollBtn').onclick = () => { const x = $('rollExpr').value.trim(); if (!x) return toast('Type dice, for example 1d20+2', true); sendRoll(x, $('rollLabel').value.trim()); $('rollLabel').value = ''; };
  $('rollExpr').addEventListener('keydown', e => { if (e.key === 'Enter') $('rollBtn').click(); });
  $('beginBtn').onclick = () => chat({ begin: true });
  $('clearBtn').onclick = act(async () => {
    if (!R || !confirm('Start the story over? The conversation is cleared; the memory ledger and loaded files stay.')) return;
    await api('clear', { run: R.run.id }); await openRun(R.run.id);
  });
  $('memClear').onclick = act(async () => { if (confirm('Forget everything in the memory ledger for this run?')) { await api('memory_delete', { run: R.run.id, all: true }); await openRun(R.run.id); } });
  $('tableBind').onclick = act(async () => {
    if (!R) return;
    await api('table_bind', { run: R.at_table ? null : R.run.id });
    await loadStatus(); await openRun(R.run.id); tellTable();
    toast(R.at_table ? 'This run now answers at the IPRPS Table' : 'Taken off the IPRPS Table');
  });

  // ---------------------------------------------------------------- setup
  function fillSetup(run) {
    $('setupTitle').textContent = run ? `Run: ${run.name}` : 'New run';
    $('sName').value = run ? run.name : '';
    document.querySelector(`input[name=venue][value=${run ? run.venue : 'solo'}]`).checked = true;
    $('sMode').value = run ? run.mode : 'auto';
    $('sModel').value = run && run.model ? run.model : '';
    $('sCampaign').value = run && run.campaign_id ? run.campaign_id : '';
    $('sPlayer').value = run ? run.player_name || '' : '';
    $('sNotes').value = run ? run.notes || '' : '';
    $('sDelete').hidden = !run;
    renderStack(run ? run.files : []);
    explain();
  }
  let draftStack = [];
  function renderStack(list) {
    draftStack = list.map(f => f.id);
    const ol = $('stackList'); ol.textContent = '';
    $('stackCount').textContent = list.length ? `(${list.length})` : '';
    if (!list.length) ol.append(h('li', { class: 'empty', text: 'No files yet. A typical solo run: an AI profile, a campaign or setting patch, and a solo overlay or session run patch.' }));
    list.forEach((f, i) => ol.append(h('li', {},
      h('span', { class: 'fold', text: folderLabel(f.folder) }), h('span', { class: 'fname', text: f.name }),
      f.mode_hint ? h('span', { class: 'tag', title: 'This file asks for this mode', text: MODE_NAMES[f.mode_hint] }) : null,
      h('span', { class: 'dim', text: kb(f.size) }),
      h('button', { class: 'mini', title: 'Earlier', text: '↑', disabled: i === 0, onclick: () => { move(i, -1); } }),
      h('button', { class: 'mini', title: 'Later', text: '↓', disabled: i === list.length - 1, onclick: () => { move(i, 1); } }),
      h('button', { class: 'mini danger', title: 'Remove from the run', text: '×', onclick: () => { list.splice(i, 1); renderStack(list); explain(list); } }))));
    function move(i, d) { const [x] = list.splice(i, 1); list.splice(i + d, 0, x); renderStack(list); }
    stackFiles = list;
    const total = list.reduce((a, f) => a + f.size, 0);
    $('sizeBox').innerHTML = list.length ? `Loaded: ${kb(total)} ≈ ${Math.round(total / 4).toLocaleString()} tokens.`
      + (total > 26000 ? ' The local model reads digests of these files (condense them in the CEREBRUM DATABASE). Claude reads them in full, with prompt caching to keep the cost down.' : '') : '';
  }
  let stackFiles = [];
  function explain(list = stackFiles) {
    const venue = document.querySelector('input[name=venue]:checked').value;
    $('playerRow').hidden = venue !== 'solo';
    const hints = list.map(f => f.mode_hint).filter(Boolean);
    const auto = ['autonomous', 'tool', 'assistant'].find(m => hints.includes(m)) || (venue === 'solo' ? 'autonomous' : 'assistant');
    const m = $('sMode').value === 'auto' ? auto : $('sMode').value;
    const what = {
      assistant: venue === 'table' ? 'helps you privately while you run the table: ideas, rulings, NPC lines and read-aloud text only you see.' : 'helps you prepare and run your game.',
      tool: 'does exactly what each command asks: generate, look up, calculate, track. No narration.',
      autonomous: venue === 'table' ? 'runs the game for everyone at the IPRPS Table: narrates, voices NPCs, asks for rolls. You can step in any time.' : 'runs a solo game for one player: narrates, voices NPCs, asks for rolls.',
    }[m];
    $('modeExplain').textContent = ($('sMode').value === 'auto' ? `Automatic picks ${MODE_NAMES[m]}${hints.length ? ' (from the loaded files)' : ''}: ` : `${MODE_NAMES[m]}: `) + 'the AI ' + what;
    const mv = $('sModel').value || (S && S.chosen) || '';
    $('modelExplain').textContent = isClaude(mv) ? 'Claude (online): reads every loaded file in full. Needs internet; Anthropic charges your account per reply.'
      : 'The local model: private and free, but slower, and it reads condensed digests of long files.';
  }
  document.querySelectorAll('input[name=venue]').forEach(r => { r.onchange = () => explain(); });
  $('sMode').onchange = () => explain(); $('sModel').onchange = () => explain();

  $('addFolder').onchange = () => fillAddFiles();
  async function fillAddFiles() {
    if (!files.length) await loadFiles();
    const sel = $('addFile'); sel.textContent = '';
    files.filter(f => f.folder === $('addFolder').value).forEach(f => sel.append(h('option', { value: f.id, text: f.name })));
  }
  $('addBtn').onclick = act(async () => {
    const id = +$('addFile').value; if (!id) return;
    const f = files.find(x => x.id === id);
    if (stackFiles.some(x => x.id === id)) return toast('Already loaded');
    renderStack([...stackFiles, f]); explain();
  });
  $('sSave').onclick = act(saveRun);
  async function saveRun(extra = {}) {
    const body = { id: R ? R.run.id : null, name: $('sName').value.trim(), venue: document.querySelector('input[name=venue]:checked').value,
      mode: $('sMode').value, model: $('sModel').value, campaign_id: +$('sCampaign').value || null, player_name: $('sPlayer').value.trim(),
      notes: $('sNotes').value, stack: draftStack, ...extra };
    const r = await api('run_save', body);
    store.set('run', r.run.id);
    await loadStatus(); await openRun(r.run.id);
    toast('Run saved'); tellTable();
    return r.run;
  }
  $('sDelete').onclick = act(async () => {
    if (!R || !confirm(`Delete the run “${R.run.name}”? Its solo story and memory ledger go with it. The CEREBRUM files stay.`)) return;
    await api('run_delete', { id: R.run.id }); store.set('run', ''); R = null;
    await loadStatus(); await openRun(+$('runSel').value || 0); tellTable();
  });

  // ---------------------------------------------------------------- CEREBRUM DATABASE
  async function loadFiles() { files = (await api('files')).files; renderFolders(); renderFiles(); }
  function renderFolders() {
    const ul = $('folderList'); ul.textContent = '';
    const counts = {}; files.forEach(f => { counts[f.folder] = (counts[f.folder] || 0) + 1; });
    (S ? S.folders : []).forEach(f => ul.append(h('li', {}, h('button', { class: 'folder' + (f.key === folder ? ' on' : ''), title: f.what,
      onclick: () => { folder = f.key; store.set('folder', folder); renderFolders(); renderFiles(); } },
      h('span', { text: f.label }), h('b', { text: String(files.length ? counts[f.key] || 0 : f.count) })))));
  }
  function renderFiles() {
    const f = S && S.folders.find(x => x.key === folder);
    $('folderTitle').textContent = f ? f.label : folder;
    $('folderWhat').textContent = f ? f.what : '';
    const q = $('fileSearch').value.trim().toLowerCase();
    const ul = $('fileList'); ul.textContent = '';
    const list = files.filter(x => x.folder === folder && (!q || x.name.toLowerCase().includes(q)));
    if (!list.length) ul.append(h('li', { class: 'empty', text: files.some(x => x.folder === folder) ? 'Nothing matches.' : 'Empty. Use Sync from Infinite Plane, Import files, or New file.' }));
    const loaded = new Set(R ? R.run.stack : []);
    list.forEach(x => ul.append(h('li', { class: (openFile && openFile.file.id === x.id ? 'on' : '') + (loaded.has(x.id) ? ' loaded' : ''), onclick: () => showFile(x.id) },
      h('span', { class: 'fname', text: x.name }),
      h('span', { class: 'badges' },
        loaded.has(x.id) ? h('span', { class: 'tag gold', text: 'in run' }) : null,
        x.mode_hint ? h('span', { class: 'tag', text: MODE_NAMES[x.mode_hint] }) : null,
        x.digest ? h('span', { class: 'tag ok', title: 'Has a digest for the local model', text: 'digest' }) : x.digest_old ? h('span', { class: 'tag bad', text: 'old digest' }) : null,
        x.edited ? h('span', { class: 'tag', title: 'Changed here; Sync keeps your version', text: 'edited' }) : x.source === 'ai' ? h('span', { class: 'tag', text: 'by the AI' }) : x.source === 'server' ? h('span', { class: 'tag dim', text: 'synced' }) : null,
        h('span', { class: 'dim', text: kb(x.size) })))));
  }
  $('fileSearch').oninput = renderFiles;

  async function showFile(id) {
    const r = await api('file', null, `&id=${id}`);
    openFile = r;
    $('viewEmpty').hidden = true; $('viewer').hidden = false;
    $('fileName').value = r.file.name;
    $('fileText').value = r.content;
    $('digestText').value = r.digest || '';
    $('digestState').textContent = r.file.digest ? `· made by ${r.digest_by}` : r.file.digest_old ? '· out of date (the file changed)' : '· none yet';
    $('digestBox').open = !r.file.digest && r.file.size > 2400;
    $('condenseProgress').textContent = '';
    $('fileBadges').innerHTML = `<span class="tag">${esc(folderLabel(r.file.folder))}</span> <span class="tag dim">${kb(r.file.size)}</span>`
      + (r.file.mode_hint ? ` <span class="tag">asks for ${esc(MODE_NAMES[r.file.mode_hint])}</span>` : '');
    updateLoadBtn();
    renderFiles();
  }
  function updateLoadBtn() {
    if (!openFile) return;
    const inRun = R && R.run.stack.includes(openFile.file.id);
    $('loadBtn').textContent = !R ? 'Load into a new run' : inRun ? `Remove from “${R.run.name}”` : `Load into “${R.run.name}”`;
    $('loadBtn').className = inRun ? 'ghost' : '';
  }
  $('loadBtn').onclick = act(async () => {
    const id = openFile.file.id;
    if (!R) {
      const name = prompt('Name the new run:', openFile.file.name.replace(/\.[^.]+$/, '').replace(/[_-]+/g, ' '));
      if (!name) return;
      const r = await api('run_save', { name, venue: 'solo', mode: 'auto', stack: [id] });
      store.set('run', r.run.id); await loadStatus(); await openRun(r.run.id);
    } else {
      const stack = R.run.stack.includes(id) ? R.run.stack.filter(x => x !== id) : [...R.run.stack, id];
      await api('run_save', { ...R.run, stack });
      await openRun(R.run.id);
    }
    updateLoadBtn(); renderFiles(); tellTable();
    toast(R.run.stack.includes(id) ? `Loaded into “${R.run.name}”` : `Removed from “${R.run.name}”`);
  });
  $('saveBtn').onclick = act(async () => {
    const r = await api('file_save', { id: openFile.file.id, name: $('fileName').value.trim(), content: $('fileText').value });
    await loadFiles(); await showFile(r.file.id); toast('Saved');
  });
  $('delBtn').onclick = act(async () => {
    if (!confirm(`Delete ${openFile.file.name}? It's removed from every run. (A synced file comes back with the next Sync.)`)) return;
    await api('file_delete', { id: openFile.file.id });
    openFile = null; $('viewer').hidden = true; $('viewEmpty').hidden = false;
    await loadFiles(); if (R) await openRun(R.run.id);
  });
  $('dlBtn').onclick = () => {
    const a = h('a', { href: URL.createObjectURL(new Blob([$('fileText').value], { type: 'text/plain' })), download: openFile.file.name.split('/').pop() });
    document.body.append(a); a.click(); a.remove();
  };
  $('newFile').onclick = act(async () => {
    const name = prompt(`New file in ${folderLabel(folder)} (for example MY_PATCH.md):`);
    if (!name) return;
    const r = await api('file_save', { folder, name, content: '' });
    await loadFiles(); await showFile(r.file.id); $('fileText').focus();
  });
  $('importFiles').onchange = act(async () => {
    const list = [...$('importFiles').files]; $('importFiles').value = '';
    let n = 0;
    for (const f of list) {
      const content = await f.text();
      try { await api('file_save', { folder, name: f.name, content }); n++; }
      catch (e) {
        if (e.data && e.data.exists && confirm(`${f.name} is already in ${folderLabel(folder)}. Replace it?`)) { await api('file_save', { folder, name: f.name, content, replace: true }); n++; }
        else if (!(e.data && e.data.exists)) toast(`${f.name}: ${e.message}`, true);
      }
    }
    await loadFiles(); await loadStatus(); toast(`Imported ${n} file${n === 1 ? '' : 's'} into ${folderLabel(folder)}`);
  });
  $('syncBtn').onclick = act(async () => {
    const ow = $('syncOverwrite').checked;
    if (ow && !confirm('Replace the files you changed here with the server\'s versions?')) return;
    $('syncBtn').disabled = true;
    let done = 0;
    try {
      await stream('sync', { overwrite: ow }, o => {
        if (o.progress && o.progress.folder) $('syncInfo').textContent = `${folderLabel(o.progress.folder)}: ${o.progress.files} file(s)…`;
        else if (o.progress && o.progress.file) { done++; $('syncInfo').textContent = `${done}: ${o.progress.file} (${o.progress.result})`; }
        else if (o.done) {
          const s = o.summary;
          $('syncInfo').textContent = `Synced: ${s.added} new, ${s.updated} updated, ${s.same} unchanged`
            + (s.kept ? `, ${s.kept} kept (you changed them here: ${s.kept_names.slice(0, 4).join(', ')}${s.kept > 4 ? '…' : ''})` : '')
            + (s.excluded ? `, ${s.excluded} left out` : '') + (s.failed ? `, ${s.failed} failed` : '') + '.';
        } else if (o.error) { $('syncInfo').textContent = o.error; toast(o.error, true); }
      });
    } finally { $('syncBtn').disabled = false; }
    const said = $('syncInfo').textContent;          // keep the result: loadStatus would put "Last synced" back
    await loadFiles(); await loadStatus();
    $('syncInfo').textContent = said;
  });
  $('condenseBtn').onclick = act(async () => {
    const id = openFile.file.id, model = $('condenseModel').value;
    $('condenseBtn').disabled = true;
    try {
      await stream('condense', { id, model }, o => {
        if (o.progress) $('condenseProgress').textContent = o.progress;
        else if (o.done) { $('digestText').value = o.digest; $('condenseProgress').textContent = `Done: ${o.chars.toLocaleString()} characters, made by ${o.by}.`; }
        else if (o.error) { $('condenseProgress').textContent = o.error; toast(o.error, true); }
      });
    } finally { $('condenseBtn').disabled = false; }
    await loadFiles(); if (openFile && openFile.file.id === id) await showFile(id); if (R) await openRun(R.run.id);
  });
  $('digestSave').onclick = act(async () => {
    await api('digest_save', { id: openFile.file.id, digest: $('digestText').value });
    await loadFiles(); await showFile(openFile.file.id); toast($('digestText').value.trim() ? 'Digest saved' : 'Digest removed');
  });

  // ---------------------------------------------------------------- start
  async function boot(user) {
    if (user) $('who').textContent = user.first_name ? `${user.first_name} ${user.last_name || ''}`.trim() : user.username;
    $('logout').onclick = () => window.IPAuth && IPAuth.logout();
    try {
      await loadStatus();
      await openRun(+$('runSel').value || 0);
      await loadFiles();
      fillAddFiles().catch(() => {});
      tab(store.get('tab', 'play'));
      if (!S.local_ok && !S.claude_key) banner('The local AI (Ollama) isn\'t running and no Claude key is stored. Open the <b>IPRPS Oracle</b> once to start the local model, or add your Anthropic key there (<b>Online AI…</b>).');
      else if (!files.length) banner('The CEREBRUM DATABASE is empty. Open it and choose <b>⟳ Sync from Infinite Plane</b> to download the profiles, patches, run patches and capstones, or <b>Import files</b> of your own.');
    } catch (e) { banner(esc(e.message)); }
  }
  if (!window.IPAuth) banner('Sign-in system not found: <code>../auth/auth-client.js</code> must exist next to this app (in <code>/srv/www/iprps/auth/</code>).');
  else if (IPAuth.user) boot(IPAuth.user);
  else document.addEventListener('ipauth:ready', e => boot(e.detail), { once: true });
})();
