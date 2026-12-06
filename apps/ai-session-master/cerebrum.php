<?php
// SPDX-License-Identifier: GPL-2.0-only
// Copyright (C) 2026 Mythical Legends Publishing, LLC
// IPRPS AI Session Master - the CEREBRUM DATABASE: files on disk (CEREBRUM_DIR/<folder>/<name>), their index in
// the database, Sync from the Infinite Plane Rooms, and digests (condensed rules) for the local model.

class CerebrumError extends RuntimeException {}

// ---------------------------------------------------------------- names and paths
function cb_folder(string $f): string {
    if (!isset(CEREBRUM_FOLDERS[$f])) throw new CerebrumError('Unknown CEREBRUM folder.');
    return $f;
}
// A file name: one part (or, in data, a few parts joined by /), letters, digits, spaces and . _ - ( ) only,
// with one of the CEREBRUM extensions. Never "..", never an absolute path.
function cb_name(string $folder, string $name): string {
    $name = trim(str_replace('\\', '/', $name));
    $parts = array_values(array_filter(explode('/', $name), fn($p) => $p !== ''));
    if (!$parts || count($parts) > ($folder === 'data' ? 4 : 1)) throw new CerebrumError($folder === 'data'
        ? 'Use a path like notes/session-1.md inside the AI files.' : 'Use a plain file name, without folders.');
    foreach ($parts as $p) {
        if ($p === '.' || $p === '..' || !preg_match('/^[\p{L}\p{N} _.,()\'&+-]{1,120}$/u', $p) || $p[0] === '.')
            throw new CerebrumError("“{$p}” isn't a usable file name. Use letters, digits, spaces, dots, dashes and underscores.");
    }
    $name = implode('/', $parts);
    if (mb_strlen($name) > 190) throw new CerebrumError('That file name is too long.');
    $ext = strtolower(pathinfo($name, PATHINFO_EXTENSION));
    if (!in_array($ext, CEREBRUM_EXTS, true)) throw new CerebrumError('CEREBRUM files are text: .' . implode(', .', CEREBRUM_EXTS) . '.');
    return $name;
}
function cb_path(string $folder, string $name): string { return CEREBRUM_DIR . '/' . cb_folder($folder) . '/' . $name; }

function cb_text(string $raw): string {
    if (str_starts_with($raw, "\xEF\xBB\xBF")) $raw = substr($raw, 3);                 // BOM
    if (!mb_check_encoding($raw, 'UTF-8')) $raw = mb_convert_encoding($raw, 'UTF-8', 'Windows-1252');
    if (str_contains($raw, "\0")) throw new CerebrumError('That file is not text.');
    return str_replace("\r\n", "\n", $raw);
}

// ---------------------------------------------------------------- what the file asks the AI to be
// An explicit line "AISM_MODE: autonomous" (or assistant / tool) wins. Otherwise the file's name and opening say it.
function cb_mode_hint(string $folder, string $name, string $content): ?string {
    if (preg_match('/AISM[_ ]MODE\s*[:=]\s*(assistant|tool|autonomous)/i', $content, $m)) return strtolower($m[1]);
    if (!in_array($folder, ['profiles', 'run_patches', 'capstones', 'script_programs', 'campaigns'], true)) return null;
    $n = strtolower($name);
    $head = strtolower(mb_substr($content, 0, 3000));
    if ($folder === 'script_programs' || preg_match('/(^|[_\- ])(tool|generator|calculator|lookup)([_\- .]|$)/', $n)) return 'tool';
    if (preg_match('/assistant|tutorial|narrative.architect|writer/', $n)) return 'assistant';
    if ($folder === 'run_patches' || str_ends_with($n, '.srpatch')
        || preg_match('/solo|soloplane|autonomous|living.session|session.master|ipsm|master.ai.profile|machine.code|runtime/', $n)) return 'autonomous';
    if (preg_match('/you are (the|an?) (ai )?session master|act as (the )?session master|autonomous session master|solo play/', $head)) return 'autonomous';
    if (preg_match('/you are (an?|the) (assistant|co-?pilot)|assist the session master/', $head)) return 'assistant';
    return null;
}

