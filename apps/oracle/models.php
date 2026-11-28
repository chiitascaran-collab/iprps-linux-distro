<?php
// SPDX-License-Identifier: GPL-2.0-only
// Copyright (C) 2026 Mythical Legends Publishing, LLC
// IPRPS Oracle - model manager: the IPRPS AI model list (from infiniteplane.space), each Session Master's own
// additions and removals, downloading a GGUF model and installing it in Ollama, and how much memory this
// computer has for a model.
//
// Everything goes through Ollama's HTTP API (blobs + create + delete), so the web server needs no sudo.
// Downloads run after the web request has answered (PHP-FPM's fastcgi_finish_request, or a background
// "php model-worker.php" elsewhere) and report progress in a job file the page polls.

require_once __DIR__ . '/gguf.php';

// Settings: config.php may define these; the defaults are used when it doesn't.
defined('ORACLE_CATALOG_URL') || define('ORACLE_CATALOG_URL', getenv('ORACLE_CATALOG_URL') ?: 'https://infiniteplane.space/iprps-ai-models/');
defined('ORACLE_DATA_DIR')    || define('ORACLE_DATA_DIR', getenv('ORACLE_DATA_DIR') ?: '/var/lib/iprps-oracle');
defined('ORACLE_RESERVE_GB')  || define('ORACLE_RESERVE_GB', 1.5);     // memory left for the desktop, browser and database
defined('ORACLE_PHP_CLI')     || define('ORACLE_PHP_CLI', getenv('ORACLE_PHP_CLI') ?: '/usr/bin/php');

const MODEL_PREFIX = 'iprps-';         // models installed from the list are named iprps-<id>
const MODEL_TEMPLATES = ['auto', 'llama3', 'chatml', 'gemma', 'phi3', 'mistral'];
const GB = 1073741824;

class ModelError extends RuntimeException {}

// ---------------------------------------------------------------- files
function md_dir(string $sub = ''): string {
    $d = rtrim(ORACLE_DATA_DIR, '/') . ($sub ? "/$sub" : '');
    if (!is_dir($d) && !@mkdir($d, 0700, true)) throw new ModelError("The Oracle's data folder $d is missing or not writable by the web server. Reinstall the IPRPS Oracle, or run: sudo install -dm700 -o apache -g apache " . ORACLE_DATA_DIR);
    return $d;
}
function md_read(string $file, $default) {
    $s = @file_get_contents($file);
    $j = $s === false ? null : json_decode($s, true);
    return is_array($j) ? $j : $default;
}
function md_write(string $file, array $data): void {
    $tmp = $file . '.' . getmypid() . '.tmp';
    if (file_put_contents($tmp, json_encode($data, JSON_PRETTY_PRINT | JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE)) === false || !rename($tmp, $file))
        throw new ModelError("Could not write $file.");
}

// ---------------------------------------------------------------- the IPRPS list (infiniteplane.space)
function http_get(string $url, int $timeout = 15, bool $head = false): array {
    $ch = curl_init($url);
    $hdr = [];
    curl_setopt_array($ch, [CURLOPT_RETURNTRANSFER => true, CURLOPT_FOLLOWLOCATION => true, CURLOPT_MAXREDIRS => 5,
        CURLOPT_TIMEOUT => $timeout, CURLOPT_CONNECTTIMEOUT => 8, CURLOPT_NOBODY => $head,
        CURLOPT_USERAGENT => 'IPRPS-Oracle/1.0', CURLOPT_HTTPHEADER => ['Accept: application/json, text/html;q=0.8'],
        CURLOPT_HEADERFUNCTION => function ($ch, $h) use (&$hdr) {
            if (str_contains($h, ':')) { [$k, $v] = explode(':', $h, 2); $hdr[strtolower(trim($k))] = trim($v); }
            return strlen($h);
        }]);
    $body = curl_exec($ch);
    $code = $body === false ? 0 : (int)curl_getinfo($ch, CURLINFO_HTTP_CODE);
    $err = curl_error($ch);
    curl_close($ch);
    return [$code, (string)$body, $hdr, $err];
}

