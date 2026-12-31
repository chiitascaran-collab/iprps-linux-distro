"""Chrome test of "your own website" over real HTTPS (nginx + PHP-FPM, as root): the Session Master's two fields, the download,
the upload, a remote player on a phone joining from the invitation, the character sheet and Leave.
   python3 tests/iprps-link/site_browser_test.py      (needs playwright, Chrome, nginx, php-fpm, openssl; adds two names to /etc/hosts while it runs)"""
import glob, json, os, shutil, subprocess, tempfile, time, urllib.request
from playwright.sync_api import sync_playwright
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SHOTS = os.environ.get("SHOTS", "/tmp/linkshots"); os.makedirs(SHOTS, exist_ok=True)
tmp = tempfile.mkdtemp(); os.chmod(tmp, 0o755); www = tmp + "/www"; os.mkdir(www); open(www + "/index.html", "w").write("<h1>My home page</h1>"); shutil.chown(www, "www-data")
hosts = open("/etc/hosts").read(); open("/etc/hosts", "a").write("\n127.0.0.1 mysite.test www.mysite.test nocert.test\n")
kids = []; log = open(tmp + "/log", "w")
def run(cmd, **env): kids.append(subprocess.Popen(cmd, env={**os.environ, **env}, stdout=log, stderr=log))
subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-keyout", tmp + "/k.pem", "-out", tmp + "/c.pem", "-subj", "/CN=mysite.test", "-addext", "subjectAltName=DNS:mysite.test,DNS:www.mysite.test"], check=True, stderr=log)
sock = tmp + "/fpm.sock"
open(tmp + "/fpm.conf", "w").write(f"[global]\npid={tmp}/fpm.pid\nerror_log={tmp}/fpm.log\n[www]\nuser=www-data\ngroup=www-data\nlisten={sock}\nlisten.mode=0666\npm=static\npm.max_children=20\n")
tmpp = "".join(f"{k}_temp_path {tmp}/{k};\n" for k in ("client_body", "fastcgi", "proxy", "uwsgi", "scgi"))
open(tmp + "/n.conf", "w").write(f"""user www-data; daemon off; pid {tmp}/n.pid; error_log {tmp}/n.log;
events {{}}
http {{ access_log off; client_max_body_size 30m; include /etc/nginx/mime.types; {tmpp} ssl_certificate {tmp}/c.pem; ssl_certificate_key {tmp}/k.pem;
server {{ listen 127.0.0.1:80; server_name mysite.test www.mysite.test; root {www}; location ~ \\.php$ {{ include /etc/nginx/fastcgi_params; fastcgi_param SCRIPT_FILENAME $document_root$fastcgi_script_name; fastcgi_pass unix:{sock}; }} }}
server {{ listen 127.0.0.1:443 ssl; server_name mysite.test; return 301 https://www.mysite.test$request_uri; }}
server {{ listen 127.0.0.1:443 ssl; server_name www.mysite.test; root {www}; index index.html;
location ~ \\.php$ {{ include /etc/nginx/fastcgi_params; fastcgi_param SCRIPT_FILENAME $document_root$fastcgi_script_name; fastcgi_pass unix:{sock}; }} }} }}""")
run([sorted(glob.glob("/usr/sbin/php-fpm*"))[-1], "-F", "-y", tmp + "/fpm.conf"]); run(["nginx", "-c", tmp + "/n.conf"])
run(["node", ROOT + "/apps/table/server.js"], IPRPS_TABLE_PORT="18777", IPRPS_TABLE_STATE=tmp + "/table", STATE_DIRECTORY="", IPRPS_TABLE_SHEET=ROOT + "/apps/character-creator/index.html")
run(["node", ROOT + "/apps/link/agent.js"], IPRPS_LINK_PORT="18778", IPRPS_LINK_TABLE="http://127.0.0.1:18777", IPRPS_LINK_STATE=tmp + "/agent", STATE_DIRECTORY="", NODE_EXTRA_CA_CERTS=tmp + "/c.pem")
time.sleep(1.5)
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def sm(path, body): return json.load(opener.open(urllib.request.Request("http://localhost:18777" + path, data=json.dumps(body).encode(), headers={"Content-Type": "application/json", "x-iprps-sm": "1"})))
errors = []; bad = []
def check(c, m):
    print("  ok " if c else "FAIL ", m)
    if not c: bad.append(m)
def wait(pg, js, secs=15):                        # the pages forbid eval, so ask from outside
    end = time.time() + secs
    while time.time() < end:
        if pg.evaluate(js): return
        time.sleep(.1)
    raise TimeoutError(js)
def watch(pg, who):
    pg.on("pageerror", lambda e: errors.append(f"{who}: {e}")); pg.on("console", lambda m: m.type == "error" and errors.append(f"{who}: {m.text}"))
