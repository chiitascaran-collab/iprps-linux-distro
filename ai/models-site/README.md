# The IPRPS AI model folder (infiniteplane.space/iprps-ai-models)

Upload these to `https://infiniteplane.space/iprps-ai-models/`, next to the `.gguf` model files:

- `index.php`: the folder's page. People see each model with a download link; `?format=json` is the list the IPRPS Oracle reads (**Models…** in the Oracle).
- `gguf.php`: reads each model's details from its file (size in parameters, quantization, chat format, context). The same file as `apps/oracle/gguf.php`.
- `models.json` (optional): better names, descriptions and more, by file name. Keys: `name`, `description`, `for` (`oracle`, `session-master` or `both`), `released` (YYYY-MM-DD), `sha256` (the Oracle checks it), `template` (`llama3`, `chatml`, `gemma`, `phi3`, `mistral`), `params_b`, `hidden` (`true` leaves the file off the list).

To add a model, upload its `.gguf` file (and add it to `models.json` if you want). Files that aren't GGUF models, or are still uploading, are left off. The details read from the files are cached in `.models-cache.json`; it updates itself when a file changes.

Name files like `Llama-IPRPS-Oracle-3B.Q4_K_M.gguf`: the Oracle uses the name for the model's ID, and reads the size and quantization from it when a list doesn't give them. **Models trained from Llama 3.2** (or its outputs) must have names that start with "Llama", come with the Llama 3.2 license and notice, and say "Built with Llama" (the page shows that line when a model is a Llama model). Upload `LICENSE-llama3.2.txt` to the folder too.

A SHA-256 for `models.json`: `sha256sum Llama-IPRPS-Oracle-3B.Q4_K_M.gguf` (Linux) or `Get-FileHash Llama-IPRPS-Oracle-3B.Q4_K_M.gguf` (PowerShell).

Without PHP, the Oracle reads `models.json` (every entry needs its file name as the key), and without that, the `.gguf` links on the folder's page.
