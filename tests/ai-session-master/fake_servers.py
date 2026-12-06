# SPDX-License-Identifier: GPL-2.0-only
# Copyright (C) 2026 Mythical Legends Publishing, LLC
# Stand-ins for the AI Session Master tests:
#   127.0.0.1:11434  Ollama (one local model, iprps-storyteller)
#   127.0.0.1:18436  Anthropic's Messages API (streaming and not)
#   127.0.0.1:18437  the Infinite Plane Rooms' CEREBRUM folders (Apache-style listings), from rooms/
# GET /_log on either AI server returns the requests it got.
import http.server, json, os, socketserver, sys, threading, time, html, urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
LOG = {'claude': [], 'ollama': []}

def reply_for(text, system):
    """A scripted Session Master: what it answers depends on the last thing it was told."""
    t = text
    if 'Condense it to at most' in t:
        return '## Digest\n- Role: autonomous Session Master for Maplewood Heights.\n- Use BTN and AR.\n- NPC: Mayor Ellis Crane, nervous.'
    if '[Dice results]' in t:
        return 'The goblin\'s blade glances off your shield. [MEMORY: A goblin scout attacked the party at the Maplewood gate.] What do you do?'
    if 'Begin the session' in t:
        return ('Rain needles the cobbles of Maplewood Heights as the gate lantern gutters. A shape lunges from the hedge!\n'
                '[ROLL: 1d20+3 | Goblin ambush attack] ')
    if 'write notes' in t:
        return 'Noted. [WRITE_FILE: notes/npcs.md]\n# NPCs\n- Mayor Ellis Crane\n[/WRITE_FILE] I saved the NPC list.'
    if 'read notes' in t:
        return 'Reading. [READ_FILE: notes/npcs.md] [LIST_FILES]'
    if 'ask for perception' in t.lower():
        return 'You hear scratching behind the wall. [ASK_ROLL: Ana | 1d20+2 | Perception] [PRIVATE: Ben] You recognise the scratching: rats, trained ones. [/PRIVATE] [SHOW: The Note] Meet me at midnight. [/SHOW] [TO_SM] Ben\'s secret is now in play. [/TO_SM]'
    if 'secret question' in t.lower():
        return 'Only you remember the old well behind the chapel.'
    if '[Player]' in t or '[Roll]' in t:
        return 'The tavern falls silent as you speak. Old Tamsin sets down her mug. "Ask your question, stranger."'
    if '[SM]' in t:
        return 'Understood. I will slow the pace and give Ben the next scene.'
    return 'I am ready. Tell me what to prepare: NPCs, a scene, or a ruling.'

def last_user(msgs):
    for m in reversed(msgs):
        if m.get('role') == 'user':
            c = m.get('content')
            return c if isinstance(c, str) else ' '.join(b.get('text', '') for b in c if isinstance(b, dict))
    return ''

class Base(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def j(self, code, obj):
        b = json.dumps(obj).encode(); self.send_response(code); self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)
    def body(self):
        n = int(self.headers.get('Content-Length', 0)); return json.loads(self.rfile.read(n) or b'{}')

class Ollama(Base):
    def do_GET(self):
        if self.path == '/api/version': return self.j(200, {'version': '0.12.0'})
        if self.path == '/api/tags': return self.j(200, {'models': [{'name': 'iprps-storyteller:latest', 'size': 3 * 1024**3}]})
        if self.path == '/_log': return self.j(200, LOG['ollama'])
        self.j(404, {'error': 'nf'})
    def do_POST(self):
        r = self.body()
        if self.path == '/api/show': return self.j(200, {'capabilities': ['completion']})
        if self.path == '/api/chat':
            msgs = r['messages']; sysm = msgs[0]['content'] if msgs and msgs[0]['role'] == 'system' else ''
            LOG['ollama'].append({'system_len': len(sysm), 'num_ctx': r.get('options', {}).get('num_ctx'), 'stream': r.get('stream'), 'last': last_user(msgs)[:300], 'system': sysm[:200000]})
            text = reply_for(last_user(msgs), sysm)
            if not r.get('stream'):
                return self.j(200, {'message': {'role': 'assistant', 'content': text}, 'done': True})
            self.send_response(200); self.send_header('Content-Type', 'application/x-ndjson'); self.end_headers()
            for i in range(0, len(text), 12):
                self.wfile.write((json.dumps({'message': {'content': text[i:i+12]}, 'done': False}) + '\n').encode()); self.wfile.flush()
            self.wfile.write((json.dumps({'done': True}) + '\n').encode())
            return
        self.j(404, {'error': 'nf'})

