# SPDX-License-Identifier: GPL-2.0-only
# Copyright (C) 2026 Mythical Legends Publishing, LLC
"""Training examples from the IPRPS supplemental guidebooks, in capped amounts.

The guidebooks hold about 7,000 entries. Used in full they would outweigh the rules (the v2 glossary data
showed what that does), so each topic gets a fixed number of examples, spread over its chapters:

  lookup   one entry, laid out for the table
  list     a small table from one chapter, to teach what kinds of things exist
  play     the entry used in a scene or a sum; every number is worked out here, by script
  guide    the book's own "how to use", culture, society and script sections

Intimacy gear, and preparations that arouse or that control a person's will, have their own topic and amount.
Left out: gene-spliced G and V repeats of an earlier entry, and the apothecary entries that Gear & Equipment repeats.
"""
import collections, math, os, random, re

BOOKS = {"monsters": "Monsters_and_Creatures", "gear": "Gear_and_Equipment", "weapons": "Weapons",
         "apothecary": "Apothecary_and_Medicine", "food": "Food_and_Drinks", "scripts": "Scripts_and_Languages", "world": "World_and_Lore"}
TITLE = {"monsters": "Monsters & Creatures", "gear": "Gear & Equipment", "weapons": "Weapons", "apothecary": "Apothecary & Medicine",
         "food": "Food & Drinks", "scripts": "Scripts & Languages", "world": "World & Lore"}
#            lookup list play
CAPS = {"monsters": (75, 15, 60), "gear": (70, 18, 25), "weapons": (70, 18, 70), "apothecary": (65, 13, 35), "food": (55, 24, 25),
        "peoples": (60, 6, 40), "towns1": (30, 5, 18), "towns2": (45, 5, 27), "intimacy": (62, 6, 14)}
# Entries for adults or about controlling a person's will. They get their own topic ("intimacy") with its own amount,
# so they never turn up in an ordinary lookup.
ADULT = re.compile(r"(?m)^CATEGORY.*Intimacy|aphrodit|erotic|sexual|arous|libido|virility|love-drug|man-glow|eternal rose|bondage|courtesan|"
                   r"concubine|mistress|striptease|nipple|docil|complian|obedien|submissi|subjugat|kneeler", re.I)
WILL = re.compile(r"docil|obe(?:y|dien)|submissi|suggestible|arous|charms those|follows? (?:all|simple|caster)", re.I)
VARIANT = re.compile(r"(\bG|\bV\d+|[- ]G|-V\d+)$|\bG V\d+$")
NOT_ENTRY = re.compile(r"index|price list|how to use|street names|appendix|by culture|cooks and kitchens|recipes, meal|diets, cuisines|food safety|ingredients, spices|"
                       r"potions & rest|medicines & ph|poisons & anti|stimulants, dep|cognitive, sensory|core materials|class & job|outfits$", re.I)

class E:
    def __init__(s, book, ch, sec, name): s.book, s.ch, s.sec, s.name, s.lines = book, ch, sec, name, []
    @property
    def text(s): return "\n".join(s.lines)

def entries(md, book):
    out, ch, sec, cur = [], "", "", None
    for l in md.split("\n"):
        m = re.match(r"^(#{1,4}) (.*)", l)
        if m and len(m[1]) < 4:
            n = len(m[1]); cur = None
            if n == 1: ch, sec = m[2].strip(), ""
            elif n == 2: sec = m[2].strip()
            else: cur = E(book, ch, sec, m[2].strip()); out.append(cur)
        elif re.match(r"^(CHAPTER|PART|APPENDIX) [A-Z0-9]+$", l.strip()): cur = None
        elif cur and l.strip(): cur.lines.append(l.strip())
    return [e for e in out if len(e.lines) >= 2]

def adult(e): return bool(ADULT.search(e.name + "\n" + e.text)) or e.ch == "Intimacy & Exchange Gear"
def usable(es, variants=False, want=False):
    seen, out = set(), []
    for e in es:
        if NOT_ENTRY.search(e.ch) or adult(e) != want: continue
        if not variants and VARIANT.search(e.name): continue
        k = e.name.lower()
        if k in seen: continue
        seen.add(k); out.append(e)
    return out

HEAD = re.compile(r"^([A-Z][A-Z ]{2,}?)  +(.+)$")
FIELD = re.compile(r"^([A-Z][A-Za-z’' /&-]{1,38})\. ?(.*)$")
FIELDS = {"strengths", "weaknesses", "best ways to deal with them", "useful applications", "why they are dangerous", "known for", "role", "description",
  "behavior", "materials", "species preferences", "associated skills", "defenses and effects", "worn or carried", "accessories", "weapons", "used for",
  "effects", "used by", "users", "ingredients", "production", "administration", "techniques", "species", "classes", "risks", "handling tips", "used in",
  "damage notes", "result", "preparation", "who drinks it", "on the menu", "notes", "source", "flavor and effect", "dungeon effect", "paired snacks",
  "species preference", "why it is illegal", "special defense", "worn", "signature weapons", "height", "weight", "iq", "magick", "specializes in",
  "best used for", "average jobs", "rarest jobs", "how to deal with them", "lore", "locations", "hazard", "equipment", "success bands", "hooks",
  "imminent threat", "purpose", "combat role", "worker drones", "scout drones", "warrior drones", "siege drones", "queen guard"}
