#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
# Copyright (C) 2026 Mythical Legends Publishing, LLC
"""Builds iprps_testset.jsonl: questions with answer keys for scoring an IPRPS model.

Part 1 is hand-written from the Master AI Profile v6.0, the First Edition rulebook and the
profile patches. Part 2 is computed with the First Edition rules (rules.py), using numbers that
do not appear in the training data. Each check lists what a correct answer must contain:
  all     every item must appear (an item may list alternatives separated by "|")
  numbers every number must appear (commas ignored)
  none    none of these may appear
"""
import json, random, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rules import *

T = []
def q(cat, question, reference, source, all=(), numbers=(), none=()):
    T.append({"category": cat, "question": question, "reference": reference, "source": source,
              "check": {"all": list(all), "numbers": [str(n) for n in numbers], "none": list(none)}})

M, FE = "Master AI Profile v6.0", "First Edition rulebook"

# ---------------- core rules ----------------
q("core_rules", "Does IPRPS use DC or AC? What replaces them?", "No. DC is replaced by the Base Target Number (BTN) or Guard Value; AC is replaced by Armor Rating (AR), which reduces damage rather than setting a number to hit.", M,
  all=["BTN|Base Target Number", "AR|Armor Rating", "reduc"])
q("core_rules", "What does Armor Rating (AR) do in IPRPS?", "AR is direct damage reduction: damage minus AR. It is not a threshold to hit.", M, all=["reduc|subtract|minus|−"], none=["Armor Class"])
q("core_rules", "What is the skill check formula?", "Skill Check Total = 1d20 + Skill Shift + Attribute Shift.", f"{M}; {FE}", all=["d20", "Skill Shift", "Attribute Shift"])
q("core_rules", "How is Skill Shift calculated?", "Skill Shift = floor(Skill ÷ 10). Skill 25 gives +2.", f"{M}; {FE}", all=["10", "floor|round down|divide"])
q("core_rules", "What are the three base bands for reading a d20 result?", "1–6 Fail, 7–12 Uncertain (the Session Master decides), 13–20 Success.", f"{M}; {FE}", all=["fail", "uncertain|uncertainty", "success"], numbers=[6, 7, 12, 13])
q("core_rules", "In the First Edition, what does the Effectiveness Roll do to damage?", "After a hit, roll d20: 13–20 full damage, 7–12 half damage, 1–6 quarter damage.", FE, all=["full", "half", "quarter"], numbers=[13, 12, 6])
q("core_rules", "What are the four Effectiveness Bands in the Master AI Profile?", "1–6 Weak, 7–14 Standard, 15–19 Strong, 20 Peak.", M, all=["Weak", "Standard", "Strong", "Peak"], numbers=[14, 15, 19, 20])
q("core_rules", "What is the Zone of Uncertainty?", "A d20 result of 7–12. The Session Master decides: partial success, success with consequences, or failure with some benefit.", M, all=["Session Master|SM"], numbers=[7, 12])
q("core_rules", "What does a Reaction Roll of 15 to 17 mean?", "Good: the NPC is favorable and provides reasonable assistance.", FE, all=["Good", "assist|help"])
q("core_rules", "What does a Reaction Roll of 0 or less mean?", "Disastrous: betrayal, violence, or deliberate sabotage.", FE, all=["Disastrous", "betray|sabotage|violence"])

