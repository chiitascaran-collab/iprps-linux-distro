<?php
// SPDX-License-Identifier: GPL-2.0-only
// Copyright (C) 2026 Mythical Legends Publishing, LLC
// IPRPS AI Session Master - settings. Change these here, not in the other files.
//
// The AI Session Master uses the IPRPS Oracle's engine (oracle/config.php and oracle/llm.php): the same
// local model (Ollama), the same Claude models and the same key vault (the Session Master's own Anthropic key).

$ORACLE_DIR = getenv('AISM_ORACLE_DIR') ?: __DIR__ . '/../oracle';
require_once $ORACLE_DIR . '/config.php';
require_once $ORACLE_DIR . '/llm.php';

// ---------------------------------------------------------------- the CEREBRUM DATABASE
// Files live here, one folder per kind (written by the web server). The database keeps their index and digests.
define('CEREBRUM_DIR', getenv('AISM_CEREBRUM_DIR') ?: '/var/lib/iprps-cerebrum');
// Where Sync downloads from: the Infinite Plane Rooms' CEREBRUM (a folder listing per kind).
define('CEREBRUM_SYNC_URL', getenv('AISM_SYNC_URL') ?: 'https://infiniteplane.space/Rooms/table/cerebrum/');
// Files Sync leaves out (one name or pattern per line, e.g.  COMPANION_*  or  profiles/ROLEPLAY_*). Optional.
define('CEREBRUM_SYNC_EXCLUDE', getenv('AISM_SYNC_EXCLUDE') ?: '/etc/iprps/cerebrum-sync-exclude');

// Folders, in the order shown, with what they hold. "data" is the AI's own working folder (its file tools).
const CEREBRUM_FOLDERS = [
    'profiles'        => ['AI Profiles', 'Foundation profiles and overlays: who the AI is and how it runs the game'],
    'patches'         => ['Profile patches', 'Campaign, setting and system patches layered on a profile'],
    'run_patches'     => ['Session run patches', 'One session or adventure run: scenes, beats, NPCs (.srpatch)'],
    'capstones'       => ['Capstones', 'Session Master and player capstones: the final word on the run'],
    'campaigns'       => ['Campaigns', 'Campaign frameworks and arcs'],
    'triggers'        => ['Triggers', 'Events and overlays that fire on conditions'],
    'script_programs' => ['Script programs', 'IPRPS command scripts (.ipcmd)'],
    'data'            => ['AI files', 'Files the AI Session Master writes itself: notes, ledgers, state'],
];
// Synced from the server (data is local only)
const CEREBRUM_SYNC_FOLDERS = ['profiles', 'patches', 'run_patches', 'capstones', 'campaigns', 'triggers', 'script_programs'];
const CEREBRUM_EXTS = ['txt', 'md', 'ipai', 'iprps', 'json', 'srpatch', 'capstone', 'pcapstone', 'ipcmd'];
const CEREBRUM_MAX_FILE = 4 * 1024 * 1024;     // one file

// ---------------------------------------------------------------- how much goes to the model
// Claude reads the full files (with prompt caching, so a loaded stack is paid for in full only once in a while).
const AISM_CLAUDE_STACK_MAX = 520000;          // characters of loaded files (~130K tokens); more uses digests
const AISM_CLAUDE_MAX_TOKENS = 3000;
// The local model (8K tokens in all) reads condensed digests instead.
const AISM_LOCAL_STACK_MAX  = 12000;           // characters of digests
const AISM_LOCAL_CTX        = 8192;
const AISM_DIGEST_TARGET    = 2400;            // characters per digest (about 600 tokens)
const AISM_CHUNK            = 9000;            // characters per piece when the local model condenses a long file
// The conversation the model sees each turn
const AISM_HISTORY_MSG      = 40;
const AISM_HISTORY_CLAUDE   = 40000;           // characters
const AISM_HISTORY_LOCAL    = 5000;
const AISM_MEMORY_MAX       = 6000;            // the AI's memory ledger and campaign memory
const AISM_READ_FILE_MAX    = 20000;           // a file the AI reads with [READ_FILE] (local model: a quarter)