// ---------------------------------------------------------------- index
function cb_row(PDO $db, int $id): array {
    $st = $db->prepare('SELECT * FROM aism_files WHERE id = ?');
    $st->execute([$id]);
    $r = $st->fetch();
    if (!$r) throw new CerebrumError('That CEREBRUM file is gone.');
    return $r;
}
function cb_row_by_name(PDO $db, string $folder, string $name): ?array {
    $st = $db->prepare('SELECT * FROM aism_files WHERE folder = ? AND name = ?');
    $st->execute([$folder, $name]);
    return $st->fetch() ?: null;
}
function cb_content(array $row): string {
    $f = cb_path($row['folder'], $row['name']);
    $raw = @file_get_contents($f);
    if ($raw === false) throw new CerebrumError("{$row['name']} is missing from the CEREBRUM folder.");
    return $raw;
}

function cb_ensure_dirs(): void {
    if (!is_dir(CEREBRUM_DIR) && !@mkdir(CEREBRUM_DIR, 0750, true))
        throw new CerebrumError('The CEREBRUM folder ' . CEREBRUM_DIR . ' is missing and could not be made.');
    foreach (array_keys(CEREBRUM_FOLDERS) as $f) if (!is_dir(CEREBRUM_DIR . "/$f")) @mkdir(CEREBRUM_DIR . "/$f", 0750, true);
    if (!is_writable(CEREBRUM_DIR . '/profiles')) throw new CerebrumError('The web server cannot write to ' . CEREBRUM_DIR . '.');
}

// Write a file and index it. $source: local (the Session Master), server (Sync) or ai (the AI's file tools).
function cb_write(PDO $db, string $folder, string $name, string $content, string $source = 'local', ?string $serverSha = null): int {
    cb_folder($folder);
    $name = cb_name($folder, $name);
    $content = cb_text($content);
    if (strlen($content) > CEREBRUM_MAX_FILE) throw new CerebrumError('That file is larger than ' . (CEREBRUM_MAX_FILE >> 20) . ' MB.');
    cb_ensure_dirs();
    $path = cb_path($folder, $name);
    if (!is_dir(dirname($path)) && !@mkdir(dirname($path), 0750, true)) throw new CerebrumError('Could not make the folder for that file.');
    $tmp = $path . '.tmp' . bin2hex(random_bytes(3));
    if (@file_put_contents($tmp, $content) === false || !@rename($tmp, $path)) { @unlink($tmp); throw new CerebrumError('Could not save the file.'); }
    $sha = hash('sha256', $content);
    $hint = cb_mode_hint($folder, $name, $content);
    $old = cb_row_by_name($db, $folder, $name);
    if ($old) {
        // A file that came from the server stays "server" while it matches what the server sent
        $src = $source === 'server' ? 'server' : ($old['source'] === 'server' && $sha === $old['server_sha'] ? 'server' : $source);
        if ($old['source'] === 'server' && $source === 'local') $src = 'local';
        $db->prepare('UPDATE aism_files SET size = ?, sha = ?, source = ?, server_sha = COALESCE(?, server_sha), mode_hint = ? WHERE id = ?')
           ->execute([strlen($content), $sha, $src, $serverSha, $hint, $old['id']]);
        return (int)$old['id'];
    }
    $db->prepare('INSERT INTO aism_files (folder, name, size, sha, source, server_sha, mode_hint) VALUES (?, ?, ?, ?, ?, ?, ?)')
       ->execute([$folder, $name, strlen($content), $sha, $source, $serverSha, $hint]);
    return (int)$db->lastInsertId();
}

function cb_delete(PDO $db, int $id): array {
    $r = cb_row($db, $id);
    $f = cb_path($r['folder'], $r['name']);
    if (is_file($f) && !@unlink($f)) throw new CerebrumError('Could not delete the file.');
    $db->prepare('DELETE FROM aism_files WHERE id = ?')->execute([$id]);
    // Take it out of every run's stack
    $st = $db->query('SELECT id, stack FROM aism_runs');
    foreach ($st->fetchAll() as $run) {
        $stack = json_decode($run['stack'], true) ?: [];
        $keep = array_values(array_filter($stack, fn($x) => (int)$x !== $id));
        if (count($keep) !== count($stack)) $db->prepare('UPDATE aism_runs SET stack = ? WHERE id = ?')->execute([json_encode($keep), $run['id']]);
    }
    return $r;
}

