<?php
// SPDX-License-Identifier: GPL-2.0-only
// Copyright (C) 2026 Mythical Legends Publishing, LLC
// IPRPS AI Session Master - dice for the AI's own rolls (the same expressions as the IPRPS Table: 2d6+3, d20, 4d6kh3, 1d6!, d%).

function aism_explode(int $sides): int {
    $t = 0; $n = 0;
    do { $r = random_int(1, $sides); $t += $r; $n++; } while ($sides > 1 && $r === $sides && $n < 21);
    return $t;
}

// Returns ['total' => int, 'detail' => 'the dice rolled', 'expr' => 'tidy expression']; throws InvalidArgumentException.
function aism_roll(string $src): array {
    $s = strtolower(preg_replace('/\s+/', '', $src));
    if ($s === '') throw new InvalidArgumentException('No dice');
    if (strlen($s) > 60) throw new InvalidArgumentException('That roll is too long');
    if ($s[0] !== '+' && $s[0] !== '-') $s = '+' . $s;
    $total = 0; $dice = 0; $pos = 0; $parts = [];
    $re = '/\G([+-])(?:(\d*)d(\d+|%)(!)?(?:k([hl])(\d+))?|(\d+))/';
    while ($pos < strlen($s) && preg_match($re, $s, $m, 0, $pos)) {
        $pos += strlen($m[0]);
        $sign = $m[1] === '-' ? -1 : 1;
        $sg = $sign < 0 ? '−' : '+';
        if (isset($m[7]) && $m[7] !== '') { $n = min(100000, (int)$m[7]); $total += $sign * $n; $parts[] = "$sg $n"; continue; }
        $n = $m[2] === '' ? 1 : (int)$m[2];
        $sides = $m[3] === '%' ? 100 : (int)$m[3];
        if ($n < 1 || $n > 100) throw new InvalidArgumentException('At most 100 dice at once');
        if ($sides < 2 || $sides > 1000) throw new InvalidArgumentException('Dice have 2 to 1000 sides');
        if (($dice += $n) > 200) throw new InvalidArgumentException('Too many dice');
        $rolls = [];
        for ($i = 0; $i < $n; $i++) $rolls[] = !empty($m[4]) ? aism_explode($sides) : random_int(1, $sides);
        $shown = implode(', ', $rolls);
        if (!empty($m[5])) {
            $k = max(1, min($n, (int)$m[6]));
            $order = array_keys($rolls);
            usort($order, fn($a, $b) => $m[5] === 'h' ? $rolls[$b] <=> $rolls[$a] : $rolls[$a] <=> $rolls[$b]);
            $keep = array_flip(array_slice($order, 0, $k));
            $shown = implode(', ', array_map(fn($v, $i) => isset($keep[$i]) ? (string)$v : "($v)", $rolls, array_keys($rolls)));
            $rolls = array_values(array_intersect_key($rolls, $keep));
        }
        $total += $sign * array_sum($rolls);
        $parts[] = "$sg {$n}d{$m[3]}" . ($m[4] ?? '') . (!empty($m[5]) ? "k{$m[5]}{$m[6]}" : '') . " [$shown]";
    }
    if ($pos !== strlen($s)) throw new InvalidArgumentException("Can't read the dice \"$src\"");
    return ['total' => $total, 'detail' => preg_replace('/^\+ /', '', implode(' ', $parts)),
            'expr' => trim(preg_replace('/([+-])/', ' $1 ', ltrim($s, '+')))];
}