def rules_terms(t):
    """The guidebooks sometimes borrow terms IPRPS does not use."""
    return re.sub(r"\bArmor Class\b", "Armor Rating", t)
NOISE = re.compile(r"(Average damage per successful hit|Total damage required to kill the creature)\.\s*")
def tidy(e, title=True):
    """The entry as Markdown: head fields and numbers as bullets, the rest with bold labels. Wording is unchanged."""
    out = [f"## {e.name}", ""] if title else []
    for l in e.lines:
        l = NOISE.sub("", l)
        if re.match(r"^#+ ", l): out += ["", "**" + l.lstrip("# ") + "**"]; continue
        parts = [p.strip() for p in re.split(r"\s{2,}[•|]\s{2,}", l)]
        heads = [HEAD.match(p) for p in parts]
        if all(heads): out += [f"- **{h[1].strip().capitalize()}:** {h[2].strip()}" for h in heads]; continue
        if len(parts) > 1 and all(":" in p for p in parts):
            out += [f"- **{p.split(':', 1)[0].strip()}:** {p.split(':', 1)[1].strip()}" for p in parts]; continue
        m = re.match(r"^(Attack Damage|Attack damage|Kill Threshold|Retail|Underground|Damage Notes|Attributes|Price|IQ)[:.] ?(.*)$", l)
        if m: out.append(f"- **{m[1]}:** {m[2]}"); continue
        m = FIELD.match(l)
        if m and m[1].lower() in FIELDS: out += (["", f"**{m[1]}.** {m[2]}".rstrip()]); continue
        if l.startswith("•"): out.append("- " + l.lstrip("• ").strip()); continue
        out += ["", l] if not l.startswith("|") else [l]
    return rules_terms(re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip())

def field(e, name):
    for l in e.lines:
        if l.lower().startswith(name.lower() + ". "): return l[len(name) + 2:].strip()
    return ""
def head(e, name):
    m = re.search(name + r"  +(.+?)(?:\s{2,}•|$)", e.text, re.M); return m[1].strip() if m else ""
def stat(e, name):
    m = re.search(name + r": ?(.+?)(?:\s{2,}\||$)", NOISE.sub("", e.text), re.M | re.I); return m[1].strip() if m else ""
def low(s): return s[:1].lower() + s[1:] if s[1:2].islower() else s
def dot(s): return s if s.endswith((".", "!", "?")) else s + "."
def the(n): return n if re.match(r"(?i)(the|a|an) ", n) else "the " + n
def cap(s): return s[:1].upper() + s[1:]

def spread(rng, es, n, key=lambda e: e.ch):
    """n entries, taken from every chapter in turn."""
    by = collections.OrderedDict()
    for e in es: by.setdefault(key(e), []).append(e)
    for v in by.values(): rng.shuffle(v)
    out = []
    while len(out) < n and any(by.values()):
        for v in by.values():
            if v and len(out) < n: out.append(v.pop())
    return out

def rng2(s):
    """'8 to 14' or '20 to 30 bludgeoning' -> (8, 14); single numbers -> (n, n); dice and words -> None"""
    if re.match(r"^\s*\d+d\d+", s): return None
    m = re.match(r"^\s*([\d,]+)(?: to ([\d,]+))?", s)
    if not m: return None
    a = int(m[1].replace(",", "")); b = int(m[2].replace(",", "")) if m[2] else a
    return (a, b) if 0 < a <= b else None

COIN = [("Aurum", "Aura", 100000), ("Argentum", "Argenta", 1000), ("Chalybs", "Chalybes", 100), ("Ferrum", "Ferra", 10), ("Lignum", "Ligna", 1)]
def coins(lig):
    out = []
    for one, many, v in COIN:
        n, lig = divmod(lig, v)
        if n: out.append(f"{n:,} {one if n == 1 else many}")
    return ", ".join(out) or "0 Ligna"
def ligna(s):
    m = re.match(r"([\d,]+) Lign", s); return int(m[1].replace(",", "")) if m else None