/** Normalize one list entry from the site or from a Session Master. */
function model_entry(array $e, string $source, string $base = ''): ?array {
    $file = trim((string)($e['file'] ?? ''));
    $url = trim((string)($e['url'] ?? ''));
    if ($url === '' && $file !== '') $url = rtrim($base, '/') . '/' . rawurlencode($file);
    if (!preg_match('#^https?://#i', $url) || !preg_match('/\.gguf$/i', (string)parse_url($url, PHP_URL_PATH))) return null;
    $guess = gguf_name_guess($url);
    $id = strtolower(preg_replace('/[^a-z0-9]+/i', '-', (string)($e['id'] ?? pathinfo(basename(parse_url($url, PHP_URL_PATH)), PATHINFO_FILENAME))));
    $id = trim(substr($id, 0, 48), '-');
    if ($id === '' || $id === 'storyteller') return null;
    $tpl = strtolower((string)($e['template'] ?? 'auto'));
    return [
        'id' => $id, 'source' => $source,
        'name' => trim((string)($e['name'] ?? '')) ?: pathinfo(basename(parse_url($url, PHP_URL_PATH)), PATHINFO_FILENAME),
        'url' => $url,
        'size' => isset($e['size_bytes']) ? (int)$e['size_bytes'] : (isset($e['size']) && is_numeric($e['size']) ? (int)$e['size'] : null),
        'params_b' => isset($e['params_b']) && is_numeric($e['params_b']) ? (float)$e['params_b'] : $guess['params_b'],
        'quant' => isset($e['quant']) ? strtoupper((string)$e['quant']) : $guess['quant'],
        'template' => in_array($tpl, MODEL_TEMPLATES, true) ? $tpl : 'auto',
        'context' => isset($e['context']) ? (int)$e['context'] : null,
        'sha256' => preg_match('/^[a-f0-9]{64}$/i', (string)($e['sha256'] ?? '')) ? strtolower($e['sha256']) : null,
        'purpose' => in_array($e['for'] ?? '', ['oracle', 'session-master', 'both'], true) ? $e['for'] : 'oracle',
        'description' => mb_substr(trim((string)($e['description'] ?? '')), 0, 400),
        'released' => preg_match('/^\d{4}-\d{2}-\d{2}$/', (string)($e['released'] ?? '')) ? $e['released'] : null,
    ];
}

/**
 * The IPRPS list: the site's catalog (folder/?format=json, then folder/models.json), else the .gguf files in the
 * folder's page. Cached for an hour; when the site can't be reached the last copy is used.
 * Returns [entries, info] where info has 'checked', 'error' and 'from'.
 */
function catalog(bool $refresh = false): array {
    $cache = md_dir() . '/catalog.json';
    $c = md_read($cache, null);
    if ($c && !$refresh && time() - ($c['checked'] ?? 0) < 3600) return [$c['models'], ['checked' => $c['checked'], 'error' => null, 'from' => $c['from']]];
    $base = rtrim(ORACLE_CATALOG_URL, '/') . '/';
    $models = null; $from = null; $error = null;
    foreach ([$base . '?format=json', $base . 'models.json'] as $u) {
        [$code, $body] = http_get($u);
        $j = $code === 200 ? json_decode($body, true) : null;
        if (is_array($j) && isset($j['models']) && is_array($j['models'])) {
            $models = [];
            foreach ($j['models'] as $k => $e) {
                if (!is_array($e) || !empty($e['hidden'])) continue;
                if (is_string($k) && empty($e['file']) && empty($e['url'])) $e['file'] = $k;     // models.json keyed by file name
                if ($m = model_entry($e, 'iprps', $base)) $models[$m['id']] = $m;
            }
            if (!$models) { $models = null; continue; }
            $from = $u; break;
        }
    }
    if ($models === null) {
        [$code, $body, , $err] = http_get($base);
        if ($code === 200 && preg_match_all('/href="([^"?#]+\.gguf)"/i', $body, $mm)) {
            $models = [];
            foreach (array_unique($mm[1]) as $href) {
                $url = preg_match('#^https?://#', $href) ? $href : $base . ltrim($href, '/');
                [$hc, , $h] = http_get($url, 8, true);
                $m = model_entry(['url' => $url, 'size' => $h['content-length'] ?? null], 'iprps', $base);
                if ($m) $models[$m['id']] = $m;
            }
            $from = $base;
        } else {
            $error = $code ? "The IPRPS model list answered HTTP $code." : "Can't reach $base" . ($err ? " ($err)" : '') . '. Is this computer online?';
        }
    }
    if ($models === null) {
        return [$c['models'] ?? [], ['checked' => $c['checked'] ?? null, 'error' => $error, 'from' => $c['from'] ?? null]];
    }
    $models = array_values($models);
    md_write($cache, ['checked' => time(), 'from' => $from, 'models' => $models]);
    return [$models, ['checked' => time(), 'error' => null, 'from' => $from]];
}

