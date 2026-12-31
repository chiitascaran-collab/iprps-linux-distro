<?php
// SPDX-License-Identifier: GPL-2.0-only
// Copyright (C) 2026 Mythical Legends Publishing, LLC
// IPRPS Link: the one file a Session Master uploads to their own website.
//
//  IPRPS Link (on the Session Master's computer) fills in the two settings below and saves this file under the
//  campaign's name, for example fog-on-pier-nine.php. Upload it anywhere on the website. Players open
//  https://example.com/fog-on-pier-nine.php and are at the IPRPS Table. There is nothing to edit and nothing to install.
//
//  How it works: IPRPS Link calls this file from the Session Master's computer (no router setup). Each request a
//  player makes waits here for a moment until IPRPS Link collects it and sends the Table's answer back.
//  Needs PHP 7.4 or newer. No database. Nothing about the game is kept.
//
//  Players:     ?p=/play, ?p=/api/info ...     (no web-server rewriting needed: works on Apache, nginx, LiteSpeed)
//  IPRPS Link:  ?link=health|open|poll|body|chunk|set|close|streamtest
declare(strict_types=1);
const LINK_SITE_VERSION = '2.0.0';
const KEY_HASH = '__KEY_HASH__';        // the SHA-256 of IPRPS Link's key: it can check the key, not give it away
const CAMPAIGN = '__CAMPAIGN__';
const MAX_UPLOAD = 20 * 1048576;        // largest file from a player (the IPRPS Table accepts 15 MB)
const STREAM_SECONDS = 50;              // how long one live-events response stays open; the browser reconnects by itself

@ini_set('zlib.output_compression', '0'); @ini_set('display_errors', '0');
if (function_exists('apache_setenv')) @apache_setenv('no-gzip', '1');
header('X-Robots-Tag: noindex, nofollow'); header('X-Content-Type-Options: nosniff'); header_remove('X-Powered-By');

// ---------------------------------------------------------------- helpers
function out_json(int $status, array $obj): void {
    http_response_code($status); header('Content-Type: application/json'); header('Cache-Control: no-store'); echo json_encode($obj); exit;
}
function page(string $title, string $body, int $refresh = 0): void {
    header('Content-Type: text/html; charset=utf-8'); header('Cache-Control: no-store');
    $t = htmlspecialchars($title, ENT_QUOTES, 'UTF-8'); $meta = $refresh ? "<meta http-equiv=\"refresh\" content=\"$refresh\">" : '';
    echo "<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">$meta<link rel=\"icon\" href=\"data:,\"><title>$t</title>"
       . '<style>body{margin:0;min-height:100vh;display:grid;place-items:center;background:#0b0e1a;color:#e6e3d6;font:17px/1.55 system-ui,sans-serif}main{max-width:520px;padding:24px;text-align:center}h1{font:600 30px Georgia,serif;color:#f1d58c;margin:0 0 12px}p{color:#c9c6b8;margin:8px 0}small{color:#a9a698}</style>'
       . "</head><body><main><h1>✦ $t</h1>$body<p><small>Infinite Plane Role-Playing System™ (IPRPS)</small></p></main></body></html>"; exit;
}
function gl(string $pattern, int $flags = 0): array { $r = @glob($pattern, $flags); return is_array($r) ? $r : []; }
function put(string $file, string $data): void { $tmp = $file . '.' . bin2hex(random_bytes(4)) . '.tmp'; if (@file_put_contents($tmp, $data) !== false) @rename($tmp, $file); }
function get_json(string $file): ?array { $s = @file_get_contents($file); if ($s === false) return null; $j = json_decode($s, true); return is_array($j) ? $j : null; }
function rmtree(string $dir): void { foreach (@scandir($dir) ?: [] as $f) { if ($f === '.' || $f === '..') continue; is_dir("$dir/$f") ? rmtree("$dir/$f") : @unlink("$dir/$f"); } @rmdir($dir); }
function limited(string $key, int $max, int $seconds): bool {
    global $D; $f = "$D/rl/" . hash('sha256', $key); $now = time();
    $a = array_values(array_filter(get_json($f) ?? [], fn($t) => $now - $t < $seconds)); $a[] = $now; put($f, (string) json_encode($a)); return count($a) > $max;
}
function no_buffering(): void { while (ob_get_level() > 0) @ob_end_flush(); header('X-Accel-Buffering: no'); }
function is_console(string $p): bool {
    $n = strtolower((string) preg_replace('#/+#', '/', rawurldecode($p)));
    return $n === '/sm' || strpos($n, '/sm/') === 0 || strpos($n, '/api/sm') === 0 || strpos($n, '..') !== false;
}
function online(): bool { global $D; clearstatcache(true, "$D/seen"); $m = @filemtime("$D/seen"); return $m && time() - $m < 45; }