function cb_rename(PDO $db, int $id, string $folder, string $name): array {
    $r = cb_row($db, $id);
    cb_folder($folder);
    $name = cb_name($folder, $name);
    if ($folder === $r['folder'] && $name === $r['name']) return $r;
    if (cb_row_by_name($db, $folder, $name)) throw new CerebrumError("There is already a file named $name there.");
    $to = cb_path($folder, $name);
    cb_ensure_dirs();
    if (!is_dir(dirname($to))) @mkdir(dirname($to), 0750, true);
    if (!@rename(cb_path($r['folder'], $r['name']), $to)) throw new CerebrumError('Could not rename the file.');
    $src = $r['source'] === 'server' ? 'local' : $r['source'];        // renamed: no longer the server's copy
    $db->prepare('UPDATE aism_files SET folder = ?, name = ?, source = ? WHERE id = ?')->execute([$folder, $name, $src, $id]);
    return cb_row($db, $id);
}

// Files put into the folders by hand (or by an older version) are added to the index; missing ones dropped.
function cb_reconcile(PDO $db, string $folder): void {
    $dir = CEREBRUM_DIR . "/$folder";
    if (!is_dir($dir)) return;
    $onDisk = [];
    $it = new RecursiveIteratorIterator(new RecursiveDirectoryIterator($dir, FilesystemIterator::SKIP_DOTS));
    foreach ($it as $f) {
        if (!$f->isFile()) continue;
        $rel = ltrim(substr($f->getPathname(), strlen($dir)), '/');
        if (str_contains($rel, '.tmp')) continue;
        try { $rel = cb_name($folder, $rel); } catch (CerebrumError $e) { continue; }
        $onDisk[$rel] = $f->getSize();
    }
    $st = $db->prepare('SELECT id, name, size FROM aism_files WHERE folder = ?');
    $st->execute([$folder]);
    $known = [];
    foreach ($st->fetchAll() as $r) {
        if (!isset($onDisk[$r['name']])) { $db->prepare('DELETE FROM aism_files WHERE id = ?')->execute([$r['id']]); continue; }
        $known[$r['name']] = true;
        if ((int)$r['size'] !== $onDisk[$r['name']]) {                 // changed outside the app
            $c = cb_text((string)@file_get_contents("$dir/{$r['name']}"));
            $db->prepare('UPDATE aism_files SET size = ?, sha = ?, mode_hint = ? WHERE id = ?')
               ->execute([strlen($c), hash('sha256', $c), cb_mode_hint($folder, $r['name'], $c), $r['id']]);
        }
    }
    foreach ($onDisk as $name => $size) {
        if (isset($known[$name])) continue;
        $c = (string)@file_get_contents("$dir/$name");
        try { $c = cb_text($c); } catch (CerebrumError $e) { continue; }
        $db->prepare('INSERT IGNORE INTO aism_files (folder, name, size, sha, source, mode_hint) VALUES (?, ?, ?, ?, ?, ?)')
           ->execute([$folder, $name, strlen($c), hash('sha256', $c), $folder === 'data' ? 'ai' : 'local', cb_mode_hint($folder, $name, $c)]);
    }
}

function cb_public(array $r): array {
    return ['id' => (int)$r['id'], 'folder' => $r['folder'], 'name' => $r['name'], 'size' => (int)$r['size'], 'source' => $r['source'],
            'edited' => $r['source'] === 'local' && $r['server_sha'] !== null,
            'digest' => $r['digest_sha'] !== null && $r['digest_sha'] === $r['sha'], 'digest_old' => $r['digest_sha'] !== null && $r['digest_sha'] !== $r['sha'],
            'mode_hint' => $r['mode_hint'], 'updated' => $r['updated_at']];
}