// ---------------------------------------------------------------- each Session Master's list
function user_list(PDO $db, int $uid): array {
    $l = json_decode((string)setting_get($db, $uid, 'oracle.model_list', ''), true);
    return ['hidden' => array_values(array_filter($l['hidden'] ?? [], 'is_string')), 'custom' => array_values(array_filter($l['custom'] ?? [], 'is_array'))];
}
function user_list_save(PDO $db, int $uid, array $l): void { setting_set($db, $uid, 'oracle.model_list', json_encode($l, JSON_UNESCAPED_SLASHES)); }

/** Refuse addresses on this computer (Ollama, the database) and anything that isn't http(s). */
function check_url(string $url): void {
    $p = parse_url($url);
    if (!$p || !in_array(strtolower($p['scheme'] ?? ''), ['http', 'https'], true) || empty($p['host'])) throw new ModelError('Enter a web address that starts with https://');
    $h = strtolower(trim($p['host'], '[]'));
    if ($h === 'localhost' || str_starts_with($h, '127.') || $h === '::1' || $h === '0.0.0.0' || str_ends_with($h, '.localhost')) throw new ModelError('Addresses on this computer can\'t be used.');
    if (!preg_match('/\.gguf$/i', $p['path'] ?? '')) throw new ModelError('The address must end in .gguf (the model file itself, not a web page about it).');
}

function model_list_add(PDO $db, int $uid, array $in): array {
    $url = trim((string)($in['url'] ?? ''));
    // A Hugging Face page link becomes the file's download link
    $url = preg_replace('#^(https://huggingface\.co/[^/]+/[^/]+)/blob/#', '$1/resolve/', $url);
    check_url($url);
    $e = model_entry(['url' => $url, 'name' => $in['name'] ?? '', 'template' => $in['template'] ?? 'auto',
                      'params_b' => ($in['params_b'] ?? '') !== '' ? $in['params_b'] : null, 'description' => $in['description'] ?? ''], 'custom');
    if (!$e) throw new ModelError('That address can\'t be used for a model.');
    // Ask the site for the file's size (for the memory check); the add still works when it doesn't say
    [$code, , $h] = http_get($e['url'], 10, true);
    if ($code >= 400 && $code !== 405) throw new ModelError("That address answered HTTP $code. Check that the file exists and doesn't need a sign-in.");
    $len = (int)($h['x-linked-size'] ?? $h['content-length'] ?? 0);      // Hugging Face gives the file's size as x-linked-size
    if ($code === 200 && $len > 1 << 20) $e['size'] = $len;
    $l = user_list($db, $uid);
    $l['custom'] = array_values(array_filter($l['custom'], fn($c) => ($c['id'] ?? '') !== $e['id']));
    $l['custom'][] = $e;
    $l['hidden'] = array_values(array_diff($l['hidden'], [$e['id']]));
    user_list_save($db, $uid, $l);
    return $e;
}
function model_list_remove(PDO $db, int $uid, string $id): void {
    $l = user_list($db, $uid);
    $before = count($l['custom']);
    $l['custom'] = array_values(array_filter($l['custom'], fn($c) => ($c['id'] ?? '') !== $id));
    if (count($l['custom']) === $before && !in_array($id, $l['hidden'], true)) $l['hidden'][] = $id;   // an IPRPS model: hide it
    user_list_save($db, $uid, $l);
}
function model_list_restore(PDO $db, int $uid): void { $l = user_list($db, $uid); $l['hidden'] = []; user_list_save($db, $uid, $l); }

/** This Session Master's list: the IPRPS models they haven't hidden, then their own. */
function model_list(PDO $db, int $uid, bool $refresh = false): array {
    [$site, $info] = catalog($refresh);
    $l = user_list($db, $uid);
    $out = [];
    foreach ($site as $m) if (!in_array($m['id'], $l['hidden'], true)) $out[$m['id']] = $m;
    foreach ($l['custom'] as $c) if (isset($c['id'])) $out[$c['id']] = $c + ['source' => 'custom'];
    $info['hidden'] = count(array_intersect($l['hidden'], array_column($site, 'id')));
    return [array_values($out), $info];
}