LOOK = {
 "monsters": ["What do I need to know to run {n} from the Monsters & Creatures guidebook?", "Give me the {n} entry: threat, damage, kill threshold and how to beat it.", "My party is about to meet {n}. Brief me.", "Stat block and tactics for {n}, please."],
 "gear": ["What is {n} in the Gear & Equipment guidebook?", "Give me the gear entry for {n}.", "A player wants {n}. What does it do and who uses it?"],
 "weapons": ["Give me the weapon entry for {n}.", "What are the stats for {n} in the IPRPS Weapons guidebook?", "My fighter found {n}. What does it do?"],
 "apothecary": ["What does {n} do, and what does it cost?", "Give me the Apothecary & Medicine entry for {n}.", "The party's healer asks about {n}. What do they learn?"],
 "food": ["What is {n} in the Food & Drinks guidebook?", "Describe {n} for my players.", "Give me the Food & Drinks entry for {n}."],
 "peoples": ["Tell me about the {n} people of the Infinite Plane.", "Give me the species profile for {n}.", "A player wants to play {n}. What should they know?"],
 "archive": ["The party has to face a hostile {n}. Give me the encounter entry.", "Species Archive entry for {n}, please: damage, kill threshold and tactics."],
 "towns": ["Tell me about the dungeon town {n}.", "The party arrives at {n}. Give me everything I need to run it.", "Give me the entry for {n}: threats, locations, hazard and hooks."]}

def table(es, cols): return "\n".join(["| " + " | ".join(c for c, _ in cols) + " |", "|" + "---|" * len(cols)] + ["| " + " | ".join((f(e) or "—").replace("|", "/") for _, f in cols) + " |" for e in es])

# ------------------------------------------------------------------ play examples
FIGHTERS = [("Kael", "Wolffolk scout"), ("Mira", "Catfolk rogue"), ("Torvin", "Dwarf smith"), ("Sable", "human ranger"), ("Ondra", "Bearfolk guard"), ("Lyra", "elven archer"), ("Pell", "Gemp investigator"), ("Asha", "human paladin")]
def band_mult(roll): return ("full damage", 1.0) if roll >= 13 else ("half damage", 0.5) if roll >= 7 else ("quarter damage", 0.25)

def play_weapon(rng, e, *_):
    lo, hi = rng2(stat(e, "Attack Damage")); nm, who = rng.choice(FIGHTERS); ar = rng.choice([0, 1, 2, 4, 6, 8])
    if rng.random() < 0.6:
        d, r = rng.randint(lo, hi), rng.randint(1, 20); lab, m = band_mult(r); sc = math.floor(d * m); fin = max(0, sc - ar)
        q = f"Standard Combat: {nm} ({who}) hits with {the(e.name)}. Damage in its range comes up {d}, the Effectiveness Roll is {r}, and the target has AR {ar}. How much damage?"
        return q, (f"**{fin} damage.**\n\n- {cap(the(e.name))} has an Attack Damage of {lo} to {hi}, so {d} is in range.\n- Effectiveness {r} → {lab} (×{m:g}): {d} × {m:g} = {d*m:g}" + (f", rounded down to {sc}" if sc != d*m else "") + f".\n- Minus AR {ar}: {sc} − {ar} = {sc-ar}" + (", so 0: the armor stops it." if sc - ar < 0 else ".") +
                   (f"\n\nIts Defense Points are {stat(e, 'Defense Points')}, and its tier is {stat(e, 'Tier')}." if stat(e, "Tier") else ""))
    base = (lo + hi) // 2; win = rng.random() < 0.5; dfn = rng.choice([1, 2, 4, 6]); m = 1.5 if win else 1; sc = math.floor(base * m); fin = max(0, sc - dfn)
    q = f"I'm running Rock-Paper-Scissors combat. {nm} the {who} uses {the(e.name)} and {'wins the matchup' if win else 'ties'} against an enemy with Defense {dfn}. What base damage do I use, and what lands?"
    return q, (f"Use the middle of the weapon's range as Base Damage: ({lo} + {hi}) ÷ 2 = **{base}**" + (" (rounded down)" if (lo + hi) % 2 else "") + f".\n\n- {'Winner: ×1.5' if win else 'Tie: normal damage'} → {base} × {m:g} = {sc}{' (rounded down)' if sc != base*m else ''}\n- Minus Defense {dfn}: **{fin} damage**\n\n" +
               ("The enemy lost the matchup, so they deal no damage." if win else "On a tie the enemy also deals their normal damage.") + " The guidebook adds STR for melee weapons or DEX for ranged weapons to a fixed base, if your table uses it.")

