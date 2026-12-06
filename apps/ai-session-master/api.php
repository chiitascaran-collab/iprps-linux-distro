<?php
// SPDX-License-Identifier: GPL-2.0-only
// Copyright (C) 2026 Mythical Legends Publishing, LLC
// IPRPS AI Session Master - JSON API for its page. Every action needs the IPRPS Universal Login.
//
// GET  ?action=status                         models, Claude key, CEREBRUM counts, runs, campaigns, the run at the Table
// GET  ?action=files[&folder=F]               the CEREBRUM DATABASE (index)
// GET  ?action=file&id=N                      one file: text, digest
// POST ?action=file_save   {id | folder+name, content, name?}   create or change a file
// POST ?action=file_delete {id}
// POST ?action=file_rename {id, folder, name}
// POST ?action=sync        {overwrite, folders?}   download the CEREBRUM from the server (streams NDJSON)
// POST ?action=condense    {id, model}        make the digest the local model reads (streams NDJSON)
// POST ?action=digest_save {id, digest}       edit a digest by hand ("" removes it)
// GET  ?action=run&id=N                       a run: files, mode, what the model reads, solo messages, memory
// POST ?action=run_save    {id?, name, model, mode, venue, campaign_id, stack, player_name, notes}
// POST ?action=run_delete  {id}
// POST ?action=chat        {run, text, as: player|sm} | {run, roll: {expr, label}} | {run, begin: true}   (streams NDJSON)
// POST ?action=clear       {run}              start the solo story over (memory stays)
// POST ?action=memory_delete {id} | {run, all: true}
// POST ?action=table_bind  {run | null}       which run sits at the IPRPS Table
// POST ?action=set_model   {model}            the default model (shared with the IPRPS Oracle)

require __DIR__ . '/config.php';
require __DIR__ . '/cerebrum.php';
require __DIR__ . '/dice.php';
require __DIR__ . '/engine.php';
require getenv('AISM_AUTH_CHECK') ?: __DIR__ . '/../auth/auth-check.php';

$USER = ip_require_login_api();
$UID  = (int)$USER['id'];
$action = $_GET['action'] ?? '';
$in = [];
if ($_SERVER['REQUEST_METHOD'] === 'POST') {
    $raw = file_get_contents('php://input');
    if (strlen($raw) > 6 * 1024 * 1024) fail('That is too much at once.', 413);
    $in = json_decode($raw, true) ?: [];
}

function out($data, int $code = 200): void {
    http_response_code($code);
    header('Content-Type: application/json; charset=utf-8');
    header('Cache-Control: no-store');
    echo json_encode($data, JSON_UNESCAPED_UNICODE);
    exit;
}
function fail(string $msg, int $code = 400): void { out(['ok' => false, 'error' => $msg], $code); }
function post_only(): void { if ($_SERVER['REQUEST_METHOD'] !== 'POST') fail('Use POST.', 405); }
function stream_start(): callable {
    set_time_limit(0);
    ignore_user_abort(false);
    @ini_set('zlib.output_compression', '0');
    while (ob_get_level()) ob_end_flush();
    ob_implicit_flush(true);
    header('Content-Type: application/x-ndjson; charset=utf-8');
    header('Cache-Control: no-store');
    header('X-Accel-Buffering: no');
    return function (array $o) { echo json_encode($o, JSON_UNESCAPED_UNICODE), "\n"; flush(); };
}
function installed_local(): array {
    $t = ollama('/api/tags');
    return $t === null ? [] : array_values(array_map(fn($m) => $m['name'], $t['models'] ?? []));
}
function run_public(PDO $db, array $run): array {
    $rows = aism_stack_rows($db, $run);
    return ['id' => (int)$run['id'], 'name' => $run['name'], 'model' => $run['model'], 'mode' => $run['mode'], 'venue' => $run['venue'],
            'campaign_id' => $run['campaign_id'] ? (int)$run['campaign_id'] : null, 'stack' => $run['stack'],
            'player_name' => $run['player_name'], 'notes' => $run['notes'], 'effective_mode' => aism_mode($run, $rows),
            'files' => array_map('cb_public', $rows), 'updated' => $run['updated_at']];
}
function table_binding(PDO $db): ?array {
    $r = $db->query('SELECT * FROM aism_table WHERE id = 1')->fetch();
    return $r && $r['run_id'] ? ['run_id' => (int)$r['run_id'], 'user_id' => (int)$r['user_id']] : null;
}
function own_run(PDO $db, $id, int $uid): array {
    try { return aism_run($db, (int)$id, $uid); } catch (AismError $e) { fail($e->getMessage(), 404); }
}
function msg_public(array $r): array {
    return ['id' => (int)$r['id'], 'role' => $r['role'], 'speaker' => $r['speaker'], 'content' => $r['content'],
            'extra' => $r['extra'] && $r['extra'] !== 'consumed' ? json_decode($r['extra'], true) : null, 'ts' => $r['created_at']];
}

