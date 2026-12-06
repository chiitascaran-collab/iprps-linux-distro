<?php
// SPDX-License-Identifier: GPL-2.0-only
// Copyright (C) 2026 Mythical Legends Publishing, LLC
// The IPRPS AI model list, for https://infiniteplane.space/iprps-ai-models/
//
// Put this file, gguf.php and the .gguf model files in the folder. The page lists every .gguf file there.
//   index.php                 a page for people, with download links
//   index.php?format=json     the list the IPRPS Oracle reads (Models… in the Oracle)
// Each model's details are read from its file (name, size in parameters, quantization, chat format).
// models.json (optional) adds or changes details by file name: name, description, for ("oracle",
// "session-master" or "both"), released (YYYY-MM-DD), sha256, template, params_b, hidden (true leaves it off).
// The details read from the files are cached in .models-cache.json; delete it to read them again.

require __DIR__ . '/gguf.php';

$dir = __DIR__;
$extra = json_decode((string)@file_get_contents("$dir/models.json"), true);
$extra = is_array($extra) ? ($extra['models'] ?? $extra) : [];
$byFile = [];
foreach ($extra as $k => $e) if (is_array($e)) $byFile[is_string($k) ? $k : ($e['file'] ?? '')] = $e;

$cacheFile = "$dir/.models-cache.json";
$cache = json_decode((string)@file_get_contents($cacheFile), true) ?: [];
$changed = false;
$models = [];
foreach (glob("$dir/*.gguf") ?: [] as $path) {
    $file = basename($path);
    $e = $byFile[$file] ?? [];
    if (!empty($e['hidden'])) continue;
    $size = filesize($path); $mtime = filemtime($path);
    $key = "$file|$size|$mtime";
    if (!isset($cache[$key])) {
        $info = gguf_info($path) ?: [];
        $cache[$key] = ['params_b' => $info['params_b'] ?? null, 'quant' => $info['quant'] ?? null, 'template' => $info['template'] ?? 'auto',
                        'context' => $info['context'] ?? null, 'architecture' => $info['architecture'] ?? null, 'gguf' => (bool)$info];
        $changed = true;
    }
    $c = $cache[$key];
    if (!$c['gguf']) continue;               // not a GGUF model (or an unfinished upload)
    $guess = gguf_name_guess($file);
    $models[] = array_filter([
        'id' => strtolower(trim(preg_replace('/[^a-z0-9]+/i', '-', pathinfo($file, PATHINFO_FILENAME)), '-')),
        'name' => $e['name'] ?? pathinfo($file, PATHINFO_FILENAME),
        'file' => $file,
        'size_bytes' => $size,
        'params_b' => $e['params_b'] ?? $c['params_b'] ?? $guess['params_b'],
        'quant' => $e['quant'] ?? $c['quant'] ?? $guess['quant'],
        'template' => $e['template'] ?? $c['template'],
        'context' => $c['context'],
        'architecture' => $c['architecture'],
        'for' => $e['for'] ?? 'oracle',
        'description' => $e['description'] ?? null,
        'released' => $e['released'] ?? date('Y-m-d', $mtime),
        'sha256' => $e['sha256'] ?? null,
    ], fn($v) => $v !== null);
}
if ($changed) {
    $keep = [];
    foreach (glob("$dir/*.gguf") ?: [] as $p) { $k = basename($p) . '|' . filesize($p) . '|' . filemtime($p); if (isset($cache[$k])) $keep[$k] = $cache[$k]; }
    @file_put_contents($cacheFile, json_encode($keep));
}
usort($models, fn($a, $b) => strcmp($b['released'], $a['released']) ?: strcmp($a['name'], $b['name']));