def play_monster(rng, e, *_):
    dm, kt = rng2(stat(e, "Attack Damage")), rng2(stat(e, "Kill Threshold")); per = rng.choice([12, 15, 18, 20, 25, 30, 40, 60]); 
    while kt[0] / per > 25: per *= 5
    n = rng.choice([3, 4, 5]); a, b = math.ceil(kt[0] / per), math.ceil(kt[1] / per); hp = rng.choice([150, 160, 165, 175, 185, 205]); ar = rng.choice([0, 2, 4])
    s1, s2 = max(0, dm[0] - ar), max(0, dm[1] - ar)
    q = rng.choice([f"My party of {n} lands about {per} damage a hit after armor. How long will {the(e.name)} last, and how dangerous is it to a hero with {hp} HP and AR {ar}?",
                    f"Help me balance an encounter with {the(e.name)}: {n} heroes, about {per} damage per hit, {hp} HP and AR {ar} each."])
    r1, r2 = max(1, math.ceil(a / n)), max(1, math.ceil(b / n))
    out = [f"**{e.name}** — threat tier {head(e, 'THREAT TIER') or 'not listed'}, kill threshold {stat(e, 'Kill Threshold').rstrip('.')}.", "",
           f"- **Hits to drop it:** " + (f"{kt[0]:,} ÷ {per} → {a}" if kt[0] == kt[1] else f"{kt[0]:,} to {kt[1]:,} ÷ {per} → {a} to {b}") + f" hit{'s' if b > 1 else ''}. If all {n} heroes hit every round, that is {r1 if r1 == r2 else f'{r1} to {r2}'} round{'s' if r2 > 1 else ''}; expect longer with misses.",
           f"- **Its damage:** {dm[0]:,}" + (f" to {dm[1]:,}" if dm[1] != dm[0] else "") + f" a hit, less AR {ar} = " + (f"{s1:,} to {s2:,}" if s1 != s2 else f"{s1:,}") + "."]
    if s2: out.append(f"- **A {hp} HP hero** drops to 0 after about {math.ceil(hp / s2)}" + (f" to {math.ceil(hp / s1)}" if s1 and math.ceil(hp / s1) != math.ceil(hp / s2) else "") + f" hit{'s' if math.ceil(hp/(s1 or s2)) > 1 else ''}, and is under one-third HP once {hp - math.ceil(hp/3) + 1} damage is in.")
    w, d = field(e, "Weaknesses"), field(e, "Best Ways to Deal With Them")
    if w: out.append(f"- **Weak to:** {w}")
    if d: out.append(f"- **How to beat it:** {d}")
    out += ["", "The guidebook's numbers assume a mid-tier party and are guidelines, so adjust them to your group."]
    return q, "\n".join(out)

