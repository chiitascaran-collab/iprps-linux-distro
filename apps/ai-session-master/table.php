<?php
// SPDX-License-Identifier: GPL-2.0-only
// Copyright (C) 2026 Mythical Legends Publishing, LLC
// IPRPS AI Session Master - the IPRPS Table's side door. Only the IPRPS Table service calls this, from this computer,
// with the shared secret from /etc/iprps/aism-table.token (only its SHA-256 is readable here).
//
// POST {action: "status"}   which run sits at the Table: name, mode, model
// POST {action: "turn", messages: [...], players: [...]}   one AI turn. messages, oldest first:
//      {from: "sm"|"player"|"ai"|"system", name, character, to: "label", kind: "msg"|"roll", text, roll: {label,total,detail}}
//   -> {public, sm: [..], private: [{to, text}], rolls: [..], asks: [{to, expr, why}], show, files: [..], mode, label}

require __DIR__ . '/config.php';
require __DIR__ . '/cerebrum.php';
require __DIR__ . '/dice.php';
require __DIR__ . '/engine.php';

function out($data, int $code = 200): void {
    http_response_code($code);
    header('Content-Type: application/json; charset=utf-8');
    header('Cache-Control: no-store');
    echo json_encode($data, JSON_UNESCAPED_UNICODE);
    exit;
}
function fail(string $msg, int $code = 400): void { out(['ok' => false, 'error' => $msg], $code); }

if (!in_array($_SERVER['REMOTE_ADDR'] ?? '', ['127.0.0.1', '::1', '::ffff:127.0.0.1'], true)) fail('Not here.', 403);
$hash = @file_get_contents(AISM_TABLE_TOKEN_HASH);
$tok = (string)($_SERVER['HTTP_X_IPRPS_TABLE_TOKEN'] ?? '');
if ($hash === false || trim($hash) === '' || $tok === '' || !hash_equals(trim($hash), hash('sha256', $tok))) fail('The IPRPS Table key does not match. Reinstall iprps-ai-session-master.', 403);
if ($_SERVER['REQUEST_METHOD'] !== 'POST') fail('Use POST.', 405);
$in = json_decode(file_get_contents('php://input'), true) ?: [];

try { $db = aism_db(); } catch (Throwable $e) { fail('The IPRPS database is not reachable (' . $e->getMessage() . ').', 503); }

$b = $db->query('SELECT * FROM aism_table WHERE id = 1')->fetch();
$run = null;
if ($b && $b['run_id']) { try { $run = aism_run($db, (int)$b['run_id']); } catch (AismError $e) { $run = null; } }

function run_status(PDO $db, ?array $run): array {
    if (!$run) return ['ok' => true, 'active' => false];
    $rows = aism_stack_rows($db, $run);
    $model = aism_model($db, $run);
    return ['ok' => true, 'active' => true, 'run' => ['id' => (int)$run['id'], 'name' => $run['name']], 'mode' => aism_mode($run, $rows),
            'mode_label' => AISM_MODES[aism_mode($run, $rows)], 'model' => $model, 'label' => model_label($db, (int)$run['user_id'], $model),
            'online' => is_claude($model), 'files' => count($rows)];
}

$action = (string)($in['action'] ?? '');
if ($action === 'status') out(run_status($db, $run));
if ($action !== 'turn') fail('Unknown action.', 404);
if (!$run) fail('No AI run is set for the IPRPS Table. Open the AI Session Master and choose “Run at the IPRPS Table”.', 409);

set_time_limit(0);
$uid = (int)$run['user_id'];
$model = aism_model($db, $run);
try {
    if (is_claude($model)) claude_key($db, $uid);
    elseif (ollama('/api/version') === null) fail('The local AI (Ollama) is not running. Choose a Claude model for this run, or start the IPRPS Oracle once.', 503);
} catch (LlmError $e) { fail($e->getMessage(), 503); }