if (strlen(KEY_HASH) !== 64) page('IPRPS Link', '<p>This is the blank template. Open <b>IPRPS Link</b> on the Session Master\'s computer and use <b>Download my file</b>.</p>');

// ---------------------------------------------------------------- the waiting room: a folder of its own with a name nobody can guess
$secret = substr(hash('sha256', 'folder:' . KEY_HASH), 0, 24); $D = '';
foreach ([__DIR__ . "/.iprps-link-$secret", rtrim(sys_get_temp_dir(), '/\\') . "/iprps-link-$secret"] as $dir) {
    if (!is_dir("$dir/q")) { @mkdir("$dir/q", 0700, true); @mkdir("$dir/r", 0700, true); @mkdir("$dir/rl", 0700, true); @file_put_contents("$dir/.htaccess", "Require all denied\n"); @file_put_contents("$dir/index.html", ''); }
    if (is_dir("$dir/r") && is_writable("$dir/r") && is_writable("$dir/q")) { $D = $dir; break; }
}
$method = $_SERVER['REQUEST_METHOD'] ?? 'GET';

// ================================================================ the Session Master's side (?link=...)
$op = isset($_GET['link']) && is_string($_GET['link']) ? $_GET['link'] : null;
if ($op !== null) {
    if ($op === 'health') out_json(200, ['ok' => true, 'relay' => 'site', 'version' => LINK_SITE_VERSION, 'id' => substr(KEY_HASH, 0, 12), 'writable' => $D !== '', 'php' => PHP_VERSION]);
    if ($op === 'streamtest') {
        header('Content-Type: text/plain'); header('Cache-Control: no-store'); no_buffering();
        echo "1\n"; flush(); usleep(500000); echo "2\n"; flush(); usleep(500000); echo "3\n"; exit;
    }
    if (!hash_equals(KEY_HASH, hash('sha256', (string) ($_SERVER['HTTP_X_LINK_KEY'] ?? '')))) out_json(401, ['ok' => false, 'error' => 'This file belongs to another IPRPS Link.']);
    if ($D === '') out_json(500, ['ok' => false, 'error' => 'The website doesn\'t let this file save anything. Make its folder writable (permissions 755).']);
    if ($op === 'open' && $method === 'POST') {
        $in = json_decode((string) file_get_contents('php://input'), true); $in = is_array($in) ? $in : [];
        foreach (gl("$D/q/*.json") as $f) @unlink($f);
        foreach (gl("$D/r/*", GLOB_ONLYDIR) as $d) rmtree($d);
        foreach (gl("$D/rl/*") as $f) if (time() - (int) @filemtime($f) > 3600) @unlink($f);
        $s = bin2hex(random_bytes(12));
        put("$D/state.json", (string) json_encode(['s' => $s, 'burst' => false, 'name' => substr((string) ($in['name'] ?? ''), 0, 200), 'https' => !empty($in['https'])]));
        touch("$D/seen");
        out_json(200, ['ok' => true, 'relay' => 'site', 'version' => LINK_SITE_VERSION, 's' => $s]);
    }
    $S = get_json("$D/state.json"); $s = (string) ($_GET['s'] ?? '');
    if (!$S || $s === '' || !hash_equals((string) $S['s'], $s)) out_json(401, ['ok' => false, 'error' => 'Not connected']);
    $rid = (string) preg_replace('/[^a-f0-9]/', '', (string) ($_GET['id'] ?? ''));

    if ($op === 'poll') {
        @set_time_limit(60);
        $until = microtime(true) + min(max((int) ($_GET['wait'] ?? 20), 1), 25); $nap = ($_GET['idle'] ?? '') === '1' ? 400000 : 70000; $n = 0;
        if (random_int(0, 20) === 0) {
            foreach (gl("$D/r/*", GLOB_ONLYDIR) as $d) { $age = time() - (int) @filemtime($d); if ($age > 900 || ($age > 90 && is_file("$d/gone"))) rmtree($d); }
            foreach (gl("$D/q/*.json") as $f) if (time() - (int) @filemtime($f) > 60) @unlink($f);
        }
        while (true) {
            if ($n++ % 20 === 0) { $now = get_json("$D/state.json"); if ($now && $now['s'] !== $s) out_json(401, ['ok' => false, 'error' => 'Turned off, or replaced by a newer connection']); touch("$D/seen"); }
            $out = []; $files = gl("$D/q/*.json"); sort($files);
            foreach ($files as $f) {
                $m = get_json($f); if (!$m) continue;
                if (@rename($f, "$D/r/{$m['id']}/meta.json")) $out[] = $m;                // otherwise the other poll took it
            }
            if ($out || microtime(true) >= $until) out_json(200, ['ok' => true, 'requests' => $out]);
            usleep($nap);
        }
    }
    if ($op === 'body') {
        $f = "$D/r/$rid/body"; if ($rid === '' || !is_file($f)) out_json(404, ['ok' => false]);
        no_buffering(); header('Content-Type: application/octet-stream'); header('Content-Length: ' . filesize($f)); readfile($f); @unlink($f); exit;
    }
    if ($op === 'chunk' && $method === 'POST') {
        $d = "$D/r/$rid";
        if ($rid === '' || !is_dir($d) || is_file("$d/gone")) out_json(200, ['ok' => true, 'gone' => true]);
        if (!empty($_SERVER['HTTP_X_LINK_HEAD']) && !is_file("$d/head.json")) put("$d/head.json", (string) base64_decode($_SERVER['HTTP_X_LINK_HEAD']));
        put(sprintf('%s/c%08d', $d, (int) ($_GET['seq'] ?? 0)), (string) file_get_contents('php://input'));
        if (($_GET['end'] ?? '') === '1') touch("$d/end");
        $until = microtime(true) + 20;                                                  // a slow player: hold the next part back
        while (count(gl("$d/c0*")) > 12 && microtime(true) < $until && !is_file("$d/gone")) { usleep(80000); clearstatcache(); }
        out_json(200, ['ok' => true, 'gone' => is_file("$d/gone")]);
    }
    if ($op === 'set' && $method === 'POST') {
        $in = json_decode((string) file_get_contents('php://input'), true);
        foreach (['burst', 'name'] as $k) if (is_array($in) && array_key_exists($k, $in)) $S[$k] = $k === 'burst' ? (bool) $in[$k] : substr((string) $in[$k], 0, 200);
        put("$D/state.json", (string) json_encode($S)); out_json(200, ['ok' => true]);
    }
    if ($op === 'close' && $method === 'POST') { $S['s'] = ''; put("$D/state.json", (string) json_encode($S)); @unlink("$D/seen"); foreach (gl("$D/r/*", GLOB_ONLYDIR) as $x) @touch("$x/gone"); out_json(200, ['ok' => true]); }
    out_json(404, ['ok' => false, 'error' => 'Not found']);
}