// ---------------------------------------------------------------- memory on this computer
function meminfo(): array {
    $f = getenv('ORACLE_MEMINFO') ?: '/proc/meminfo';
    $m = [];
    foreach (@file($f) ?: [] as $line) if (preg_match('/^(\w+):\s+(\d+)\s*kB/', $line, $x)) $m[$x[1]] = (int)$x[2] * 1024;
    return ['total' => $m['MemTotal'] ?? 0, 'available' => $m['MemAvailable'] ?? (($m['MemFree'] ?? 0) + ($m['Cached'] ?? 0))];
}
/** Dedicated graphics memory (AMD and Intel Arc report it in sysfs), in bytes; 0 when there is none. */
function gpu_vram(): int {
    $max = 0;
    foreach (glob((getenv('ORACLE_SYS_DRM') ?: '/sys/class/drm') . '/card*/device/mem_info_vram_total') ?: [] as $f)
        $max = max($max, (int)trim((string)@file_get_contents($f)));
    return $max;
}
const QUANT_GB_PER_B = ['Q2_K' => 0.37, 'Q3_K_S' => 0.43, 'Q3_K_M' => 0.49, 'Q4_0' => 0.57, 'Q4_K_S' => 0.58, 'Q4_K_M' => 0.61,
    'IQ4_XS' => 0.55, 'Q5_K_S' => 0.69, 'Q5_K_M' => 0.71, 'Q6_K' => 0.82, 'Q8_0' => 1.07, 'F16' => 2.0, 'BF16' => 2.0, 'F32' => 4.0];
/** Memory a model needs to answer, in GB: its weights, the conversation cache (about 0.3 GB per billion parameters at 8K) and 0.5 GB for the engine. */
function model_need_gb(?int $size, ?float $params, ?string $quant, int $ctx): ?float {
    $bpp = QUANT_GB_PER_B[$quant ?? ''] ?? 0.61;
    if ($params === null && $size) $params = $size / GB / $bpp;
    if ($params === null) return null;
    $weights = $size ? $size / GB : $params * $bpp;
    $kv = min(2.5, max(0.25, 0.3 * $params)) * ($ctx / 8192);
    return round($weights + $kv + 0.5, 1);
}
/** What this computer can run: memory now free for a model (Ollama keeps one model loaded and swaps it), and the largest model sizes that fit. */
function memory_report(?array $ps): array {
    $mi = meminfo();
    $loaded = 0;
    foreach ($ps['models'] ?? [] as $m) $loaded += (int)($m['size'] ?? 0);
    $usable = max(0.0, ($mi['available'] + $loaded) / GB - ORACLE_RESERVE_GB);
    $vram = gpu_vram();
    $ctx = defined('ORACLE_NUM_CTX') ? ORACLE_NUM_CTX : 8192;
    $max = function (float $bpp) use ($usable, $ctx) {
        $p = ($usable * 0.85 - 0.5) / ($bpp + 0.3 * $ctx / 8192);
        foreach ([70, 32, 27, 24, 22, 14, 13, 12, 9, 8, 7, 4, 3, 2, 1.5, 1, 0.5] as $s) if ($p >= $s) return $s;
        return 0;
    };
    $q4 = $max(QUANT_GB_PER_B['Q4_K_M']); $q8 = $max(QUANT_GB_PER_B['Q8_0']);
    $text = $q4 ? "This computer can run models up to about {$q4}B parameters at Q4_K_M" . ($q8 ? " or {$q8}B at Q8_0" : '') . '.'
                : 'This computer doesn\'t have enough free memory for a local model right now. Close other programs, or use Claude (online).';
    if ($q4 > 8 && !$vram) $text .= ' Without a graphics card, models above 8B answer slowly; 3B–4B models are the quickest.';
    $disk = @disk_free_space(is_dir(ORACLE_DATA_DIR) ? ORACLE_DATA_DIR : '/');
    return ['total_gb' => round($mi['total'] / GB, 1), 'available_gb' => round($mi['available'] / GB, 1), 'loaded_gb' => round($loaded / GB, 1),
            'usable_gb' => round($usable, 1), 'reserve_gb' => ORACLE_RESERVE_GB, 'vram_gb' => $vram ? round($vram / GB, 1) : null,
            'disk_free_gb' => $disk !== false ? round($disk / GB, 1) : null, 'max_q4_b' => $q4, 'max_q8_b' => $q8,
            'recommendation' => $text, 'context' => $ctx];
}
/** "good", "tight" or "too_big" for one model on this computer. */
function model_fit(array $m, array $mem): array {
    $need = model_need_gb($m['size'] ?? null, $m['params_b'] ?? null, $m['quant'] ?? null, $mem['context']);
    if ($need === null) return ['need_gb' => null, 'fit' => 'unknown'];
    $u = $mem['usable_gb'];
    return ['need_gb' => $need, 'fit' => $need <= $u * 0.85 ? 'good' : ($need <= $u ? 'tight' : 'too_big')];
}