function cb_list(PDO $db, ?string $folder = null): array {
    $folders = $folder ? [cb_folder($folder)] : array_keys(CEREBRUM_FOLDERS);
    foreach ($folders as $f) cb_reconcile($db, $f);
    $in = implode(',', array_fill(0, count($folders), '?'));
    $st = $db->prepare("SELECT * FROM aism_files WHERE folder IN ($in) ORDER BY folder, name");
    $st->execute($folders);
    return array_map('cb_public', $st->fetchAll());
}

function cb_counts(PDO $db): array {
    $out = array_fill_keys(array_keys(CEREBRUM_FOLDERS), 0);
    foreach ($db->query('SELECT folder, COUNT(*) n FROM aism_files GROUP BY folder')->fetchAll() as $r) if (isset($out[$r['folder']])) $out[$r['folder']] = (int)$r['n'];
    return $out;
}

// ---------------------------------------------------------------- Sync from the Infinite Plane Rooms
function cb_http(string $url, int $max = CEREBRUM_MAX_FILE): array {
    $ch = curl_init($url);
    $buf = '';
    curl_setopt_array($ch, [CURLOPT_FOLLOWLOCATION => true, CURLOPT_MAXREDIRS => 3, CURLOPT_TIMEOUT => 60, CURLOPT_CONNECTTIMEOUT => 10,
        CURLOPT_PROTOCOLS => CURLPROTO_HTTPS | CURLPROTO_HTTP, CURLOPT_USERAGENT => 'IPRPS-AI-Session-Master/1.0',
        CURLOPT_WRITEFUNCTION => function ($ch, $d) use (&$buf, $max) { $buf .= $d; return strlen($buf) > $max ? 0 : strlen($d); }]);
    $ok = curl_exec($ch);
    $code = (int)curl_getinfo($ch, CURLINFO_HTTP_CODE);
    $err = curl_error($ch);
    curl_close($ch);
    if (strlen($buf) > $max) return [0, '', 'larger than ' . ($max >> 20) . ' MB'];
    if ($ok === false) return [0, '', $err ?: 'no answer'];
    return [$code, $buf, null];
}
// File names in a server folder listing (Apache's index page)
function cb_listing(string $html): array {
    preg_match_all('/href\s*=\s*"([^"]+)"/i', $html, $m);
    $out = [];
    foreach ($m[1] as $href) {
        $href = html_entity_decode($href, ENT_QUOTES);
        if ($href === '' || $href[0] === '?' || $href[0] === '/' || str_contains($href, '..') || str_contains($href, '://')) continue;
        $name = rawurldecode(explode('?', $href)[0]);
        if (str_ends_with($name, '/') || str_contains($name, '/')) continue;
        if (!in_array(strtolower(pathinfo($name, PATHINFO_EXTENSION)), CEREBRUM_EXTS, true)) continue;
        $out[$name] = true;
    }
    return array_keys($out);
}
function cb_excludes(): array {
    $f = CEREBRUM_SYNC_EXCLUDE;
    if (!is_file($f)) return [];
    $out = [];
    foreach (file($f, FILE_IGNORE_NEW_LINES) ?: [] as $l) { $l = trim($l); if ($l !== '' && $l[0] !== '#') $out[] = $l; }
    return $out;
}
function cb_excluded(array $pats, string $folder, string $name): bool {
    foreach ($pats as $p) if (fnmatch($p, $name, FNM_CASEFOLD) || fnmatch($p, "$folder/$name", FNM_CASEFOLD)) return true;
    return false;
}