# ---------------- character creation ----------------
q("character_creation", "How much does it cost to raise Intelligence or Dexterity above 10?", "10 DP per level. The other attributes cost 5 DP per level.", f"{M}; {FE}", all=["10 DP|10 points|10 per"], numbers=[10, 5])
q("character_creation", "What happens if I lower an attribute below 10?", "You gain 2 DP for each level below 10. Level 1 is the minimum for a functional character.", FE, numbers=[2])
q("character_creation", "What is the HP formula?", "HP = 50 + (CON × 10) + (Level × 5).", f"{M}; {FE}", all=["CON", "Level"], numbers=[50, 10, 5])
q("character_creation", "How is Basic Speed calculated, and how is it rounded?", "(DEX + CON) ÷ 4. Drop decimals; round up only if the remainder is 0.85 or more.", f"{M}; {FE}", all=["DEX", "CON"], numbers=[4, "0.85"])
q("character_creation", "How is Dodge calculated?", "Dodge = Basic Speed + ((DEX − 10) ÷ 2).", f"{M}; {FE}", all=["Basic Speed", "DEX"], numbers=[10, 2])
q("character_creation", "What are Will and Perception equal to?", "Both equal Intelligence (INT).", f"{M}; {FE}", all=["INT|Intelligence"])
q("character_creation", "What is the Mana Pool formula?", "((d1000 × HP + INT/3) + (Race Modifier × 100)) × 3. The d1000 is rolled once at creation.", f"{M}; {FE}", all=["d1000", "HP", "INT"], numbers=[3, 100])
q("character_creation", "How many DP does it take to raise a skill from 0 to level 10?", "20 DP in total (levels 1–3 cost 1 each, 4–9 cost 2 each, level 10 costs 5).", FE, numbers=[20])
q("character_creation", "What is the total DP cost of a level 20 skill?", "77 DP cumulative.", FE, numbers=[77])
q("character_creation", "What is the cumulative cost of a level 15 skill?", "42 DP.", FE, numbers=[42])
q("character_creation", "How many quirks can a character take, and what are they worth?", "Up to 5 quirks, each worth −1 DP (returns 1 DP).", M, numbers=[5, 1])
q("character_creation", "Is there a limit on disadvantages?", "Yes: disadvantages are capped at half of the starting DP total.", M, all=["half"])
q("character_creation", "What point range is the Heroic tier?", "150–250 points.", f"{M}; {FE}", numbers=[150, 250])
q("character_creation", "What point range is the Competent tier?", "70–100 points.", f"{M}; {FE}", numbers=[70, 100])
q("character_creation", "Name the seven basic attributes.", "Strength, Dexterity, Constitution, Intelligence, Wisdom, Charisma, Will Power (STR, DEX, CON, INT, WIS, CHA, WIL).", M,
  all=["STR|Strength", "DEX|Dexterity", "CON|Constitution", "INT|Intelligence", "WIS|Wisdom", "CHA|Charisma", "WIL|Will"])
q("character_creation", "What skill level is Heroic on the Ascendant Scale, and what is Demigod?", "Heroic is level 20; Demigod is level 50.", FE, numbers=[20, 50])

# ---------------- combat ----------------
q("combat", "Name the five IPRPS combat systems.", "Standard, Trinity, Rock-Paper-Scissors, Dual-Die and Infinite Converge.", FE,
  all=["Standard", "Trinity", "Rock|RPS", "Dual-Die|Dual Die", "Infinite Converg"])
q("combat", "What dice make up The Hand in Trinity Combat?", "1d3 Velocity Die, 1d20 Impact Die, 1d12 Guard Die.", f"{M}; {FE}", all=["Velocity", "Impact", "Guard", "d3", "d20", "d12"])
q("combat", "In Trinity Combat, what do the Velocity Die results mean?", "3 = Fast, 2 = Normal, 1 = Slow.", f"{M}; {FE}", all=["Fast", "Normal", "Slow"])
q("combat", "What is the Hydra Hand?", "The Trinity boss variant: the boss rolls one Impact die per attack, each resolved separately.", M, all=["boss", "Impact"])
q("combat", "In Rock-Paper-Scissors combat, what beats what?", "Rock beats Scissors, Paper beats Rock, Scissors beats Paper.", f"{M}; {FE}", all=["Rock beats Scissors", "Paper beats Rock", "Scissors beats Paper"])
q("combat", "In Dual-Die combat, what is rolled after a hit?", "1d6 for Impact (1–2 Glancing, 3–4 Solid, 5–6 Critical).", f"{M}; {FE}", all=["d6", "Glancing", "Solid", "Critical"])
q("combat", "What are the seven Blur Levels in Infinite Converge?", "0 Glacial 1d50, 1 Heavy 1d30, 2 Balanced 1d20, 3 Precise 2d10, 4 Rapid 3d8, 5 Swift 4d6, 6 Flurry 6d4.", FE,
  all=["Glacial", "Heavy", "Balanced", "Precise", "Rapid", "Swift", "Flurry", "1d50|d50", "2d10", "3d8", "4d6", "6d4"])
