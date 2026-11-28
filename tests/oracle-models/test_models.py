# SPDX-License-Identifier: GPL-2.0-only
# Copyright (C) 2026 Mythical Legends Publishing, LLC
# Tests for the IPRPS Oracle's Models… (apps/oracle/models.php and its api.php actions).
#
#   python3 tests/oracle-models/test_models.py <model.gguf> <db.php>
#
# <model.gguf>: any GGUF model (only its first 12 MB are used). <db.php>: a MariaDB config like
# /etc/iprps/db.php for an empty test database. Needs PHP (curl, pdo_mysql) and port 11434 free (no Ollama running).
import json, os, shutil, subprocess, sys, tempfile, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ORACLE = os.path.join(HERE, '..', '..', 'apps', 'oracle')
gguf, dbconf = sys.argv[1], os.path.abspath(sys.argv[2])
tmp = tempfile.mkdtemp()
site = os.path.join(HERE, 'site'); os.makedirs(site, exist_ok=True)
with open(gguf, 'rb') as f, open(os.path.join(site, 'IPRPS-Oracle-3B.Q4_K_M.gguf'), 'wb') as o: o.write(f.read(12_000_000))
with open(os.path.join(site, 'junk.gguf'), 'wb') as o: o.write(os.urandom(3_000_000))
open(os.path.join(tmp, 'auth.php'), 'w').write("<?php function ip_require_login_api() { return ['id' => 1, 'username' => 'sm']; }")
open(os.path.join(tmp, 'meminfo'), 'w').write('MemTotal: 16000000 kB\nMemFree: 2000000 kB\nMemAvailable: 9000000 kB\n')
env = dict(os.environ, ORACLE_AUTH_CHECK=os.path.join(tmp, 'auth.php'), ORACLE_DB_CONFIG=dbconf, ORACLE_DATA_DIR=os.path.join(tmp, 'data'),
           ORACLE_CATALOG_URL='http://127.0.0.1:18435/iprps-ai-models/', ORACLE_MEMINFO=os.path.join(tmp, 'meminfo'), ORACLE_PHP_CLI=shutil.which('php'))
procs = [subprocess.Popen([sys.executable, os.path.join(HERE, 'fake_servers.py')]),
         subprocess.Popen(['php', '-S', '127.0.0.1:18080', '-t', ORACLE], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)]
time.sleep(1.5)
A = 'http://127.0.0.1:18080/api.php?action='
def call(action, body=None):
    req = urllib.request.Request(A + action, data=json.dumps(body).encode() if body is not None else None, method='POST' if body is not None else 'GET')
    try: return json.load(urllib.request.urlopen(req, timeout=30))
    except urllib.error.HTTPError as e: return json.load(e)
def wait_job():
    for _ in range(40):
        j = call('model_job')['job']
        if j['stage'] in ('done', 'failed', 'cancelled'): return j
        time.sleep(0.5)
    return j
ok = fail = 0
def check(name, cond):
    global ok, fail
    ok, fail = ok + bool(cond), fail + (not cond)
    print(('PASS ' if cond else 'FAIL ') + name)
try:
    d = call('models&refresh=1')
    ids = {m['id']: m for m in d['list']}
    check('IPRPS list read', 'oracle-3b-q4' in ids and 'huge-70b' in ids)
    check('memory: 9.1 GB free for a model, 7B at Q4_K_M, 4B at Q8_0', (d['memory']['usable_gb'], d['memory']['max_q4_b'], d['memory']['max_q8_b']) == (9.1, 7, 4))
    check('fit badges', ids['oracle-3b-q4']['fit'] == 'good' and ids['huge-70b']['fit'] == 'too_big' and ids['junk']['fit'] == 'unknown')
    check('too big refused', 'needs about' in call('model_install', {'id': 'huge-70b'}).get('error', ''))
    r = call('model_install', {'id': 'oracle-3b-q4', 'use': True})
    check('install starts', r.get('ok'))
    check('one download at a time', 'Another model' in call('model_install', {'id': 'junk'}).get('error', '') or wait_job()['stage'] == 'done')
    j = wait_job()
    check('installed', j['stage'] == 'done')
    st = json.load(urllib.request.urlopen('http://127.0.0.1:11434/_state'))
    c = st['creates'][-1]
    check('created in Ollama with the Llama 3 format', c['model'] == 'iprps-oracle-3b-q4' and '<|eot_id|>' in c['parameters']['stop'] and 'IPRPS' in c['system'])
    s = call('status')
    check('used for my Oracle, named in the Model menu', s['chosen'] == 'iprps-oracle-3b-q4:latest' and s['model_labels'].get('iprps-oracle-3b-q4') == 'IPRPS Oracle 3B · Q4_K_M')
    call('model_install', {'id': 'junk'}); check('not a GGUF file refused', "isn't a GGUF" in wait_job()['message'])
    call('model_install', {'id': 'badsha'}); check('wrong SHA-256 refused', 'SHA-256' in wait_job()['message'])
    r = call('model_install', {'id': 'slow'}); time.sleep(2.5); call('model_cancel', {'id': r['job']['id']})
    check('cancel', wait_job()['stage'] == 'cancelled' and not os.listdir(os.path.join(tmp, 'data', 'downloads')))
    check('this computer refused', 'this computer' in call('model_add', {'url': 'http://127.0.0.1/x.gguf'}).get('error', ''))
    check('only .gguf', '.gguf' in call('model_add', {'url': 'https://example.com/page.html'}).get('error', ''))
    r = call('model_add', {'url': 'https://models.invalid/Qwen2.5-7B-Instruct-Q4_K_M.gguf', 'template': 'chatml'})
    e = r.get('entry') or {}
    check('add: size and quantization from the name', e.get('params_b') == 7 and e.get('quant') == 'Q4_K_M' and e.get('template') == 'chatml')
    call('model_remove', {'id': 'huge-70b'}); d = call('models')
    check('hide an IPRPS model', 'huge-70b' not in [m['id'] for m in d['list']] and d['catalog']['hidden'] == 1)
    call('model_remove', {'id': e.get('id', '')}); call('model_restore', {}); d = call('models')
    check('delete my own, restore hidden', [m['id'] for m in d['list']].count('huge-70b') == 1 and e.get('id') not in [m['id'] for m in d['list']])
    check('default model kept', 'Only models' in call('model_uninstall', {'name': 'iprps-storyteller'}).get('error', ''))
    check('remove from computer', call('model_uninstall', {'name': 'iprps-oracle-3b-q4:latest'}).get('ok') and call('status').get('chosen') is None)
finally:
    for p in procs: p.terminate()
    shutil.rmtree(tmp, ignore_errors=True); shutil.rmtree(site, ignore_errors=True)
print(f'{ok} passed, {fail} failed'); sys.exit(1 if fail else 0)
