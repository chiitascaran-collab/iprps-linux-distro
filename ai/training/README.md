# IPRPS AI model training

Tools for building a custom IPRPS model for the IPRPS Oracle: making the training data, fine-tuning,
scoring each version, and installing the result. The base model is NVIDIA's **Llama 3.1 Nemotron Nano 4B v1.1**,
fine-tuned with Unsloth (LoRA) and exported as GGUF.

| Folder | What's in it |
|---|---|
| `dataset/` | `build_jsonl.py` and its generators: they turn the AI Training Files folder (the AI profiles, patches and First Edition rulebook) into `iprps_train.jsonl` and `iprps_eval.jsonl`. It also holds `canon.py` (brings the older profiles up to the current rules while they are read), `style.py` (the storytelling add-on, now included automatically), `supplements.py` (capped examples from the supplemental guidebooks) and `IPRPS_Core_Dictionary.md` (304 core terms). |
| `kit/` | `train_iprps.py` (fine-tuning and GGUF export), `score_model.py` with `iprps_testset.jsonl` (166 test questions with answer keys), `make_testset.py`, and `fix_chat_template.py` for older GGUF files |
| `oracle/` | `Modelfile` for installing a trained model as the Oracle's `iprps-storyteller` |
| `../../tools/model-loader/` | IPRPS Model Loader, a desktop app (Windows, macOS, Linux) for loading any GGUF model and chatting with it |

The training data itself (the source documents and the generated `.jsonl` files) is not in this repository.

## Steps

1. **Build the data** from the AI Training Files folder:
   ```
   python dataset/build_jsonl.py "<AI Training Files folder>" "<output folder>" "<Supplements folder>"
   ```
   Leave out the Supplements folder to build without the guidebooks. If several First Edition `.docx` files are in the
   folder, only the newest is used (by the date in its name). The build stops if a superseded rule is still in the text.
2. **Train.** You need an NVIDIA GPU with 8 GB or more and `pip install unsloth`. WSL2 is the most reliable setup on Windows.
   ```
   python kit/train_iprps.py --data "<output folder>" --run-name iprps-v6
   ```
   This writes `runs/iprps-v6/lora/` (the adapter) and `runs/iprps-v6/gguf/` (Q4_K_M and Q8_0 files with the right chat template).
3. **Score it** against a running llama-server, LM Studio or Ollama:
   ```
   llama-server -m runs/iprps-v6/gguf/<model>.Q4_K_M.gguf --port 8080 -c 8192
   python kit/score_model.py --label v6
   python kit/score_model.py --compare results_v5.json results_v6.json
   ```
4. **Install it in the Oracle** (Medium and Advanced): copy `oracle/Modelfile` next to the `.gguf` file, set its `FROM` line,
   then run `sudo iprps-ai-model install-modelfile Modelfile`. Undo with `sudo iprps-ai-model reset`.

## Chat format

The model uses the **Llama 3** chat format. Its tokenizer has no ChatML tokens (`<|im_start|>`, `<|im_end|>`), so a
model trained or loaded with ChatML never stops its replies. `train_iprps.py` sets the same Llama 3 template
that `fix_chat_template.py` writes into GGUF files. When no system message is given, that template uses the training
system prompt:

> You are the AI Session Master and rules assistant for the Infinite Plane Role Playing System (IPRPS) by Mythical
> Legends Publishing, LLC. You apply the official IPRPS AI profiles, profile patches, campaign patches and rules
> accurately, completely and in their intended tone.

## The training sessions so far