try {
    $db = aism_db();
} catch (Throwable $e) {
    fail('The IPRPS database is not reachable. Is MariaDB running? (' . $e->getMessage() . ')', 503);
}

try {
switch ($action) {

case 'status':
    $local = installed_local();
    $chosen = setting_get($db, $UID, 'oracle.model') ?: ORACLE_MODEL . ':latest';
    $st = $db->prepare('SELECT * FROM aism_runs WHERE user_id = ? ORDER BY updated_at DESC');
    $st->execute([$UID]);
    $runs = array_map(fn($r) => ['id' => (int)$r['id'], 'name' => $r['name'], 'venue' => $r['venue'], 'mode' => $r['mode'], 'updated' => $r['updated_at']], $st->fetchAll());
    $camps = [];
    try { $camps = $db->query("SELECT id, name, status FROM campaigns ORDER BY status = 'finished', name")->fetchAll(); } catch (Throwable $e) {}
    $folders = [];
    $counts = cb_counts($db);
    foreach (CEREBRUM_FOLDERS as $k => [$label, $what]) $folders[] = ['key' => $k, 'label' => $label, 'what' => $what, 'count' => $counts[$k]];
    $tb = table_binding($db);
    out(['ok' => true, 'user' => $USER['username'] ?? '', 'local_ok' => ollama('/api/version') !== null, 'local' => $local,
         'default_model' => ORACLE_MODEL . ':latest', 'chosen' => $chosen, 'claude' => claude_models($db, $UID),
         'claude_key' => vault_hint($db, $UID, 'anthropic'), 'folders' => $folders, 'synced' => (int)setting_get($db, 0, 'aism.synced', '0'),
         'sync_url' => CEREBRUM_SYNC_URL, 'runs' => $runs, 'campaigns' => $camps, 'modes' => AISM_MODES,
         'table' => $tb ? $tb + ['mine' => $tb['user_id'] === $UID] : null, 'cerebrum_dir' => CEREBRUM_DIR]);

case 'files':
    out(['ok' => true, 'files' => cb_list($db, isset($_GET['folder']) && $_GET['folder'] !== '' ? (string)$_GET['folder'] : null)]);

case 'file':
    $r = cb_row($db, (int)($_GET['id'] ?? 0));
    out(['ok' => true, 'file' => cb_public($r), 'content' => cb_text(cb_content($r)), 'digest' => $r['digest'], 'digest_by' => $r['digest_by']]);

case 'file_save':
    post_only();
    $content = (string)($in['content'] ?? '');
    if (!empty($in['id'])) {
        $r = cb_row($db, (int)$in['id']);
        if (isset($in['name']) && $in['name'] !== $r['name']) $r = cb_rename($db, (int)$r['id'], $r['folder'], (string)$in['name']);
        $id = cb_write($db, $r['folder'], $r['name'], $content, $r['folder'] === 'data' ? 'ai' : 'local');
    } else {
        $folder = cb_folder((string)($in['folder'] ?? ''));
        $name = cb_name($folder, (string)($in['name'] ?? ''));
        if (cb_row_by_name($db, $folder, $name) && empty($in['replace'])) out(['ok' => false, 'exists' => true, 'error' => "There is already a file named $name in " . CEREBRUM_FOLDERS[$folder][0] . '.'], 409);
        $id = cb_write($db, $folder, $name, $content, 'local');
    }
    out(['ok' => true, 'file' => cb_public(cb_row($db, $id))]);

case 'file_delete':
    post_only();
    $r = cb_delete($db, (int)($in['id'] ?? 0));
    out(['ok' => true, 'deleted' => $r['name']]);

case 'file_rename':
    post_only();
    $r = cb_rename($db, (int)($in['id'] ?? 0), (string)($in['folder'] ?? ''), (string)($in['name'] ?? ''));
    out(['ok' => true, 'file' => cb_public($r)]);

case 'digest_save':
    post_only();
    $r = cb_row($db, (int)($in['id'] ?? 0));
    $d = trim((string)($in['digest'] ?? ''));
    if ($d === '') $db->prepare('UPDATE aism_files SET digest = NULL, digest_sha = NULL, digest_by = NULL WHERE id = ?')->execute([$r['id']]);
    else $db->prepare('UPDATE aism_files SET digest = ?, digest_sha = ?, digest_by = ? WHERE id = ?')->execute([mb_substr($d, 0, 20000), $r['sha'], 'edited by hand', $r['id']]);
    out(['ok' => true, 'file' => cb_public(cb_row($db, (int)$r['id']))]);

case 'sync':
    post_only();
    $emit = stream_start();
    $only = isset($in['folders']) && is_array($in['folders']) ? array_values(array_intersect($in['folders'], CEREBRUM_SYNC_FOLDERS)) : null;
    try {
        $sum = cb_sync($db, fn($e) => $emit(['progress' => $e]), !empty($in['overwrite']), $only ?: null);
        $emit(['done' => true, 'summary' => $sum]);
    } catch (Throwable $e) { $emit(['error' => $e->getMessage()]); }
    exit;

case 'condense':
    post_only();
    $model = (string)($in['model'] ?? '');
    if ($model === '') fail('Choose the model that condenses the file.');
    if (is_claude($model)) claude_key($db, $UID);
    $emit = stream_start();
    try {
        $r = cb_condense($db, $UID, (int)($in['id'] ?? 0), $model, fn($m) => $emit(['progress' => $m]));
        $emit(['done' => true] + $r);
    } catch (Throwable $e) { $emit(['error' => $e->getMessage()]); }
    exit;

case 'run':
    $run = own_run($db, $_GET['id'] ?? 0, $UID);
    [$static, $dynamic, $info] = aism_system($db, $run, ['player' => $run['player_name'], 'players' => []]);
    $st = $db->prepare("SELECT * FROM aism_messages WHERE run_id = ? AND role IN ('user','assistant') AND (extra IS NULL OR extra <> 'consumed') ORDER BY id DESC LIMIT 300");
    $st->execute([(int)$run['id']]);
    $msgs = array_reverse(array_map('msg_public', $st->fetchAll()));
    $st = $db->prepare('SELECT id, text, created_at FROM aism_memory WHERE run_id = ? ORDER BY id');
    $st->execute([(int)$run['id']]);
    out(['ok' => true, 'run' => run_public($db, $run), 'info' => $info + ['label' => model_label($db, $UID, $info['model']),
         'chars' => mb_strlen($static) + mb_strlen($dynamic), 'tokens' => (int)ceil((mb_strlen($static) + mb_strlen($dynamic)) / 4)],
         'messages' => $msgs, 'memory' => $st->fetchAll(), 'at_table' => (table_binding($db)['run_id'] ?? 0) === (int)$run['id']]);

case 'run_save':
    post_only();
    $name = trim((string)($in['name'] ?? ''));
    if ($name === '') fail('Name the run (for example: Maple Heights solo, or Friday table).');
    $mode = in_array($in['mode'] ?? 'auto', ['auto', 'assistant', 'tool', 'autonomous'], true) ? $in['mode'] : 'auto';
    $venue = ($in['venue'] ?? 'solo') === 'table' ? 'table' : 'solo';
    $stack = array_values(array_unique(array_filter(array_map('intval', (array)($in['stack'] ?? [])))));
    if ($stack) {
        $q = $db->prepare('SELECT id FROM aism_files WHERE id IN (' . implode(',', array_fill(0, count($stack), '?')) . ')');
        $q->execute($stack);
        $ok = array_map('intval', array_column($q->fetchAll(), 'id'));
        $stack = array_values(array_filter($stack, fn($x) => in_array($x, $ok, true)));
    }
    $model = trim((string)($in['model'] ?? '')) ?: null;
    $camp = (int)($in['campaign_id'] ?? 0) ?: null;
    $vals = [mb_substr($name, 0, 160), $model, $mode, $venue, $camp, json_encode($stack), mb_substr(trim((string)($in['player_name'] ?? '')), 0, 80) ?: null, trim((string)($in['notes'] ?? '')) ?: null];
    if (!empty($in['id'])) {
        own_run($db, $in['id'], $UID);
        $db->prepare('UPDATE aism_runs SET name = ?, model = ?, mode = ?, venue = ?, campaign_id = ?, stack = ?, player_name = ?, notes = ? WHERE id = ? AND user_id = ?')
           ->execute([...$vals, (int)$in['id'], $UID]);
        $id = (int)$in['id'];
        if ($venue === 'solo') $db->prepare('UPDATE aism_table SET run_id = NULL WHERE id = 1 AND run_id = ?')->execute([$id]);
    } else {
        $db->prepare('INSERT INTO aism_runs (user_id, name, model, mode, venue, campaign_id, stack, player_name, notes) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)')
           ->execute([$UID, ...$vals]);
        $id = (int)$db->lastInsertId();
    }
    out(['ok' => true, 'run' => run_public($db, aism_run($db, $id, $UID))]);

case 'run_delete':
    post_only();
    $run = own_run($db, $in['id'] ?? 0, $UID);
    foreach (['aism_messages', 'aism_memory'] as $t) $db->prepare("DELETE FROM $t WHERE run_id = ?")->execute([$run['id']]);
    $db->prepare('DELETE FROM aism_runs WHERE id = ?')->execute([$run['id']]);
    $db->prepare('UPDATE aism_table SET run_id = NULL WHERE id = 1 AND run_id = ?')->execute([$run['id']]);
    out(['ok' => true]);

case 'chat':
    post_only();
    $run = own_run($db, $in['run'] ?? 0, $UID);
    $model = aism_model($db, $run);
    if (is_claude($model)) claude_key($db, $UID);                      // fail now, not halfway
    elseif (!in_array($model, installed_local(), true) && !in_array($model . ':latest', installed_local(), true))
        fail(ollama('/api/version') === null ? 'The local AI (Ollama) is not running. Open the IPRPS Oracle once, or choose a Claude model.' : "The local model $model is not installed. Choose another model.", 503);
    $player = $run['player_name'] ?: 'Player';
    $speaker = ($in['as'] ?? 'player') === 'sm' ? 'SM' : $player;
    $extra = null;
    if (!empty($in['roll'])) {
        try { $r = aism_roll((string)($in['roll']['expr'] ?? '')); } catch (InvalidArgumentException $e) { fail($e->getMessage()); }
        $label = mb_substr(trim((string)($in['roll']['label'] ?? '')), 0, 80);
        $text = "🎲 " . ($label ? "$label: " : '') . "{$r['expr']} = {$r['total']}  ({$r['detail']})";
        $speaker = "Roll · $player";
        $extra = json_encode(['roll' => ['label' => $label ?: $r['expr'], 'expr' => $r['expr'], 'total' => $r['total'], 'detail' => $r['detail'], 'by' => $player]]);
    } elseif (!empty($in['begin'])) {
        $text = aism_mode($run, aism_stack_rows($db, $run)) === 'autonomous' ? 'Begin the session. Set the opening scene.' : 'Introduce yourself briefly and say what you can do with the files loaded.';
        $speaker = 'SM';
    } else {
        $text = trim((string)($in['text'] ?? ''));
        if ($text === '') fail('Type something first.');
        $text = mb_substr($text, 0, 8000);
    }
    $db->prepare("INSERT INTO aism_messages (run_id, role, speaker, content, extra) VALUES (?, 'user', ?, ?, ?)")->execute([$run['id'], $speaker, $text, $extra]);
    $askId = (int)$db->lastInsertId();
    $userMsg = msg_public(['id' => $askId, 'role' => 'user', 'speaker' => $speaker, 'content' => $text, 'extra' => $extra, 'created_at' => date('Y-m-d H:i:s')]);

    $emit = stream_start();
    $emit(['start' => true, 'user' => $userMsg, 'label' => model_label($db, $UID, $model), 'online' => is_claude($model)]);
    try {
        $local = !is_claude($model);
        $res = aism_turn($db, $run, ['player' => $player, 'players' => []], aism_solo_messages($db, $run, $local),
                         function (string $ev, array $d) use ($emit) { $emit(['ev' => $ev] + $d); });
        $extra = ['rolls' => $res['rolls'], 'asks' => $res['asks'], 'files' => array_map(fn($f) => ['ok' => $f['ok'], 'summary' => $f['summary']], $res['files']),
                  'memory' => $res['memory'], 'show' => $res['show'], 'private' => $res['private'], 'sm' => $res['sm'], 'parts' => $res['parts']];
        $text = $res['text'];
        foreach ($res['private'] as $p) $text .= "\n\n*(to {$p['to']})* {$p['text']}";
        foreach ($res['sm'] as $s) $text .= "\n\n*(note)* $s";
        if ($res['show']) $text .= "\n\n**" . ($res['show']['title'] ?: 'Card') . "**\n" . $res['show']['text'];
        $db->prepare("INSERT INTO aism_messages (run_id, role, speaker, content, extra) VALUES (?, 'assistant', 'AI Session Master', ?, ?)")
           ->execute([$run['id'], $text === '' ? '…' : $text, json_encode($extra, JSON_UNESCAPED_UNICODE)]);
        $mid = (int)$db->lastInsertId();
        $db->prepare('UPDATE aism_runs SET updated_at = NOW() WHERE id = ?')->execute([$run['id']]);
        $emit(['done' => true, 'message' => ['id' => $mid, 'role' => 'assistant', 'speaker' => 'AI Session Master', 'content' => $text, 'extra' => $extra],
               'warnings' => $res['info']['warnings'], 'mode' => $res['info']['mode']]);
    } catch (Throwable $e) {
        // A message that got no answer leaves the history, so it isn't sent twice (a roll stays: it happened)
        if (empty($in['roll'])) $db->prepare('DELETE FROM aism_messages WHERE id = ?')->execute([$askId]);
        $emit(['error' => $e->getMessage(), 'removed' => empty($in['roll']) ? $askId : null]);
    }
    exit;

case 'clear':
    post_only();
    $run = own_run($db, $in['run'] ?? 0, $UID);
    $db->prepare('DELETE FROM aism_messages WHERE run_id = ?')->execute([$run['id']]);
    out(['ok' => true]);

case 'memory_delete':
    post_only();
    if (!empty($in['all'])) {
        $run = own_run($db, $in['run'] ?? 0, $UID);
        $db->prepare('DELETE FROM aism_memory WHERE run_id = ?')->execute([$run['id']]);
    } else {
        $db->prepare('DELETE m FROM aism_memory m JOIN aism_runs r ON r.id = m.run_id WHERE m.id = ? AND r.user_id = ?')->execute([(int)($in['id'] ?? 0), $UID]);
    }
    out(['ok' => true]);

case 'table_bind':
    post_only();
    if (empty($in['run'])) {
        $db->exec('REPLACE INTO aism_table (id, run_id, user_id) VALUES (1, NULL, NULL)');
        out(['ok' => true, 'table' => null]);
    }
    $run = own_run($db, $in['run'], $UID);
    if ($run['venue'] !== 'table') $db->prepare("UPDATE aism_runs SET venue = 'table' WHERE id = ?")->execute([$run['id']]);
    $db->prepare('REPLACE INTO aism_table (id, run_id, user_id) VALUES (1, ?, ?)')->execute([$run['id'], $UID]);
    out(['ok' => true, 'table' => ['run_id' => (int)$run['id'], 'user_id' => $UID, 'mine' => true]]);

case 'set_model':
    post_only();
    $m = trim((string)($in['model'] ?? ''));
    if ($m === '') fail('Choose a model.');
    setting_set($db, $UID, 'oracle.model', $m);
    out(['ok' => true]);

default:
    fail('Unknown action.', 404);
}
} catch (CerebrumError | AismError $e) { fail($e->getMessage()); }
  catch (LlmError $e) { fail($e->getMessage(), 503); }