// The conversation as the model reads it: its own messages as its turns, everything else labeled.
$local = !is_claude($model);
$max = $local ? AISM_HISTORY_LOCAL : AISM_HISTORY_CLAUDE;
$lines = [];
foreach (array_slice((array)($in['messages'] ?? []), -AISM_HISTORY_MSG) as $m) {
    $from = (string)($m['from'] ?? '');
    $text = mb_substr(trim((string)($m['text'] ?? '')), 0, 4000);
    if ($from === 'ai') { $lines[] = ['role' => 'assistant', 'content' => $text !== '' ? $text : '…']; continue; }
    $who = $from === 'sm' ? '[SM] Session Master' : ($from === 'system' ? '[Event]' : '[Player] ' . mb_substr((string)($m['name'] ?? 'Player'), 0, 40)
         . (!empty($m['character']) ? ' (' . mb_substr((string)$m['character'], 0, 48) . ')' : ''));
    $to = !empty($m['to']) && $m['to'] !== 'Everyone' ? ' → ' . mb_substr((string)$m['to'], 0, 60) : '';
    if (($m['kind'] ?? '') === 'roll' && !empty($m['roll'])) {
        $r = $m['roll'];
        $line = '[Roll] ' . mb_substr((string)($m['name'] ?? ''), 0, 40) . ': ' . mb_substr((string)($r['label'] ?? ''), 0, 80)
              . (isset($r['total']) && $r['total'] !== null ? " = {$r['total']}" : '') . ' (' . mb_substr((string)($r['detail'] ?? ''), 0, 200) . ')'
              . ($text !== '' ? " — $text" : '');
    } else $line = "$who$to: $text";
    $lines[] = ['role' => 'user', 'content' => $line];
}
// Keep the newest within the budget
$msgs = []; $len = 0;
foreach (array_reverse($lines) as $l) { $len += mb_strlen($l['content']); if ($len > $max && $msgs) break; $msgs[] = $l; }
$msgs = array_reverse($msgs);
if (!$msgs || end($msgs)['role'] !== 'user') $msgs[] = ['role' => 'user', 'content' => '[Event] The Session Master asks you to continue.'];

$players = array_map(fn($p) => ['name' => mb_substr((string)($p['name'] ?? ''), 0, 40), 'character' => mb_substr((string)($p['character'] ?? ''), 0, 48)],
                     array_slice((array)($in['players'] ?? []), 0, 40));
try {
    $res = aism_turn($db, $run, ['player' => null, 'players' => $players], $msgs);
} catch (LlmError | CerebrumError $e) { fail($e->getMessage(), 503); }

$mode = $res['info']['mode'];
$o = ['ok' => true, 'mode' => $mode, 'label' => model_label($db, $uid, $model), 'public' => '', 'sm' => $res['sm'], 'private' => [],
      'rolls' => $res['rolls'], 'asks' => [], 'show' => null, 'files' => array_map(fn($f) => $f['summary'], $res['files']), 'memory' => $res['memory'],
      'warnings' => $res['info']['warnings']];
if ($mode === 'autonomous') {
    $o['public'] = $res['text'];
    $o['private'] = $res['private'];
    $o['asks'] = $res['asks'];
    $o['show'] = $res['show'];
} else {
    // Assistant and Tool modes answer the Session Master only
    $t = $res['text'];
    foreach ($res['private'] as $p) $t .= "\n\n(for {$p['to']}) {$p['text']}";
    foreach ($res['asks'] as $a) $t .= "\n\n(suggested roll for {$a['to']}: {$a['expr']}" . ($a['why'] ? ", {$a['why']}" : '') . ')';
    if ($res['show']) $t .= "\n\n(text card) " . ($res['show']['title'] ? $res['show']['title'] . ': ' : '') . $res['show']['text'];
    array_unshift($o['sm'], trim($t));
}
$db->prepare('UPDATE aism_runs SET updated_at = NOW() WHERE id = ?')->execute([$run['id']]);
out($o);
