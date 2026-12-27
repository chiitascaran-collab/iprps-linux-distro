# SPDX-License-Identifier: GPL-2.0-only
# Copyright (C) 2026 Mythical Legends Publishing, LLC
"""Brings older AI profiles up to the current First Edition rules before they are used for training.

The source files are not changed; build_jsonl.py passes each one through apply(). Current rules (December 2026):
  - Infinite Converge (older name: Infinite Convergence): Blur 0-6 = 1d50, 1d30, 1d20, 2d10, 3d8, 4d6, 6d4;
    Total = Dice + full Attribute + full Skill (up to the Blur Cap); d30 is a step on the Shift ladder;
    margins 0-4 Tie, 5-14 Narrow, 15-29 Strong, 30+ Overwhelming.
  - Rock-Paper-Scissors: winner x1.5, tie normal damage, loser takes full damage and deals none.
  - Dual-Die: 1d20 + full Attribute + full Skill against Guard Value.
  - Spelling: nanyte; Infinite Plane Role-Playing System.
"""
import re

BLUR = [("Glacial", "1d50", 50), ("Heavy", "1d30", 30), ("Balanced", "1d20", 20), ("Precise", "2d10", 10),
        ("Rapid", "3d8", 8), ("Swift", "4d6", 6), ("Flurry", "6d4", 4)]
STYLE = ["All or nothing. Highest ceiling, lowest floor.", "A powerful, deliberate swing.", "Controlled and professional.",
         "A technical, two-beat attack.", "Several fast strikes.", "Light cuts and feints.",
         "Overwhelming quantity. Weak against heavy armor."]
LADDER = "d4 → d6 → d8 → d10 → d12 → d20 → d30 → d50 → d100"
BLUR_TABLE = "| Blur | Name | Dice | Blur Cap | Style |\n|---|---|---|---|---|\n" + "\n".join(
    f"| {i} | {n} | {d} | +{c} | {STYLE[i]} |" for i, (n, d, c) in enumerate(BLUR))
MARGINS = """| Margin | Result | What Happens |
|---|---|---|
| 0 to 4 | Tie | Both strikes land. Both sides are wounded, disarmed or thrown back, as the SM decides. |
| 5 to 14 | Narrow | The winner disarms the loser, knocks them out or forces them to yield. The loser lives. |
| 15 to 29 | Strong | The winner chooses to kill, disarm or knock out. |
| 30 or more | Overwhelming | A clean, decisive strike. The winner chooses the outcome. |

**Catastrophic loss:** if the loser is mounted or in a vehicle, the margin is 5 or more, and any of the winner's dice exploded, the loser's mount falls or vehicle is destroyed as well."""

PART13 = f"""## PART 13 — INFINITE CONVERGE (THE 5TH COMBAT SYSTEM)

A single-roll duel system that settles a one-on-one clash in one simultaneous exchange. Use it for duels, showdowns, jousts, dogfights and final blows. For groups, use another mode.

**Total = Dice (with explosions) + Attribute + Skill (up to the Blur Cap).** Use the full scores from the character sheet. The higher total wins, and the result bypasses HP.

### 13.1 BLUR LEVELS

Both fighters secretly choose a Blur Level and reveal together. A low Blur is one slow, perfect strike with room for skill. A high Blur is many small dice, more explosions and little room for skill.

{BLUR_TABLE}

### 13.2 ADVANTAGES AND DISADVANTAGES (SHIFTS)

Each advantage raises the die size one step (Shift Up). Each disadvantage lowers it one step (Shift Down). Ups and Downs cancel out. The number of dice never changes, and the Blur Cap follows the new die.

Steps: {LADDER}. Example: 4d6 with one Shift Up becomes 4d8, cap +8. 1d20 with one Shift Down becomes 1d12, cap +12.

Shift Up: high ground, longer weapon reach, striking from ambush, a magickal aura cast beforehand, mastery of the surroundings.
Shift Down: bad footing, drawing from a poor angle, blinded, injured (HP below one-third of maximum), exhausted.

### 13.3 EXPLODING DICE

Any die that lands on its highest number explodes: roll it again and add the result, with no limit. In space, dice also explode on a 1.

### 13.4 THE BLUR CAP

The most skill a fighter can add equals the highest number on the die rolled. Skill 25 adds all 25 at Glacial or Heavy, 20 at Balanced and only 4 at Flurry. The attribute is never capped.

### 13.5 RESOLUTION

Subtract the lower total from the higher total and read the margin.

{MARGINS}

After a Tie, a second clash may follow; both sides count as injured and take one Shift Down. In a contest or honor duel, the winner may only disarm, knock out or force a yield.

### 13.6 PLATFORMS, MOUNTS AND VEHICLES

| Platform Class | Blur Allowed | Examples |
|---|---|---|
| Heavy | 0 to 2 | Heavy armor, tanks, warships, war elephants |
| Medium | 1 to 4 | Standard infantry, warhorses, galleons |
| Agile | 3 to 6 | Rapier duelists, light fighters, wyverns, skiffs |

**Handling:** a mount or vehicle adds +2 to +10 to Riding, Mounted Combat or Piloting before the Blur Cap is applied.

| Domain | Effect |
|---|---|
| Land | Shift Up on terrain you are built for; Shift Down on hazardous terrain. |
| Air | Shift Up if you begin at higher altitude. |
| Water Surface | Shift Up attacking from behind; Shift Down for Medium and Agile vessels in rough seas. |
| Water Depth | One Shift Down per depth tier below your Pressure Rating. If dice would drop below d4, the hull or body is crushed and you lose at once. |
| Space | Dice explode on their highest number and also on a 1. |
"""