try:
    sm("/api/sm/table", {"name": "Fog on Pier Nine"})
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-proxy-server"])
        ctx = br.new_context(viewport={"width": 900, "height": 900}, permissions=["clipboard-read", "clipboard-write"]); con = ctx.new_page(); watch(con, "Link window")
        con.goto("http://localhost:18778/"); wait(con, "document.getElementById('campaign').value === 'Fog on Pier Nine'")
        check(con.is_disabled("#toggle"), "nothing to turn on yet; the campaign name is already filled in")
        con.fill("#address", "nocert.test"); con.click("#make-btn"); con.wait_for_selector("#upload:not([hidden])"); con.click("#toggle")
        wait(con, "document.getElementById('status-text').textContent.includes('security certificate')"); check(True, "a site without a certificate: " + con.inner_text("#status-text"))
        con.click("#change"); con.fill("#address", "mysite.test"); con.screenshot(path=SHOTS + "/s1-make.png"); con.click("#make-btn"); con.wait_for_selector("#upload:not([hidden])")
        with con.expect_download() as d: con.click("#download")
        name = d.value.suggested_filename; check(name == "fog-on-pier-nine.php", "downloads " + name)
        time.sleep(3.2); con.screenshot(path=SHOTS + "/s2-upload.png", full_page=True)
        con.click("#toggle"); wait(con, "document.getElementById('status-text').textContent.includes(\"isn't there yet\")"); con.screenshot(path=SHOTS + "/s3-waiting.png")
        shutil.copy(d.value.path(), www + "/" + name); os.chmod(www + "/" + name, 0o644)
        con.wait_for_selector("#share:not([hidden])", timeout=20000)
        check(con.input_value("#url") == "https://www.mysite.test/fog-on-pier-nine.php", "follows the site's own redirect to www: " + con.input_value("#url"))
        con.click("#table-open"); wait(con, "document.getElementById('table-text').textContent.includes('is open')"); con.click("#invite"); inv = con.evaluate("navigator.clipboard.readText()"); print("---\n" + inv + "\n---")
        link = [l for l in inv.splitlines() if l.startswith("https://")][0]
        phone = br.new_context(viewport={"width": 420, "height": 860}, ignore_https_errors=True, user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) Mobile")
        pl = phone.new_page(); watch(pl, "player"); pl.goto(link.replace("https://", "http://")); pl.wait_for_selector("#join:not([hidden])")
        check(pl.url.startswith("https://"), "an http:// link moves to https://"); check(len(pl.input_value("#code")) == 6, "the join code is filled in from the invitation")
        pl.fill("#name", "Riley"); pl.fill("#character", "Vex"); pl.screenshot(path=SHOTS + "/s4-join.png"); pl.press("#character", "Enter")
        pl.wait_for_selector("#composer textarea"); pl.fill("#composer textarea", "Hello from three states away"); pl.press("#composer textarea", "Enter"); pl.wait_for_selector("text=Hello from three states away")
        sm("/api/sm/send", {"text": "Welcome to Pier Nine, Vex.", "to": "all"}); pl.wait_for_selector("text=Welcome to Pier Nine, Vex."); check(True, "chat both ways")
        pl.locator("#dice button").first.click(); time.sleep(1); pl.screenshot(path=SHOTS + "/s5-player.png")
        with phone.expect_page() as pop: pl.click("#sheetBtn")
        sh = pop.value; watch(sh, "sheet"); sh.wait_for_selector("#iprpsSend"); sh.evaluate("character.characterName='Vex'; const n=document.querySelector('#characterName'); if(n) n.value='Vex'"); sh.click("#iprpsSend"); wait(sh, "document.getElementById('iprpsMsg').textContent.startsWith('Sent!')"); check(True, "character sheet sent to the Session Master")
        wait(con, "document.getElementById('remote').textContent.includes('Riley (Vex)')"); con.set_viewport_size({"width": 900, "height": 1000}); con.screenshot(path=SHOTS + "/s6-on.png")
        pl.on("dialog", lambda x: x.accept()); pl.click("#playersBtn"); time.sleep(.4); pl.click("#leaveBtn"); pl.wait_for_selector("#join:not([hidden])"); check("fog-on-pier-nine.php" in pl.url, "Leave returns to the campaign's sign-in: " + pl.url)
        con.click("#toggle"); pl.goto(link); pl.wait_for_selector("text=isn't connected yet"); pl.screenshot(path=SHOTS + "/s7-waiting.png")
        con.click("#toggle"); pl.wait_for_selector("#join:not([hidden])", timeout=20000); check(True, "the waiting page opens the table by itself")
        br.close()
    print("page errors:", errors or "none"); print("FAILED: " + "; ".join(bad) if bad else "all passed")
finally:
    open("/etc/hosts", "w").write(hosts)
    for k in kids: k.terminate()
    time.sleep(.5); shutil.rmtree(tmp, ignore_errors=True)
