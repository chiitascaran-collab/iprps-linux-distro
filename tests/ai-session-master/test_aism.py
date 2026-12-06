# SPDX-License-Identifier: GPL-2.0-only
# Copyright (C) 2026 Mythical Legends Publishing, LLC
# Tests for the IPRPS AI Session Master (apps/ai-session-master) and its seat at the IPRPS Table (apps/table).
#
#   python3 tests/ai-session-master/test_aism.py <db.php> [--keep]
#
# <db.php>: a MariaDB config like /etc/iprps/db.php for a test database that has the IPRPS core schema
# (database/iprps-core.sql). Needs PHP 8 (curl, pdo_mysql, openssl, mbstring), Node.js, and ports 11434, 18436-18438
# and 17777 free. Stand-ins replace Ollama, Claude and the Infinite Plane Rooms (fake_servers.py).
# --keep leaves the servers running for screenshots (Ctrl-C to stop).
import hashlib, json, os, shutil, subprocess, sys, tempfile, time, urllib.request, http.cookiejar

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
dbconf = os.path.abspath(sys.argv[1])
KEEP = '--keep' in sys.argv
tmp = tempfile.mkdtemp(prefix='aism-')

# ---------------------------------------------------------------- the Rooms' CEREBRUM (made up for the test)
rooms = os.path.join(HERE, 'rooms')
shutil.rmtree(rooms, ignore_errors=True)
def room(folder, name, text):
    os.makedirs(os.path.join(rooms, folder), exist_ok=True)
    open(os.path.join(rooms, folder, name), 'w').write(text)
big = '# IPRPS MASTER AI PROFILE v6 (test copy)\nYou are the AI Session Master of the Infinite Plane.\n\n' + \
      '\n\n'.join(f'## Rule {i}\nThe Session Master AI keeps rule {i}: use BTN and AR, track every NPC, describe with sensory detail. ' * 3 for i in range(160))
room('profiles', 'IPRPS_MASTER_AI_PROFILE_v6.md', big)
room('profiles', 'Soloplane_Universal_Overlay_Patch_v1.0.txt', 'SOLOPLANE OVERLAY\nSolo play: one player. The AI runs every NPC.\n')
room('profiles', 'MAPLEWOOD_HEIGHTS_PATCH.md', '# Maplewood Heights\nA small town with a nervous mayor, Ellis Crane.\n')
room('profiles', 'tier1_writers_assistant.ipai', 'Writer\'s assistant tier 1.\n')
room('profiles', 'COMPANION_HEART_PATCH.md', 'Left out by the exclude list.\n')
room('profiles', 'setup.exe', 'not a CEREBRUM file')
room('patches', 'AI_PROFILE_PATCH_WEATHER_ENGINE.md', 'Weather engine: roll 1d6 each morning.\n')
room('run_patches', 'SRP-2026-MALL-001.srpatch', 'SESSION RUN PATCH: The Mall. Scene 1: the fountain.\n')
room('capstones', 'IPRPS_Capstone_Specification.md', 'CAPSTONE: final word. Keep the tone hopeful.\n')
room('triggers', 'IPRPS_WHOO_HOO_BIRD_TRIGGER_OVERLAY.md', 'Trigger: when a bird calls twice, a stranger arrives.\n')
room('script_programs', 'dice_tools.ipcmd', 'ROLL TABLE COMMANDS\n')
# (no campaigns folder: the server answers 404 for it)