// ---------------------------------------------------------------- installed models
function installed_index(): array { return md_read(md_dir() . '/installed.json', []); }
function ollama_name(string $id): string { return MODEL_PREFIX . $id; }

/** Remove a model the Oracle installed. The IPRPS default model (iprps-storyteller) is never removed here. */
function model_uninstall(string $name): void {
    $name = preg_replace('/:latest$/', '', $name);
    if (!str_starts_with($name, MODEL_PREFIX) || $name === 'iprps-storyteller') throw new ModelError('Only models added in the Oracle can be removed here.');
    $ch = curl_init(OLLAMA_URL . '/api/delete');
    curl_setopt_array($ch, [CURLOPT_CUSTOMREQUEST => 'DELETE', CURLOPT_POSTFIELDS => json_encode(['model' => $name]),
        CURLOPT_HTTPHEADER => ['Content-Type: application/json'], CURLOPT_RETURNTRANSFER => true, CURLOPT_TIMEOUT => 60]);
    $r = curl_exec($ch); $code = (int)curl_getinfo($ch, CURLINFO_HTTP_CODE); curl_close($ch);
    if ($code !== 200 && $code !== 404) throw new ModelError('Ollama could not remove the model' . ($r ? ': ' . (json_decode($r, true)['error'] ?? $r) : '.'));
    $idx = installed_index(); unset($idx[$name]); md_write(md_dir() . '/installed.json', $idx);
}

// ---------------------------------------------------------------- chat formats for Ollama
function ollama_template(string $family): ?array {
    return match ($family) {
        'llama3' => ['template' => "<|start_header_id|>system<|end_header_id|>\n\n{{ if .System }}{{ .System }}{{ end }}<|eot_id|>\n"
            . "{{- range \$i, \$_ := .Messages }}\n{{- \$last := eq (len (slice \$.Messages \$i)) 1 }}\n"
            . "{{- if eq .Role \"user\" }}<|start_header_id|>user<|end_header_id|>\n\n{{ .Content }}<|eot_id|>{{ if \$last }}<|start_header_id|>assistant<|end_header_id|>\n\n{{ end }}\n"
            . "{{- else if eq .Role \"assistant\" }}<|start_header_id|>assistant<|end_header_id|>\n\n{{ .Content }}{{ if not \$last }}<|eot_id|>{{ end }}\n"
            . "{{- end }}\n{{- end }}", 'stop' => ['<|eot_id|>', '<|start_header_id|>']],
        'chatml' => ['template' => "{{- if .System }}<|im_start|>system\n{{ .System }}<|im_end|>\n{{ end }}"
            . "{{- range \$i, \$_ := .Messages }}{{- \$last := eq (len (slice \$.Messages \$i)) 1 }}"
            . "<|im_start|>{{ .Role }}\n{{ .Content }}{{ if not (and \$last (eq .Role \"assistant\")) }}<|im_end|>\n{{ end }}"
            . "{{- if and \$last (ne .Role \"assistant\") }}<|im_start|>assistant\n{{ end }}{{- end }}", 'stop' => ['<|im_end|>', '<|im_start|>']],
        'gemma' => ['template' => "{{- range \$i, \$_ := .Messages }}{{- \$last := eq (len (slice \$.Messages \$i)) 1 }}"
            . "{{- if eq .Role \"user\" }}<start_of_turn>user\n{{ if and (eq \$i 0) \$.System }}{{ \$.System }}\n\n{{ end }}{{ .Content }}<end_of_turn>\n{{ if \$last }}<start_of_turn>model\n{{ end }}"
            . "{{- else if eq .Role \"assistant\" }}<start_of_turn>model\n{{ .Content }}{{ if not \$last }}<end_of_turn>\n{{ end }}{{- end }}{{- end }}", 'stop' => ['<end_of_turn>']],
        'phi3' => ['template' => "{{- if .System }}<|system|>\n{{ .System }}<|end|>\n{{ end }}"
            . "{{- range \$i, \$_ := .Messages }}{{- \$last := eq (len (slice \$.Messages \$i)) 1 }}"
            . "<|{{ .Role }}|>\n{{ .Content }}{{ if not (and \$last (eq .Role \"assistant\")) }}<|end|>\n{{ end }}"
            . "{{- if and \$last (ne .Role \"assistant\") }}<|assistant|>\n{{ end }}{{- end }}", 'stop' => ['<|end|>', '<|endoftext|>']],
        'mistral' => ['template' => "{{- range \$i, \$_ := .Messages }}{{- \$last := eq (len (slice \$.Messages \$i)) 1 }}"
            . "{{- if eq .Role \"user\" }}[INST] {{ if and \$last \$.System }}{{ \$.System }}\n\n{{ end }}{{ .Content }} [/INST]"
            . "{{- else if eq .Role \"assistant\" }} {{ .Content }}{{ if not \$last }}</s>{{ end }}{{- end }}{{- end }}", 'stop' => ['[INST]', '</s>']],
        default => null,
    };
}
const IPRPS_TRAINING_SYSTEM = 'You are the AI Session Master and rules assistant for the Infinite Plane Role Playing System (IPRPS) by Mythical Legends Publishing, LLC. You apply the official IPRPS AI profiles, profile patches, campaign patches and rules accurately, completely and in their intended tone.';

