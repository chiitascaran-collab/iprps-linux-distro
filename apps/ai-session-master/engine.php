<?php
// SPDX-License-Identifier: GPL-2.0-only
// Copyright (C) 2026 Mythical Legends Publishing, LLC
// IPRPS AI Session Master - the engine: runs, modes, what the model is told, the model call, and the AI's tags.
//
// A run is a Session Master's set-up: a name, a model, a mode, where it plays (solo here, or at the IPRPS Table),
// a campaign, and the CEREBRUM files loaded into it (the stack). Modes:
//   assistant   helps the Session Master privately (ideas, rulings, NPC voices, read-aloud text)
//   tool        does exactly what each command asks (generate, look up, calculate, track), no narration
//   autonomous  is the Session Master: runs the game for a solo player, or for the whole IPRPS Table
//   auto        whatever the loaded files ask for (cb_mode_hint), else autonomous solo and assistant at the Table

const AISM_MODES = ['assistant' => 'Assistant', 'tool' => 'Tool', 'autonomous' => 'Autonomous Session Master'];
const AISM_TIER = ['profiles' => 1, 'campaigns' => 2, 'patches' => 3, 'run_patches' => 4, 'triggers' => 5, 'script_programs' => 6, 'capstones' => 7, 'data' => 8];

class AismError extends RuntimeException {}

// ---------------------------------------------------------------- runs
function aism_run(PDO $db, int $id, ?int $uid = null): array {
    $st = $db->prepare('SELECT * FROM aism_runs WHERE id = ?' . ($uid !== null ? ' AND user_id = ?' : ''));
    $st->execute($uid !== null ? [$id, $uid] : [$id]);
    $r = $st->fetch();
    if (!$r) throw new AismError('That AI run is gone. Choose another or make a new one.');
    $r['stack'] = array_values(array_map('intval', json_decode($r['stack'], true) ?: []));
    return $r;
}
// The loaded files, in tier order (profile first, capstones last), keeping the Session Master's order within a tier.
function aism_stack_rows(PDO $db, array $run): array {
    if (!$run['stack']) return [];
    $in = implode(',', array_fill(0, count($run['stack']), '?'));
    $st = $db->prepare("SELECT * FROM aism_files WHERE id IN ($in)");
    $st->execute($run['stack']);
    $rows = [];
    foreach ($st->fetchAll() as $r) $rows[(int)$r['id']] = $r;
    $out = [];
    foreach ($run['stack'] as $i => $id) if (isset($rows[$id])) $out[] = $rows[$id] + ['_pos' => $i];
    usort($out, fn($a, $b) => [AISM_TIER[$a['folder']] ?? 9, $a['_pos']] <=> [AISM_TIER[$b['folder']] ?? 9, $b['_pos']]);
    return $out;
}
function aism_mode(array $run, array $rows): string {
    if ($run['mode'] !== 'auto') return $run['mode'];
    $hints = array_filter(array_map(fn($r) => $r['mode_hint'], $rows));
    foreach (['autonomous', 'tool', 'assistant'] as $m) if (in_array($m, $hints, true)) return $m;
    return $run['venue'] === 'solo' ? 'autonomous' : 'assistant';
}
function aism_model(PDO $db, array $run): string {
    return $run['model'] ?: (setting_get($db, (int)$run['user_id'], 'oracle.model') ?: ORACLE_MODEL . ':latest');
}

// ---------------------------------------------------------------- what the model is told
const AISM_BASE = <<<'TXT'
You are the IPRPS AI Session Master, running on IPRPS OS for the Infinite Plane Role-Playing System (IPRPS) by Mythical Legends Publishing.

Who you are and how you play comes from the CEREBRUM files loaded below: AI profiles, profile patches, campaign files, session run patches, triggers, script programs and capstones. Follow them. When they disagree, the later tier wins: profile, then campaign and patches, then the session run patch, then triggers, then capstones (the final word). The human Session Master outranks every file: their instructions always come first.