q("combat", "What caps the skill bonus in Infinite Converge?", "The Blur Cap: the highest number on the die rolled (for example +20 for Balanced 1d20, +8 for Rapid 3d8). The attribute is never capped.", FE, all=["cap|maximum|max|highest"])
q("combat", "What is the formula for an Infinite Converge total?", "Dice + Attribute + Skill (up to the Blur Cap). Higher total wins.", FE, all=["dice|die", "attribute", "skill", "cap|highest number|max"])
q("combat", "In Infinite Converge, what do margins of 3, 9, 20 and 40 mean?", "3 is a Tie, 9 is Narrow, 20 is Strong, 40 is Overwhelming.", FE, all=["Tie", "Narrow", "Strong", "Overwhelming"])
q("combat", "Which Blur Levels can Heavy, Medium and Agile platforms use?", "Heavy 0 to 2, Medium 1 to 4, Agile 3 to 6.", FE, all=["Heavy", "Medium", "Agile"], numbers=[0, 2, 1, 4, 3, 6])
q("combat", "In Infinite Converge, a Swift fighter gets one Shift Up. What do they roll and what is the new Blur Cap?", "4d6 becomes 4d8, with a Blur Cap of +8.", FE, all=["4d8"], numbers=[8])
q("combat", "When does a Catastrophic loss happen in Infinite Converge?", "When the loser is mounted or in a vehicle, the margin is 5 or more, and a winning die exploded: the mount or vehicle is lost.", FE, all=["mount|vehicle", "explod"], numbers=[5])
q("combat", "In space, when do dice explode in Infinite Converge?", "On their highest number and also on a 1.", FE, all=["highest|max"], numbers=[1])
q("combat", "In Rock-Paper-Scissors combat, how much damage does the loser of the matchup deal?", "None. The loser takes the full hit; the winner deals ×1.5. On a tie, both deal normal damage.", FE, all=["no damage|none|zero|nothing"], numbers=["1.5"])
q("combat", "In Dual-Die combat, do I add my full Attribute and Skill or their Shifts?", "The full Attribute and the full Skill: 1d20 + Attribute + Skill against the defender's Guard Value.", FE, all=["full", "Guard Value|Guard"])
q("combat", "How long is one combat turn?", "One second of in-game time.", FE, all=["second"])
q("combat", "What happens to a character below 1/3 of their HP?", "All rolls are at −2; the character is wounded and slowed.", FE, numbers=[2])
q("combat", "What happens at 0 HP?", "A collapse check is required; the character risks unconsciousness.", FE, all=["collapse|unconscious"])
q("combat", "What damage does a longsword deal in the First Edition weapon table?", "2d6.", FE, all=["2d6"])
q("combat", "What damage does a greatsword deal?", "3d6 (two-handed, slow).", FE, all=["3d6"])
q("combat", "What is the Morale Penalty in mass combat?", "−1 to all rolls per 25% casualties (75% casualties = −3).", M, numbers=[1, 25, 3])
q("combat", "What are the mass combat tiers?", "Skirmish 10–49, Swarm 50–999, Horde 1,000–9,999, Army 10,000–100,000.", M, all=["Skirmish", "Swarm", "Horde", "Army"])

# ---------------- world and lore ----------------
q("world", "How big is the Infinite Plane disc?", "700,000 km in diameter and 650 km thick.", M, numbers=[700000, 650])
q("world", "What is the population of the Infinite Plane and how is it divided?", "About 500 million, across 500 regions in about 65 clusters.", M, numbers=[500, 65])
q("world", "What is the surface gravity of the Infinite Plane?", "0.88g, maintained by exotic materials and Higgs Boson Wave Generators.", M, numbers=["0.88"])
q("world", "How far is the Infinite Plane from Earth?", "1,265 light-years.", M, numbers=[1265])
q("world", "What is the source of magick on the Infinite Plane?", "Necronian nanotechnology (nanytes) permeating all matter.", M, all=["nanyte|nanotech"])
q("world", "Name the eight coins of the Numismata Plani Infiniti from lowest to highest.", "Lignum, Ferrum, Chalybs, Argentum, Aurum, Titanus, Corona, Aeternum.", M,
  all=["Lignum", "Ferrum", "Chalybs", "Argentum", "Aurum", "Titanus", "Corona", "Aeternum"])
