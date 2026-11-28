// SPDX-License-Identifier: GPL-2.0-only
// Copyright (C) 2026 Mythical Legends Publishing, LLC
// IPRPS Oracle - front end. Talks only to api.php (same origin, Universal Login token
// added by auth-client.js), never to Ollama directly.
(() => {
  const API = 'api.php';
  const $ = id => document.getElementById(id);
  const store = {
    get(k, d) { try { return localStorage.getItem('oracle.' + k) ?? d; } catch { return d; } },
    set(k, v) { try { localStorage.setItem('oracle.' + k, v); } catch {} },
  };
  let busy = null;            // AbortController while a reply is streaming
  let S = null;               // the last status: local models, Claude key and models
  const isClaude = v => (v || '').startsWith('claude:');

  // ---------------------------------------------------------------- helpers
  async function api(action, body, params = '') {
    const opt = body ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) } : {};
    const r = await fetch(`${API}?action=${action}${params}`, opt);
    let j;
    try { j = await r.json(); } catch { throw new Error(`Server error (HTTP ${r.status})`); }
    if (!j.ok) throw new Error(j.error || 'Request failed');
    return j;
  }
  function toast(msg, bad = false) {
    const t = $('toast');
    t.textContent = msg; t.className = 'toast' + (bad ? ' bad' : ''); t.hidden = false;
    clearTimeout(toast.h); toast.h = setTimeout(() => { t.hidden = true; }, 3200);
  }
  const campaign = () => +$('campaign').value || 0;
  const campaignName = () => $('campaign').selectedOptions[0]?.textContent || '';
  function banner(html) { const b = $('banner'); b.innerHTML = html || ''; b.hidden = !html; }

  // ---------------------------------------------------------------- chat log
  function clearLog() { $('log').innerHTML = ''; }
  function addMsg(role, text, id) {
    $('log').querySelector('.welcome')?.remove();
    const el = document.createElement('div');
    el.className = 'msg ' + role;
    el.innerHTML = `<div class="who">${role === 'user' ? 'Session Master' : '✦ Oracle'}</div><div class="prose"></div>`;
    el.dataset.text = text; if (id) el.dataset.id = id;
    setBody(el, text);
    if (role === 'assistant') addActions(el);
    const sheet = role === 'assistant' && text.match(/^\*\*Character sheet saved: .*\(\w+, sheet #(\d+)\)/);
    if (sheet) addSheetLink(el, sheet[1]);
    $('log').appendChild(el);
    el.scrollIntoView({ block: 'end' });
    return el;
  }
  function setBody(el, text) {
    el.dataset.text = text;
    const p = el.querySelector('.prose');
    if (el.classList.contains('user')) p.textContent = text; else p.innerHTML = IPMarkdown.render(text);
  }
  // Shorten generator requests (stored with their format instructions) for display
  function shownUserText(t) {
    const m = t.match(/^(Create one NPC|Describe one location|Generate a treasure|Design one encounter|Give three distinct plot hooks|Give 12 names|Write a read-aloud|Create an NPC character sheet|Create a creature character sheet)/);
    if (!m) return t;
    const d = t.match(/(?:Extra details[^:]*|The scene): ([^\n]*?)\.?\s*(?:\n|$)/);
    const label = { 'Create one NPC': 'NPC', 'Describe one location': 'Location', 'Generate a treasure': 'Loot',
      'Design one encounter': 'Encounter', 'Give three distinct plot hooks': 'Plot hook', 'Give 12 names': 'Names',
      'Write a read-aloud': 'Read-aloud', 'Create an NPC character sheet': 'NPC sheet', 'Create a creature character sheet': 'Creature sheet' }[m[1]];
    return '⟡ ' + label + (d && d[1] && d[1] !== 'none' ? ': ' + d[1] : '');
  }

  function addActions(el) {
    const bar = document.createElement('div');
    bar.className = 'actions';
    const acts = [
      ['Copy', () => navigator.clipboard.writeText(el.dataset.text).then(() => toast('Copied'))],
      ['Pin to memory', () => pin(el.dataset.text)],
      ['Show players', () => showPlayers(el.dataset.text)],
      ['Save NPC', () => save('npc', el.dataset.text)],
      ['Save quest', () => save('quest', el.dataset.text)],
      ['Add to log', () => save('log', el.dataset.text)],
    ];
    for (const [label, fn] of acts) {
      const b = document.createElement('button');
      b.type = 'button'; b.className = 'mini'; b.textContent = label;
      b.onclick = async () => { try { await fn(); } catch (e) { toast(e.message, true); } };
      bar.appendChild(b);
    }
    el.appendChild(bar);
  }

  // A reply that saved a character sheet gets a button that opens it in Character Sheets
  function addSheetLink(el, id) {
    const b = document.createElement('button');
    b.type = 'button'; b.className = 'mini gold'; b.textContent = '📇 Open the sheet';
    b.onclick = () => window.open(`../character-sheets/?id=${encodeURIComponent(id)}`, 'iprps-character-sheets');
    el.querySelector('.actions')?.prepend(b);
  }

  // Character sheets from the Oracle (NPCs and creatures), saved to Character Sheets
  async function sheetGen(kind) {
    if (busy) return;
    busy = new AbortController();
    $('send').disabled = true;
    const label = kind === 'creature' ? 'Creature sheet' : 'NPC sheet';
    const d = $('details').value.trim();
    addMsg('user', '⟡ ' + label + (d ? ': ' + d : ''));
    const wait = addMsg('assistant', `✦ Writing the ${label.toLowerCase()}… ${isClaude($('model').value) ? 'this takes a few seconds.' : 'this can take a minute or two.'}`);
    wait.classList.add('streaming'); wait.querySelector('.actions')?.remove();
    try {
      const j = await api('sheet_generate', { kind, details: d, campaign: campaign(), model: $('model').value });
      wait.remove();
      addMsg('assistant', j.message, j.message_id);
      toast(`Saved “${j.name}” to Character Sheets`);
      loadMemory();
    } catch (e) { wait.remove(); toast(e.message, true); }
    finally { busy = null; $('send').disabled = false; }
  }

  // ---------------------------------------------------------------- actions on replies
  async function pin(text) {
    const short = text.length > 600 ? prompt('Pin a shorter fact (edit as needed):', text.slice(0, 600)) : text;
    if (!short) return;
    await api('pin', { campaign: campaign(), text: short });
    toast('Pinned to campaign memory'); loadMemory();
  }
  async function showPlayers(text) {
    // Players see the read-aloud part when there is one, otherwise the whole reply
    const m = text.match(/Read-aloud\W*:\s*([\s\S]*?)(?:\n\s*\n|\n\W*[A-Z][A-Za-z ]+:|$)/i);
    const nm = text.match(/^\W*(?:Name|Title)\W*:\s*(.+)$/mi);
    const body = prompt('Text shown to the players (edit before showing):', (m ? m[1] : text).trim());
    if (!body) return;
    await api('display', { campaign: campaign(), title: nm ? nm[1].replace(/[*_#]/g, '').trim() : '', body });
    toast('Showing on the player display');
  }
  async function save(type, text) {
    if (!campaign()) throw new Error('Choose a campaign first.');
    const body = { campaign: campaign(), type, text };
    if (type === 'npc' && !/^\W*Name\W*:/mi.test(text)) {
      body.name = prompt('Name for this NPC:'); if (!body.name) return;
    }
    if (type === 'quest' && !/^\W*(Title|Name)\W*:/mi.test(text)) {
      body.name = prompt('Title for this quest:'); if (!body.name) return;
    }
    if (type === 'log') {
      body.kind = (prompt('Log entry type: note, event, loot, combat, roll or xp', 'note') || '').trim().toLowerCase();
      if (!body.kind) return;
    }
    const j = await api('save', body);
    toast(j.saved); loadMemory();
  }

  // ---------------------------------------------------------------- sending
  async function send(payload) {
    if (busy) return;
    busy = new AbortController();
    $('send').disabled = true; $('stop').hidden = false;
    const userEl = payload.generator ? null : addMsg('user', payload.message);
    let reply = null, text = '';
    try {
      const r = await fetch(`${API}?action=chat`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, signal: busy.signal,
        body: JSON.stringify({ campaign: campaign(), model: $('model').value, use_memory: $('useMemory').checked, ...payload }),
      });
      if (!r.ok || !(r.headers.get('Content-Type') || '').includes('ndjson')) {
        let msg = `Server error (HTTP ${r.status})`;
        try { msg = (await r.json()).error || msg; } catch {}
        throw new Error(msg);
      }
      const reader = r.body.getReader(), dec = new TextDecoder();
      let buf = '';
      for (;;) {
        const { value, done } = await reader.read();
        if (done) break;
        buf += dec.decode(value, { stream: true });
        let i;
        while ((i = buf.indexOf('\n')) >= 0) {
          const line = buf.slice(0, i); buf = buf.slice(i + 1);
          if (!line.trim()) continue;
          const o = JSON.parse(line);
          if (o.start) {
            if (payload.generator) addMsg('user', o.shown);
            reply = addMsg('assistant', '');
            reply.classList.add('streaming');
          } else if (o.t) {
            text += o.t;
            setBody(reply, text.replace(/<think>[\s\S]*?(<\/think>|$)/g, '').trimStart());
            reply.scrollIntoView({ block: 'end' });
          } else if (o.error) {
            toast(o.error, true);
          } else if (o.done && o.id) {
            reply.dataset.id = o.id;
          }
        }
      }
    } catch (e) {
      if (e.name !== 'AbortError') { toast(e.message, true); if (!reply && userEl) userEl.classList.add('failed'); }
    } finally {
      if (reply) {
        reply.classList.remove('streaming');
        if (!reply.dataset.text) reply.remove();
      }
      busy = null; $('send').disabled = false; $('stop').hidden = true;
    }
  }

  // ---------------------------------------------------------------- loading
  async function loadStatus() {
    try {
      const s = S = await api('status');
      fillModels(s.chosen || store.get('model', s.default_model));
      const local = !isClaude($('model').value);
      if (!s.ollama) {
        banner(local ? 'The local AI service isn\'t running. Open a terminal and run <code>sudo systemctl start ollama</code>, then reload. Or choose a Claude model (online).' : '');
      } else if (!s.models.length) {
        banner(local ? 'No local AI model is installed. Open <b>Models…</b> to download one, run <code>sudo iprps-ai-model status</code> in a terminal for help, or choose a Claude model (online).' : '');
      } else if (s.local_upgrade) {
        banner(`A new local model is ready for the Oracle: <b>${s.local_upgrade}</b>. To download it (about 3.4 GB, needs internet), open a terminal and run <code>sudo iprps-ai-model upgrade</code>. Until then the Oracle keeps using the current model.`);
      } else {
        banner(s.models.some(m => m.startsWith(s.iprps_model)) ? '' :
          `The IPRPS model <b>${s.iprps_model}</b> isn't installed; using <b>${$('model').selectedOptions[0]?.textContent || ''}</b>.`);
      }
      updateOnline();
      if (s.claude.check_due) checkModels(true);
      const g = $('gens'); g.innerHTML = '';
      for (const gen of s.generators) {
        const b = document.createElement('button');
        b.type = 'button'; b.className = 'gen';
        b.innerHTML = `<span>${gen.icon}</span>${gen.label}`;
        b.onclick = () => send({ generator: gen.key, details: $('details').value });
        g.appendChild(b);
      }
      $('sheetBox').hidden = !s.sheets;
      if (s.sheets) {
        const sg = $('sheetGens'); sg.innerHTML = '';
        for (const [kind, icon, label] of [['npc', '📇', 'NPC sheet'], ['creature', '🐾', 'Creature sheet']]) {
          const b = document.createElement('button');
          b.type = 'button'; b.className = 'gen';
          b.innerHTML = `<span>${icon}</span>${label}`;
          b.onclick = () => sheetGen(kind);
          sg.appendChild(b);
        }
      }
    } catch (e) { banner(e.message); }
  }
  // The Model menu: models on this computer, then Claude (online)
  function fillModels(want) {
    const sel = $('model'); sel.innerHTML = '';
    if (S.models.length) {
      const g = document.createElement('optgroup'); g.label = 'On this computer (offline, private)';
      const labels = S.model_labels || {};
      for (const m of S.models) {
        const n = m.replace(/:latest$/, '');
        g.appendChild(new Option(labels[n] || n.replace(/^iprps-storyteller$/, 'iprps-storyteller (Llama 3.2 3B)'), m));
      }
      sel.appendChild(g);
    }
    const g = document.createElement('optgroup');
    g.label = S.claude.key ? 'Online: Claude (internet, your API key)' : 'Online: Claude (add your API key first)';
    for (const m of S.claude.models) g.appendChild(new Option(`${m.label} · ${m.what}`, m.value));
    sel.appendChild(g);
    const all = [...sel.options].map(o => o.value);
    sel.value = all.includes(want) ? want : (S.default_model || all[0] || '');
  }
  function updateOnline() {
    const v = $('model').value, on = isClaude(v);
    $('onlineNote').hidden = !on;
    if (on) {
      $('status').textContent = S.claude.key ? 'Online · ' + ($('model').selectedOptions[0]?.textContent.split(' · ')[0] || 'Claude') : 'Online · no API key';
      $('status').className = 'pill ' + (S.claude.key ? 'online' : 'bad');
    } else if (!S.ollama) { $('status').textContent = 'AI offline'; $('status').className = 'pill bad'; }
    else if (!S.models.length) { $('status').textContent = 'No model'; $('status').className = 'pill bad'; }
    else { $('status').textContent = 'On this computer'; $('status').title = 'Ollama ' + S.ollama; $('status').className = 'pill ok'; }
  }
  async function chooseModel() {
    const v = $('model').value;
    store.set('model', v); updateOnline();
    try { await api('set_model', { model: v }); } catch {}
    if (isClaude(v) && !S.claude.key) openOnline();
  }

  // Online AI dialog: the Anthropic API key and the Claude model list
  function fillOnline() {
    const c = S.claude;
    $('keyHave').hidden = !c.key; $('keyNew').hidden = !!c.key; $('keyHint').textContent = c.key || '';
    $('claudeCheck').disabled = !c.key;
    const ul = $('claudeList'); ul.innerHTML = '';
    for (const m of c.models) {
      const li = document.createElement('li');
      li.innerHTML = '<span></span><span></span>';
      li.firstChild.textContent = m.label; li.lastChild.innerHTML = `<code></code> · ${m.what}`;
      li.lastChild.querySelector('code').textContent = m.id;
      ul.appendChild(li);
    }
    $('claudeChecked').textContent = c.checked ? 'Last checked ' + new Date(c.checked * 1000).toLocaleString() : (c.key ? 'Not checked yet' : 'Add your key to check');
  }
  function openOnline() { fillOnline(); $('online').showModal(); setTimeout(() => (S.claude.key ? $('claudeCheck') : $('keyInput')).focus(), 50); }
  async function checkModels(quiet) {
    try {
      $('claudeCheck').disabled = true;
      const j = await api('claude_check', {});
      const want = j.chosen || $('model').value;
      S.claude.models = j.models; S.claude.checked = j.checked; S.claude.check_due = false;
      fillModels(want); updateOnline(); fillOnline();
      if (j.new.length) toast('New Claude model' + (j.new.length > 1 ? 's' : '') + ' added: ' + j.new.join(', '));
      else if (!quiet) toast('The Claude models are up to date');
    } catch (e) { if (!quiet) toast(e.message, true); }
    finally { $('claudeCheck').disabled = !S.claude.key; }
  }

  async function loadCampaigns() {
    try {
      const j = await api('campaigns');
      const sel = $('campaign');
      for (const c of j.campaigns) sel.add(new Option(c.name + (c.setting ? ` — ${c.setting}` : ''), c.id));
      const want = store.get('campaign', '');
      if ([...sel.options].some(o => o.value === want)) sel.value = want;
    } catch (e) { toast(e.message, true); }
  }
  async function loadMemory() {
    try {
      const j = await api('memory', null, `&campaign=${campaign()}`);
      $('memory').textContent = j.memory || (campaign() ? 'Nothing recorded for this campaign yet.' : 'Choose a campaign.');
      const ul = $('pins'); ul.innerHTML = '';
      for (const p of j.pins) {
        const li = document.createElement('li');
        li.textContent = p.text;
        const x = document.createElement('button');
        x.className = 'x'; x.title = 'Unpin'; x.textContent = '×';
        x.onclick = async () => { await api('unpin', { id: p.id }); loadMemory(); };
        li.appendChild(x); ul.appendChild(li);
      }
    } catch (e) { toast(e.message, true); }
  }
  async function loadHistory() {
    clearLog();
    try {
      const j = await api('history', null, `&campaign=${campaign()}`);
      if (!j.messages.length) {
        $('log').innerHTML = `<div class="welcome"><div class="sigil big">✦</div><h1>The Oracle is listening.</h1>
          <p>${campaign() ? 'Campaign: <b>' + campaignName().replace(/[<>&]/g, '') + '</b>.<br>' : ''}Ask a rules question, improvise an NPC, describe a scene, or use a quick generator.</p></div>`;
      }
      for (const m of j.messages) addMsg(m.role, m.role === 'user' ? shownUserText(m.content) : m.content, m.id);
    } catch (e) { toast(e.message, true); }
  }

  // ---------------------------------------------------------------- Models dialog (models.php)
  let M = null;               // the last model list answer
  let jobTimer = null;
  const esc = t => String(t ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const gb = b => !b ? '' : b < 1073741824 ? Math.max(1, Math.round(b / 1048576)) + ' MB' : (b / 1073741824).toFixed(b < 1073741824 * 10 ? 1 : 0) + ' GB';
  const FIT = { good: ['fit-good', 'Fits well'], tight: ['fit-tight', 'Tight: close other programs'], too_big: ['fit-bad', 'Too big for this computer'], unknown: ['fit-unknown', 'Size unknown'] };

  async function openModels() {
    $('models').showModal();
    $('memBox').textContent = 'Checking this computer…';
    await loadModels(false);
  }
  async function loadModels(refresh) {
    try {
      M = await api('models', null, refresh ? '&refresh=1' : '');
      fillMem(); fillList(); fillInstalled(); showJob(M.job);
      if (M.job && ['queued', 'downloading', 'checking', 'installing'].includes(M.job.stage)) pollJob();
    } catch (e) { $('memBox').textContent = e.message; }
  }
  function fillMem() {
    const m = M.memory;
    $('memBox').innerHTML = `
      <div class="memgrid">
        <div><span>Memory (RAM)</span><b>${m.total_gb} GB</b></div>
        <div><span>Free for a model</span><b>${m.usable_gb} GB</b></div>
        ${m.vram_gb ? `<div><span>Graphics memory</span><b>${m.vram_gb} GB</b></div>` : ''}
        <div><span>Free disk space</span><b>${m.disk_free_gb ?? '?'} GB</b></div>
      </div>
      <p class="rec">${esc(m.recommendation)}</p>
      <p class="hint">“Free for a model” is the memory available now, plus the model the AI already has loaded, minus ${m.reserve_gb} GB kept for the desktop, browser and database. Each model also needs memory for the conversation (about 0.3 GB per billion parameters at ${(m.context / 1024) | 0}K).</p>`;
  }
  function fillList() {
    const c = M.catalog;
    $('catalogNote').innerHTML = c.error ? `⚠ ${esc(c.error)}${M.list.length ? ' Showing the last copy.' : ''}`
      : `IPRPS AI models from <a href="${esc(c.url)}" target="_blank" rel="noopener">${esc(c.url.replace(/^https:\/\//, ''))}</a>` + (c.checked ? ` · checked ${new Date(c.checked * 1000).toLocaleString()}` : '');
    $('modelsRestore').hidden = !c.hidden;
    $('modelsRestore').textContent = `Show hidden IPRPS models (${c.hidden})`;
    const ul = $('modelList'); ul.innerHTML = '';
    if (!M.list.length) ul.innerHTML = '<li class="empty">No models on the list yet. Add a GGUF model below, or refresh the IPRPS list.</li>';
    const busyJob = M.job && ['queued', 'downloading', 'checking', 'installing'].includes(M.job.stage);
    for (const m of M.list) {
      const [cls, label] = FIT[m.fit] || FIT.unknown;
      const li = document.createElement('li');
      const facts = [m.params_b ? m.params_b + 'B' : '', m.quant, m.size ? gb(m.size) : '', m.need_gb ? `needs ~${m.need_gb} GB memory` : '',
                     m.template !== 'auto' ? { llama3: 'Llama 3 format', chatml: 'ChatML', gemma: 'Gemma', phi3: 'Phi-3', mistral: 'Mistral' }[m.template] : ''].filter(Boolean).join(' · ');
      li.innerHTML = `<div class="mtop"><b>${esc(m.name)}</b> ${m.source === 'custom' ? '<span class="tag">Added by you</span>' : '<span class="tag iprps">IPRPS</span>'}
          ${m.purpose === 'session-master' ? '<span class="tag">AI Session Master</span>' : ''} <span class="fit ${cls}">${label}</span></div>
        <div class="hint">${esc(facts)}${m.released ? ' · ' + esc(m.released) : ''}</div>
        ${m.description ? `<div class="mdesc">${esc(m.description)}</div>` : ''}
        <div class="row"></div>`;
      const row = li.querySelector('.row');
      const btn = (text, cls, fn, title) => { const b = document.createElement('button'); b.type = 'button'; b.className = cls; b.textContent = text; if (title) b.title = title; b.onclick = fn; row.appendChild(b); return b; };
      if (m.installed) {
        const name = m.ollama_name + ':latest';
        const using = $('model').value === name;
        btn(using ? 'In use ✓' : 'Use for the Oracle', using ? 'ghost' : '', () => useModel(name)).disabled = using;
        btn('Remove from computer', 'ghost danger', () => uninstall(m.ollama_name, m.name));
      } else {
        const b = btn(m.fit === 'too_big' ? 'Too big to install' : `Download and install${m.size ? ' (' + gb(m.size) + ')' : ''}`, '', () => install(m));
        b.disabled = busyJob || m.fit === 'too_big';
      }
      btn(m.source === 'custom' ? 'Delete from list' : 'Hide from list', 'ghost', () => removeFromList(m), m.source === 'custom' ? '' : 'Hide this IPRPS model; “Show hidden IPRPS models” brings it back');
      ul.appendChild(li);
    }
  }
  function fillInstalled() {
    const ul = $('installedList'); ul.innerHTML = '';
    if (!M.installed.length) { ul.innerHTML = '<li class="empty">None yet.</li>'; return; }
    for (const m of M.installed) {
      const li = document.createElement('li');
      li.innerHTML = `<div class="mtop"><b>${esc(m.label)}</b> <code>${esc(m.name)}</code> ${m.present ? '' : '<span class="fit fit-bad">missing from Ollama</span>'}</div><div class="row"></div>`;
      const b = document.createElement('button'); b.type = 'button'; b.className = 'ghost danger'; b.textContent = 'Remove from computer';
      b.onclick = () => uninstall(m.name, m.label);
      li.querySelector('.row').appendChild(b);
      ul.appendChild(li);
    }
  }
  async function install(m) {
    if (m.fit === 'tight' && !confirm(`${m.name} needs about ${m.need_gb} GB of memory and this computer has about ${M.memory.usable_gb} GB free for a model. It may be slow, or fail to load, unless you close other programs. Install it anyway?`)) return;
    if (M.memory.disk_free_gb !== null && m.size && M.memory.disk_free_gb < m.size * 2.05 / 1073741824 &&
        !confirm(`Installing needs about ${(m.size * 2.05 / 1073741824).toFixed(1)} GB of free disk space for a short time, and this computer has ${M.memory.disk_free_gb} GB. Try anyway?`)) return;
    try {
      const j = await api('model_install', { id: m.id, use: $('useNew').checked, make_default: $('makeDefault').checked });
      showJob(j.job); pollJob(); fillList();
      toast('Downloading ' + m.name);
    } catch (e) { toast(e.message, true); }
  }
  function showJob(j) {
    const box = $('jobBox');
    if (!j || (['done', 'failed', 'cancelled'].includes(j.stage) && Date.now() / 1000 - j.updated > 600)) { box.hidden = true; return; }
    box.hidden = false;
    $('jobName').textContent = j.name;
    const stage = { queued: 'Starting', downloading: 'Downloading', checking: 'Checking', installing: 'Installing', done: 'Done', failed: 'Failed', cancelled: 'Cancelled' }[j.stage] || j.stage;
    $('jobStage').textContent = stage;
    const active = ['queued', 'downloading', 'checking', 'installing'].includes(j.stage);
    $('jobCancel').hidden = !active || j.stage === 'installing';
    const bar = $('jobBar');
    if (j.stage === 'downloading' && j.total) { bar.max = j.total; bar.value = j.bytes; }
    else if (active) bar.removeAttribute('value'); else { bar.max = 1; bar.value = j.stage === 'done' ? 1 : 0; }
    let text = j.message || '';
    if (j.stage === 'downloading') {
      const secs = Math.max(1, (j.updated || 0) - j.started);
      const rate = j.bytes / secs;
      text = `${gb(j.bytes) || '0 GB'}${j.total ? ' of ' + gb(j.total) : ''}` + (rate > 0 ? ` · ${(rate / 1048576).toFixed(1)} MB/s` : '')
        + (j.total && rate > 0 ? ` · about ${Math.ceil((j.total - j.bytes) / rate / 60)} min left` : '');
    }
    $('jobText').textContent = text;
    box.className = 'jobbox ' + j.stage;
  }
  function pollJob() {
    clearTimeout(jobTimer);
    jobTimer = setTimeout(async () => {
      try {
        const { job } = await api('model_job');
        showJob(job);
        if (job && ['queued', 'downloading', 'checking', 'installing'].includes(job.stage)) return pollJob();
        if (job?.stage === 'done') {
          toast(job.message);
          await loadStatus();
          if (job.use) { fillModels(job.model + ':latest'); updateOnline(); }
          if ($('models').open) loadModels(false);
        } else if (job?.stage === 'failed') { toast(job.message, true); if ($('models').open) loadModels(false); }
      } catch (e) { pollJob(); }
    }, 1500);
  }
  async function useModel(name) {
    fillModels(name); await chooseModel(); fillList();
    toast('The Oracle now uses ' + ($('model').selectedOptions[0]?.textContent || name));
  }
  async function uninstall(name, label) {
    if (!confirm(`Remove ${label} from this computer? You can download it again from the list.`)) return;
    try {
      await api('model_uninstall', { name });
      await loadStatus(); await loadModels(false);
      toast(label + ' removed');
    } catch (e) { toast(e.message, true); }
  }
  async function removeFromList(m) {
    if (m.source === 'custom' && !confirm(`Delete ${m.name} from your list?` + (m.installed ? ' It stays installed until you remove it from the computer.' : ''))) return;
    try { await api('model_remove', { id: m.id }); await loadModels(false); } catch (e) { toast(e.message, true); }
  }
  async function addModel() {
    const url = $('addUrl').value.trim();
    if (!url) return $('addUrl').focus();
    try {
      const j = await api('model_add', { url, name: $('addName').value.trim(), template: $('addTemplate').value, params_b: $('addParams').value });
      $('addUrl').value = ''; $('addName').value = ''; $('addParams').value = ''; $('addTemplate').value = 'auto';
      await loadModels(false);
      toast(`Added ${j.entry.name} to your list`);
    } catch (e) { toast(e.message, true); }
  }

  // ---------------------------------------------------------------- wiring
  function boot(user) {
    $('who').textContent = user.first_name ? `${user.first_name} ${user.last_name || ''}`.trim() : user.username;
    $('logout').onclick = () => IPAuth.logout();
    $('useMemory').checked = store.get('useMemory', '1') === '1';
    $('useMemory').onchange = () => store.set('useMemory', $('useMemory').checked ? '1' : '0');
    $('model').onchange = chooseModel;
    $('onlineOpen').onclick = openOnline;
    $('modelsOpen').onclick = openModels;
    $('modelsRefresh').onclick = () => loadModels(true);
    $('modelsRestore').onclick = async () => { try { await api('model_restore', {}); loadModels(false); } catch (e) { toast(e.message, true); } };
    $('addModel').onclick = addModel;
    $('addUrl').onkeydown = e => { if (e.key === 'Enter') { e.preventDefault(); addModel(); } };
    $('jobCancel').onclick = async () => { const id = M?.job?.id; if (!id) return; try { await api('model_cancel', { id }); toast('Cancelling…'); } catch (e) { toast(e.message, true); } };
    $('claudeCheck').onclick = () => checkModels(false);
    $('keySave').onclick = async () => {
      const k = $('keyInput').value.trim(); if (!k) return $('keyInput').focus();
      $('keySave').disabled = true; $('keySave').textContent = 'Checking…';
      try {
        const j = await api('claude_key', { secret: k });
        $('keyInput').value = '';
        Object.assign(S.claude, { key: j.key, models: j.models, checked: j.checked, check_due: false });
        fillModels($('model').value); fillOnline(); updateOnline();
        toast('API key saved. Claude models are in the Model menu.');
      } catch (e) { toast(e.message, true); }
      finally { $('keySave').disabled = false; $('keySave').textContent = 'Check and save'; }
    };
    $('keyRemove').onclick = async () => {
      if (!confirm('Remove your Anthropic API key from this computer? The Oracle goes back to the local model.')) return;
      try {
        await api('claude_key_delete', {});
        S.claude.key = null;
        if (isClaude($('model').value)) { fillModels(S.default_model); chooseModel(); } else fillModels($('model').value);
        fillOnline(); updateOnline(); toast('API key removed');
      } catch (e) { toast(e.message, true); }
    };
    $('keyInput').onkeydown = e => { if (e.key === 'Enter') { e.preventDefault(); $('keySave').click(); } };
    $('campaign').onchange = () => { store.set('campaign', $('campaign').value); loadHistory(); loadMemory(); };
    $('composer').onsubmit = e => {
      e.preventDefault();
      const t = $('input').value.trim(); if (!t) return;
      $('input').value = ''; send({ message: t });
    };
    $('input').onkeydown = e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); $('composer').requestSubmit(); } };
    $('stop').onclick = () => busy?.abort();
    $('pinAdd').onclick = async () => {
      const t = $('pinText').value.trim(); if (!t) return;
      try { await api('pin', { campaign: campaign(), text: t }); $('pinText').value = ''; loadMemory(); toast('Pinned'); }
      catch (e) { toast(e.message, true); }
    };
    $('clearChat').onclick = async () => {
      if (!confirm('Delete this chat history? Pinned facts and saved campaign entries stay.')) return;
      await api('clear', { campaign: campaign() }); loadHistory();
    };
    $('displayClear').onclick = async () => { try { await api('display_clear', {}); toast('Player display cleared'); } catch (e) { toast(e.message, true); } };
    $('displayOpen').onclick = () => window.open('display.php', 'iprps-player-display', 'popup,width=1280,height=720');
    loadStatus();
    api('model_job').then(({ job }) => { if (job && ['queued', 'downloading', 'checking', 'installing'].includes(job.stage)) { M = { job }; pollJob(); } }).catch(() => {});
    loadCampaigns().then(() => { loadHistory(); loadMemory(); });
  }

  if (!window.IPAuth) {
    banner('Sign-in system not found: <code>../auth/auth-client.js</code> must exist next to this app (in <code>/srv/www/iprps/auth/</code>).');
  } else if (IPAuth.user) {
    boot(IPAuth.user);
  } else {
    document.addEventListener('ipauth:ready', e => boot(e.detail), { once: true });
  }
})();