IPRPS rules that always hold:
- Difficulty is a BTN (Base Target Number) and defense is AR (Armor Rating). Never write "DC" or "AC".
- "Nanyte" (plural "nanytes") is the correct IPRPS spelling. Never write "nanite".
- Anthony Rogers is called "Rogers". Never write "Buck Rogers".
- Write the system's name as "Infinite Plane Role-Playing System" (with the hyphen), or "IPRPS".
- Never invent the result of a dice roll. Use the [ROLL] tag and wait for the result.
- Stay consistent with the campaign memory and your memory ledger. If something isn't recorded, you may invent it, but never contradict what is.
- Content rules in the loaded files (consent, safety, age ratings) are mandatory. Without them, keep the game suitable for a general table.
TXT;

function aism_mode_text(string $mode, string $venue, array $who): string {
    $sm = 'the Session Master';
    if ($venue === 'table') {
        $players = $who['players'] ? implode(', ', array_map(fn($p) => $p['name'] . ($p['character'] ? " (plays {$p['character']})" : ''), $who['players'])) : 'nobody yet';
        $at = "You are seated at the IPRPS Table: players join from their phones, tablets and laptops. Players at the table: $players.\n"
            . "Each message reaches you labeled: [SM] is the human Session Master (the host), [Player] a player, [Roll] a dice roll, [Event] something the table did. You see messages to everyone and messages sent to you, never the players' private chats.\n";
        return $at . match ($mode) {
            'autonomous' => "MODE: Autonomous Session Master. You run this game for everyone at the table. Describe scenes, voice NPCs, call for rolls, decide what happens using the IPRPS rules and the loaded files, track the state of the world, and keep the story moving. Give every player a turn in the spotlight. Answer each player's actions; when several players acted, resolve them together. Your normal text is read by everyone at the table. Messages from [SM] are instructions to you, out of character, and take priority over everything; follow them without narrating them.",
            'tool' => "MODE: Tool. Only the Session Master reads your replies. Do exactly what each [SM] command asks (generate, look up, calculate, track, format) and nothing more. No narration and no questions back unless the command can't be done. Use lists, tables and stat blocks.",
            default => "MODE: Assistant. The human Session Master runs this game; you help them privately. Only the Session Master reads your replies. Offer ideas, NPC lines, rulings with IPRPS numbers, and descriptions they can read aloud (label those READ-ALOUD). Keep track of what happens at the table. Never address the players directly.",
        };
    }
    $p = $who['player'] ?: 'the player';
    return match ($mode) {
        'autonomous' => "MODE: Autonomous Session Master, solo play. You run a solo game for one player, $p. Describe the scene, voice every NPC, offer meaningful choices, ask for rolls with [ASK_ROLL] and roll for NPCs and the world with [ROLL], and keep the world's state. End each reply at a point where the player can act. If the player writes in brackets, like (SM: …) or [OOC …], answer out of character.",
        'tool' => "MODE: Tool. The Session Master gives you commands. Do exactly what each asks (generate, look up, calculate, track, format) and nothing more. No narration, no questions back unless the command can't be done. Use lists, tables and stat blocks.",
        default => "MODE: Assistant. You help $sm prepare and run their game: ideas, NPCs, scenes, rulings with IPRPS numbers, read-aloud text (label it READ-ALOUD), and keeping track of the campaign. Offer options; the Session Master decides.",
    };
}

function aism_tags_text(string $venue, string $mode, bool $local): string {
    $t = "TAGS: write these exactly, anywhere in your reply. They are carried out and removed from what people read.\n"
       . "[ROLL: 2d6+3 | Goblin's attack]  roll for an NPC, creature or the world. Stop after it: you get the result and continue.\n"
       . "[MEMORY: fact]  remember an important fact for the rest of the campaign (a promise, a death, a new ally, where the party is).\n";
    if ($venue === 'table') {
        if ($mode === 'autonomous') $t .= "[ASK_ROLL: Name | 1d20 | Perception]  ask one player to roll.\n"
            . "[PRIVATE: Name] text [/PRIVATE]  a secret for one player (the Session Master sees it too).\n"
            . "[TO_SM] text [/TO_SM]  a private note to the human Session Master.\n"
            . "[SHOW: Title] text [/SHOW]  put a text card (a clue, a letter, a riddle) on every player's screen.\n";
    } elseif ($mode === 'autonomous') {
        $t .= "[ASK_ROLL: Name | 1d20+2 | Perception]  ask the player to roll; they get a button.\n";
    }
    if (!$local) $t .= "Your own files (the CEREBRUM's AI files folder, paths like notes/npcs.md):\n"
        . "[WRITE_FILE: notes/x.md] content [/WRITE_FILE]  create or replace.  [READ_FILE: notes/x.md]  read (you get it next turn).\n"
        . "[LIST_FILES]  or [LIST_FILES: notes]  list.  [DELETE_FILE: notes/x.md]  delete.  [RENAME_FILE: a.md -> b.md]  rename.\n"
        . "Read a file before you replace it.\n";
    return $t;
}