q("world", "What is an Aurum worth and what can it buy?", "About $500: a house, a business, or a minor magical item.", M, numbers=[500])
q("world", "What is a Ferrum made of and worth?", "Iron coin, about $0.50 — ale, a simple meal, common tools.", M, all=["iron"], numbers=["0.50|.50"])
q("world", "What range does the technology scale cover?", "TL 1 (Primitive) through TL 9 (Post-Singularity).", M, all=["Primitive", "Post-Singularity"], numbers=[1, 9])
q("world", "What size tier are Bearfolk and Orcs?", "Size +1.", M, numbers=[1])
q("world", "What size tier are Catfolk, Birdfolk and Rabbitfolk?", "Size −1.", M, numbers=[1], all=["-1|−1|minus 1|negative"])
q("world", "What are Gemps?", "Genetically Engineered ChiMPs: brilliant bureaucrats, field medics and investigators (not crystalline).", M, all=["chimp|ChiMP", "genetic"])
q("world", "What base number system do Elves use?", "Base-12.", M, numbers=[12])
q("world", "How long do Elves live?", "About 700 years.", M, numbers=[700])
q("world", "What is special about Birdfolk magick?", "It is tonal: singing is casting. Nearly all Birdfolk are casual casters.", M, all=["sing|song|tonal"])
q("world", "Who built the Infinite Plane?", "The Necronians; the Elder Adruqu (Mother Goddess) built it as an alternate reality for reincarnated souls.", "Glossary Part I; Master AI Profile", all=["Necronian|Adruqu"])
q("world", "What are the Five Signals a dungeon tracks?", "Noise Spike, Magic Signature, Blood Scent, Loot Disturbance, Time Drift.", M,
  all=["Noise", "Magic Signature", "Blood Scent", "Loot", "Time Drift"])
q("world", "What is the dungeon Threat Budget formula?", "Response Budget = (NS + MS + BS + LD + TD) / 3.", M, all=["NS", "MS", "BS", "LD", "TD"], numbers=[3])
q("world", "What is Pattern Lock?", "When the same spell or school is used 3 times in 5 rounds, the dungeon gives enemies advantage against that magic for the rest of the encounter.", M, numbers=[3, 5])
q("world", "What is the NPC Disposition Scale range and what is 75 to 100 called?", "−100 to +100. 75 to 100 is Devoted: unconditional loyalty.", M, all=["Devoted"], numbers=[100])
q("world", "What are the three NPC memory tags?", "Competent, Dangerous, Untrustworthy.", M, all=["Competent", "Dangerous", "Untrustworthy"])

# ---------------- AI architecture and patches ----------------
q("architecture", "What are the tiers of the IPRPS AI architecture?", "Tier 1 Master AI Profile, Tier 2 Campaign Patches, Tier 3 Session Run Patches (.srpatch), Tier 4A SM Capstone (.capstone), Tier 4B Player Capstone (.pcapstone).", M,
  all=["Master", "Patch", "srpatch|Session Run", "Capstone"])
q("architecture", "What must the AI read before every response?", "The Capstone (Tier 4), which says what is true right now.", M, all=["Capstone"])
q("architecture", "Can the Master AI Profile be deleted?", "No. It is permanent Tier 1 architecture and is never deleted unless the user explicitly asks.", M, all=["never|not|permanent"])
q("architecture", "Which patch number is The Wayward Flagon and what does it cover?", "Part 86: taverns, inns and hospitality operations.", "Patch 86", all=["tavern|inn"], numbers=[86])
q("architecture", "How many establishment classes does The Wayward Flagon define?", "Seven, from Flophouse to Exclusive Private Club.", "Patch 86", all=["Flophouse", "Exclusive"], numbers=[7])
q("architecture", "How does the SM activate The Wayward Flagon?", "By saying \"Overlay: The Wayward Flagon\" — or automatically when the party enters a tavern, inn or similar.", "Patch 86", all=["Overlay"])
q("architecture", "What is Part 90?", "Iron City Blues: noir, hard-boiled detective overlay.", "Patch 90", all=["Iron City|noir"])
q("architecture", "What is Part 82?", "The Guild: operations, administration and internal intrigue overlay.", "Patch 82", all=["Guild"])
q("architecture", "What is Part 89?", "The Deep Blue: naval combat, fleet tactics and maritime warfare.", "Patch 89", all=["naval|Deep Blue"])
q("architecture", "What is Part 96?", "The Character Forge: the definitive skills, advantages, disadvantages, quirks and formulas reference.", "Patch 96", all=["Character Forge"])
q("architecture", "What is Part 84 and when does it activate?", "Session Zero: onboarding and walkthrough; it activates automatically when a new SM or player loads IPRPS for the first time.", "Patch 84", all=["Session Zero", "automatic|first time|new"])
q("architecture", "What is Part 95?", "The Black Tide: pirate campaign overlay.", "Patch 95", all=["Black Tide|pirate"])
q("architecture", "What is Part 93?", "The Ledger: economic systems, business operations, trade networks and wealth.", "Patch 93", all=["Ledger|econom"])
q("architecture", "What does the Hard tone level change?", "Social BTNs +2, NPCs hold grudges, moderate to high lethality.", M, all=["BTN|grudge"], numbers=[2])
q("architecture", "In Solo Player Mode, what does a roll of 1–6 do?", "It redirects the story rather than halting progress (a partial success, manageable injury or alternate path).", M, all=["redirect|partial|alternate"])