MASTER35 = f"""### 3.5 — Infinite Converge (Mode 5)

A single-roll decisive system for duels, climactic moments, chases, and vehicular combat.

**Mechanic:** Each combatant secretly selects a Blur Level. It sets the dice rolled, and the die's highest number (the Blur Cap) limits how much skill can be added.

{BLUR_TABLE}

**Resolution:** `Dice Result + Attribute + Skill (up to the Blur Cap) = Final Total`. Highest total wins instantly, and the result bypasses HP. A die that lands on its highest number explodes: roll it again and add.

{MARGINS}

**Example:** A Samurai (DEX 14, Blades 22) declares an iaijutsu strike at Balanced (1d20). A Bandit (STR 12, Blades 4) swings wildly at Glacial (1d50). The Samurai rolls 14 + 14 + 20 (skill 22, capped at 20) = 48. The Bandit rolls 9 + 12 + 4 = 25. Margin 23, Strong: the Samurai wins in a single flash of steel and chooses the outcome.

---

"""

EXAMPLES_AUTO = """#### Worked Example A — Melee: Bearfolk vs. Catfolk

**Setup:** Bearfolk (Heavy; STR 18, Blades 15) vs. Catfolk Assassin (Agile; DEX 16, Blades 5).

**Blur Commitment:** Bearfolk → Level 1 (1d30, cap +30). Catfolk → Level 6 (6d4, cap +4).

**Shift:** the Catfolk drops from the rafters, high ground, so her 6d4 shifts up to **6d6** (cap +6).

**The Roll:**
- Bearfolk (1d30): rolls **8**. Total: 8 + 18 + 15 = **41**
- Catfolk (6d6): rolls 2, 3, 5, 1, 6, 6. The two 6s explode into 4 and 6; the new 6 explodes into 2. Dice = 35. Total: 35 + 16 + 5 = **56**

**Result — 56 vs. 41:** margin 15, Strong. The Catfolk wins and chooses to disarm rather than kill.

---

#### Worked Example B — Magick: Grandmage Duel

**Setup:** Pyromancer (INT 16, Pyromancy 25) vs. Void-Caster (INT 17, Void Magick 22). Both commit to **Level 0 (1d50, cap +50)**.

**Shift:** the Pyromancer draws power from a nearby volcano, so 1d50 shifts up to **1d100** (cap +100).

**The Roll:**
- Void-Caster (1d50): rolls **42**. Total: 42 + 17 + 22 = **81**
- Pyromancer (1d100): rolls **60**. Total: 60 + 16 + 25 = **101**

**Result — 101 vs. 81:** margin 20, Strong. The volcano-fed spell shatters the Void-Caster's magick.

"""

def _blur_rows(text):
    """Old seven-row Blur tables (| 0 | 1d50 | style | +50 |) become the current names, dice and caps."""
    def row(m):
        i = int(m.group(3)); n, d, c = BLUR[i]
        return f"| {i} | {d} | {n}: {STYLE[i][0].lower()}{STYLE[i][1:]} | +{c} |"
    pat = re.compile(r"^(\| )(\*\*Level )?([0-6])(\*\*)? \| (\d+d\d+) \|(.*\+\d+(?: max)? \|)$", re.M)
    return pat.sub(row, text)