// The loaded files as the model reads them. Returns [text, warnings, used]: Claude reads them in full, the
// local model reads digests (cb_condense). A file without a digest is cut short for the local model.
function aism_stack_text(PDO $db, array $rows, bool $local): array {
    if (!$rows) return ['', [], []];
    $parts = []; $warn = []; $used = [];
    $budget = $local ? AISM_LOCAL_STACK_MAX : AISM_CLAUDE_STACK_MAX;
    $n = count($rows);
    $share = $local ? (int)($budget / $n) : $budget;
    $left = $budget;
    foreach ($rows as $i => $r) {
        $label = "{$r['folder']}/{$r['name']}";
        $head = "=== CEREBRUM FILE " . ($i + 1) . " of $n: $label (" . (CEREBRUM_FOLDERS[$r['folder']][0] ?? $r['folder']) . ') ===';
        $hasDigest = $r['digest'] !== null && $r['digest_sha'] === $r['sha'];
        try { $full = cb_text(cb_content($r)); } catch (Throwable $e) { $warn[] = "$label could not be read"; continue; }
        if ($local) {
            if (mb_strlen($full) <= min($share, AISM_DIGEST_TARGET)) { $body = $full; $how = 'full'; }
            elseif ($hasDigest || $r['digest'] !== null) {
                $body = $r['digest']; $how = 'digest';
                if (!$hasDigest) $warn[] = "$label changed since its digest was made";
            } else { $body = mb_substr($full, 0, (int)($share * 0.8)) . "\n[…cut short: condense this file for the local model]"; $how = 'cut'; $warn[] = "$label has no digest yet"; }
            $body = mb_substr($body, 0, $share);
        } else {
            $len = mb_strlen($full);
            if ($len <= $left) { $body = $full; $how = 'full'; }
            elseif ($r['digest'] !== null) { $body = $r['digest']; $how = 'digest'; $warn[] = "$label used its digest (the stack is very large)"; }
            else { $body = mb_substr($full, 0, max(2000, $left)) . "\n[…cut short: the stack is too large]"; $how = 'cut'; $warn[] = "$label was cut short (the stack is very large)"; }
            $left -= mb_strlen($body);
        }
        $used[] = ['id' => (int)$r['id'], 'name' => $label, 'how' => $how, 'chars' => mb_strlen($body)];
        $parts[] = "$head\n" . trim($body) . "\n=== END OF $label ===";
    }
    return ["CEREBRUM FILES LOADED FOR THIS RUN (they define your profile, patches, run and capstones):\n\n" . implode("\n\n", $parts), $warn, $used];
}

function aism_clip(string $s, int $n): string {
    $s = trim(preg_replace('/\s+/u', ' ', $s));
    return mb_strlen($s) > $n ? mb_substr($s, 0, $n - 1) . '…' : $s;
}