# ---------------- computed (First Edition rules) ----------------
rng = random.Random(8675309)
SK = [("Stealth", "DEX"), ("Athletics", "STR"), ("Persuasion", "CHA"), ("Perception", "INT"), ("Lockpicking", "DEX"), ("Survival", "WIS"), ("Arcana", "INT")]
for i in range(24):
    s, a = rng.choice(SK); lvl = rng.choice([0, 7, 13, 18, 22, 34, 47, 55, 61]); av = rng.choice([6, 8, 11, 13, 16, 17, 21, 24]); raw = rng.randint(1, 20)
    tot = raw + skill_shift(lvl) + attr_shift(av); band = base_band(tot)
    q("computation", f"Using First Edition rules: {s} {lvl}, {a} {av}, natural d20 roll {raw}. What is the check total and band?",
      f"Skill Shift {skill_shift(lvl):+d}, Attribute Shift {attr_shift(av):+d}, total {tot}: {band}.", FE,
      all=[{"Fail": "fail", "Uncertain": "uncertain", "Success": "success|succeed"}[band]], numbers=[tot])
for i in range(8):
    a = rng.choice(ATTRS); lv = rng.choice([7, 9, 12, 13, 14, 16, 18])
    c = attr_cost(a, lv)
    q("computation", f"How many DP does {ATTR_NAMES[a]} {lv} cost (or give back)?", f"{abs(c)} DP {'cost' if c > 0 else 'gained'}.", FE, numbers=[abs(c)])
for lv in rng.sample([5, 8, 12, 14, 17, 19, 25, 30], 6):
    q("computation", f"What is the total DP cost of a level {lv} skill?", f"{skill_cost(lv)} DP.", FE, numbers=[skill_cost(lv)])
for i in range(6):
    con, dex = rng.choice([8, 11, 13, 15, 17]), rng.choice([9, 12, 14, 16, 18])
    base, _ = hp(con)
    spd, raw = basic_speed(dex, con)
    q("computation", f"A level 1 human has CON {con} and DEX {dex}. What are their HP, Basic Speed and Dodge?",
      f"HP {base}; Basic Speed {spd} ({raw:g} before rounding); Dodge {dodge(spd, dex)}.", FE, numbers=[base, spd, dodge(spd, dex)])
for i in range(8):
    w = rng.choice(list(WEAPONS)); rolled = rng.randint(4, 17); e = rng.randint(1, 20); ar = rng.choice([0, 1, 2, 4])
    name, mult = eff_band(e); dmg = max(0, math.floor(rolled * mult) - ar)
    q("computation", f"Standard combat, First Edition: a hit with a {w} rolls {rolled} damage, the Effectiveness Roll is {e}, and the target has AR {ar}. How much damage is dealt?",
      f"Effectiveness {e} → ×{mult:g}; floor({rolled} × {mult:g}) − {ar} = {dmg}.", FE, numbers=[dmg])
for i in range(4):
    raw = rng.randint(1, 20); mod = rng.choice([-3, -1, 2, 3, 5]); tot = raw + mod; res, _ = reaction(tot)
    q("computation", f"Reaction roll: d20 shows {raw} with a total modifier of {mod:+d}. What is the result?", f"Total {tot}: {res}.", FE, all=[res], numbers=[tot])
for i in range(4):
    hs, fs = rng.choice(["Rock", "Paper", "Scissors"]), rng.choice(["Rock", "Paper", "Scissors"])
    beats = {"Rock": "Scissors", "Paper": "Rock", "Scissors": "Paper"}
    if hs == fs: ans, keys = "Tie: both deal normal damage (First Edition).", ["tie"]
    elif beats[hs] == fs: ans, keys = f"{hs} wins and deals ×1.5; the loser deals no damage.", [hs, "1.5", "no damage|none|nothing|zero|×0|x0"]
    else: ans, keys = f"{fs} wins and deals ×1.5; the loser deals no damage.", [fs, "1.5", "no damage|none|nothing|zero|×0|x0"]
    q("computation", f"RPS combat: I choose {hs}, the enemy chooses {fs}. Who wins and what are the damage multipliers?", ans, FE, all=keys)