// ---------------------------------------------------------------- download and install jobs
function job_file(string $id): string { return md_dir('jobs') . '/' . preg_replace('/[^a-z0-9]/', '', $id) . '.json'; }
function job_get(string $id): ?array { return md_read(job_file($id), null); }
function job_put(array $j): void { $j['updated'] = time(); md_write(job_file($j['id']), $j); }
/** The job that is still running, if any (one download at a time). */
function job_active(): ?array {
    foreach (glob(md_dir('jobs') . '/*.json') ?: [] as $f) {
        $j = md_read($f, null);
        if (!$j) continue;
        if (in_array($j['stage'], ['queued', 'downloading', 'checking', 'installing'], true)) {
            if (time() - ($j['updated'] ?? 0) < 900) return $j;
            $j['stage'] = 'failed'; $j['message'] = 'The download stopped (the computer restarted or the web server was restarted). Start it again.';
            job_put($j);
        } elseif (time() - ($j['updated'] ?? 0) > 7 * 86400) @unlink($f);
    }
    return null;
}
function job_latest(int $uid): ?array {
    $best = null;
    foreach (glob(md_dir('jobs') . '/*.json') ?: [] as $f) {
        $j = md_read($f, null);
        if ($j && ($j['uid'] ?? 0) === $uid && (!$best || $j['started'] > $best['started'])) $best = $j;
    }
    return $best;
}

/** Start installing a list entry: makes the job and returns it; job_run() does the work. */
function job_start(int $uid, array $entry, bool $use, bool $make_default, array $mem): array {
    if ($a = job_active()) throw new ModelError("Another model is downloading ({$a['name']}). Wait for it to finish, or cancel it.");
    $fit = model_fit($entry, $mem);
    if ($fit['fit'] === 'too_big') throw new ModelError("{$entry['name']} needs about {$fit['need_gb']} GB of memory, but this computer has about {$mem['usable_gb']} GB free for a model. Choose a smaller model or a smaller quantization (Q4_K_M).");
    $j = ['id' => bin2hex(random_bytes(8)), 'uid' => $uid, 'entry' => $entry, 'name' => $entry['name'], 'model' => ollama_name($entry['id']),
          'use' => $use, 'make_default' => $make_default, 'stage' => 'queued', 'bytes' => 0, 'total' => $entry['size'], 'started' => microtime(true),
          'message' => 'Starting…', 'cancel' => false];
    job_put($j);
    return $j;
}
function job_cancel(string $id, int $uid): void {
    $j = job_get($id);
    if (!$j || ($j['uid'] ?? 0) !== $uid) throw new ModelError('No such download.');
    touch(job_file($id) . '.cancel');
}