# ---------------------------------------------------------------- a web root like /srv/www/iprps
www = os.path.join(tmp, 'www'); os.makedirs(os.path.join(www, 'iprps', 'auth'))
os.symlink(os.path.join(REPO, 'apps', 'ai-session-master'), os.path.join(www, 'iprps', 'ai-session-master'))
os.symlink(os.path.join(REPO, 'apps', 'oracle'), os.path.join(www, 'iprps', 'oracle'))
open(os.path.join(tmp, 'auth.php'), 'w').write("<?php function ip_require_login_api() { return ['id' => 1, 'username' => 'chiita']; }")
open(os.path.join(www, 'iprps', 'auth', 'auth-client.js'), 'w').write("window.IPAuth = { user: { username: 'chiita', first_name: 'James' }, logout() {} };")
vault = os.path.join(tmp, 'vault'); os.makedirs(vault)
cdir = os.path.join(tmp, 'cerebrum'); os.makedirs(cdir)
token = 'test-table-token-1234567890'
open(os.path.join(tmp, 'token'), 'w').write(token + '\n')
open(os.path.join(tmp, 'token.hash'), 'w').write(hashlib.sha256(token.encode()).hexdigest() + '\n')
open(os.path.join(tmp, 'exclude'), 'w').write('# test\nCOMPANION_*\n')
env = dict(os.environ, AISM_AUTH_CHECK=os.path.join(tmp, 'auth.php'), ORACLE_DB_CONFIG=dbconf, IPRPS_VAULT_DIR=vault,
           ORACLE_ANTHROPIC_URL='http://127.0.0.1:18436', AISM_CEREBRUM_DIR=cdir, AISM_SYNC_URL='http://127.0.0.1:18437/Rooms/table/cerebrum/',
           AISM_SYNC_EXCLUDE=os.path.join(tmp, 'exclude'), AISM_TABLE_TOKEN_HASH_FILE=os.path.join(tmp, 'token.hash'), PHP_CLI_SERVER_WORKERS='6')
# Fresh AI Session Master tables, and the Session Master's Anthropic key in the vault
subprocess.run(['php', '-r', f"""
require '{REPO}/apps/oracle/config.php'; require '{REPO}/apps/oracle/llm.php';
$db = oracle_db(); foreach (['aism_files','aism_runs','aism_messages','aism_memory','aism_table','user_settings','user_secrets'] as $t) $db->exec("DROP TABLE IF EXISTS $t");
vault_put($db, 1, 'anthropic', 'Anthropic', 'sk-ant-test-key');
$db->exec("DELETE FROM campaigns"); $db->exec("INSERT INTO campaigns (id, name, setting, status) VALUES (7, 'Maplewood Nights', 'Maplewood Heights', 'active')");
"""], env=env, check=True)

procs = [subprocess.Popen([sys.executable, os.path.join(HERE, 'fake_servers.py')], stdout=subprocess.DEVNULL),
         subprocess.Popen(['php', '-S', '127.0.0.1:18438', '-t', www], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)]
tstate = os.path.join(tmp, 'table'); os.makedirs(tstate)
tenv = dict(os.environ, IPRPS_TABLE_PORT='17777', IPRPS_TABLE_BIND='127.0.0.1', IPRPS_TABLE_STATE=tstate,
            IPRPS_AISM_URL='http://127.0.0.1:18438/iprps/ai-session-master/table.php', IPRPS_AISM_TOKEN=os.path.join(tmp, 'token'),
            IPRPS_AISM_PAGE='http://localhost:18438/iprps/ai-session-master/', IPRPS_TABLE_SHEETS_URL='http://localhost:18438/iprps/character-sheets/')