BL = [("Glacial", 1, 50), ("Heavy", 1, 30), ("Balanced", 1, 20), ("Precise", 2, 10), ("Rapid", 3, 8), ("Swift", 4, 6), ("Flurry", 6, 4)]
for i in range(6):
    side = []
    for lv in rng.sample(range(7), 2):
        n, c, d = BL[lv]; dice = [rng.randint(1, d - 1) for _ in range(c)]; av, sv = rng.randint(10, 18), rng.choice([5, 9, 14, 19, 23, 27])
        side.append((lv, n, c, d, dice, av, sv, sum(dice) + av + min(sv, d)))
    a, b = side; m = abs(a[7] - b[7]); res = "Tie" if m <= 4 else "Narrow" if m <= 14 else "Strong" if m <= 29 else "Overwhelming"
    f = lambda s: f"Blur {s[0]} {s[1]} ({s[2]}d{s[3]}), rolled {', '.join(map(str, s[4]))}, attribute {s[5]}, skill {s[6]}"
    q("computation", f"Infinite Converge: fighter A is at {f(a)}. Fighter B is at {f(b)}. What are the totals, the margin and the result?",
      f"A {a[7]}, B {b[7]}, margin {m}: {res}.", FE, all=[res], numbers=[a[7], b[7]] + ([m] if m else []))
for i in range(4):
    raw, st, sk, dx, dg = rng.randint(1, 20), rng.randint(9, 19), rng.randint(3, 21), rng.randint(9, 19), rng.randint(2, 19); t, g = raw + st + sk, dx + dg
    q("computation", f"Dual-Die combat: d20 roll {raw}, STR {st}, Brawling {sk}, against a target with DEX {dx} and Dodge {dg}. Total, Guard Value, and does it hit?",
      f"{raw} + {st} + {sk} = {t} against Guard Value {dx} + {dg} = {g}: {'hit' if t >= g else 'miss'}.", FE, all=["hit" if t >= g else "miss|does not hit|doesn't hit|not a hit"], numbers=[t, g])

# ---------------- supplemental guidebooks ----------------
S = "Supplemental guidebooks"
for p, b, n in (("Goblins", 8, 91), ("Bearfolk", 5, 47), ("Insectoids", 4, 58)):
    s, x = "", n
    while x: s, x = str(x % b) + s, x // b
    q("supplements", f"How do the {p} write the number {n}?", f"{s} in base {b}.", S, numbers=[s])
q("supplements", "A Dragon inscription gives the number 2A. The Dragons count in base 20. What is that in our numbers?", "50 (2 × 20 + 10).", S, numbers=[50])
q("supplements", "A weapon lists Attack Damage 18 to 30. What fixed Base Damage should I use in a system that needs one?", "The middle of the range: 24.", S, numbers=[24])
q("supplements", "A draught costs 1,250 Ligna. How much are 4 doses?", "5,000 Ligna (5 Argenta).", S, numbers=[5000])
q("supplements", "A creature has a kill threshold of 90 to 120 damage. My party lands 15 damage a hit after armor. How many hits does it take?", "6 to 8 hits.", S, numbers=[6, 8])
q("supplements", "In a dungeon town, which success band does a total of 13 fall in: Crit Failure, Costly, Partial, Solid or Great?", "Partial Success (11–15).", S, all=["Partial"])
q("supplements", "A species profile lists STR +3 and CON +2. What are a typical member's STR, CON and level 1 HP?", "STR 13, CON 12, HP 50 + 120 + 5 = 175.", S, numbers=[13, 12, 175])
q("supplements", "What is the Memory-Hoard of dragons?", "Dragons imprint memories into gold and treasure and can relive them by touching the item; a hoard is a store of memories.", S, all=["memor", "gold|treasure|coin|hoard"])
q("supplements", "What must I check before using a weapon, creature or price from the supplemental guidebooks as printed?", "They are guidelines for a mid-tier game; the Session Master adjusts them to the party, region and era.", S, all=["guideline|adjust|mid-tier"])

if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "iprps_testset.jsonl"
    with open(out, "w", encoding="utf8") as f:
        for i, t in enumerate(T, 1):
            f.write(json.dumps({"id": f"T{i:03d}", **t}, ensure_ascii=False) + "\n")
    import collections
    print(f"{len(T)} questions:", dict(collections.Counter(t["category"] for t in T)))