// ================================================================ the players' side
// ?p=/api/info&x=1 is the Table's /api/info?x=1; no ?p= is the sign-in page
$rest = '/'; $keep = []; $wasHttps = false;
foreach (explode('&', (string) ($_SERVER['QUERY_STRING'] ?? '')) as $part) {
    if ($part === '') continue;
    if (strpos($part, 'p=') === 0) { $rest = str_ireplace(['%2F', '%3F'], ['/', '?'], substr($part, 2)); $q = strpos($rest, '?'); if ($q !== false) { array_unshift($keep, substr($rest, $q + 1)); $rest = substr($rest, 0, $q); } }
    elseif ($part === 'https=1') $wasHttps = true;
    else $keep[] = $part;
}
if ($rest === '' || $rest[0] !== '/') $rest = '/' . $rest;
$search = $keep ? '?' . implode('&', $keep) : '';
$wantsPage = $method === 'GET' && strpos($_SERVER['HTTP_ACCEPT'] ?? '', 'text/html') !== false && strpos($rest, '/api/') !== 0;
$S = $D !== '' ? get_json("$D/state.json") : null;
if (!$S || !online()) {
    if ($wantsPage) page(($S['name'] ?? '') ?: CAMPAIGN, '<p>The Session Master isn\'t connected yet.</p><p>Leave this page open. It brings you to the table as soon as remote play is on.</p>', 6);
    out_json(503, ['ok' => false, 'error' => 'The Session Master\'s table isn\'t connected right now.']);
}
// The Table's sign-in is a secure cookie, so an http:// visitor is sent to https:// (once: some proxies hide which one it was)
if ($wantsPage && !empty($S['https']) && !$wasHttps && (empty($_SERVER['HTTPS']) || $_SERVER['HTTPS'] === 'off') && ($_SERVER['HTTP_X_FORWARDED_PROTO'] ?? '') !== 'https') {
    $path = (string) parse_url($_SERVER['REQUEST_URI'] ?? '/', PHP_URL_PATH);
    header('Location: https://' . ($_SERVER['HTTP_HOST'] ?? '') . $path . '?' . ($rest !== '/' ? "p=$rest&" : '') . ($keep ? implode('&', $keep) . '&' : '') . 'https=1', true, 302); exit;
}
if (is_console($rest)) out_json(403, ['ok' => false, 'error' => 'The Session Master console only opens on the Session Master\'s computer.']);
$ip = $_SERVER['REMOTE_ADDR'] ?? ''; $ua = $_SERVER['HTTP_USER_AGENT'] ?? '';
if ($method === 'POST' && $rest === '/api/join' && limited("join:$ip", 20, 300)) out_json(429, ['ok' => false, 'error' => 'Too many tries. Wait a few minutes and try again.']);
$len = (int) ($_SERVER['CONTENT_LENGTH'] ?? 0); $mb = MAX_UPLOAD / 1048576;
if ($len > MAX_UPLOAD) out_json(413, ['ok' => false, 'error' => "That file is too big (limit $mb MB)."]);