LIT = [
    # Rock-Paper-Scissors
    ("| Advantage (you win) | Base × 1.5 | Base × 0.5 |", "| Advantage (you win) | Base × 1.5 | None |"),
    ("| Disadvantage (you lose) | Base × 0.5 | Base × 1.5 |", "| Disadvantage (you lose) | None | Base × 1.5 |"),
    ("attack fails completely, take double disadvantage damage plus negative effect", "attack fails completely, take double the winner's damage plus negative effect"),
    ("Attack fails; take double disadvantage damage; suffer negative effect.", "Attack fails; take double the winner's damage; suffer negative effect."),
    ("attack fails; take double disadvantage damage; suffer a negative effect", "attack fails; take double the winner's damage; suffer a negative effect"),
    ("**Damage Modifiers:** Advantage ×1.5 / Disadvantage ×0.5 / Tie ×1.0", "**Damage Modifiers:** Winner deals ×1.5 / Tie, both deal ×1.0 / Loser deals no damage"),
    ("Tie: both deal `Base Damage × 0.5`. Loser deals no damage.", "Tie: both deal normal `Base Damage − Enemy Defense`. Loser takes the full hit and deals no damage."),
    ("The winner deals standard damage immediately. Ties deal half damage. The loser takes full damage and deals quarter damage.", "The winner deals damage × 1.5. On a tie, both deal normal damage. The loser takes the full hit and deals no damage."),
    ("Winner deals standard damage × unit size. Tie deals half damage × unit size to both. Loser takes full damage × unit size, deals quarter damage × unit size.", "Winner deals damage × 1.5 × unit size. On a tie, both deal normal damage × unit size. Loser takes the full hit and deals no damage."),
    ("**Damage:** Advantage ×1.5 / Disadvantage ×0.5 / Tie ×1.0", "**Damage:** Winner deals ×1.5 / Tie, both deal ×1.0 / Loser deals no damage"),
    ("×1.5/×0.5/×1.0 damage", "winner ×1.5, tie ×1.0, loser none"),
    ("×1.5/×0.5/×1.0", "winner ×1.5, tie ×1.0, loser none"),
    ("×1.5 / ×0.5 / ×1.0 damage by matchup", "winner ×1.5, tie ×1.0, loser deals none"),
    ("| ×0.5 damage; you take full |", "| You deal no damage; you take the full hit |"),
    # Infinite Converge
    ("Blur Levels (e.g., 5d6 or 6d4)", "Blur Levels (4d6 or 6d4)"), ("(5d6 or 6d4)", "(4d6 or 6d4)"),
    ("Total equals dice sum plus capped skill.", "Total equals dice sum plus Attribute plus capped skill."),
    ("Total = (All dice + explosions) + (Skill capped at die size)", "Total = (All dice + explosions) + Attribute + (Skill capped at die size)"),
    ("Total = (All dice + explosions) + (Skill, capped at die size)", "Total = (All dice + explosions) + Attribute + (Skill, capped at die size)"),
    ("d12→d20→d50→d100", "d12→d20→d30→d50→d100"), ("d12 → d20 → d50 → d100", "d12 → d20 → d30 → d50 → d100"),
    ("Max die explodes. Skill capped at die size. Highest total wins.", "Max die explodes. Total = Dice + Attribute + Skill (capped at die size). Highest total wins."),
    ("Infinite Momentum: max die explodes — reroll and add, infinitely. Highest total wins.", "Infinite Momentum: max die explodes — reroll and add, infinitely. Total = Dice + Attribute + Skill (capped at die size). Highest total wins."),
    ("Level 6's 6d4 becomes 6d6; Level 1's 1d20 becomes 1d50", "Level 6's 6d4 becomes 6d6; Level 2's 1d20 becomes 1d30"),
    ("Level 1's 1d20 becomes 1d12; Level 5's 5d6 becomes 5d4", "Level 2's 1d20 becomes 1d12; Level 5's 4d6 becomes 4d4"),
    ("| d20 | +20 |\n| d50 | +50 |", "| d20 | +20 |\n| d30 | +30 |\n| d50 | +50 |"),
    ("- A d20 explodes on a roll of 20\n- A d50", "- A d20 explodes on a roll of 20\n- A d30 explodes on a roll of 30\n- A d50"),
    ("A Skill Rank of 25 using Level 5 (5d6)", "A Skill Rank of 25 using Level 5 (4d6)"),
    ("TOTAL = (Sum of all dice + all explosion results) + (Skill Bonus, capped at die size)", "TOTAL = (Sum of all dice + all explosion results) + Attribute + (Skill Bonus, capped at die size)"),
    # Dual-Die
    ("roll their own Dual-Die pair (2d20) on their turn", "roll their own Dual-Die pair (1d20 to hit, then 1d6 Impact) on their turn"),
    ("Attack Die + Skill Modifier vs. Target Defense\nDamage Die × Weapon/Ability Modifier = Raw Damage", "1d20 + Attribute + Skill vs. Target Guard Value\nWeapon/Ability Damage × Impact (1–2 ×0.25, 3–4 ×0.50, 5–6 ×1.00) = Damage"),
    ("- **Action Die:** 1d20 + Attribute + Skill shift (standard Effectiveness Band)", "- **Action Die:** 1d20 + full Attribute + full Skill against Guard Value for an attack; for a chase or task, use a normal skill check and the Effectiveness Bands"),
    ("- **Action Die:** 1d20 + relevant attribute and skill shift (standard Effectiveness Band)", "- **Action Die:** 1d20 + full Attribute + full Skill against Guard Value for an attack; for a chase or task, use a normal skill check and the Effectiveness Bands"),
    ("**Example:** A sniper rolls 1d20 = 18 vs Guard 14. Hit. Impact 1d6 = 5.", "**Example:** A sniper (DEX 14, Ranged Weapons 12) rolls 1d20 = 8. Total 8 + 14 + 12 = 34 vs Guard Value 17 (DEX 12 + Dodge 5). Hit. Impact 1d6 = 5."),
]
CATSEYE = {"0 | 1d20 | Glacial": 0, "1 | 1d12 | Heavy": 1, "2 | 2d10 | Double-Step": 2, "3 | 3d8 | Rapid": 3,
           "4 | 4d6 | Blurring": 4, "5 | 5d6 | Wild Flurry": 5, "6 | 6d4 | Infinite Hand": 6}