/** The download, check and install. Runs after the web request answered. $on_done($job) runs at the end. */
function job_run(string $id, ?callable $on_done = null): void {
    @set_time_limit(0); ignore_user_abort(true);
    $j = job_get($id);
    if (!$j || $j['stage'] !== 'queued') return;
    $part = md_dir('downloads') . "/{$j['id']}.gguf.part";
    $cancelled = fn() => is_file(job_file($id) . '.cancel');
    try {
        $e = $j['entry'];
        // 1. Download
        $j['stage'] = 'downloading'; $j['message'] = 'Downloading…'; job_put($j);
        $f = fopen($part, 'wb');
        if (!$f) throw new ModelError('Could not create the download file in ' . md_dir('downloads') . '.');
        $last = 0;
        $ch = curl_init($e['url']);
        curl_setopt_array($ch, [CURLOPT_FILE => $f, CURLOPT_FOLLOWLOCATION => true, CURLOPT_MAXREDIRS => 8, CURLOPT_FAILONERROR => true,
            CURLOPT_CONNECTTIMEOUT => 20, CURLOPT_LOW_SPEED_LIMIT => 1024, CURLOPT_LOW_SPEED_TIME => 120, CURLOPT_USERAGENT => 'IPRPS-Oracle/1.0',
            CURLOPT_NOPROGRESS => false,
            CURLOPT_XFERINFOFUNCTION => function ($ch, $dlt, $dl) use (&$j, &$last, $cancelled, $part) {
                if (time() - $last >= 1) {
                    $last = time();
                    if ($dlt > 0 && !$j['total']) {
                        $j['total'] = $dlt;
                        $free = @disk_free_space(dirname($part));
                        if ($free !== false && $free < $dlt * 2.05 - $dl) { $j['message'] = 'Not enough disk space: the model needs about ' . round($dlt * 2.05 / GB, 1) . ' GB free while it installs.'; return 1; }
                    }
                    $j['bytes'] = $dl; job_put($j);
                    if ($cancelled()) return 1;
                }
                return 0;
            }]);
        $ok = curl_exec($ch);
        $cerr = curl_error($ch); $code = (int)curl_getinfo($ch, CURLINFO_HTTP_CODE);
        curl_close($ch); fclose($f);
        if ($cancelled()) throw new ModelError('Cancelled.');
        if (!$ok) throw new ModelError(str_starts_with($j['message'], 'Not enough disk') ? $j['message'] : ('The download failed' . ($code >= 400 ? " (HTTP $code)" : '') . ($cerr ? ": $cerr" : '.')));
        $j['bytes'] = filesize($part); $j['total'] = $j['bytes'];

        // 2. Check: a GGUF file, the right checksum, the chat format
        $j['stage'] = 'checking'; $j['message'] = 'Checking the file…'; job_put($j);
        $info = gguf_info($part);
        if (!$info) throw new ModelError('The downloaded file isn\'t a GGUF model. Check the address: it must be the .gguf file itself.');
        $digest = sha256_progress($part, function ($done, $total) use (&$j) { $j['message'] = 'Checking the file… ' . (int)(100 * $done / max(1, $total)) . '%'; job_put($j); });
        if ($e['sha256'] && $e['sha256'] !== $digest) throw new ModelError('The file is damaged or changed (its SHA-256 doesn\'t match the IPRPS list). Try again.');
        if ($cancelled()) throw new ModelError('Cancelled.');
        $family = $e['template'] !== 'auto' ? $e['template'] : $info['template'];

        // 3. Install in Ollama: upload the file, then create the model
        $j['stage'] = 'installing'; $j['message'] = 'Installing in the local AI (Ollama)…'; job_put($j);
        ollama_upload_blob($part, $digest, function ($done, $total) use (&$j) { $j['message'] = 'Installing in the local AI (Ollama)… ' . (int)(100 * $done / max(1, $total)) . '%'; job_put($j); });
        @unlink($part);
        $tpl = ollama_template($family);
        $req = ['model' => $j['model'], 'files' => [basename(parse_url($e['url'], PHP_URL_PATH)) => "sha256:$digest"], 'stream' => false,
                'parameters' => ['num_ctx' => defined('ORACLE_NUM_CTX') ? ORACLE_NUM_CTX : 8192, 'temperature' => 0.7, 'top_p' => 0.9, 'repeat_penalty' => 1.1]];
        if ($tpl) { $req['template'] = $tpl['template']; $req['parameters']['stop'] = $tpl['stop']; }
        if (str_contains(strtolower($e['name'] . ' ' . $e['url']), 'iprps')) $req['system'] = IPRPS_TRAINING_SYSTEM;
        ollama_create($req);
        if ($j['make_default']) { $req['model'] = 'iprps-storyteller'; ollama_create($req); }

        $idx = installed_index();
        $idx[$j['model']] = ['id' => $e['id'], 'name' => $e['name'], 'url' => $e['url'], 'size' => $j['bytes'], 'params_b' => $e['params_b'] ?? $info['params_b'],
                             'quant' => $e['quant'] ?? $info['quant'], 'template' => $family, 'sha256' => $digest, 'installed' => time()];
        md_write(md_dir() . '/installed.json', $idx);
        $j['stage'] = 'done'; $j['message'] = "{$e['name']} is installed" . ($j['make_default'] ? ' and is now this computer\'s default model.' : '.');
        $j['template'] = $family;
    } catch (Throwable $ex) {
        $j['stage'] = $cancelled() ? 'cancelled' : 'failed';
        $j['message'] = $cancelled() ? 'Cancelled.' : $ex->getMessage();
        @unlink($part);
    }
    @unlink(job_file($id) . '.cancel');
    job_put($j);
    if ($on_done) $on_done($j);
}