$rid = bin2hex(random_bytes(9)); $d = "$D/r/$rid";
if (!@mkdir($d, 0700, true)) out_json(503, ['ok' => false, 'error' => 'The table is busy. Try again in a moment.']);
$hasBody = false;
if ($method !== 'GET' && $method !== 'HEAD') {
    $in = fopen('php://input', 'rb'); $o = fopen("$d/body", 'wb'); $n = (int) stream_copy_to_stream($in, $o, MAX_UPLOAD + 1); fclose($in); fclose($o);
    if ($n > MAX_UPLOAD || $n < $len) { rmtree($d); out_json(413, ['ok' => false, 'error' => $n < $len ? 'The website didn\'t accept a file that big. Try a smaller one.' : "That file is too big (limit $mb MB)."]); }
    $hasBody = $n > 0; if (!$hasBody) @unlink("$d/body");
}
$headers = [];                                                                          // only what the Table needs travels on
foreach (['accept', 'range', 'if-none-match', 'if-modified-since', 'if-range', 'user-agent', 'x-iprps', 'x-filename', 'accept-language', 'last-event-id'] as $h) { $v = $_SERVER['HTTP_' . strtoupper(str_replace('-', '_', $h))] ?? null; if ($v !== null) $headers[$h] = $v; }
if (!empty($_SERVER['CONTENT_TYPE'])) $headers['content-type'] = $_SERVER['CONTENT_TYPE'];
if (preg_match('/(?:^|;\s*)iprps_table=([^;]*)/', $_SERVER['HTTP_COOKIE'] ?? '', $ck)) $headers['cookie'] = 'iprps_table=' . $ck[1];      // never the website's own cookies
put(sprintf('%s/q/%015.4f_%s.json', $D, microtime(true), $rid), (string) json_encode(['id' => $rid, 'method' => $method, 'path' => $rest . $search, 'headers' => $headers, 'hasBody' => $hasBody,
    'client' => substr(hash('sha256', $ip . '|' . $ua), 0, 16)], JSON_INVALID_UTF8_SUBSTITUTE));