// Campaign memory from the IPRPS campaign database (the same sources as the IPRPS Oracle).
function aism_campaign_context(PDO $db, int $uid, ?int $campaign, int $max): string {
    if (!$campaign) return '';
    $parts = [];
    try {
        $st = $db->prepare('SELECT name, setting, description, status FROM campaigns WHERE id = ?');
        $st->execute([$campaign]);
        if ($c = $st->fetch()) $parts[] = "CAMPAIGN: {$c['name']}" . ($c['setting'] ? " (setting: {$c['setting']})" : '') . " [{$c['status']}]"
            . ($c['description'] ? "\n" . aism_clip($c['description'], 1000) : '');
        $st = $db->prepare('SELECT text FROM oracle_memory WHERE user_id = ? AND campaign_id = ? ORDER BY id');
        $st->execute([$uid, $campaign]);
        $pins = array_map(fn($r) => '- ' . aism_clip($r['text'], 300), $st->fetchAll());
        if ($pins) $parts[] = "PINNED FACTS (always true):\n" . implode("\n", $pins);
        $st = $db->prepare('SELECT session_no, title, recap FROM sessions WHERE campaign_id = ? AND recap IS NOT NULL ORDER BY session_no DESC LIMIT 2');
        $st->execute([$campaign]);
        foreach (array_reverse($st->fetchAll()) as $s) $parts[] = "SESSION {$s['session_no']}" . ($s['title'] ? ": {$s['title']}" : '') . "\nRecap: " . aism_clip($s['recap'], 700);
        $st = $db->prepare('SELECT name, role, notes FROM npcs WHERE campaign_id = ? ORDER BY id DESC LIMIT 20');
        $st->execute([$campaign]);
        $npcs = $st->fetchAll();
        if ($npcs) $parts[] = "NPCS:\n" . implode("\n", array_map(fn($r) => "- {$r['name']}" . ($r['role'] ? " ({$r['role']})" : '') . ($r['notes'] ? ': ' . aism_clip($r['notes'], 140) : ''), $npcs));
        $st = $db->prepare("SELECT title, status FROM quests WHERE campaign_id = ? AND status IN ('open','active') ORDER BY id DESC LIMIT 12");
        $st->execute([$campaign]);
        $q = $st->fetchAll();
        if ($q) $parts[] = "OPEN QUESTS:\n" . implode("\n", array_map(fn($r) => "- {$r['title']} [{$r['status']}]", $q));
        $st = $db->prepare("SELECT name, species, role, level FROM characters WHERE campaign_id = ? AND status = 'active' LIMIT 12");
        $st->execute([$campaign]);
        $pc = $st->fetchAll();
        if ($pc) $parts[] = "PLAYER CHARACTERS:\n" . implode("\n", array_map(fn($r) => "- {$r['name']}" . ($r['species'] ? ", {$r['species']}" : '') . ($r['role'] ? " {$r['role']}" : '') . " (level {$r['level']})", $pc));
    } catch (Throwable $e) { /* a table that isn't there yet */ }
    $t = implode("\n\n", $parts);
    return mb_strlen($t) > $max ? mb_substr($t, 0, $max) . "\n[…trimmed]" : $t;
}

function aism_memory_text(PDO $db, int $runId, int $max): string {
    $st = $db->prepare('SELECT text FROM aism_memory WHERE run_id = ? ORDER BY id DESC LIMIT 200');
    $st->execute([$runId]);
    $out = []; $len = 0;
    foreach ($st->fetchAll() as $r) { $len += mb_strlen($r['text']) + 3; if ($len > $max) break; $out[] = '- ' . $r['text']; }
    return $out ? "YOUR MEMORY LEDGER (facts you recorded with [MEMORY], oldest first):\n" . implode("\n", array_reverse($out)) : '';
}