| Date | Dataset | What changed |
|---|---|---|
| 2026-11-18 | v1: 1,068 examples | Every AI profile and patch split into sections of under 4,096 tokens, with headers, tables of contents, index entries and repeated passages removed; 90/10 train/eval split |
| 2026-11-18 | v2: 9,127 examples | Added the First Edition rulebook and the IPRPS Glossary (7,961 one-term examples) |
| 2026-11-20 | Model check | The first GGUF exports carried NVIDIA's original chat template, which current llama.cpp can't parse ("Incorrect chat template"). In tests the model answered best in the Llama 3 format and never stopped in ChatML. `fix_chat_template.py` swaps the template in place (about 2 KB of the file; the original is backed up). IPRPS Model Loader was built and tested with the Q4_K_M model. |
| 2026-11-20 | v3: 3,061 examples | Glossary removed (it outweighed the rules and taught short glossary-style answers). Added the core dictionary and rule-checked worked examples: character builds, skill checks and contests, reaction rolls, all five combat systems, and spellcasting with the 107 official trap and anti-magick spells |
| 2026-11-20 | Training kit | `train_iprps.py`, the 137-question test set and `score_model.py`. The first glossary-trained model passed 2 of the first 8 questions. |
| 2026-11-21 | v4: 5,089 examples | Added 560 formula examples (242 of them Mana Pool), 288 builds of all 18 species in administrative, religious, combat and adventurer roles (including roles against their species' reputation), NPC reactions and behavior, weather effects on skills and spellcasting, and dungeon rooms and checks for solo and group play |
| 2026-11-29 | v5: 5,545 examples | v4 plus a storytelling add-on (`dataset/style.py`, 456 examples, 8.2%): 12 structures, tones and techniques (Hero's Journey, three-act, Story Circle, Five Room Dungeon, kishōtenketsu, mystery, Three-Clue Rule, heist, gothic horror, noir, fail forward, fronts and clocks), 27–37 examples each. Every example names its style in the request, 48 plain examples keep the default voice, all set in IPRPS with First Edition skill checks (71 rolls recalculated, no errors). Train on the full v5, then compare the rules score with v4 |
| 2026-12-27 | v6: 6,819 examples | **Current rules everywhere:** the December First Edition, Infinite Converge (seven Blur Levels, full Attribute and Skill, Shifts, platforms, margins), the Rock-Paper-Scissors rule (the loser deals no damage) and Dual-Die against Guard Value. Older profiles are corrected by `canon.py` as they are read. Converge duels went from 70 to 170, plus 40 on choosing a Blur Level. **Supplemental guidebooks:** 1,103 examples (16% of the examples, 12% of the text). Character builds now use general disadvantages only, so a Dwarf no longer gets Hollow Bones. Test set: 166 questions; `--compare` matches by question |

v4 contents: 1,166 document sections, 305 dictionary entries and 3,618 worked examples. Every roll total, DP total and
Mana Pool in the worked examples was recalculated by script, with no errors.

## Rules notes

- **The two rule books still differ in places.** The worked examples follow the **First Edition rulebook** where it differs from
  the Master AI Profile v6.0: attribute shifts are clamped by a table, and damage is scaled by a separate
  Effectiveness Roll. They also differ on Dual-Die wounds and critical ranges.
  For those terms, the dictionary gives both versions.
- **Infinite Converge, Rock-Paper-Scissors and Dual-Die attacks follow the First Edition only.** `canon.py` rewrites the
  older versions in the profiles, including the group-combat Rock-Paper-Scissors rule (its loser dealt quarter damage).
  The source files themselves are not changed.
- **The system prompt keeps its original wording** ("Role Playing", no hyphen), because the Oracle and the GGUF chat
  template send exactly that text. Everything else uses the hyphenated name.
- **Why the guidebooks are capped.** They hold about 7,000 entries. All of them would outweigh the rules, as the glossary
  did in v2. `CAPS` in `supplements.py` sets the amounts. Left out: "G" and "V5" repeats of an entry, and the apothecary
  list that Gear & Equipment repeats.
- **Intimacy gear and will-altering potions** have their own topic (`intimacy`, 82 examples) and stay out of ordinary gear
  and apothecary answers. Potions that take away someone's choice carry a Session Master note, marked as not part of the
  entry. Set `CAPS["intimacy"]` to `(0, 0, 0)` for an all-ages model.
- **Interpretations** where the documents give no exact rule:
  - The five NPC Social Behavior inputs and the Weather Engine's mood modifiers are added to the Reaction Roll.
  - Weather Potency is added to spell damage after the Effectiveness Roll.
  - A miscast check (when Stability is below −2) is a d20 roll where 1–6 means a miscast.
  - Solo play gets about half the dungeon spawn budget.