// The IPRPS Table talks to table.php with a shared secret; only its SHA-256 is stored here for PHP.
define('AISM_TABLE_TOKEN_HASH', getenv('AISM_TABLE_TOKEN_HASH_FILE') ?: '/etc/iprps/aism-table.hash');

// ---------------------------------------------------------------- tables
function aism_db(): PDO {
    static $done = false;
    $db = oracle_db();
    if ($done) return $db;
    llm_tables($db);
    $db->exec("CREATE TABLE IF NOT EXISTS aism_files (
        id          INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
        folder      VARCHAR(40) NOT NULL,
        name        VARCHAR(190) NOT NULL,
        size        INT UNSIGNED NOT NULL DEFAULT 0,
        sha         CHAR(64) NOT NULL DEFAULT '',
        source      ENUM('server','local','ai') NOT NULL DEFAULT 'local',
        server_sha  CHAR(64) NULL,
        digest      MEDIUMTEXT NULL,
        digest_sha  CHAR(64) NULL,
        digest_by   VARCHAR(120) NULL,
        mode_hint   VARCHAR(20) NULL,
        updated_at  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
        UNIQUE KEY (folder, name)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4");
    $db->exec("CREATE TABLE IF NOT EXISTS aism_runs (
        id          INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
        user_id     INT NOT NULL,
        name        VARCHAR(160) NOT NULL,
        model       VARCHAR(160) NULL,
        mode        ENUM('auto','assistant','tool','autonomous') NOT NULL DEFAULT 'auto',
        venue       ENUM('solo','table') NOT NULL DEFAULT 'solo',
        campaign_id INT UNSIGNED NULL,
        stack       TEXT NOT NULL,
        player_name VARCHAR(80) NULL,
        notes       TEXT NULL,
        created_at  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
        INDEX (user_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4");
    $db->exec("CREATE TABLE IF NOT EXISTS aism_messages (
        id          BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
        run_id      INT UNSIGNED NOT NULL,
        role        ENUM('user','assistant','event') NOT NULL,
        speaker     VARCHAR(80) NULL,
        content     MEDIUMTEXT NOT NULL,
        extra       TEXT NULL,
        created_at  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
        INDEX (run_id, id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4");
    $db->exec("CREATE TABLE IF NOT EXISTS aism_memory (
        id          BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
        run_id      INT UNSIGNED NOT NULL,
        text        TEXT NOT NULL,
        created_at  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
        INDEX (run_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4");
    // Which run sits at the IPRPS Table (one table per computer)
    $db->exec("CREATE TABLE IF NOT EXISTS aism_table (
        id          TINYINT UNSIGNED PRIMARY KEY,
        run_id      INT UNSIGNED NULL,
        user_id     INT NULL,
        updated_at  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4");
    // Messages to the display may come from here (oracle_schema made display_items)
    $done = true;
    return $db;
}

// The Oracle's api.php defines this; llm.php needs it for the local model.
if (!function_exists('ollama')) {
    function ollama(string $path, ?array $body = null, int $timeout = 10): ?array {
        $ch = curl_init(OLLAMA_URL . $path);
        curl_setopt_array($ch, [CURLOPT_RETURNTRANSFER => true, CURLOPT_TIMEOUT => $timeout, CURLOPT_CONNECTTIMEOUT => 3]);
        if ($body !== null) {
            curl_setopt($ch, CURLOPT_POSTFIELDS, json_encode($body));
            curl_setopt($ch, CURLOPT_HTTPHEADER, ['Content-Type: application/json']);
        }
        $r = curl_exec($ch);
        $code = curl_getinfo($ch, CURLINFO_HTTP_CODE);
        curl_close($ch);
        if ($r === false || $code >= 400) return null;
        return json_decode($r, true);
    }
}
