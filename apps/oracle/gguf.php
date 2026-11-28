<?php
// SPDX-License-Identifier: GPL-2.0-only
// Copyright (C) 2026 Mythical Legends Publishing, LLC
// IPRPS Oracle - read a GGUF model file's header (never its weights): architecture, size, quantization,
// context length and the chat format its tokenizer was built for. Also used by the iprps-ai-models site page.

const GGUF_FILE_TYPES = [0 => 'F32', 1 => 'F16', 2 => 'Q4_0', 3 => 'Q4_1', 7 => 'Q8_0', 8 => 'Q5_0', 9 => 'Q5_1',
    10 => 'Q2_K', 11 => 'Q3_K_S', 12 => 'Q3_K_M', 13 => 'Q3_K_L', 14 => 'Q4_K_S', 15 => 'Q4_K_M', 16 => 'Q5_K_S',
    17 => 'Q5_K_M', 18 => 'Q6_K', 19 => 'IQ2_XXS', 20 => 'IQ2_XS', 21 => 'Q2_K_S', 22 => 'IQ3_XS', 23 => 'IQ3_XXS',
    24 => 'IQ1_S', 25 => 'IQ4_NL', 26 => 'IQ3_S', 27 => 'IQ3_M', 28 => 'IQ2_S', 29 => 'IQ2_M', 30 => 'IQ4_XS',
    31 => 'IQ1_M', 32 => 'BF16', 36 => 'TQ1_0', 37 => 'TQ2_0', 38 => 'MXFP4'];

/** Header of a .gguf file, or null if it isn't one. Reads at most $limit bytes. */
function gguf_info(string $path, int $limit = 64 << 20): ?array {
    $f = @fopen($path, 'rb');
    if (!$f) return null;
    $buf = ''; $pos = 0; $read = 0;
    $need = function (int $n) use ($f, &$buf, &$pos, &$read, $limit) {
        while (strlen($buf) - $pos < $n) {
            if ($read >= $limit) throw new RuntimeException('header too large');
            $chunk = fread($f, max(1 << 20, $n));
            if ($chunk === false || $chunk === '') throw new RuntimeException('file ends inside the header');
            $read += strlen($chunk);
            $buf = substr($buf, $pos) . $chunk; $pos = 0;
        }
    };
    $u32 = function () use (&$buf, &$pos, $need) { $need(4); $v = unpack('V', $buf, $pos)[1]; $pos += 4; return $v; };
    $u64 = function () use (&$buf, &$pos, $need) { $need(8); $v = unpack('P', $buf, $pos)[1]; $pos += 8; return $v; };
    $str = function () use (&$buf, &$pos, $need, $u64) { $n = $u64(); $need($n); $s = substr($buf, $pos, $n); $pos += $n; return $s; };
    $sizes = [0 => 1, 1 => 1, 2 => 2, 3 => 2, 4 => 4, 5 => 4, 6 => 4, 7 => 1, 10 => 8, 11 => 8, 12 => 8];
    try {
        $need(4);
        if (substr($buf, 0, 4) !== 'GGUF') { fclose($f); return null; }
        $pos = 4;
        $ver = $u32();
        if ($ver < 2) throw new RuntimeException('GGUF v1 is not supported');
        $u64(); $nkv = $u64();
        $meta = []; $tokens = [];
        for ($i = 0; $i < $nkv; $i++) {
            $key = $str(); $t = $u32();
            if ($t === 8) { $meta[$key] = $str(); continue; }
            if ($t === 9) {
                $at = $u32(); $n = $u64();
                if ($at === 8) {
                    $keep = $key === 'tokenizer.ggml.tokens';
                    for ($j = 0; $j < $n; $j++) { $s = $str(); if ($keep) $tokens[] = $s; }
                } else { $need($sizes[$at] * $n); $pos += $sizes[$at] * $n; }
                $meta[$key] = "[$n]";
                continue;
            }
            $sz = $sizes[$t] ?? throw new RuntimeException("unknown value type $t");
            $need($sz);
            $meta[$key] = match ($t) {
                0 => ord($buf[$pos]), 1 => unpack('c', $buf, $pos)[1], 2 => unpack('v', $buf, $pos)[1], 3 => unpack('s', $buf, $pos)[1],
                4 => unpack('V', $buf, $pos)[1], 5 => unpack('l', $buf, $pos)[1], 6 => unpack('g', $buf, $pos)[1], 7 => ord($buf[$pos]) !== 0,
                10 => unpack('P', $buf, $pos)[1], 11 => unpack('q', $buf, $pos)[1], 12 => unpack('e', $buf, $pos)[1],
            };
            $pos += $sz;
        }
    } catch (Throwable $e) { fclose($f); return null; }
    fclose($f);
    $arch = $meta['general.architecture'] ?? 'unknown';
    $vocab = array_flip($tokens);
    $family = match (true) {
        isset($vocab['<|start_header_id|>'], $vocab['<|eot_id|>']) => 'llama3',
        isset($vocab['<|im_start|>'], $vocab['<|im_end|>'])        => 'chatml',
        isset($vocab['<start_of_turn>'])                           => 'gemma',
        isset($vocab['<|user|>'], $vocab['<|end|>'])               => 'phi3',
        isset($vocab['[INST]'])                                    => 'mistral',
        default                                                    => 'auto',
    };
    $label = $meta['general.size_label'] ?? null;
    $params = $label && preg_match('/^(\d+(?:\.\d+)?)\s*B$/i', $label, $m) ? (float)$m[1] : null;
    return [
        'name' => $meta['general.name'] ?? null, 'architecture' => $arch, 'size_label' => $label, 'params_b' => $params,
        'quant' => GGUF_FILE_TYPES[$meta['general.file_type'] ?? -1] ?? null,
        'context' => $meta["$arch.context_length"] ?? null, 'template' => $family,
        'has_template' => isset($meta['tokenizer.chat_template']),
    ];
}

/** Parameters (billions) and quantization guessed from a file name like "Llama-3.2-3B-IPRPS.Q4_K_M.gguf". */
function gguf_name_guess(string $file): array {
    $base = basename(parse_url($file, PHP_URL_PATH) ?: $file);
    $p = preg_match('/(?<![\d.])(\d+(?:\.\d+)?)\s*[Bb](?![a-zA-Z])/', $base, $m) ? (float)$m[1] : null;
    $q = preg_match('/\b(I?Q\d(?:_[A-Z0-9]+)*|BF16|F16|F32)\b/i', str_replace(['.', '-'], ' ', $base), $m) ? strtoupper($m[1]) : null;
    return ['params_b' => $p, 'quant' => $q];
}
