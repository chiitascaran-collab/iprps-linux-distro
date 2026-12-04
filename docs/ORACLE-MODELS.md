# IPRPS Oracle: AI models (Models…)

The IPRPS Oracle runs on a local AI model (through Ollama) or on Claude (online). **Models…**, in the Oracle's top bar, lets each Session Master download more local models and choose the one their Oracle uses.

## What the dialog shows

- **This computer:** total memory, the memory free for a model, graphics memory (AMD and Intel Arc cards report it), free disk space, and the recommendation: the largest model size that fits, at Q4_K_M and at Q8_0.
  - *Free for a model* = the memory available now, plus the model Ollama already has loaded (it swaps models), minus 1.5 GB kept for the desktop, browser and database.
  - A model needs its file size, plus about 0.3 GB per billion parameters for the conversation (8K tokens), plus 0.5 GB.
  - Each model on the list gets a badge: **Fits well** (needs at most 85% of the free memory), **Tight** (close other programs) or **Too big** (can't be installed).
  - Without a graphics card, models over 8B answer slowly; the 3B–4B models are the quickest.
- **Your model list:** the IPRPS models from `https://infiniteplane.space/iprps-ai-models/` (refreshed every hour, or with **Refresh the IPRPS list**), and the models you added. **Hide from list** takes an IPRPS model off your list (**Show hidden IPRPS models** brings it back); **Delete from list** removes one you added. Each Session Master has their own list.
- **Download and install:** downloads the file, checks that it is a GGUF model (and its SHA-256 when the IPRPS list gives one), reads its chat format, and installs it in Ollama as `iprps-<id>`. One download at a time; the progress bar shows the speed and time left, and **Cancel** stops it. You can close the dialog or the Oracle: the download keeps going.
  - **Use a model for my Oracle when it's installed** switches your Oracle to it.
  - **Also make it this computer's default** installs it as `iprps-storyteller` too, the model every Session Master gets until they choose another. `sudo iprps-ai-model reset` puts back the IPRPS OS original.
- **Add a GGUF model:** paste the address of a `.gguf` file (a Hugging Face page link `…/blob/main/…gguf` is changed to its download link). Choose the chat format if the file doesn't say (Llama 3, ChatML, Gemma, Phi-3, Mistral); *automatic* reads it from the file.
- **Installed from the Oracle:** **Remove from computer** deletes the model from Ollama. The IPRPS default model is never removed here.

## After an update

The Oracle opens through `index.php`, which tells the browser not to keep the page and gives its `.css` and `.js` files new addresses with each version, so an update shows at once. Updates from before this change may still need one reload with **Ctrl+Shift+R** (close every Oracle window first if it opens in its own window).

## Where things are kept

- `/var/lib/iprps-oracle/` (made by the `iprps-oracle` package, owned by the web server): `catalog.json` (the last IPRPS list), `installed.json`, `jobs/` (download progress) and `downloads/` (a file while it downloads; deleted when it's installed).
- Each Session Master's list (hidden and added models) is the setting `oracle.model_list` in `user_settings`.
- Installing needs about twice the model's size free on disk for a moment (the download, then Ollama's copy).

## Settings (config.php, optional)

| Setting | Default |
|---|---|
| `ORACLE_CATALOG_URL` | `https://infiniteplane.space/iprps-ai-models/` |
| `ORACLE_DATA_DIR` | `/var/lib/iprps-oracle` |
| `ORACLE_RESERVE_GB` | `1.5` |

Needs Ollama 0.5.5 or newer (the `/api/create` with `files`).

## The model folder on infiniteplane.space

`ai/models-site/` has the files for the folder: see its README. Models trained from Llama 3.2 keep its license: their names start with "Llama" (for example `Llama-IPRPS-Oracle-3B.Q4_K_M.gguf`), the Llama license and notice go with them, and the folder's page says "Built with Llama".