// Download every CEREBRUM file from the server. Files you changed here are kept unless $overwrite.
// $progress(array $event) is told about each folder and file.
function cb_sync(PDO $db, callable $progress, bool $overwrite = false, ?array $only = null): array {
    cb_ensure_dirs();
    $sum = ['added' => 0, 'updated' => 0, 'same' => 0, 'kept' => 0, 'excluded' => 0, 'failed' => 0, 'kept_names' => [], 'failed_names' => []];
    $pats = cb_excludes();
    $base = rtrim(CEREBRUM_SYNC_URL, '/') . '/';
    foreach (CEREBRUM_SYNC_FOLDERS as $folder) {
        if ($only && !in_array($folder, $only, true)) continue;
        [$code, $html, $err] = cb_http($base . rawurlencode($folder) . '/', 2 * 1024 * 1024);
        if ($code !== 200) {
            if ($code === 404) { $progress(['folder' => $folder, 'files' => 0, 'note' => 'not on the server']); continue; }
            throw new CerebrumError("Can't reach the CEREBRUM on the server ($folder: " . ($err ?: "HTTP $code") . '). Is this computer online?');
        }
        $names = cb_listing($html);
        $progress(['folder' => $folder, 'files' => count($names)]);
        foreach ($names as $name) {
            if (cb_excluded($pats, $folder, $name)) { $sum['excluded']++; continue; }
            try { $name = cb_name($folder, $name); } catch (CerebrumError $e) { $sum['failed']++; $sum['failed_names'][] = "$folder/$name"; continue; }
            [$c2, $body, $e2] = cb_http($base . rawurlencode($folder) . '/' . rawurlencode($name));
            if ($c2 !== 200) { $sum['failed']++; $sum['failed_names'][] = "$folder/$name"; $progress(['file' => "$folder/$name", 'result' => 'failed']); continue; }
            try { $body = cb_text($body); } catch (CerebrumError $e) { $sum['failed']++; $sum['failed_names'][] = "$folder/$name"; continue; }
            $sha = hash('sha256', $body);
            $old = cb_row_by_name($db, $folder, $name);
            if (!$old) { cb_write($db, $folder, $name, $body, 'server', $sha); $sum['added']++; $result = 'added'; }
            elseif ($old['sha'] === $sha) {
                if ($old['server_sha'] !== $sha || $old['source'] !== 'server') $db->prepare("UPDATE aism_files SET server_sha = ?, source = 'server' WHERE id = ?")->execute([$sha, $old['id']]);
                $sum['same']++; $result = 'same';
            } elseif ($old['source'] === 'server' || $old['sha'] === $old['server_sha'] || $overwrite) {
                cb_write($db, $folder, $name, $body, 'server', $sha); $sum['updated']++; $result = 'updated';
            } else {
                $db->prepare('UPDATE aism_files SET server_sha = ? WHERE id = ?')->execute([$sha, $old['id']]);
                $sum['kept']++; $sum['kept_names'][] = "$folder/$name"; $result = 'kept';
            }
            $progress(['file' => "$folder/$name", 'result' => $result]);
        }
    }
    setting_set($db, 0, 'aism.synced', (string)time());
    return $sum;
}

// ---------------------------------------------------------------- digests for the local model
const CB_CONDENSE_SYSTEM = <<<'TXT'
You condense IPRPS (Infinite Plane Role-Playing System) AI files: profiles, patches, session run patches, capstones and triggers. A small AI model will run the game from your digest alone, so keep what changes its behavior and drop everything else.
Keep, as short plain bullet lines under a few headings: who the AI is and its role; the mode it runs in; hard rules and priorities; mechanics, numbers and rolls (IPRPS uses BTN and AR, never DC or AC); the setting's essentials; named NPCs, places and factions with one line each; triggers and their conditions; commands, tags and output formats the file requires; anything the file marks as mandatory (consent, safety or content rules stay word for word).
Drop: examples, flavor prose, repetition, version history, marketing, formatting decoration.
Write the digest only: no preamble, no closing remarks.
TXT;

function cb_condense_piece(PDO $db, int $uid, string $model, string $name, string $text, int $target, string $part = ''): string {
    $msgs = [
        ['role' => 'system', 'content' => CB_CONDENSE_SYSTEM],
        ['role' => 'user', 'content' => "File: $name$part\nCondense it to at most $target characters.\n\n---- FILE ----\n$text\n---- END ----"],
    ];
    $opts = ['temperature' => 0.2, 'max_tokens' => max(400, (int)($target / 3))];
    if (!is_claude($model)) {
        // The local model: the whole request must fit its context
        $req = ['model' => $model, 'stream' => false, 'messages' => $msgs, 'options' => ['num_ctx' => AISM_LOCAL_CTX, 'temperature' => 0.2, 'num_predict' => (int)($target / 3)]];
        ollama_no_think($model, $req);
        $r = ollama('/api/chat', $req, 1200);
        if ($r === null) throw new LlmError('The local AI stopped or timed out while condensing. Try again, or condense with Claude.');
        return trim(preg_replace('/<think>.*?<\/think>/s', '', (string)($r['message']['content'] ?? '')));
    }
    return llm_complete($db, $uid, $model, $msgs, $opts);
}