function sha256_progress(string $file, callable $tick): string {
    $h = hash_init('sha256'); $f = fopen($file, 'rb'); $total = filesize($file); $done = 0; $last = time();
    while (!feof($f)) {
        $b = fread($f, 8 << 20); if ($b === false) break;
        hash_update($h, $b); $done += strlen($b);
        if (time() - $last >= 2) { $last = time(); $tick($done, $total); }
    }
    fclose($f);
    return hash_final($h);
}
function ollama_upload_blob(string $file, string $digest, ?callable $tick = null): void {
    $url = OLLAMA_URL . "/api/blobs/sha256:$digest";
    $ch = curl_init($url);
    curl_setopt_array($ch, [CURLOPT_NOBODY => true, CURLOPT_RETURNTRANSFER => true, CURLOPT_TIMEOUT => 20]);
    curl_exec($ch); $have = (int)curl_getinfo($ch, CURLINFO_HTTP_CODE) === 200; curl_close($ch);
    if ($have) return;
    $fh = fopen($file, 'rb');
    $ch = curl_init($url);
    curl_setopt_array($ch, [CURLOPT_UPLOAD => true, CURLOPT_CUSTOMREQUEST => 'POST', CURLOPT_INFILE => $fh, CURLOPT_INFILESIZE => filesize($file),
        CURLOPT_HTTPHEADER => ['Content-Type: application/octet-stream', 'Expect:'], CURLOPT_RETURNTRANSFER => true, CURLOPT_TIMEOUT => 3600,
        CURLOPT_NOPROGRESS => $tick === null,
        CURLOPT_XFERINFOFUNCTION => function ($ch, $dlt, $dl, $ult, $ul) use ($tick) {
            static $last = 0;
            if ($tick && time() - $last >= 2) { $last = time(); $tick($ul, $ult); }
            return 0;
        }]);
    $r = curl_exec($ch); $code = (int)curl_getinfo($ch, CURLINFO_HTTP_CODE); $err = curl_error($ch);
    curl_close($ch); fclose($fh);
    if ($code !== 201 && $code !== 200) throw new ModelError('The local AI (Ollama) did not accept the model file' . ($code ? " (HTTP $code)" : '') . ($err ? ": $err" : '') . '. Is Ollama running?');
}
function ollama_create(array $req): void {
    $ch = curl_init(OLLAMA_URL . '/api/create');
    curl_setopt_array($ch, [CURLOPT_POST => true, CURLOPT_POSTFIELDS => json_encode($req, JSON_UNESCAPED_SLASHES), CURLOPT_RETURNTRANSFER => true,
        CURLOPT_HTTPHEADER => ['Content-Type: application/json'], CURLOPT_TIMEOUT => 1800]);
    $r = curl_exec($ch); $code = (int)curl_getinfo($ch, CURLINFO_HTTP_CODE); curl_close($ch);
    $last = null;
    foreach (preg_split('/\n/', trim((string)$r)) as $line) { $x = json_decode($line, true); if (is_array($x)) $last = $x; }
    if ($code !== 200 || isset($last['error'])) throw new ModelError('The local AI (Ollama) could not create the model: ' . ($last['error'] ?? "HTTP $code") . '. Ollama 0.5.5 or newer is needed.');
}

/** Answer the web request now and keep running $work afterwards (PHP-FPM), else hand it to a background PHP process. */
function run_after_response(array $response, string $job_id): void {
    $body = json_encode($response, JSON_UNESCAPED_UNICODE);
    if (function_exists('fastcgi_finish_request') && !getenv('ORACLE_JOB_CLI')) {
        http_response_code(200);
        header('Content-Type: application/json; charset=utf-8'); header('Cache-Control: no-store');
        header('Content-Length: ' . strlen($body));
        echo $body;
        session_write_close();
        fastcgi_finish_request();
        job_run($job_id);
        exit;
    }
    $cmd = escapeshellarg(ORACLE_PHP_CLI) . ' ' . escapeshellarg(__DIR__ . '/model-worker.php') . ' ' . escapeshellarg($job_id) . ' > /dev/null 2>&1 &';
    exec($cmd);
    http_response_code(200);
    header('Content-Type: application/json; charset=utf-8'); header('Cache-Control: no-store');
    echo $body;
    exit;
}