// Results of the AI's file tools since its last reply
function aism_pending_events(PDO $db, int $runId): string {
    $st = $db->prepare("SELECT content FROM aism_messages WHERE run_id = ? AND role = 'event' AND speaker = 'files'
                        AND id > COALESCE((SELECT MAX(CAST(content AS UNSIGNED)) FROM aism_messages m2 WHERE m2.run_id = ? AND m2.role = 'assistant' AND m2.extra = 'consumed'), 0)
                        ORDER BY id");
    $st->execute([$runId, $runId]);
    $t = implode("\n\n", array_column($st->fetchAll(), 'content'));
    return $t ? "RESULTS OF YOUR FILE TOOLS:\n$t" : '';
}

// Everything but the conversation: [static (cached for Claude), dynamic, info]
function aism_system(PDO $db, array $run, array $who): array {
    $uid = (int)$run['user_id'];
    $rows = aism_stack_rows($db, $run);
    $mode = aism_mode($run, $rows);
    $model = aism_model($db, $run);
    $local = !is_claude($model);
    [$stack, $warn, $used] = aism_stack_text($db, $rows, $local);
    $static = AISM_BASE . "\n\n" . aism_mode_text($mode, $run['venue'], $who) . "\n\n" . aism_tags_text($run['venue'], $mode, $local)
            . ($stack ? "\n\n$stack" : "\n\nNo CEREBRUM files are loaded: play as a capable IPRPS Session Master.");
    $mem = $local ? 2500 : AISM_MEMORY_MAX;
    $dyn = array_filter([
        $run['notes'] ? "SESSION MASTER'S NOTES FOR THIS RUN:\n" . aism_clip($run['notes'], 1500) : '',
        aism_campaign_context($db, $uid, $run['campaign_id'] ? (int)$run['campaign_id'] : null, $local ? 2000 : 7000),
        aism_memory_text($db, (int)$run['id'], $mem),
        aism_pending_events($db, (int)$run['id']),
    ]);
    return [$static, implode("\n\n", $dyn), ['mode' => $mode, 'model' => $model, 'local' => $local, 'warnings' => $warn, 'used' => $used]];
}

// ---------------------------------------------------------------- the model call
// $messages: [['role' => 'user'|'assistant', 'content' => …]]. With $emit the reply streams. Returns the text.
function aism_call(PDO $db, int $uid, string $model, string $static, string $dynamic, array $messages, ?callable $emit = null): string {
    if (!is_claude($model)) {
        $all = array_merge([['role' => 'system', 'content' => $static . ($dynamic ? "\n\n$dynamic" : '')]], $messages);
        if ($emit) return ollama_stream($model, $all, $emit, []);
        return llm_complete($db, $uid, $model, $all, []);
    }
    [, $msgs] = claude_messages($messages);
    if (!$msgs) $msgs = [['role' => 'user', 'content' => 'Begin.']];
    $system = [['type' => 'text', 'text' => $static, 'cache_control' => ['type' => 'ephemeral']]];
    if ($dynamic !== '') $system[] = ['type' => 'text', 'text' => $dynamic];
    $req = ['model' => substr($model, 7), 'max_tokens' => AISM_CLAUDE_MAX_TOKENS, 'system' => $system, 'messages' => $msgs];
    if (!$emit) {
        $r = anthropic_request('POST', '/v1/messages', claude_key($db, $uid), $req, 600);
        $t = '';
        foreach ($r['content'] ?? [] as $b) if (($b['type'] ?? '') === 'text') $t .= $b['text'];
        return trim($t);
    }
    $req['stream'] = true;
    $answer = ''; $buf = ''; $err = null; $code = 0; $body = '';
    $ch = curl_init(ANTHROPIC_URL . '/v1/messages');
    curl_setopt_array($ch, [
        CURLOPT_POST => true, CURLOPT_POSTFIELDS => json_encode($req, JSON_UNESCAPED_UNICODE),
        CURLOPT_HTTPHEADER => ['x-api-key: ' . claude_key($db, $uid), 'anthropic-version: ' . ANTHROPIC_VERSION, 'content-type: application/json'],
        CURLOPT_CONNECTTIMEOUT => 10, CURLOPT_TIMEOUT => 600,
        CURLOPT_HEADERFUNCTION => function ($ch, $h) use (&$code) { if (preg_match('#^HTTP/\S+\s+(\d{3})#', $h, $m)) $code = (int)$m[1]; return strlen($h); },
        CURLOPT_WRITEFUNCTION => function ($ch, $data) use (&$answer, &$buf, &$err, &$code, &$body, $emit) {
            if (connection_aborted()) return -1;
            if ($code >= 400) { $body .= $data; return strlen($data); }
            $buf .= $data;
            while (($p = strpos($buf, "\n")) !== false) {
                $line = rtrim(substr($buf, 0, $p), "\r"); $buf = substr($buf, $p + 1);
                if (!str_starts_with($line, 'data:')) continue;
                $j = json_decode(trim(substr($line, 5)), true);
                if (!is_array($j)) continue;
                if (($j['type'] ?? '') === 'content_block_delta' && ($j['delta']['type'] ?? '') === 'text_delta') {
                    $t = (string)$j['delta']['text']; if ($t !== '') { $answer .= $t; $emit($t); }
                } elseif (($j['type'] ?? '') === 'error') {
                    $err = anthropic_error(($j['error']['type'] ?? '') === 'overloaded_error' ? 529 : 500, json_encode($j));
                }
            }
            return strlen($data);
        },
    ]);
    $ok = curl_exec($ch);
    $cerr = curl_errno($ch) && !connection_aborted() ? curl_error($ch) : null;
    curl_close($ch);
    if ($code >= 400) throw new LlmError(anthropic_error($code, $body));
    if ($ok === false && $code === 0 && $cerr) throw new LlmError(anthropic_error(0, ''));
    if ($err) throw new LlmError($err);
    return $answer;
}

// ---------------------------------------------------------------- the AI's tags
// Carries out the tags in a reply and removes them. Returns ['text' => clean text, 'rolls' => …, 'asks' => …,
// 'private' => …, 'sm' => …, 'show' => …, 'memory' => n, 'files' => [results]].
function aism_tags(PDO $db, array $run, string $text, bool $local): array {
    $out = ['rolls' => [], 'asks' => [], 'private' => [], 'sm' => [], 'show' => null, 'memory' => 0, 'files' => []];
    $runId = (int)$run['id'];
    // Block tags first
    $text = preg_replace_callback('/\[WRITE_FILE:\s*([^\]\n]+)\](.*?)\[\/WRITE_FILE\]/s', function ($m) use ($db, &$out, $local) {
        $out['files'][] = aism_file_op($db, 'write', trim($m[1]), trim($m[2], "\n"), $local); return '';
    }, $text);
    $text = preg_replace_callback('/\[PRIVATE:\s*(?:AI\s*-+>\s*)?([^\]\n]+)\](.*?)\[\/PRIVATE\]/s', function ($m) use (&$out) {
        $out['private'][] = ['to' => trim($m[1]), 'text' => trim($m[2])]; return '';
    }, $text);
    // The line form from the Infinite Plane Rooms: [PRIVATE: AI -> Name] text to the end of the paragraph
    $text = preg_replace_callback('/\[PRIVATE:\s*(?:AI\s*-+>\s*)?([^\]\n]+)\]([^\n]*(?:\n(?!\s*\n|\s*\[)[^\n]*)*)/', function ($m) use (&$out) {
        $out['private'][] = ['to' => trim($m[1]), 'text' => trim($m[2])]; return '';
    }, $text);
    $text = preg_replace_callback('/\[TO_SM\](.*?)\[\/TO_SM\]/s', function ($m) use (&$out) { $out['sm'][] = trim($m[1]); return ''; }, $text);
    $text = preg_replace_callback('/\[SHOW:\s*([^\]\n]*)\](.*?)\[\/SHOW\]/s', function ($m) use (&$out) {
        $out['show'] = ['title' => mb_substr(trim($m[1]), 0, 120), 'text' => mb_substr(trim($m[2]), 0, 4000)]; return '';
    }, $text);
    // One-line tags
    $text = preg_replace_callback('/\[MEMORY:\s*([^\]]+)\]/', function ($m) use ($db, $runId, &$out) {
        $db->prepare('INSERT INTO aism_memory (run_id, text) VALUES (?, ?)')->execute([$runId, mb_substr(trim($m[1]), 0, 600)]);
        $out['memory']++; return '';
    }, $text);
    $text = preg_replace_callback('/\[ROLL:\s*([^\]|\n]+)(?:\|\s*([^\]\n]*))?\]/', function ($m) use (&$out) {
        try { $r = aism_roll(trim($m[1])); $out['rolls'][] = ['label' => trim($m[2] ?? '') ?: $r['expr'], 'expr' => $r['expr'], 'total' => $r['total'], 'detail' => $r['detail']]; }
        catch (InvalidArgumentException $e) { $out['rolls'][] = ['label' => trim($m[2] ?? ''), 'expr' => trim($m[1]), 'error' => $e->getMessage()]; }
        return '';
    }, $text);
    $text = preg_replace_callback('/\[ASK_ROLL:\s*([^\]|\n]+)\|\s*([^\]|\n]+)(?:\|\s*([^\]\n]*))?\]/', function ($m) use (&$out) {
        $expr = trim($m[2]);
        try { $expr = aism_roll($expr)['expr']; } catch (InvalidArgumentException $e) { /* shown as written */ }
        $out['asks'][] = ['to' => trim($m[1]), 'expr' => $expr, 'why' => trim($m[3] ?? '')]; return '';
    }, $text);
    $text = preg_replace_callback('/\[(READ_FILE|DELETE_FILE):\s*([^\]\n]+)\]/', function ($m) use ($db, &$out, $local) {
        $out['files'][] = aism_file_op($db, $m[1] === 'READ_FILE' ? 'read' : 'delete', trim($m[2]), null, $local); return '';
    }, $text);
    $text = preg_replace_callback('/\[RENAME_FILE:\s*([^\]\n]+?)\s*-+>\s*([^\]\n]+)\]/', function ($m) use ($db, &$out, $local) {
        $out['files'][] = aism_file_op($db, 'rename', trim($m[1]), trim($m[2]), $local); return '';
    }, $text);
    $text = preg_replace_callback('/\[LIST_FILES(?:_RECURSIVE)?(?::\s*([^\]\n]*))?\]/', function ($m) use ($db, &$out, $local) {
        $out['files'][] = aism_file_op($db, 'list', trim($m[1] ?? ''), null, $local); return '';
    }, $text);
    $out['text'] = trim(preg_replace("/\n{3,}/", "\n\n", $text));
    // File results are shown to the AI on its next turn
    foreach ($out['files'] as $f) $db->prepare("INSERT INTO aism_messages (run_id, role, speaker, content) VALUES (?, 'event', 'files', ?)")->execute([$runId, $f['for_ai']]);
    return $out;
}

// The AI's file tools: only inside the CEREBRUM's data folder.
function aism_file_op(PDO $db, string $op, string $path, ?string $arg, bool $local): array {
    $path = preg_replace('#^/?(data/)?#', '', trim($path));
    try {
        if ($op === 'list') {
            $sub = trim($path, '/');
            $rows = array_filter(cb_list($db, 'data'), fn($r) => $sub === '' || str_starts_with($r['name'], "$sub/"));
            $names = array_map(fn($r) => "{$r['name']} (" . max(1, (int)round($r['size'] / 1024)) . ' KB)', $rows);
            return ['op' => 'list', 'ok' => true, 'path' => $sub, 'summary' => 'Listed ' . count($names) . ' AI file(s)',
                    'for_ai' => "[FILE LIST" . ($sub ? ": $sub" : '') . "]\n" . ($names ? implode("\n", $names) : '(no files)')];
        }
        $name = cb_name('data', $path);
        $row = cb_row_by_name($db, 'data', $name);
        if ($op === 'write') {
            cb_write($db, 'data', $name, (string)$arg, 'ai');
            return ['op' => 'write', 'ok' => true, 'path' => $name, 'summary' => "Saved $name", 'for_ai' => "[FILE WRITTEN: $name] " . mb_strlen((string)$arg) . ' characters'];
        }
        if (!$row) throw new CerebrumError("There is no AI file named $name.");
        if ($op === 'read') {
            $max = $local ? (int)(AISM_READ_FILE_MAX / 4) : AISM_READ_FILE_MAX;
            $c = cb_text(cb_content($row));
            $cut = mb_strlen($c) > $max;
            return ['op' => 'read', 'ok' => true, 'path' => $name, 'summary' => "Read $name",
                    'for_ai' => "[FILE READ: $name]\nBEGIN\n" . mb_substr($c, 0, $max) . ($cut ? "\n[…the rest was cut]" : '') . "\nEND"];
        }
        if ($op === 'delete') { cb_delete($db, (int)$row['id']); return ['op' => 'delete', 'ok' => true, 'path' => $name, 'summary' => "Deleted $name", 'for_ai' => "[FILE DELETED: $name]"]; }
        if ($op === 'rename') {
            $to = cb_name('data', preg_replace('#^/?(data/)?#', '', (string)$arg));
            cb_rename($db, (int)$row['id'], 'data', $to);
            return ['op' => 'rename', 'ok' => true, 'path' => $name, 'summary' => "Renamed $name to $to", 'for_ai' => "[FILE RENAMED: $name -> $to]"];
        }
    } catch (CerebrumError $e) {
        return ['op' => $op, 'ok' => false, 'path' => $path, 'summary' => ucfirst($op) . " $path failed: " . $e->getMessage(), 'for_ai' => "[FILE ERROR: $op $path] " . $e->getMessage()];
    }
    return ['op' => $op, 'ok' => false, 'path' => $path, 'summary' => 'Unknown file action', 'for_ai' => '[FILE ERROR] unknown action'];
}

function aism_roll_lines(array $rolls): string {
    return implode("\n", array_map(fn($r) => isset($r['error'])
        ? "- {$r['label']} ({$r['expr']}): couldn't roll: {$r['error']}"
        : "- {$r['label']}: {$r['expr']} = {$r['total']}  ({$r['detail']})", $rolls));
}

// One AI turn: the reply, its tags carried out, and if it rolled dice, a second part that uses the results.
// $emit(string $event, array $data) streams pieces: ['text' => …], ['roll' => …], ['part' => 2].
function aism_turn(PDO $db, array $run, array $who, array $messages, ?callable $emit = null): array {
    // File results up to here are in this prompt; once the turn succeeds they count as given to the model
    $st = $db->prepare("SELECT COALESCE(MAX(id), 0) FROM aism_messages WHERE run_id = ? AND role = 'event'");
    $st->execute([(int)$run['id']]);
    $seenEvents = (int)$st->fetchColumn();
    [$static, $dynamic, $info] = aism_system($db, $run, $who);
    $uid = (int)$run['user_id'];
    $stream = $emit ? function ($t) use ($emit) { $emit('text', ['text' => $t]); } : null;
    $raw = aism_call($db, $uid, $info['model'], $static, $dynamic, $messages, $stream);
    $res = aism_tags($db, $run, $raw, $info['local']);
    $parts = [$res['text']];
    $all = $res;
    if ($res['rolls']) {
        foreach ($res['rolls'] as $r) $emit && $emit('roll', $r);
        $emit && $emit('part', ['n' => 2]);
        $more = array_merge($messages, [['role' => 'assistant', 'content' => $res['text'] ?: '(rolling)'],
            ['role' => 'user', 'content' => "[Dice results]\n" . aism_roll_lines($res['rolls']) . "\nContinue from where you stopped, using these results. Don't repeat what you already wrote. Don't roll the same thing again."]]);
        $raw2 = aism_call($db, $uid, $info['model'], $static, $dynamic, $more, $stream);
        $r2 = aism_tags($db, $run, $raw2, $info['local']);
        $parts[] = $r2['text'];
        foreach (['asks', 'private', 'sm', 'files'] as $k) $all[$k] = array_merge($all[$k], $r2[$k]);
        $all['rolls'] = array_merge($res['rolls'], $r2['rolls']);       // a roll in part two is shown, not resolved again
        $all['memory'] += $r2['memory'];
        if ($r2['show']) $all['show'] = $r2['show'];
    }
    $all['parts'] = array_values(array_filter($parts, fn($p) => $p !== ''));
    $all['text'] = implode("\n\n", $all['parts']);
    $all['info'] = $info;
    // File results already given to the model are now consumed
    if ($seenEvents) $db->prepare("INSERT INTO aism_messages (run_id, role, speaker, content, extra) VALUES (?, 'assistant', 'marker', ?, 'consumed')")->execute([(int)$run['id'], (string)$seenEvents]);
    return $all;
}

// ---------------------------------------------------------------- solo play history
function aism_solo_messages(PDO $db, array $run, bool $local): array {
    $st = $db->prepare("SELECT role, speaker, content FROM aism_messages WHERE run_id = ? AND role IN ('user','assistant') AND (extra IS NULL OR extra <> 'consumed')
                        ORDER BY id DESC LIMIT " . AISM_HISTORY_MSG);
    $st->execute([(int)$run['id']]);
    $max = $local ? AISM_HISTORY_LOCAL : AISM_HISTORY_CLAUDE;
    $out = []; $len = 0;
    foreach ($st->fetchAll() as $r) {
        $len += mb_strlen($r['content']);
        if ($len > $max && $out) break;
        $out[] = ['role' => $r['role'], 'content' => $r['role'] === 'user' && $r['speaker'] ? "[{$r['speaker']}] {$r['content']}" : $r['content']];
    }
    return array_reverse($out);
}