def name(text):
    """Infinite Plane Role-Playing System, with the hyphen; "SystemTM" from Word superscripts becomes ™."""
    return re.sub(r"(?i)\b(playing system)TM\b", r"\1™", re.sub(r"(?i)\b(role) (playing system)", r"\1-\2", text))

def apply(text):
    t = text
    for a, b in (("Infinite Convergence", "Infinite Converge"), ("INFINITE CONVERGENCE", "INFINITE CONVERGE"),
                 ("Infinite_Convergence", "Infinite_Converge"), ("infinite convergence", "Infinite Converge")):
        t = t.replace(a, b)
    t = name(t)
    t = re.sub(r"(?i)\bnan(?:tye|ite)(s?)\b", lambda m: ("Nanyte" if m.group(0)[0] == "N" else "nanyte") + m.group(1), t)
    t = re.sub(r"## PART 13 — INFINITE CONVERGE \(THE 5TH COMBAT SYSTEM\).*?\*\*Vehicular Resolution:\*\*[^\n]*\n", lambda m: PART13, t, flags=re.S)
    t = re.sub(r"### 3\.5 — Infinite Converge \(Mode 5\).*?(?=## SECTION 4 )", lambda m: MASTER35, t, flags=re.S)
    for k, i in CATSEYE.items():
        n, d, c = BLUR[i]
        t = re.sub(r"\| " + re.escape(k) + r" \| \+\d+ \|", f"| {i} | {d} | {n} | +{c} |", t)
    for a, b in LIT: t = t.replace(a, b)
    t = _blur_rows(t)
    t = re.sub(r"\| Margin \| (?:Narrative )?Result \|\n\|[-| ]+\|\n\| (?:\*\*)?15.*?(?=\n\n|\Z)", lambda m: MARGINS, t, flags=re.S)
    t = re.sub(r"#### Worked Example A — Melee: Bearfolk vs\. Catfolk.*?(?=---\n\n\*\*Approvals Required:\*\* AI Blur)", lambda m: EXAMPLES_AUTO, t, flags=re.S)
    return t

STALE = re.compile(r"infinite convergence|nantye|\bnanites?\b|5d6 or 6d4|double disadvantage|Base × 0\.5|Disadvantage ×0\.5|deals? quarter damage|"
                   r"Ties? deals? half|d20 ?→ ?d50|\| [1-6](?:\*\*)? \| (2d12|1d12|3d10|4d8|5d6) \||Role Playing System|15 or more\*\* — Overwhelming", re.I)
def stale(text):
    """Old wording still present after apply(); build_jsonl.py stops if any reaches the training files."""
    return sorted({m.group(0) for m in STALE.finditer(text)})