procs.append(subprocess.Popen(['node', os.path.join(REPO, 'apps', 'table', 'server.js')], env=tenv, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
time.sleep(2)

A = 'http://127.0.0.1:18438/iprps/ai-session-master/api.php?action='
def call(action, body=None, params=''):
    req = urllib.request.Request(A + action + params, data=json.dumps(body).encode() if body is not None else None,
                                 headers={'Content-Type': 'application/json'}, method='POST' if body is not None else 'GET')
    try: return json.load(urllib.request.urlopen(req, timeout=60))
    except urllib.error.HTTPError as e: return json.load(e)
def lines(action, body):
    req = urllib.request.Request(A + action, data=json.dumps(body).encode(), headers={'Content-Type': 'application/json'}, method='POST')
    try: r = urllib.request.urlopen(req, timeout=120)
    except urllib.error.HTTPError as e: return [json.load(e)]
    return [json.loads(l) for l in r.read().decode().splitlines() if l.strip()]
def log(which): return json.load(urllib.request.urlopen(f'http://127.0.0.1:{18436 if which == "claude" else 11434}/_log'))
ok = fail = 0
def check(name, cond):
    global ok, fail
    ok, fail = ok + bool(cond), fail + (not cond)
    print(('PASS ' if cond else 'FAIL ') + name, flush=True)

try:
    # ---------------------------------------------------------------- status and Sync
    s = call('status')
    check('status: empty CEREBRUM, Claude key found, local model listed', s['ok'] and sum(f['count'] for f in s['folders']) == 0 and s['claude_key'] == '…-key' and 'iprps-storyteller:latest' in s['local'])
    ev = lines('sync', {})
    sm = ev[-1].get('summary', {})
    check('sync: 9 files added, exclude list and non-CEREBRUM files left out', sm.get('added') == 9 and sm.get('excluded') == 1 and sm.get('failed') == 0)
    check('sync: a folder missing on the server is noted, not an error', any(e.get('progress', {}).get('note') == 'not on the server' for e in ev))
    files = call('files')['files']
    byname = {f['name']: f for f in files}
    check('index: names, folders and sources', byname['SRP-2026-MALL-001.srpatch']['folder'] == 'run_patches' and byname['dice_tools.ipcmd']['source'] == 'server' and 'setup.exe' not in byname)
    check('mode hints from the files', byname['Soloplane_Universal_Overlay_Patch_v1.0.txt']['mode_hint'] == 'autonomous' and byname['tier1_writers_assistant.ipai']['mode_hint'] == 'assistant'
          and byname['dice_tools.ipcmd']['mode_hint'] == 'tool' and byname['MAPLEWOOD_HEIGHTS_PATCH.md']['mode_hint'] is None)
    check('sync again: nothing changes', lines('sync', {})[-1]['summary']['same'] == 9)

    # ---------------------------------------------------------------- file CRUD
    mh = byname['MAPLEWOOD_HEIGHTS_PATCH.md']
    r = call('file_save', {'id': mh['id'], 'content': '# Maplewood Heights\nMayor Ellis Crane. Edited at home.\n'})
    check('edit a synced file: marked edited', r['ok'] and r['file']['edited'])
    room('profiles', 'MAPLEWOOD_HEIGHTS_PATCH.md', '# Maplewood Heights v2 from the server\n')
    room('patches', 'AI_PROFILE_PATCH_WEATHER_ENGINE.md', 'Weather engine v2: roll 2d6 each morning.\n')
    sm = lines('sync', {})[-1]['summary']
    check('sync keeps my edit and updates the untouched file', sm['kept'] == 1 and sm['updated'] == 1 and 'Edited at home' in call('file', None, f'&id={mh["id"]}')['content'])
    sm = lines('sync', {'overwrite': True, 'folders': ['profiles']})[-1]['summary']
    check('sync with Replace takes the server\'s version', sm['updated'] == 1 and 'v2 from the server' in call('file', None, f'&id={mh["id"]}')['content'])
    check('bad names refused', 'file name' in call('file_save', {'folder': 'profiles', 'name': '../evil.md', 'content': 'x'})['error'] or 'usable' in call('file_save', {'folder': 'profiles', 'name': '../evil.md', 'content': 'x'})['error'])
    check('only CEREBRUM text types', 'CEREBRUM files are text' in call('file_save', {'folder': 'patches', 'name': 'x.php', 'content': '<?php'})['error'])
    r = call('file_save', {'folder': 'patches', 'name': 'MY_HOUSE_RULES.md', 'content': 'House rule: criticals explode.'})
    mine = r['file']['id']
    check('new file', r['ok'] and r['file']['source'] == 'local' and os.path.isfile(os.path.join(cdir, 'patches', 'MY_HOUSE_RULES.md')))
    check('same name again asks first', call('file_save', {'folder': 'patches', 'name': 'MY_HOUSE_RULES.md', 'content': 'y'}).get('exists'))
    r = call('file_rename', {'id': mine, 'folder': 'patches', 'name': 'HOUSE_RULES.md'})
    check('rename', r['ok'] and os.path.isfile(os.path.join(cdir, 'patches', 'HOUSE_RULES.md')))
    open(os.path.join(cdir, 'triggers', 'DROPPED_IN_BY_HAND.md'), 'w').write('Trigger added straight into the folder.')
    check('files put in the folder by hand appear', any(f['name'] == 'DROPPED_IN_BY_HAND.md' for f in call('files', None, '&folder=triggers')['files']))

    # ---------------------------------------------------------------- a solo run with Claude
    ids = {f['name']: f['id'] for f in call('files')['files']}
    stack = [ids['SRP-2026-MALL-001.srpatch'], ids['IPRPS_Capstone_Specification.md'], ids['MAPLEWOOD_HEIGHTS_PATCH.md'], ids['IPRPS_MASTER_AI_PROFILE_v6.md'], ids['Soloplane_Universal_Overlay_Patch_v1.0.txt']]
    r = call('run_save', {'name': 'Maple Heights solo', 'venue': 'solo', 'mode': 'auto', 'model': 'claude:claude-sonnet-5-5', 'campaign_id': 7, 'player_name': 'Ana', 'stack': stack})
    run = r['run']
    check('run saved; automatic mode picks Autonomous from the files', r['ok'] and run['effective_mode'] == 'autonomous')
    check('stack read in tier order: profiles, run patch, capstone last', [f['folder'] for f in run['files']] == ['profiles', 'profiles', 'profiles', 'run_patches', 'capstones'])
    ev = lines('chat', {'run': run['id'], 'begin': True})
    kinds = [e.get('ev') for e in ev]
    done = ev[-1]
    check('begin: streams text, rolls the AI\'s dice, then continues', ev[0].get('start') and 'roll' in kinds and 'part' in kinds and done.get('done'))
    msg = done['message']
    check('the roll is real and the tags are gone', msg['extra']['rolls'][0]['label'] == 'Goblin ambush attack' and 4 <= msg['extra']['rolls'][0]['total'] <= 23
          and '[ROLL' not in msg['content'] and '[MEMORY' not in msg['content'] and 'glances off your shield' in msg['content'])
    cl = log('claude')
    first, second = cl[-2], cl[-1]
    check('Claude: profile cached, full files, rules, mode, campaign', first['cached'] and 'Rule 159' in first['system'] and 'BTN' in first['system']
          and 'MODE: Autonomous Session Master, solo play' in first['system'] and 'CAMPAIGN: Maplewood Nights' in first['system'] and first['stream'])
    check('Claude: second part gets the dice results', '[Dice results]' in second['last'] and 'Goblin ambush attack' in second['last'])
    i_cap, i_srp, i_prof = first['system'].find('IPRPS_Capstone'), first['system'].find('SRP-2026-MALL'), first['system'].find('IPRPS_MASTER_AI_PROFILE')
    check('Claude: profile before run patch before capstone', 0 < i_prof < i_srp < i_cap)
    rr = call('run', None, f'&id={run["id"]}')
    check('memory ledger kept the fact', any('goblin scout' in m['text'] for m in rr['memory']))
    check('history: begin + answer', [m['role'] for m in rr['messages']] == ['user', 'assistant'])
    ev = lines('chat', {'run': run['id'], 'roll': {'expr': '1d20+2', 'label': 'Perception'}})
    check('player roll is posted and answered', ev[0]['user']['extra']['roll']['label'] == 'Perception' and ev[-1].get('done'))
    ev = lines('chat', {'run': run['id'], 'text': 'Please write notes about the NPCs', 'as': 'sm'})
    check('AI file tools: write', any('Saved notes/npcs.md' in f['summary'] for f in ev[-1]['message']['extra']['files']) and os.path.isfile(os.path.join(cdir, 'data', 'notes', 'npcs.md')))
    lines('chat', {'run': run['id'], 'text': 'now read notes', 'as': 'sm'})
    lines('chat', {'run': run['id'], 'text': 'and continue'})
    check('AI file tools: read and list results reach the AI next turn', '[FILE READ: notes/npcs.md]' in log('claude')[-1]['system'] and 'Mayor Ellis Crane' in log('claude')[-1]['system']
          and '[FILE LIST]' in log('claude')[-1]['system'])
    lines('chat', {'run': run['id'], 'text': 'one more'})
    check('…and only once', '[FILE READ' not in log('claude')[-1]['system'])
    check('AI files are in the CEREBRUM (source: ai)', any(f['name'] == 'notes/npcs.md' and f['source'] == 'ai' for f in call('files', None, '&folder=data')['files']))

    # ---------------------------------------------------------------- the local model and digests
    r = call('run_save', {**{k: run[k] for k in ('id', 'name', 'venue', 'mode', 'campaign_id', 'player_name')}, 'stack': run['stack'], 'model': 'iprps-storyteller:latest'})
    rr = call('run', None, f'&id={run["id"]}')
    check('local model: the big profile is cut short and flagged', rr['info']['local'] and any('no digest yet' in w for w in rr['info']['warnings']))
    ev = lines('condense', {'id': ids['IPRPS_MASTER_AI_PROFILE_v6.md'], 'model': 'iprps-storyteller:latest'})
    done = ev[-1]
    parts = [e['progress'] for e in ev if 'progress' in e]
    check('condense with the local model: in parts, each fitting its 8K context', done.get('done') and len(parts) >= 4 and all(o['num_ctx'] == 8192 and o['system_len'] < 4000 for o in log('ollama')))
    rr = call('run', None, f'&id={run["id"]}')
    check('digest used, no more warning', not rr['info']['warnings'] and any(u['how'] == 'digest' for u in rr['info']['used']))
    ev = lines('chat', {'run': run['id'], 'text': 'I open the door.'})
    o = log('ollama')[-1]
    check('local chat: streams, and the whole prompt fits the local budget', ev[-1].get('done') and o['stream'] and o['system_len'] < 26000 and 'Digest' in o['system'])
    check('local model: no file tools offered (they would crowd its context)', 'WRITE_FILE' not in o['system'])
    ev = lines('condense', {'id': ids['MAPLEWOOD_HEIGHTS_PATCH.md'], 'model': 'claude:claude-sonnet-5-5'})
    check('a short file is its own digest', ev[-1].get('done') and 'v2 from the server' in ev[-1]['digest'])
    call('file_save', {'id': ids['MAPLEWOOD_HEIGHTS_PATCH.md'], 'content': 'changed after the digest'})
    check('a digest goes out of date when its file changes', any(f['digest_old'] for f in call('files', None, '&folder=profiles')['files'] if f['name'] == 'MAPLEWOOD_HEIGHTS_PATCH.md'))

    # ---------------------------------------------------------------- modes
    r2 = call('run_save', {'name': 'Prep helper', 'venue': 'solo', 'mode': 'auto', 'stack': [ids['tier1_writers_assistant.ipai']], 'model': 'claude:claude-sonnet-5-5'})
    check('automatic: a writer\'s assistant file makes an Assistant', r2['run']['effective_mode'] == 'assistant')
    r3 = call('run_save', {'name': 'Dice tool', 'venue': 'table', 'mode': 'auto', 'stack': [ids['dice_tools.ipcmd']]})
    check('automatic: a script program makes a Tool', r3['run']['effective_mode'] == 'tool')
    r4 = call('run_save', {'name': 'Nothing loaded', 'venue': 'table', 'mode': 'auto', 'stack': []})
    check('automatic with nothing loaded: Assistant at the Table, Autonomous solo', r4['run']['effective_mode'] == 'assistant' and call('run_save', {**r4['run'], 'venue': 'solo'})['run']['effective_mode'] == 'autonomous')
    lines('chat', {'run': r2['run']['id'], 'begin': True})
    check('assistant mode prompt', 'MODE: Assistant' in log('claude')[-1]['system'])

    # ---------------------------------------------------------------- the Table's door
    T = 'http://127.0.0.1:18438/iprps/ai-session-master/table.php'
    def door(body, tok=token):
        req = urllib.request.Request(T, data=json.dumps(body).encode(), headers={'Content-Type': 'application/json', 'X-IPRPS-Table-Token': tok}, method='POST')
        try: return json.load(urllib.request.urlopen(req, timeout=60))
        except urllib.error.HTTPError as e: return json.load(e)
    check('door: wrong key refused', not door({'action': 'status'}, 'nope')['ok'])
    check('door: no run at the table yet', door({'action': 'status'}) == {'ok': True, 'active': False})
    table_run = call('run_save', {'name': 'Friday table', 'venue': 'table', 'mode': 'autonomous', 'model': 'claude:claude-sonnet-5-5', 'stack': [ids['IPRPS_MASTER_AI_PROFILE_v6.md'], ids['IPRPS_WHOO_HOO_BIRD_TRIGGER_OVERLAY.md']]})['run']
    check('bind a run to the Table', call('table_bind', {'run': table_run['id']})['table']['run_id'] == table_run['id'])
    st = door({'action': 'status'})
    check('door: status names the run and mode', st['active'] and st['run']['name'] == 'Friday table' and st['mode'] == 'autonomous' and st['online'])

    # ---------------------------------------------------------------- the IPRPS Table with players
    TB = 'http://127.0.0.1:17777'
    def sm(path, body):
        req = urllib.request.Request(TB + '/api/sm/' + path, data=json.dumps(body).encode(), headers={'Content-Type': 'application/json', 'X-IPRPS-SM': '1', 'Host': 'localhost'}, method='POST')
        try: return json.load(urllib.request.urlopen(req, timeout=60))
        except urllib.error.HTTPError as e: return json.load(e)
    def player(name, character):
        jar = http.cookiejar.CookieJar(); op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
        def p(path, body):
            req = urllib.request.Request(TB + path, data=json.dumps(body).encode(), headers={'Content-Type': 'application/json', 'X-IPRPS': '1'}, method='POST')
            try: return json.load(op.open(req, timeout=30))
            except urllib.error.HTTPError as e: return json.load(e)
        return p
    def state():
        for _ in range(40):
            try: return json.load(open(os.path.join(tstate, 'state.json')))
            except (FileNotFoundError, json.JSONDecodeError): time.sleep(0.25)
        raise RuntimeError('no Table state')
    def wait_ai(n0, timeout=20):
        for _ in range(timeout * 4):
            time.sleep(0.25)
            msgs = state()['messages']
            if len([m for m in msgs if m['from'] == 'ai']) > n0: time.sleep(1.5); return state()['messages']
        return state()['messages']
    t = sm('table', {'open': True, 'name': 'Friday Night'})['table']
    check('Table: the console sees the AI Session Master as installed', t['aism']['installed'] and not t['aism']['on'])
    ana, ben = player('Ana', 'Kira'), player('Ben', 'Rook')
    check('players join', ana('/api/join', {'code': t['code'], 'name': 'Ana', 'character': 'Kira'})['ok'] and ben('/api/join', {'code': t['code'], 'name': 'Ben', 'character': 'Rook'})['ok'])
    check('players can\'t write to the AI before the SM allows it', 'hasn\'t opened' in ana('/api/p/send', {'to': {'type': 'ai'}, 'text': 'hi'}).get('error', ''))
    r = sm('ai', {'on': True, 'players': True})
    check('SM switches the AI on: status from the door, players allowed in Autonomous mode', r['ok'] and r['table']['aism']['status']['mode'] == 'autonomous' and r['table']['ai']['players'])
    n0 = 0
    ana('/api/p/send', {'to': {'type': 'all'}, 'text': 'I walk into the tavern and ask about the missing cart.'})
    msgs = wait_ai(n0)
    ai_msgs = [m for m in msgs if m['from'] == 'ai']
    check('Autonomous: a public action gets a public answer from the AI', ai_msgs and ai_msgs[-1]['aud'] == '*' and 'Old Tamsin' in ai_msgs[-1]['text'])
    last = log('claude')[-1]
    check('the AI saw the player, labeled, and the table roster', '[Player] Ana (Kira)' in last['last'] and 'Players at the table: Ana (plays Kira), Ben (plays Rook)' in last['system'])
    n0 = len(ai_msgs)
    ana('/api/p/send', {'to': {'type': 'all'}, 'text': 'Ask for Perception from me please'})
    msgs = wait_ai(n0)
    new = [m for m in msgs if m['from'] == 'ai'][n0:]
    pid = {p['name']: p['id'] for p in state()['players'].values()}
    ask = [m for m in new if m.get('ask')]
    priv = [m for m in new if isinstance(m['aud'], list) and pid['Ben'] in m['aud'] and not m.get('ask')]
    note = [m for m in new if m['aud'] == ['sm', 'ai'] and 'secret is now in play' in m['text']]
    check('ASK_ROLL goes to Ana with a roll button', ask and pid['Ana'] in ask[0]['aud'] and ask[0]['ask']['expr'] == '1d20 + 2')
    check('PRIVATE goes to Ben only (and the SM)', priv and 'trained ones' in priv[0]['text'] and pid['Ana'] not in priv[0]['aud'])
    check('TO_SM note is for the Session Master only', bool(note))
    st_ = state()['stage']
    check('SHOW puts a text card on every player\'s screen', st_.get(pid['Ana'], {}).get('title') == 'The Note' and st_.get(pid['Ben'], {}).get('text') == 'Meet me at midnight.')
    n0 = len([m for m in state()['messages'] if m['from'] == 'ai'])
    ben('/api/p/send', {'to': {'type': 'ai'}, 'text': 'Secret question: what does Rook remember about this town?'})
    msgs = wait_ai(n0)
    new = [m for m in msgs if m['from'] == 'ai'][n0:]
    check('a player\'s private question gets a private answer', new and new[-1]['aud'] == ['sm', 'ai', pid['Ben']] and 'old well' in new[-1]['text'])
    n0 = len([m for m in state()['messages'] if m['from'] == 'ai'])
    sm('send', {'to': {'type': 'ai'}, 'text': 'Slow down and give Ben the next scene.'})
    msgs = wait_ai(n0)
    new = [m for m in msgs if m['from'] == 'ai'][n0:]
    check('the SM\'s private instruction is answered privately', new and new[-1]['aud'] == ['sm', 'ai'] and 'slow the pace' in new[-1]['text'])
    ana('/api/p/send', {'to': {'type': 'players'}, 'text': 'PSST the AI must not see this'})
    time.sleep(5)
    check('…a players-only message does not wake the AI or reach it', all('PSST' not in e['last'] and 'PSST' not in e['system'] for e in log('claude')[-3:]))
    # Assistant mode at the Table: answers only the SM
    call('run_save', {**table_run, 'mode': 'assistant'})
    r = sm('ai-status', {})
    check('mode change seen; players lose AI access outside Autonomous', r['table']['aism']['status']['mode'] == 'assistant' and not r['table']['ai']['players'])
    check('…and their messages to it are refused', 'hasn\'t opened' in ana('/api/p/send', {'to': {'type': 'ai'}, 'text': 'hello?'}).get('error', ''))
    n0 = len([m for m in state()['messages'] if m['from'] == 'ai'])
    ana('/api/p/send', {'to': {'type': 'all'}, 'text': 'I attack the bandit!'})
    time.sleep(6)
    check('Assistant mode: public play does not wake the AI', len([m for m in state()['messages'] if m['from'] == 'ai']) == n0)
    sm('send', {'to': {'type': 'ai'}, 'text': 'Ask for perception from Ana'})
    msgs = wait_ai(n0)
    new = [m for m in msgs if m['from'] == 'ai'][n0:]
    check('Assistant mode: everything goes to the SM, suggestions included', new and all(m['aud'] == ['sm', 'ai'] for m in new) and 'suggested roll for Ana' in new[0]['text'])
    # Problems are shown to the SM
    call('run_save', {**table_run, 'mode': 'autonomous', 'model': 'iprps-storyteller:latest'})
    call('table_bind', {'run': None})
    n0 = len([m for m in state()['messages'] if m['from'] == 'ai'])
    sm('ai-go', {})
    msgs = wait_ai(n0)
    new = [m for m in msgs if m['from'] == 'ai'][n0:]
    check('no run at the Table: the SM is told how to fix it', new and new[-1].get('problem') and 'Run at the IPRPS Table' in new[-1]['text'] and new[-1]['aud'] == ['sm', 'ai'])
    r = sm('ai', {'on': False}); time.sleep(1.5)
    check('SM switches the AI off', not r['table']['ai']['on'] and 'left the table' in state()['messages'][-1]['text'])
    check('Table console CSP allows the AI Session Master frame',
          'localhost:18438' in urllib.request.urlopen(urllib.request.Request(TB + '/sm/', headers={'Host': 'localhost'})).headers['Content-Security-Policy'])
    call('table_bind', {'run': table_run['id']})
    call('run_save', {**table_run, 'mode': 'autonomous', 'model': 'claude:claude-sonnet-5-5'})
    print(json.dumps({'run_ids': [run['id'], table_run['id']]}))
    if KEEP:
        sm('ai', {'on': True, 'players': True})
        print('servers running: AI Session Master http://localhost:18438/iprps/ai-session-master/  Table console http://localhost:17777/sm/', flush=True)
        while True: time.sleep(3600)
finally:
    for p in procs: p.terminate()
    if not KEEP: shutil.rmtree(tmp, ignore_errors=True)
    shutil.rmtree(rooms, ignore_errors=True)
print(f'{ok} passed, {fail} failed'); sys.exit(1 if fail else 0)
