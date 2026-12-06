<?php
// SPDX-License-Identifier: GPL-2.0-only
// Copyright (C) 2026 Mythical Legends Publishing, LLC
// IPRPS AI Session Master - serves index.html so that browsers always show the installed version after an update:
// the page itself is never kept from an earlier visit, and each of its .css and .js files gets ?v=<its date>,
// so a new version is a new address the browser can't have kept.
// Apache's DirectoryIndex lists index.php before index.html, so "ai-session-master/" opens this.
header('Content-Type: text/html; charset=utf-8');
header('Cache-Control: no-cache');
$html = (string)@file_get_contents(__DIR__ . '/index.html');
echo preg_replace_callback('/\b(href|src)="([a-z0-9_.-]+\.(?:css|js))"/i', function ($m) {
    $t = @filemtime(__DIR__ . '/' . $m[2]);
    return $t ? "{$m[1]}=\"{$m[2]}?v=$t\"" : $m[0];
}, $html);