// Condense one file into a digest and keep it with the file. $progress(string) is told what's happening.
function cb_condense(PDO $db, int $uid, int $id, string $model, callable $progress): array {
    $r = cb_row($db, $id);
    $text = cb_text(cb_content($r));
    $label = model_label($db, $uid, $model);
    if (mb_strlen($text) <= AISM_DIGEST_TARGET) {
        $digest = trim($text);                                   // already small: used as it is
    } elseif (is_claude($model)) {
        $pieces = mb_str_split($text, 300000);
        $out = [];
        foreach ($pieces as $i => $p) {
            $progress(count($pieces) > 1 ? "Condensing part " . ($i + 1) . ' of ' . count($pieces) . " with $label…" : "Condensing with $label…");
            $out[] = cb_condense_piece($db, $uid, $model, $r['name'], $p, (int)(AISM_DIGEST_TARGET / count($pieces)) + 200,
                                       count($pieces) > 1 ? ' (part ' . ($i + 1) . ' of ' . count($pieces) . ')' : '');
        }
        $digest = implode("\n", $out);
    } else {
        $pieces = cb_chunks($text, AISM_CHUNK);
        $each = max(500, (int)(AISM_DIGEST_TARGET * 1.6 / count($pieces)));
        $out = [];
        foreach ($pieces as $i => $p) {
            $progress('Condensing part ' . ($i + 1) . ' of ' . count($pieces) . " with $label (the local model takes a minute or more per part)…");
            $out[] = cb_condense_piece($db, $uid, $model, $r['name'], $p, $each, ' (part ' . ($i + 1) . ' of ' . count($pieces) . ')');
        }
        $digest = implode("\n", $out);
        // Merge passes until it fits
        for ($pass = 0; mb_strlen($digest) > AISM_DIGEST_TARGET * 1.4 && $pass < 3; $pass++) {
            $groups = cb_chunks($digest, AISM_CHUNK);
            $out = [];
            foreach ($groups as $i => $g) {
                $progress('Merging the digest' . (count($groups) > 1 ? ' (' . ($i + 1) . ' of ' . count($groups) . ')' : '') . '…');
                $out[] = cb_condense_piece($db, $uid, $model, $r['name'], $g, (int)(AISM_DIGEST_TARGET / count($groups)), ' (digest notes)');
            }
            $digest = implode("\n", $out);
        }
    }
    if (trim($digest) === '') throw new LlmError('The model returned an empty digest. Try again.');
    $digest = mb_substr(trim($digest), 0, AISM_DIGEST_TARGET * 2);
    $db->prepare('UPDATE aism_files SET digest = ?, digest_sha = ?, digest_by = ? WHERE id = ?')->execute([$digest, $r['sha'], $label, $id]);
    return ['digest' => $digest, 'by' => $label, 'chars' => mb_strlen($digest)];
}

// Split text into pieces of at most $n characters, at paragraph or line breaks where possible.
function cb_chunks(string $text, int $n): array {
    $out = []; $cur = '';
    foreach (preg_split("/(\n\s*\n)/", $text, -1, PREG_SPLIT_DELIM_CAPTURE) as $para) {
        if (mb_strlen($cur) + mb_strlen($para) <= $n) { $cur .= $para; continue; }
        if ($cur !== '') { $out[] = $cur; $cur = ''; }
        while (mb_strlen($para) > $n) {
            $cut = mb_strrpos(mb_substr($para, 0, $n), "\n") ?: $n;
            $out[] = mb_substr($para, 0, $cut); $para = mb_substr($para, $cut);
        }
        $cur = $para;
    }
    if (trim($cur) !== '') $out[] = $cur;
    return array_values(array_filter($out, fn($x) => trim($x) !== ''));
}