def play_apothecary(rng, e, *_):
    r, u = ligna(stat(e, "Retail")), ligna(stat(e, "Underground")); n = rng.choice([2, 3, 4, 5, 6]); left = r * n
    purse = left + rng.choice([-1, 1, 1]) * max(10, int(left * rng.choice([0.1, 0.25, 0.4])) // 10 * 10); purse = max(10, purse)
    q = f"My party wants to buy {n} doses of {e.name} at a legal shop. They have {purse:,} Ligna. Can they afford it, and what would the underground charge?"
    ok = purse >= left
    return q, (f"**{'Yes' if ok else 'No'}.** {n} × {r:,} Ligna = **{left:,} Ligna** ({coins(left)}).\n\n- " + (f"They keep {purse-left:,} Ligna ({coins(purse-left)})." if ok else f"They are {left-purse:,} Ligna short ({coins(left-purse)}).") +
               f"\n- Underground: {n} × {u:,} = {u*n:,} Ligna ({coins(u*n)}), {'cheaper' if u < r else 'dearer' if u > r else 'the same price'}, with no guarantee of quality.\n- What it does: {field(e, 'Effects')}\n- How it is taken: {field(e, 'Administration')}\n\nPrices are guidelines. A siege, a plague or a remote region can move them.")

def play_gear(rng, e, *_):
    nm, who = rng.choice(FIGHTERS); sk = [x.strip() for x in field(e, "Associated Skills").rstrip(".").split(",") if x.strip()]
    if not sk: return None
    s = rng.choice(sk); lvl = rng.choice([8, 12, 15, 18, 22, 25, 31, 40]); av = rng.choice([9, 10, 12, 13, 15, 16, 18]); raw = rng.randint(1, 20)
    from rules import skill_shift, attr_shift, base_band
    ss, at = skill_shift(lvl), attr_shift(av); tot = raw + ss + at; b = base_band(tot)
    res = {"Fail": "The attempt fails, and the gear doesn't save it.", "Uncertain": "It lands in the Zone of Uncertainty: the Session Master may let the right gear tip it toward a partial success.", "Success": "The attempt succeeds, and the gear is part of how you describe it."}[b]
    q = f"{nm} the {who} uses {the(e.name)} for a {s} check: skill {lvl}, attribute {av}, d20 roll {raw}. How does the gear come into it?"
    return q, (f"**Check:** {raw} {ss:+d} (Skill {lvl}) {at:+d} (attribute {av}) = **{tot}** → {b}.\n\n".replace("-", "−") + f"{res}\n\n**{e.name}:** {dot(field(e, 'Defenses and Effects') or 'no listed effect')} Its associated skills are {', '.join(sk)}, so {s} fits. The entry lists no number, so it gives a reason to try, not a bonus, unless the Session Master rules one.")

def play_food(rng, e, *_):
    d = field(e, "Description") or field(e, "Preparation"); nm, who = rng.choice(FIGHTERS)
    use = field(e, "Used in") or field(e, "Result") or field(e, "On the menu"); tip = field(e, "Handling tips")
    if not (d and use): return None
    q = rng.choice([f"My party is camping and {nm} the {who} wants to cook with {e.name}. What can you tell them?", f"Put {e.name} on the table in a tavern scene, and keep it true to the guidebook."])
    if q.startswith("Put"):
        return q, f"The innkeeper sets it down without ceremony: **{e.name}**. {dot(d)}\n\nAsk about it and you get the kitchen's version: {low(dot(use))}" + (f" There is a trick to it, too: {low(dot(tip))}" if tip else "") + f"\n\n**For the Session Master:** it comes from the Food & Drinks guidebook, chapter {e.ch}." + (f" Found in: {head(e, 'HABITAT')}." if head(e, "HABITAT") else "")
    return q, f"**{e.name}.** {dot(d)}\n\n" + (f"- **Where it grows:** {head(e, 'HABITAT')}\n" if head(e, "HABITAT") else "") + (f"- **Handling:** {tip}\n" if tip else "") + f"- **Good for:** {use}" + (f"\n- **Watch out for:** {field(e, 'Weaknesses')}" if field(e, "Weaknesses") else "") + "\n\nIf the meal matters to the story, call for a Cooking check: d20 + Skill Shift + Attribute Shift, with 13 or more a success."

AT = ["STR", "INT", "DEX", "WIS", "CHA", "WIL", "CON"]
def mods(e):
    m = re.search(r"^Attributes: (.+)$", e.text, re.M)
    if not m: return None
    r = {k: (-1 if s in "-−" else 1) * int(n) for k, s, n in re.findall(r"([A-Z]{3}) ([+−±-])(\d+)", m[1])}
    return r if set(r) == set(AT) else None
def play_people(rng, e, *_):
    from rules import attr_shift, hp
    m = mods(e)
    if not m: return None
    v = {k: 10 + m[k] for k in AT}; order = ["STR", "DEX", "CON", "INT", "WIS", "CHA", "WIL"]; best = sorted(order, key=lambda k: -m[k])[:2]; worst = min(order, key=lambda k: m[k])
    h0, _ = hp(v["CON"]); job = field(e, "Average jobs").split(",")[0].strip().rstrip(".")
    q = rng.choice([f"Build me a quick {e.name} NPC using the species profile.", f"What do a typical {e.name}'s attributes look like at level 1?"])
    f = lambda n: f"+{n}" if n > 0 else f"−{-n}" if n < 0 else "±0"
    return q, (f"**Typical {e.name}, level 1** (human average of 10 plus the species modifiers)\n\n| Attribute | Modifier | Score | Shift |\n|---|---|---|---|\n" + "\n".join(f"| {k} | {f(m[k])} | {v[k]} | {f(attr_shift(v[k]))} |" for k in order) +
               f"\n\n- **HP:** 50 + (CON {v['CON']} × 10) + (Level 1 × 5) = {h0}\n- **Plays to:** {best[0]} and {best[1]}" + (f"; weakest in {worst}" if m[worst] < 0 else "") + f"\n- **Good at:** {dot(field(e, 'Specializes in'))}\n- **Likely job:** {job or 'adventurer'}\n- **Known for:** {dot(field(e, 'Known for'))}\n\nAdjust any score with Development Points as usual.")

def bands(e):
    return [(int(a), int(b) if b else 99, n.strip(), t.strip()) for a, b, n, t in re.findall(r"\[(\d+)(?:-(\d+)|\+)\] ([^:\n]+): (.+)", e.text.replace("–", "-"))]
def play_town(rng, e, *_):
    bs = bands(e)
    if len(bs) != 5: return None
    raw = rng.randint(1, 20); mod = rng.choice([-2, 0, 1, 2, 3, 4, 5]); tot = raw + mod
    hit = next((b for b in bs if b[0] <= max(1, tot) <= b[1]), None)
    if not hit: return None
    locs = re.findall(r"^• +(.+)$", e.text.split("Magick.")[0], re.M); hooks = re.findall(r"^• +([^\[].+)$", e.text.split("Hooks.")[-1].split("Imminent")[0], re.M)
    q = f"We're in {e.name}. {rng.choice(['The party pushes deeper', 'They try their luck', 'They go for the hook: ' + low(hooks[0]) if hooks else 'The party pushes deeper'])}. The d20 shows {raw}, total modifier {mod:+d}. Read the town's success bands."
    rg = f"{hit[0]}+" if hit[1] == 99 else f"{hit[0]}–{hit[1]}"
    return q.replace("..", "."), (f"**{raw} {mod:+d} = {tot}** → {hit[2]} ({rg}).\n\n".replace("-", "−") + f"{dot(hit[3])}\n\n**Keep in play:** " + dot(field(e, "Hazard")) + (f" Possible next stop: {rng.choice(locs)}." if locs else "") + f"\n\n**What's coming:** {field(e, 'Imminent threat')}")

DIG = "0123456789ABCDEFGHIJ"
BASES = [("Insectoids", 4), ("Bearfolk", 5), ("Fairies", 6), ("Birdfolk", 6), ("Goblins", 8), ("Angelicus", 9), ("Dragons", 20)]
def to_base(n, b):
    s = ""
    while n: n, r = divmod(n, b); s = DIG[r] + s
    return s or "0"
def check_bases(md):
    """Compare to_base() with the book's own counting table; returns the number of cells checked."""
    n = 0
    for l in md.split("# Counting Across the Bases")[1].split("\n"):
        c = [x.strip() for x in l.strip("| ").split("|")]
        if len(c) == 7 and c[0].isdigit():
            for v, b in zip(c[1:], (4, 5, 6, 8, 9, 20)):
                if v != to_base(int(c[0]), b): raise ValueError(f"base {b}: {c[0]} is {to_base(int(c[0]), b)}, the book says {v}")
                n += 1
    return n
def play_number(rng):
    p, b = rng.choice(BASES); n = rng.choice([rng.randint(b, 60), rng.randint(60, 400), rng.randint(400, 3000)]); s = to_base(n, b)
    places = " + ".join(f"{DIG.index(ch)}×{b**(len(s)-1-i)}" for i, ch in enumerate(s) if ch != "0")
    extra = " The letters A to J stand for the digits 10 to 19." if b == 20 else ""
    if rng.random() < 0.55:
        steps, x = [], n
        while x: steps.append(f"{x} ÷ {b} = {x//b} remainder {x%b}" + (f" ({DIG[x%b]})" if x % b > 9 else "")); x //= b
        return f"How do the {p} write the number {n}?", f"**{s}** in base {b}.\n\n" + "\n".join("- " + t for t in steps) + f"\n\nRead the remainders from last to first: {s}. Check: {places} = {n}.{extra}"
    return f"A {'Dragon' if p == 'Dragons' else p} inscription gives the number {s}. The {p} count in base {b}. What is that in our numbers?", f"**{n}.** The {p} count in base {b}, so {s} is {places} = {n}.{extra}"

# ------------------------------------------------------------------ build
def build(folder, docx_text, chunk, est, seed=1227):
    rng = random.Random(seed); rows, seen = [], set()
    def book(k): return next((os.path.join(folder, f) for f in sorted(os.listdir(folder)) if f == f"IPRPS_{BOOKS[k]}.docx"), None)
    def add(topic, k, sec, q, a):
        a = rules_terms(a)
        if q in seen or est(a) > 2900: return False
        seen.add(q); rows.append((f"supplement_{topic}", f"IPRPS_{BOOKS[k]}.docx", sec, q, a)); return True
    def chapters(topic, k, md, limit=None):
        cs = []
        for part in re.split(r"(?m)^(?=# )", md):   # never let one chapter run into the next
            t = part.split("\n")[0].lstrip("# ").strip()
            for pth, body in chunk(re.sub(r"(?m)^(PART|CHAPTER|APPENDIX) [A-Z0-9]+$|^THE (SCRIPT|NUMBERS?|NUMERALS?)$", "", part)) if part.strip() else []:
                cs.append(([t] + [x for x in pth[-2:] if x != t], body))
        cs = [c for c in cs if est(c[1]) > 60 and not re.search(r"index|about the glyphs|what’s inside", (c[0] or [""])[-1], re.I)]
        for i, (pth, body) in enumerate(cs[:limit]):
            sec = " > ".join(pth); ask = ", ".join([pth[0]] + [x.title() if x.isupper() else x for x in pth[1:]])
            add(topic, k, sec, ["Explain {s} from the {b} guidebook.", "What does the {b} guidebook say about {s}?", "Walk me through {s} in the {b} guidebook."][i % 3].format(s=ask, b=TITLE[k]), body.strip())
    def lookups(topic, k, es, n, kind=None, key=lambda e: e.ch):
        ts = LOOK[kind or topic]
        for i, e in enumerate(spread(rng, es, n, key)): add(topic, k, f"{e.ch} > {e.name}", ts[i % len(ts)].format(n=the(e.name) if ts is LOOK["monsters"] or ts is LOOK["gear"] or ts is LOOK["weapons"] else e.name), tidy(e))
    def lists(topic, k, es, n, cols, what, group=lambda e: e.ch):
        by = collections.OrderedDict()
        for e in es: by.setdefault(group(e), []).append(e)
        gs = [g for g in by if len(by[g]) >= 4]; i = 0
        while i < n and gs:
            g = gs[i % len(gs)]; m = rng.choice([5, 6, 8]); pick = rng.sample(by[g], min(m, len(by[g])))
            w = what(g); i += 1
            add(topic, k, g, rng.choice([f"List {len(pick)} {w} with their key details.", f"I need {len(pick)} {w} for tonight's session. Give me a table.", f"Show me {len(pick)} {w} from the {TITLE[k]} guidebook."]), f"**{cap(w)}** ({TITLE[k]} guidebook)\n\n" + table(pick, cols))
    def plays(topic, k, es, n, fn, key=lambda e: e.ch):
        made = 0
        for e in spread(rng, es, len(es), key):
            if made >= n: break
            r = fn(rng, e)
            if r and add(topic, k, f"{e.ch} > {e.name}", *r): made += 1
    def intro(topic, k, md):
        m = re.search(r"^# How to Use This Guidebook\n.*?(?=^## (?:The Collections|What’s Inside|How the Book)|^(?:PART|CHAPTER) |^# (?!How))", md, re.M | re.S)
        if m: chapters(topic, k, m[0])
    short = lambda s, n=110: s if len(s) <= n else s[:n].rsplit(". ", 1)[0].rstrip(". ") + "." if ". " in s[:n] else s[:n].rsplit(" ", 1)[0] + "…"

    md = {k: docx_text(book(k)) for k in BOOKS if book(k)}
    miss = [BOOKS[k] for k in BOOKS if k not in md]
    if miss: print("Supplements not found, skipped:", ", ".join(miss))
    for k in md: intro({"world": "peoples"}.get(k, k), k, md[k])

    if "monsters" in md:
        es = usable(entries(md["monsters"], "monsters")); L, T, P = CAPS["monsters"]
        lookups("monsters", "monsters", es, L)
        lists("monsters", "monsters", es, T, [("Creature", lambda e: e.name), ("Threat", lambda e: head(e, "THREAT TIER")), ("Damage", lambda e: short(stat(e, "Attack Damage"), 60)), ("Kill threshold", lambda e: short(stat(e, "Kill Threshold"), 40)), ("Weak to", lambda e: short(field(e, "Weaknesses"), 70))],
              lambda g: {"Dungeon Outskirts": "creatures of the dungeon outskirts", "Classic Monsters": "classic monsters", "Dungeon Dwellers": "dungeon dwellers"}.get(g, "creatures from the chapter " + g))
        plays("monsters", "monsters", [e for e in es if rng2(stat(e, "Attack Damage")) and rng2(stat(e, "Kill Threshold"))], P, play_monster)
    if "gear" in md:
        es = [e for e in usable(entries(md["gear"], "gear")) if "STREET NAME" not in e.text]; L, T, P = CAPS["gear"]
        lookups("gear", "gear", es, L)
        lists("gear", "gear", es, T, [("Item", lambda e: e.name), ("Category", lambda e: head(e, "CATEGORY")), ("Effect", lambda e: short(field(e, "Defenses and Effects"), 90)), ("Skills", lambda e: short(field(e, "Associated Skills"), 70))], lambda g: "items from the chapter " + g)
        plays("gear", "gear", es, P, play_gear)
    if "weapons" in md:
        es = usable(entries(md["weapons"], "weapons")); L, T, P = CAPS["weapons"]
        lookups("weapons", "weapons", es, L)
        lists("weapons", "weapons", es, T, [("Weapon", lambda e: e.name), ("Damage", lambda e: stat(e, "Attack Damage")), ("Defense", lambda e: stat(e, "Defense Points")), ("Tier", lambda e: stat(e, "Tier")), ("Range", lambda e: short(head(e, "RANGE"), 50))], lambda g: "weapons from the chapter " + g)
        plays("weapons", "weapons", [e for e in es if rng2(stat(e, "Attack Damage"))], P, play_weapon)
    if "apothecary" in md:
        es = usable(entries(md["apothecary"], "apothecary")); L, T, P = CAPS["apothecary"]
        lookups("apothecary", "apothecary", es, L)
        lists("apothecary", "apothecary", es, T, [("Preparation", lambda e: e.name), ("Effects", lambda e: short(field(e, "Effects"), 110)), ("Retail", lambda e: stat(e, "Retail")), ("Taken", lambda e: field(e, "Administration"))], lambda g: "preparations from the chapter " + g)
        plays("apothecary", "apothecary", [e for e in es if ligna(stat(e, "Retail")) and ligna(stat(e, "Underground"))], P, play_apothecary)
    if "gear" in md and "apothecary" in md and any(CAPS["intimacy"]):
        L, T, P = CAPS["intimacy"]
        gear = [e for e in usable(entries(md["gear"], "gear"), want=True) if "STREET NAME" not in e.text]
        pots = usable(entries(md["apothecary"], "apothecary"), want=True)
        def table_note(e):
            if not WILL.search(e.text): return ""
            return "\n\n**Session Master note** (not part of the entry): this takes away someone's choice, so treat it as a villain's tool or a danger to resist. Give the target a Will Power check, and settle with your players beforehand whether it belongs in the game."
        for i, e in enumerate(pots): add("intimacy", "apothecary", f"{e.ch} > {e.name}", LOOK["apothecary"][i % 3].format(n=e.name), tidy(e) + table_note(e))
        lookups("intimacy", "gear", gear, L - len(pots), key=lambda e: (e.ch, e.sec), kind="gear")
        lists("intimacy", "gear", gear, T, [("Item", lambda e: e.name), ("Category", lambda e: head(e, "CATEGORY")), ("Effect", lambda e: short(field(e, "Defenses and Effects"), 90)), ("Skills", lambda e: short(field(e, "Associated Skills"), 70))], lambda g: {"Intimacy": "intimacy items", "Restraint": "restraint items from the Intimacy & Exchange chapter", "Impact": "impact items from the Intimacy & Exchange chapter", "Sensory": "sensory items from the Intimacy & Exchange chapter"}.get(g, "adult gear items: " + g), lambda e: e.sec)
        made = 0
        for e in pots:
            if made < P and ligna(stat(e, "Retail")) and ligna(stat(e, "Underground")):
                q, a = play_apothecary(rng, e); made += add("intimacy", "apothecary", f"{e.ch} > {e.name}", q, a + table_note(e))
    if "food" in md:
        es = usable(entries(md["food"], "food")); L, T, P = CAPS["food"]
        lookups("food", "food", es, L)
        lists("food", "food", es, T, [("Name", lambda e: e.name), ("Found or served", lambda e: head(e, "HABITAT") or head(e, "CULTURE") or head(e, "COURSE") or head(e, "TYPE")), ("What it is", lambda e: short(field(e, "Description") or field(e, "Preparation") or field(e, "Ingredients"), 120))], lambda g: "entries from the chapter " + g)
        plays("food", "food", es, P, play_food)
        for t in ("Recipes, Meal Quality and Magical Cooking", "Diets, Cuisines and the Food Economy", "Food Safety and Kitchen Adventures", "Ingredients, Spices and Preservation"):
            m = re.search(rf"^# {re.escape(t)}\n.*?(?=^# )", md["food"], re.M | re.S)
            if m: chapters("food", "food", m[0], 3)
    if "world" in md:
        w = md["world"]; part = lambda a, b: w[w.index("\n# " + a + "\n"):w.index("\n# " + b + "\n")] if b else w[w.index("\n# " + a + "\n"):]
        ch = re.findall(r"^# (.+)$", w, re.M); nxt = lambda t: ch[ch.index(t) + 1]
        L, T, P = CAPS["peoples"]
        pro = [e for e in entries(part("Species Profiles", "The Fae Miniatus"), "world") if not ADULT.search(e.name)]
        arc = usable(entries(part("The Classic Species Archive", nxt("The Classic Species Archive")), "world"))
        lookups("peoples", "world", pro, L * 3 // 4, "peoples"); lookups("peoples", "world", arc, L // 4, "archive")
        lists("peoples", "world", [e for e in pro if mods(e)], T, [("People", lambda e: e.name), ("Lifespan", lambda e: head(e, "LIFESPAN")), ("Best attributes", lambda e: ", ".join(f"{k} +{v}" for k, v in sorted(mods(e).items(), key=lambda x: -x[1])[:2] if v > 0) or "none above average"), ("Specializes in", lambda e: short(field(e, "Specializes in"), 90))], lambda g: "peoples from " + g)
        plays("peoples", "world", pro, P, play_people)
        chapters("peoples", "world", part("The Fae Miniatus", "The Classic Species Archive"), 8)
        t = "Dragons: Variants, Hoards, Society and War"; sec = ""
        for b in re.split(r"(?m)^(?=#{2,3} )", part(t, nxt(t))):   # one example per section, so a short chapter still counts
            hd, _, body = b.partition("\n"); hd2 = hd.lstrip("# ").strip()
            if hd.startswith("## "): sec = hd2
            if not hd.startswith("##") or est(body) < 40: continue
            ps = [body.strip()] if est(body) < 1100 else re.split(r"\n\n(?=[A-Z][^\n]{3,60} = |[A-Z][A-Za-z' -]+ Dragons?:?\n)", body.strip())
            for j, pb in enumerate(ps):
                if est(pb) < 40: continue
                nm = hd2 if len(ps) == 1 else pb.split("\n")[0].strip(": ")
                add("dragons", "world", f"{sec} > {nm}", rng.choice(["Tell me about {s} on the Infinite Plane.", "I'm running a dragon campaign. Explain {s}.", "What does the World & Lore guidebook say about {s}?"]).format(s=nm if "ragon" in nm else f"{nm} ({sec})"), f"## {nm}\n\n" + pb.replace("•  ", "- ").strip())
        for tp, t, label in (("towns1", "Dungeon Towns, First Edition", "Towns 1"), ("towns2", "Dungeon Towns, Second Edition", "Towns 2")):
            es = entries(part(t, nxt(t)), "world"); L, T, P = CAPS[tp]; era = lambda e: e.sec
            lookups(tp, "world", es, L, "towns", era)
            lists(tp, "world", es, T, [("Town", lambda e: e.name), ("Low threat", lambda e: stat(e, "Low threat")), ("High threat", lambda e: stat(e, "High threat")), ("Hazard", lambda e: short(field(e, "Hazard"), 100))], lambda g: f"dungeon towns of {g.replace(' · ', ', ')} ({t.split(', ')[1]})", era)
            plays(tp, "world", es, P, play_town, era)
    if "scripts" in md:
        s = md["scripts"]; print("Number tables checked:", check_bases(s), "cells match")
        a, b = s.index("\n# Dragons\n"), s.index("\n# Counting Across the Bases\n"); chapters("scripts", "scripts", s[a:b])
        n = 0
        while n < 55: n += add("scripts", "scripts", "Counting Across the Bases", *play_number(rng))
    return rows