ignore_user_abort(true); @set_time_limit(0);
$leave = function () use ($d) { @touch("$d/gone"); exit; };
$until = microtime(true) + 45;                                                          // wait for the Session Master's computer to answer
while (!is_file("$d/head.json")) {
    if (microtime(true) >= $until) { @touch("$d/gone"); out_json(504, ['ok' => false, 'error' => 'The Session Master\'s computer did not answer.']); }
    if (!online()) { @touch("$d/gone"); out_json(503, ['ok' => false, 'error' => 'The Session Master\'s table isn\'t connected right now.']); }      // turned off meanwhile
    if (connection_aborted()) $leave();
    usleep(30000); clearstatcache();
}
$head = get_json("$d/head.json") ?? ['status' => 502, 'headers' => []];
http_response_code((int) ($head['status'] ?? 502)); $live = false;
foreach ((array) ($head['headers'] ?? []) as $k => $v) {
    if (preg_match('/^(connection|keep-alive|transfer-encoding|upgrade)$/i', (string) $k)) continue;
    if (strtolower((string) $k) === 'content-type' && strpos((string) (is_array($v) ? $v[0] : $v), 'event-stream') !== false) $live = true;
    foreach (array_values((array) $v) as $i => $one) header("$k: $one", $i === 0);
}
no_buffering();
$seq = 0; $started = microtime(true); $lastData = 0.0; $sent = false; $burst = $live && !empty((get_json("$D/state.json") ?? [])['burst']);
$give = function () use ($d, &$seq): ?int { $f = sprintf('%s/c%08d', $d, $seq); if (!is_file($f)) return null; $n = (int) filesize($f); if ($n) { readfile($f); flush(); } @unlink($f); $seq++; clearstatcache(); return $n; };
while (true) {
    $n = $give();
    if ($n !== null) { if ($n) { $sent = true; $lastData = microtime(true); } if (connection_aborted()) $leave(); continue; }
    if (is_file("$d/end")) { clearstatcache(); if (!is_file(sprintf('%s/c%08d', $d, $seq))) break; continue; }
    if (connection_aborted()) $leave();
    if ($live) {
        $now = microtime(true);
        // A web host that holds responses back until they end: end this one after each burst of events. The browser reconnects at once.
        if (($burst && $sent && $now - $lastData > 0.2) || $now - $started > STREAM_SECONDS) { @touch("$d/gone"); usleep(30000); clearstatcache(); while ($give() !== null); exit; }
        if (!$burst && $now - $lastData > 15) { echo ": ping\n\n"; flush(); $lastData = $now; }
        if (!online()) $leave();                                             // remote play was turned off
    } elseif (microtime(true) - max($started, $lastData) > 120) $leave();
    usleep($live ? 40000 : 15000); clearstatcache();
}
@touch("$d/gone");