class Claude(Base):
    def do_GET(self):
        if self.path == '/_log': return self.j(200, LOG['claude'])
        if self.path.startswith('/v1/models'): return self.j(200, {'data': [{'id': 'claude-sonnet-5-5', 'display_name': 'Claude Sonnet 5.5', 'created_at': '2026-05-01T00:00:00Z'}], 'has_more': False})
        self.j(404, {'error': {'type': 'not_found', 'message': 'nf'}})
    def do_POST(self):
        r = self.body()
        if self.headers.get('x-api-key') != 'sk-ant-test-key':
            return self.j(401, {'type': 'error', 'error': {'type': 'authentication_error', 'message': 'invalid x-api-key'}})
        system = r.get('system')
        systext = system if isinstance(system, str) else ' '.join(b.get('text', '') for b in (system or []))
        cached = isinstance(system, list) and any('cache_control' in b for b in system)
        LOG['claude'].append({'model': r['model'], 'stream': bool(r.get('stream')), 'cached': cached, 'system_len': len(systext),
                              'system': systext, 'last': last_user(r['messages'])[:400], 'n': len(r['messages']), 'max_tokens': r.get('max_tokens')})
        text = reply_for(last_user(r['messages']), systext)
        if not r.get('stream'):
            return self.j(200, {'content': [{'type': 'text', 'text': text}], 'stop_reason': 'end_turn'})
        self.send_response(200); self.send_header('Content-Type', 'text/event-stream'); self.end_headers()
        def ev(name, data): self.wfile.write(f'event: {name}\ndata: {json.dumps(data)}\n\n'.encode()); self.wfile.flush()
        ev('message_start', {'type': 'message_start'})
        for i in range(0, len(text), 15):
            ev('content_block_delta', {'type': 'content_block_delta', 'delta': {'type': 'text_delta', 'text': text[i:i+15]}})
            time.sleep(0.005)
        ev('message_stop', {'type': 'message_stop'})

class Rooms(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        p = urllib.parse.unquote(urllib.parse.urlparse(self.path).path)
        pre = '/Rooms/table/cerebrum/'
        if not p.startswith(pre): self.send_error(404); return
        rel = p[len(pre):]
        full = os.path.join(HERE, 'rooms', rel)
        if os.path.isdir(full):
            items = ''.join(f'<li><a href="{urllib.parse.quote(n)}">{html.escape(n)}</a></li>' for n in sorted(os.listdir(full)))
            b = f'<html><body><h1>Index of {html.escape(p)}</h1><ul><li><a href="/Rooms/table/cerebrum/">Parent Directory</a></li><li><a href="?C=N;O=D">Name</a></li>{items}</ul></body></html>'.encode()
            self.send_response(200); self.send_header('Content-Type', 'text/html'); self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b); return
        if os.path.isfile(full):
            b = open(full, 'rb').read(); self.send_response(200); self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b); return
        self.send_error(404)

class T(socketserver.ThreadingMixIn, http.server.HTTPServer): daemon_threads = True; allow_reuse_address = True
servers = [T(('127.0.0.1', 11434), Ollama), T(('127.0.0.1', 18436), Claude), T(('127.0.0.1', 18437), Rooms)]
for s in servers: threading.Thread(target=s.serve_forever, daemon=True).start()
print('fake servers up', flush=True)
while True: time.sleep(3600)
