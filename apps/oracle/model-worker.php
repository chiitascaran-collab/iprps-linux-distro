<?php
// SPDX-License-Identifier: GPL-2.0-only
// Copyright (C) 2026 Mythical Legends Publishing, LLC
// IPRPS Oracle - runs one model download and install in the background:  php model-worker.php <job id>
// Used when PHP isn't running under PHP-FPM (which keeps working after it answers the page instead).
if (PHP_SAPI !== 'cli') { http_response_code(404); exit; }
require __DIR__ . '/config.php';
require __DIR__ . '/models.php';
job_run((string)($argv[1] ?? ''));
