# SPDX-License-Identifier: GPL-2.0-only
# Copyright (C) 2026 Mythical Legends Publishing, LLC
# Stand-ins for the tests: Ollama's API on 127.0.0.1:11434 and the IPRPS model site on 127.0.0.1:18435.
# site/ holds the model files (test_models.py makes them).
import http.server, json, sys, os, hashlib, threading, socketserver
STATE = {'blobs': {}, 'models': {}, 'creates': []}
class Ollama(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def j(self, code, obj):
        b = json.dumps(obj).encode(); self.send_response(code); self.send_header('Content-Type','application/json'); self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        if self.path == '/api/version': return self.j(200, {'version': '0.12.0'})
        if self.path == '/api/tags': return self.j(200, {'models': [{'name': n + ':latest', 'size': s} for n, s in STATE['models'].items()]})
        if self.path == '/api/ps': return self.j(200, {'models': [{'name': 'iprps-storyteller:latest', 'size': 2 * 1024**3}]})
        if self.path == '/_state': return self.j(200, {'blobs': list(STATE['blobs']), 'models': STATE['models'], 'creates': STATE['creates']})
        self.j(404, {'error': 'nf'})
    def do_HEAD(self):
        d = self.path.split('sha256:')[-1]
        self.send_response(200 if d in STATE['blobs'] else 404); self.end_headers()
    def do_POST(self):
        n = int(self.headers.get('Content-Length', 0)); body = self.rfile.read(n)
        if self.path.startswith('/api/blobs/sha256:'):
            d = self.path.split('sha256:')[-1]
            if hashlib.sha256(body).hexdigest() != d: return self.j(400, {'error': 'digest mismatch'})
            STATE['blobs'][d] = len(body); self.send_response(201); self.send_header('Content-Length','0'); self.end_headers(); return
        if self.path == '/api/create':
            r = json.loads(body); STATE['creates'].append(r)
            for f, dg in r['files'].items():
                if dg.split(':')[1] not in STATE['blobs']: return self.j(400, {'error': 'missing blob'})
            STATE['models'][r['model']] = STATE['blobs'][dg.split(':')[1]]
            return self.j(200, {'status': 'success'})
        self.j(404, {'error': 'nf'})
    def do_DELETE(self):
        n = int(self.headers.get('Content-Length', 0)); r = json.loads(self.rfile.read(n))
        if r['model'] in STATE['models']: del STATE['models'][r['model']]; return self.j(200, {})
        self.j(404, {'error': 'model not found'})
class Site(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
    def __init__(self, *a, **k): super().__init__(*a, directory=os.path.join(os.path.dirname(__file__), 'site'), **k)
    def do_GET(self):
        if self.path.startswith('/iprps-ai-models/?format=json'):
            f = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'site', 'IPRPS-Oracle-3B.Q4_K_M.gguf')
            b = json.dumps({'models': [
                {'id': 'oracle-3b-q4', 'name': 'IPRPS Oracle 3B', 'file': 'IPRPS-Oracle-3B.Q4_K_M.gguf', 'size_bytes': os.path.getsize(f), 'params_b': 3.2, 'quant': 'Q4_K_M', 'template': 'llama3', 'for': 'oracle', 'description': 'Test'},
                {'id': 'junk', 'name': 'Junk', 'file': 'junk.gguf'},
                {'id': 'badsha', 'name': 'Bad SHA', 'file': 'IPRPS-Oracle-3B.Q4_K_M.gguf', 'sha256': '0'*64, 'params_b': 3, 'quant': 'Q4_K_M'},
                {'id': 'slow', 'name': 'Slow', 'url': 'http://127.0.0.1:18435/slow/Slow-1B.Q4_K_M.gguf'},
                {'id': 'huge-70b', 'name': 'Huge 70B', 'file': 'Huge-70B.Q8_0.gguf', 'size_bytes': 75 * 1024**3, 'quant': 'Q8_0'}]}).encode()
            self.send_response(200); self.send_header('Content-Type','application/json'); self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b); return
        if self.path.startswith('/slow/'):
            import time
            self.send_response(200); self.send_header('Content-Length', str(50*1024*1024)); self.end_headers()
            try:
                for i in range(200): self.wfile.write(b'x' * 262144); time.sleep(0.1)
            except Exception: pass
            return
        if self.path.startswith('/iprps-ai-models/'): self.path = self.path[len('/iprps-ai-models'):]
        super().do_GET()
class T(socketserver.ThreadingMixIn, http.server.HTTPServer): daemon_threads = True
threading.Thread(target=T(('127.0.0.1', 11434), Ollama).serve_forever, daemon=True).start()
T(('127.0.0.1', 18435), Site).serve_forever()
