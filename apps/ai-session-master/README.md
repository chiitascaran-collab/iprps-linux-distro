# IPRPS AI Session Master

An AI Session Master for IPRPS OS (Medium and Advanced). The Session Master loads AI profiles, profile patches, session run patches, triggers, script programs and capstones from the **CEREBRUM DATABASE** into a **run**; what's loaded decides whether the AI is an **Assistant**, a **Tool** or an **Autonomous Session Master**, for solo play here or a group at the IPRPS Table.

| File | What it does |
| --- | --- |
| `index.html`, `index.php`, `aism.js`, `aism.css` | The page: Play, CEREBRUM DATABASE, Run setup. `?embed=table` is the Table console's drawer |
| `api.php` | The page's JSON API (Universal Login) |
| `table.php` | The IPRPS Table's door: localhost only, with the secret from `/etc/iprps/aism-table.token` (PHP sees only its SHA-256) |
| `config.php` | Settings: CEREBRUM folder and Sync address, how much goes to each model, the database tables |
| `cerebrum.php` | Files, index, Sync from the Rooms, digests (Condense) |
| `engine.php` | Runs, modes, the prompt, the model call (Claude with prompt caching, or Ollama), the AI's tags |
| `dice.php` | The AI's dice (same expressions as the IPRPS Table) |

It needs the IPRPS Oracle (`../oracle/config.php`, `../oracle/llm.php`): the same local model, Claude models and key vault.

**Tags the AI can use:** `[ROLL: expr | label]`, `[ASK_ROLL: Name | expr | why]`, `[MEMORY: fact]`; at the Table `[PRIVATE: Name] … [/PRIVATE]`, `[TO_SM] … [/TO_SM]`, `[SHOW: Title] … [/SHOW]`; with Claude `[WRITE_FILE: path] … [/WRITE_FILE]`, `[READ_FILE: path]`, `[LIST_FILES]`, `[DELETE_FILE: path]`, `[RENAME_FILE: a -> b]` inside `data/`. A CEREBRUM file can ask for a mode with a line `AISM_MODE: autonomous` (or `assistant`, `tool`).

Tests: `python3 tests/ai-session-master/test_aism.py <db.php>`. Build guide 12.17; Session Master manual, Chapter 8.