if (($_GET['format'] ?? '') === 'json') {
    header('Content-Type: application/json; charset=utf-8');
    header('Cache-Control: public, max-age=300');
    header('Access-Control-Allow-Origin: *');
    echo json_encode(['publisher' => 'Mythical Legends Publishing, LLC', 'updated' => date('c'), 'models' => $models],
                     JSON_PRETTY_PRINT | JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE);
    exit;
}
$h = fn($s) => htmlspecialchars((string)$s, ENT_QUOTES);
$gb = fn($b) => number_format($b / 1073741824, 1) . ' GB';
$fmt = ['llama3' => 'Llama 3', 'chatml' => 'ChatML', 'gemma' => 'Gemma', 'phi3' => 'Phi-3', 'mistral' => 'Mistral', 'auto' => ''];
?><!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>IPRPS AI Models — Infinite Plane</title>
<style>
body { margin: 0; background: #0b0e1a; color: #e6e3d6; font: 16px/1.5 system-ui, sans-serif; }
main { max-width: 900px; margin: 0 auto; padding: 32px 20px; }
h1 { font-family: Georgia, serif; color: #f1d58c; margin: 0 0 6px; }
p.lead { color: #9aa0bf; margin-top: 0; }
.m { border: 1px solid #2a3260; border-radius: 12px; padding: 14px 18px; margin: 14px 0; background: #161c38; }
.m h2 { margin: 0; font-size: 1.15rem; } .facts { color: #9aa0bf; font-size: .9rem; margin: 4px 0 8px; }
a { color: #4fc3c7; } .dl { display: inline-block; padding: 6px 14px; border-radius: 8px; background: #d9b45a; color: #0b0e1a; font-weight: 600; text-decoration: none; }
code { background: #121731; padding: 1px 5px; border-radius: 4px; }
</style></head><body><main>
<h1>IPRPS AI Models</h1>
<p class="lead">Models trained on the Infinite Plane Role-Playing System™ (IPRPS) by Mythical Legends Publishing, LLC, for the IPRPS Oracle and the AI Session Master.
In IPRPS OS, open the <b>IPRPS Oracle</b> and choose <b>Models…</b> to download and use them. They are GGUF files and also work in other programs that run GGUF models, such as the IPRPS Model Loader, Ollama and llama.cpp.</p>
<?php if (!$models): ?><p>No models yet.</p><?php endif; ?>
<?php foreach ($models as $m): ?>
<div class="m">
  <h2><?= $h($m['name']) ?></h2>
  <div class="facts"><?= $h(implode(' · ', array_filter([isset($m['params_b']) ? $m['params_b'] . 'B parameters' : '', $m['quant'] ?? '', $gb($m['size_bytes']),
      ($fmt[$m['template'] ?? 'auto'] ?? '') ? $fmt[$m['template']] . ' chat format' : '', $m['for'] === 'session-master' ? 'AI Session Master' : ($m['for'] === 'both' ? 'Oracle and AI Session Master' : 'Oracle'),
      $m['released'] ?? '']))) ?></div>
  <?php if (!empty($m['description'])): ?><p><?= $h($m['description']) ?></p><?php endif; ?>
  <a class="dl" href="<?= $h(rawurlencode($m['file'])) ?>" download>Download <?= $h($m['file']) ?></a>
  <?php if (!empty($m['sha256'])): ?><div class="facts">SHA-256 <code><?= $h($m['sha256']) ?></code></div><?php endif; ?>
</div>
<?php endforeach; ?>
<?php if (array_filter($models, fn($m) => ($m['architecture'] ?? '') === 'llama' || stripos($m['file'], 'llama') !== false)): ?>
<p class="facts"><b>Built with Llama.</b> Llama 3.2 is licensed under the Llama 3.2 Community License, Copyright © Meta Platforms, Inc. All Rights Reserved.<?php if (is_file(__DIR__ . '/LICENSE-llama3.2.txt')): ?> <a href="LICENSE-llama3.2.txt">License</a>.<?php endif; ?></p>
<?php endif; ?>
<p class="facts">For programs: <a href="?format=json">this list as JSON</a>.</p>
<p class="facts">Infinite Plane Role-Playing System™ (IPRPS) is a trademark of Mythical Legends Publishing, LLC (U.S. trademark application Serial No. 50254010).</p>
</main></body></html>
