"""IPRPS storytelling add-on: labeled examples of 12 storytelling structures and styles, set in the Infinite Plane.

Every example names its style in the user's request, so the model uses a style only when asked; requests that name
no style get the plain Oracle voice. Skill checks use the First Edition rules in rules.py (d20 + Skill Shift +
Attribute Shift; 1-6 Fail, 7-12 Uncertain, 13+ Success; raw 18-20 critical success, 1-3 critical failure).

    python3 style.py <out folder>      -> iprps_story_train.jsonl, iprps_story_eval.jsonl, story_manifest.csv
"""
import csv, json, os, random, sys
from rules import skill_shift, attr_shift, base_band, crit, ATTR_NAMES

SYSTEM = ("You are the AI Session Master and rules assistant for the Infinite Plane Role Playing System (IPRPS) by Mythical "
          "Legends Publishing, LLC. You apply the official IPRPS AI profiles, profile patches, campaign patches and rules "
          "accurately, completely and in their intended tone.")

def sg(x): return f"+ {x}" if x >= 0 else f"− {abs(x)}"
def cap(t): return t[0].upper() + t[1:]
def pick(rng, xs, k): return rng.sample(xs, k)

# ------------------------------------------------------------------ the Infinite Plane ingredients
SPECIES = ["Human", "Elf", "Dwarf", "Catfolk", "Wolffolk", "Bearfolk", "Birdfolk", "Rabbitfolk", "Gemp", "Orc", "Goblin",
           "Angelicus", "Lamia", "Merfolk"]
NPC_ROLES = ["records clerk", "temple almoner", "dock foreman", "caravan master", "lighthouse keeper", "guild registrar",
             "retired duelist", "apothecary", "ferryman", "archivist", "tax assessor", "beekeeper-priest", "mapmaker",
             "jailer", "innkeeper", "glassblower", "border sergeant", "street preacher", "bounty broker", "court scribe",
             "shipwright", "midwife", "salt merchant", "bell-ringer", "fence"]
NAMES = ["Marrow Pell", "Isolde Varn", "Tobin Ashgrove", "Quill Hartsong", "Sabeth Orlo", "Garrick Thune", "Nessa Brightwater",
         "Old Hobb", "Veyra Moss", "Dunstan Pike", "Lio Tamsk", "Brannoch", "Sefa Ilun", "Calder Wren", "Mother Ysolde",
         "Pim Draycott", "Oskar Fenn", "Talia Rook", "Uthric Stone", "Wenna Callow", "Rusk", "Ilsabet Morrow", "Kett", "Odalys Vane",
         "Fennick", "Harrow Bede", "Saoirse Dunmore", "Mirela Kost", "Jory Flint", "Ambrose Tull"]
PLACES = [("the river port of Saltreach", "tar-black piers, gull cries and customs bells"),
          ("a mountain monastery above the cloud line", "prayer flags, thin air and cold stone"),
          ("the sky-docks of a floating trade city", "creaking moorings, wind and the smell of lamp oil"),
          ("a drowned quarter where the canals rose", "green water lapping at second-floor doors"),
          ("a frontier fort on the salt flats", "white dust, heat shimmer and a single well"),
          ("a guild hall of scribes and lawyers", "ink, wax seals and whispered fees"),
          ("an elven archive grown inside a living tree", "amber light and the hush of rustling leaves"),
          ("a dwarven deep-road waystation", "lantern soot, echoing hammers and stale ale"),
          ("a carnival camped outside the city walls", "painted wagons, calliope music and fried dough"),
          ("a fog-bound fishing village", "nets on every fence and a foghorn that never stops"),
          ("a Catfolk night market", "paper lanterns, spice smoke and a hundred bargaining voices"),
          ("an abandoned observatory on a sea cliff", "a cracked brass telescope and a roof open to the stars"),
          ("a Merfolk trading reef at low tide", "slick coral stairs and tide pools full of coins"),
          ("a border town under curfew", "shuttered windows, patrol horns and wet cobblestones"),
          ("a manor house on the moor", "peat smoke, long corridors and portraits with scratched-out faces"),
          ("a Wolffolk hunting lodge in the pines", "antler rafters, a roaring hearth and the howl of the pack"),
          ("a temple of a forgotten god", "cracked mosaics, moss and a single burning candle no one lit"),
          ("an academy of magic during exams", "singed robes, floating books and nervous students"),
          ("a mining town after the seam ran dry", "empty bunkhouses and a company store with too many guards"),
          ("a Goblin scrapyard bazaar", "tin roofs, sparking contraptions and haggling in three languages")]
GOALS = ["recover a stolen reliquary", "find a missing apprentice", "deliver a sealed letter before the council votes",
         "clear the debt that binds a friend to the harbor boss", "bring medicine through a quarantine line",
         "prove a jailed Rabbitfolk courier innocent", "map the old road before the snows close it",
         "return a Merfolk pearl-crown to its reef", "learn who poisoned the guild master", "escort a defecting Orc scholar to safety",
         "win back a family farm lost in a rigged card game", "silence a bell that rings for the dead",
         "stop a smuggling ring that sells forged healing potions", "recover the last copy of a banned book"]
THREATS = ["a smuggling ring with friends on the city watch", "the Brine Syndicate", "a rival adventuring company",
           "a debt-collector who never forgets a face", "a cult that rings the old bells at midnight", "a corrupt watch captain",
           "a noble who wants the matter buried", "a Demon Lord's broker offering easy bargains", "a merchant-prince and his hired blades",
           "a necromancer's apprentice", "the Lantern Guild's enforcers", "a bandit gang led by a disgraced knight"]
OBJECTS = ["a brass key shaped like a fish", "a ledger with one page torn out", "a child's carved wooden bird", "a cracked moonstone ring",
           "a map drawn on the back of a wanted poster", "a vial of silver ink", "a bell clapper wrapped in black cloth",
           "a letter sealed with green wax", "a Gemp-made music box that plays backwards", "a sword hilt with no blade"]
TITLE_NOUN = {"a brass key shaped like a fish": "Brass Key", "a ledger with one page torn out": "Missing Page",
              "a child's carved wooden bird": "Wooden Bird", "a cracked moonstone ring": "Moonstone Ring",
              "a map drawn on the back of a wanted poster": "Wanted Map", "a vial of silver ink": "Silver Ink",
              "a bell clapper wrapped in black cloth": "Silent Bell", "a letter sealed with green wax": "Green Seal",
              "a Gemp-made music box that plays backwards": "Backward Song", "a sword hilt with no blade": "Bladeless Hilt"}
PLACE_TITLE = ["Saltreach", "the Cloud Monastery", "the Sky-Docks", "the Drowned Quarter", "the Salt Fort", "the Scribes' Hall",
               "the Amber Archive", "the Deep Road", "the Carnival", "the Fog Village", "the Night Market", "the Cliff Observatory",
               "the Tide Reef", "the Curfew Town", "the Moor Manor", "the Pine Lodge", "the Forgotten Temple", "the Academy",
               "the Dry Seam", "the Scrapyard"]
# (skill, attribute, task as an infinitive phrase)
TASKS = [("Stealth", "DEX", "slip past the night watch"), ("Persuasion", "CHA", "talk the gatekeeper into opening up"),
         ("Perception", "INT", "spot what is wrong with the room"), ("Lockpicking", "DEX", "open the iron strongbox"),
         ("Athletics", "STR", "force the swollen cellar door"), ("Climbing", "DEX", "climb the wet bell tower"),
         ("Lore (Arcana)", "INT", "read the warding runes on the door"), ("Streetwise", "CHA", "find who buys stolen relics"),
         ("Deception", "CHA", "pass the forged writ at the checkpoint"), ("Tracking", "WIS", "follow the trail through the rain"),
         ("Intimidation", "CHA", "make the smuggler talk"), ("Survival", "WIS", "find shelter before the storm breaks"),
         ("Swimming", "STR", "swim the flooded culvert"), ("Navigation", "INT", "find the old road through the fog"),
         ("Meditation", "WIL", "shut out the whispering from the idol"), ("First Aid", "INT", "stop the guard's bleeding"),
         ("Balance", "DEX", "cross the iced-over rope bridge"), ("Engineering", "INT", "jam the gear train of the lift"),
         ("Investigation", "INT", "piece together the torn ledger"), ("Empathy", "WIS", "tell whether the widow is lying")]
PARTY = ["a Catfolk scout, a Dwarf priest and a Human duelist", "a Bearfolk bodyguard and an Elf archivist",
         "a Goblin tinker, a Lamia diviner and a Wolffolk tracker", "a lone Rabbitfolk courier", "an Orc bard and a Birdfolk sky-sailor",
         "a Gemp clerk who has never left the city and her Angelicus cousin", "a Merfolk diplomat, a Human sellsword and a Dwarf engineer",
         "two Elf siblings and a retired Bearfolk sergeant", "a party of four new adventurers", "a Wolffolk hunter and a Catfolk thief"]

def npc(rng, used=None):
    while True:
        n = rng.choice(NAMES)
        if not used or n not in used: break
    if used is not None: used.add(n)
    return n, rng.choice(SPECIES), rng.choice(NPC_ROLES)
def an(w): return ("an " if w[0].lower() in "aeiou" else "a ") + w
def npc_s(t): return f"{t[0]}, {an(t[1])} {t[2]}"

def ingredients(rng):
    used = set()
    place, feel = rng.choice(PLACES)
    return dict(place=place, feel=feel, goal=rng.choice(GOALS), threat=rng.choice(THREATS), obj=rng.choice(OBJECTS),
                party=rng.choice(PARTY), n1=npc(rng, used), n2=npc(rng, used), n3=npc(rng, used), H=hinter(rng))

SKILLS = {"social": [("Persuasion", "CHA"), ("Deception", "CHA"), ("Intimidation", "CHA"), ("Empathy", "WIS"), ("Streetwise", "CHA"), ("Etiquette", "CHA")],
          "move": [("Stealth", "DEX"), ("Climbing", "DEX"), ("Athletics", "STR"), ("Acrobatics", "DEX"), ("Lockpicking", "DEX"), ("Balance", "DEX"), ("Swimming", "STR")],
          "know": [("Perception", "INT"), ("Investigation", "INT"), ("Lore (Arcana)", "INT"), ("Lore (History)", "INT"), ("Research", "INT")],
          "wild": [("Tracking", "WIS"), ("Survival", "WIS"), ("Navigation", "INT"), ("Riding", "DEX")],
          "nerve": [("Meditation", "WIL"), ("Endurance", "CON"), ("Willpower", "WIL")],
          "fight": [("Melee Weapons", "STR"), ("Ranged Weapons", "DEX"), ("Brawling", "STR"), ("Tactics", "INT")],
          "sneak": [("Stealth", "DEX"), ("Disguise", "CHA"), ("Deception", "CHA")],
          "trap": [("Perception", "INT"), ("Acrobatics", "DEX"), ("Balance", "DEX"), ("Engineering", "INT")]}
def hinter(rng):
    used = set()
    def H(cat):
        opts = [x for x in SKILLS[cat] if x[0] not in used] or SKILLS[cat]
        sk, at = rng.choice(opts); used.add(sk)
        return f"**{sk}** ({at})"
    return H

BANDS_TXT = "1–6 Fail, 7–12 Uncertain, 13+ Success"
def check_block(rng, t=None, raw=None, lvl=None, av=None):
    """A resolved First Edition skill check. Returns (question text, resolution lines, band, raw)."""
    skill, at, task = t
    lvl = lvl if lvl is not None else rng.choice([0, 5, 8, 10, 12, 15, 20, 25, 30])
    av = av if av is not None else rng.choice([8, 9, 10, 11, 12, 13, 14, 15, 16])
    raw = raw if raw is not None else rng.randint(1, 20)
    ss, ash = skill_shift(lvl), attr_shift(av)
    tot = raw + ss + ash
    band = base_band(tot)
    lines = [f"**{skill} check:** d20 {raw} {sg(ss)} (Skill {lvl}) {sg(ash)} ({at} {av}) = **{tot}** → **{band}** ({BANDS_TXT})"]
    c = crit(raw)
    if c: lines.append(f"The raw {raw} is a **{c}**.")
    return f"{skill} {lvl}, {at} {av}, and I rolled {raw}", lines, band, c

# ------------------------------------------------------------------ the styles (canonical definitions)
STYLES = {}
def style(key, name, what, beats, best, tip, kind="structure"):
    STYLES[key] = dict(name=name, what=what, beats=beats, best=best, tip=tip, kind=kind)

style("hero", "the Hero's Journey",
      "A twelve-stage structure (Christopher Vogler's version of Joseph Campbell's monomyth) in which a hero leaves the familiar world, is tested in an unknown one, and comes home changed.",
      ["Ordinary World", "Call to Adventure", "Refusal of the Call", "Meeting the Mentor", "Crossing the Threshold",
       "Tests, Allies and Enemies", "Approach to the Inmost Cave", "The Ordeal", "Reward", "The Road Back", "Resurrection",
       "Return with the Elixir"],
      "long campaigns and character-driven arcs where one character's growth carries the story",
      "Spread the stages over several sessions. Let a player's own backstory supply the Refusal, so the hesitation is theirs, not yours.")
style("three_act", "three-act structure",
      "A story in three parts: Act I sets up the situation and ends on a turning point that commits the characters; Act II escalates complications to a midpoint reversal and a low point; Act III resolves everything in a climax.",
      ["Act I: Setup (hook, inciting incident, first turning point at about 25%)",
       "Act II: Confrontation (rising complications, midpoint reversal, low point)",
       "Act III: Resolution (climax, aftermath)"],
      "one-shots, convention games and single sessions that need a clean beginning, middle and end",
      "Time it against the clock: in a four-hour session, aim for the first turning point by the end of the first hour and the climax in the last forty minutes.")
style("circle", "Dan Harmon's Story Circle",
      "An eight-step loop, a simplified Hero's Journey: a character in a comfort zone wants something, goes into an unfamiliar situation, adapts, gets what they wanted, pays a heavy price, returns to the familiar, and has changed.",
      ["1. You (a character in a zone of comfort)", "2. Need (but they want something)", "3. Go (they enter an unfamiliar situation)",
       "4. Search (they adapt to it)", "5. Find (they get what they wanted)", "6. Take (they pay a heavy price for it)",
       "7. Return (they go back to the familiar)", "8. Change (having changed)"],
      "single sessions and episodes; it is small enough to run one circle per night",
      "Steps 1–4 are the first half of the night, 5–8 the second. Step 6, the price, is where the session's best scene usually is.")
style("five_room", "the Five Room Dungeon",
      "A compact adventure of five scenes or rooms, not necessarily in a dungeon and not necessarily in this order: an entrance with a guardian, a puzzle or roleplaying challenge, a trick or setback, a climax, and a reward or revelation.",
      ["Room 1: Entrance and Guardian", "Room 2: Puzzle or Roleplaying Challenge", "Room 3: Trick or Setback",
       "Room 4: Climax, Big Battle or Conflict", "Room 5: Reward, Revelation or Plot Twist"],
      "a quick adventure for one session, a side quest, or filling a gap when players go somewhere unplanned",
      "Each room should test something different: force, wits, nerve, teamwork. Room 3 is there to spend resources before Room 4.")
style("kisho", "kishōtenketsu",
      "A four-part structure from Chinese and Japanese storytelling (introduction, development, twist, reconciliation) that needs no conflict: the twist shows the earlier parts in a new light, and the ending brings them together.",
      ["Ki: Introduction", "Shō: Development", "Ten: Twist", "Ketsu: Reconciliation"],
      "quiet sessions, downtime, festivals, mysteries of meaning rather than villains, and scenes between battles",
      "The twist is not an attack or a betrayal; it is a new piece that changes what everything before it means. No one has to roll for initiative.")
style("mystery", "a mystery (whodunit)",
      "A story built around a question (who did it, how and why) that the players answer by finding clues, questioning suspects and ruling out false leads, ending in a reveal where the answer was fair and findable.",
      ["The Crime (the question)", "The Suspects", "The Investigation (scenes with clues)", "The Red Herring", "The Reveal and Confrontation"],
      "investigation sessions, city campaigns and players who like to take notes",
      "Write the truth first, then the clues. Every suspect needs a secret, so even the innocent act guilty about something.")
style("three_clue", "the Three-Clue Rule",
      "A preparation rule for mysteries (from Justin Alexander): for every conclusion the players must reach, prepare at least three clues, because players will miss one, ignore one and misread one.",
      ["Conclusion 1 (three clues)", "Conclusion 2 (three clues)", "Conclusion 3 (three clues)", "Backup: a proactive clue that comes to the players"],
      "any adventure where the plot stops if the players miss one fact",
      "Clues can be things, people or places. Put them behind different skills, so every character can find something.")
style("heist", "a heist",
      "A caper structure: a job worth doing, a crew with matching skills, a plan, a setup, the execution where things go wrong, a twist the crew (or the audience) didn't see, and the getaway.",
      ["The Job", "The Crew", "The Plan", "The Setup", "The Execution", "The Complication", "The Twist", "The Getaway"],
      "groups that like planning, specialists who each get a moment, and city or noble-house settings",
      "Let the players plan for 20 minutes at most, then cut to the job. Allow flashbacks: a player can spend a moment to reveal something they 'set up earlier'.")
style("gothic", "gothic horror",
      "A tone and structure of dread: an isolated, decaying place with a buried past, signs that escalate from odd to terrible, a revelation about that past, and a confrontation or escape that costs something.",
      ["The Isolated Place", "Unease (small wrong things)", "The Secret Past", "Escalation", "The Revelation", "The Confrontation or Escape"],
      "haunted houses, cursed bloodlines, horror one-shots and Horror Campaign patch games",
      "Describe what the characters hear and smell before what they see. Hold the monster back; dread lives in waiting.", kind="tone")
style("noir", "noir",
      "A tone and structure of moral compromise: a case walks in, the city's underside opens up, everyone lies, a betrayal turns the case, and the truth costs more than it pays. Usually first person, with hard similes and a world-weary narrator.",
      ["The Case Walks In", "Into the Underside", "Everyone Lies", "The Betrayal", "The Costly Truth", "The Bittersweet End"],
      "city investigations, intrigue, smugglers and corrupt watch captains, and characters with debts",
      "Give every NPC something to hide and something to sell. Nobody in noir is completely innocent, including the hero.", kind="tone")
style("fail_forward", "fail forward",
      "A Session Master technique: a failed roll never means 'nothing happens'. The story moves anyway, through a cost, a complication, a partial success, new information at a price, or a hard choice. In IPRPS the Uncertain band (7–12) already leans this way; fail forward applies it to Fail (1–6) too.",
      ["Success with a cost", "A complication", "A partial success", "Information at a price", "A hard choice"],
      "any game, especially when one failed roll would stall the adventure",
      "Fail forward is not 'always succeed'. The failure must still hurt; it just has to point somewhere.", kind="technique")
style("clocks", "fronts and clocks",
      "A Session Master technique (from games like Apocalypse World and Blades in the Dark, not an IPRPS rule): each threat gets a clock of segments; a segment fills when the players ignore the threat, fail, or time passes, and each filled segment is a visible event. When the clock is full, the threat's doom happens.",
      ["The Front (the threat and what it wants)", "The Clock (six segments, each an event)", "The Doom (what happens when it fills)", "What advances it", "What sets it back"],
      "sandboxes and living worlds, where villains act even when the players are elsewhere",
      "Show the players the clock, or at least its effects. A threat that visibly moves makes their choices matter.", kind="technique")

ORDER = list(STYLES)

# ------------------------------------------------------------------ explain examples
EXPLAIN_Q = ["What is {name}?", "Explain {name} for a Session Master.", "How does {name} work in a game?",
             "I'm new to running games. What's {name} and when should I use it?", "Give me a quick summary of {name}."]
def gen_explain(rng, key, variant):
    s = STYLES[key]
    q = EXPLAIN_Q[variant % len(EXPLAIN_Q)].format(name=s["name"])
    label = {"structure": "The parts", "tone": "The beats", "technique": "The options" if key == "fail_forward" else "The parts"}[s["kind"]]
    lines = [f"**{cap(s['name'])}** is " + s["what"][0].lower() + s["what"][1:], "", f"**{label}:**"]
    lines += [f"- {b}" for b in s["beats"]]
    lines += ["", f"**Best for:** {s['best']}.", "", f"**At the table:** {s['tip']}"]
    if variant % 2 == 0:
        lines += ["", f"Ask me to outline an adventure using {s['name']} and I'll set it on the Infinite Plane, with the checks your players will roll."]
    return q, "\n".join(lines)

# ------------------------------------------------------------------ outline (apply) examples
APPLY_Q = ["Outline an adventure using {name}. Setting: {place}. The party is {party}.",
           "Use {name} to plan a session for {party} in {place}. The goal: {goal}.",
           "Plan a one-session adventure with {name}: {party} must {goal}.",
           "Give me a {name_short} outline set in {place}, with a threat of {threat}.",
           "Build me an IPRPS adventure in the style of {name}. Party: {party}. Hook: they must {goal}."]
SHORT = {"hero": "Hero's Journey", "three_act": "three-act", "circle": "Story Circle", "five_room": "Five Room Dungeon",
         "kisho": "kishōtenketsu", "mystery": "mystery", "three_clue": "Three-Clue Rule", "heist": "heist", "gothic": "gothic horror",
         "noir": "noir", "fail_forward": "fail-forward", "clocks": "fronts-and-clocks"}

def apply_hero(rng, I):
    a, b, c = I["n1"], I["n2"], I["n3"]; H = I["H"]
    return [
     ("Ordinary World", f"{cap(I['place'])}: {I['feel']}. The hero is comfortable here and owes nothing to anyone, or thinks so."),
     ("Call to Adventure", f"{npc_s(a)}, arrives with {I['obj']} and a plea: {I['goal']}."),
     ("Refusal of the Call", f"The hero has a reason to say no: a debt, a fear, a promise. Let the player name it; {a[0]} won't beg twice."),
     ("Meeting the Mentor", f"{npc_s(b)}, knows more than they say and gives one useful thing: a name, a map or a warning about {I['threat']}."),
     ("Crossing the Threshold", f"Leaving the familiar costs something. Check: {H('move')}. On a Fail, they cross anyway, but someone saw them go."),
     ("Tests, Allies and Enemies", f"Two or three short scenes. One ally to win over ({H('social')}), one enemy who works for {I['threat']}."),
     ("Approach to the Inmost Cave", f"The plan for the hardest place. Let the players argue it out; {npc_s(c)}, offers a risky shortcut."),
     ("The Ordeal", f"The worst moment: the threat at full strength and the hero's fear made real. Check: {H('fight')}."),
     ("Reward", f"They gain what they came for, and learn what {I['obj']} really is."),
     ("The Road Back", "Leaving is harder than arriving: pursuit, a collapse, or a price that comes due."),
     ("Resurrection", f"A final test that uses what the hero learned. Check: {H('nerve')}; let the earlier allies step in if it fails."),
     ("Return with the Elixir", f"Home again, changed. What the hero brings back helps more than themselves; show how {a[0]} and the old place react."),
    ]

def apply_three_act(rng, I):
    a, b, c = I["n1"], I["n2"], I["n3"]; H = I["H"]
    return [
     ("Act I: Setup", f"Open in {I['place']} ({I['feel']}). {npc_s(a)}, brings the hook: {I['goal']}. "
                      f"Inciting incident: {I['threat']} strikes first, and {I['obj']} goes missing. "
                      f"**First turning point:** the party commits when they learn {b[0]} is in danger. Check: {H('know')}."),
     ("Act II: Confrontation", f"Complications pile up: a rival, a closed road, a lie from {npc_s(c)}. "
                               f"**Midpoint reversal:** the party wins a fight ({H('fight')}) and finds out they were chasing the wrong target. "
                               f"**Low point:** {I['threat']} takes something they care about."),
     ("Act III: Resolution", f"**Climax:** a direct confrontation where the earlier clues and allies pay off. Check: {H('fight')}, "
                             f"then {H('nerve')} to finish it. **Aftermath:** what changed in {I['place']}, and who remembers it."),
    ]

def apply_circle(rng, I):
    a, b, c = I["n1"], I["n2"], I["n3"]; H = I["H"]
    return [
     ("1. You", f"The party in {I['place']}, settled and comfortable. Show it in one scene: {I['feel']}."),
     ("2. Need", f"{npc_s(a)}, needs them to {I['goal']}. The party wants the reward, or {I['obj']}."),
     ("3. Go", f"They step into the unfamiliar: the territory of {I['threat']}. Check: {H('move')}."),
     ("4. Search", f"They adapt and learn the rules of this new place. {npc_s(b)}, helps for a price. Check: {H('social')}."),
     ("5. Find", f"They get what they wanted: {I['obj']} is in their hands."),
     ("6. Take", f"The price: {I['threat']} takes something back, or {c[0]} pays for their success. Check: {H('nerve')} to limit the cost."),
     ("7. Return", f"Back to {I['place']}, but the familiar looks different now. Check: {H('wild')} on the way."),
     ("8. Change", "One question for each player: what does your character do differently now? Their answers are the ending."),
    ]

def apply_five_room(rng, I):
    a, b, c = I["n1"], I["n2"], I["n3"]; H = I["H"]
    return [
     ("Room 1: Entrance and Guardian", f"To {I['goal']}, the party must enter the stronghold of {I['threat']}, below {I['place']}. A guardian blocks it: {npc_s(a)}, loyal but underpaid. "
                                        f"Fight, bribe or sneak ({H('sneak')})."),
     ("Room 2: Puzzle or Roleplaying Challenge", f"A sealed hall and a riddle tied to {I['obj']}. Check: {H('know')}, or a clever answer from the players earns it without a roll."),
     ("Room 3: Trick or Setback", f"The obvious path is a trap: the floor floods, a false door, or {b[0]} turns out to be working for the other side. "
                                   f"Check: {H('trap')}; on a Fail, the party loses time, gear or Hit Points before the climax."),
     ("Room 4: Climax", f"The heart of {I['threat']}. Give the enemy a second tactic halfway through. Check: {H('fight')} to break their advantage."),
     ("Room 5: Reward or Revelation", f"They find what they came for, and a twist: {npc_s(c)}, was the one who sent them, and why."),
    ]

KISHO_TWISTS = [
 "{c}, has been leaving gifts like this for years, one for every person who once helped them",
 "the object was never lost: {c}, hid it on purpose, so that two old friends would have a reason to talk again",
 "the 'stranger' everyone has been describing is {a_name} themselves, twenty years younger, in a portrait no one remembered",
 "the festival everyone is preparing for began as an apology, and {c}, is the last person who knows to whom",
 "the object belongs to the town's founder, and {c}, has been its quiet keeper all along, waiting for someone to ask"]
KISHO_ENDS = ["{a_name} and {c_name} meet", "the town gathers for the evening bell", "the object goes back where it belongs",
              "the party is invited to the family table"]
def apply_kisho(rng, I):
    a, b, c = I["n1"], I["n2"], I["n3"]; H = I["H"]
    tw = rng.choice(KISHO_TWISTS).format(c=npc_s(c), a_name=a[0]); end = rng.choice(KISHO_ENDS).format(a_name=a[0], c_name=c[0])
    return [
     ("Ki (Introduction)", f"{cap(I['place'])}: {I['feel']}. {npc_s(a)}, asks the party for help with a small thing: {I['obj']}, left on their doorstep."),
     ("Shō (Development)", f"The party follows it through the place's quiet life. {npc_s(b)}, recognizes it ({H('know')}); "
                           f"each person they meet adds a piece of an old story."),
     ("Ten (Twist)", f"A new element changes what everything meant: {tw}. No villain appears; nobody needs to fight."),
     ("Ketsu (Reconciliation)", f"The pieces come together: {end}. Let the players decide how the scene ends; "
                                f"a gentle check ({H('social')}) can choose the right words, but no result makes it a tragedy."),
    ]

def apply_mystery(rng, I):
    a, b, c = I["n1"], I["n2"], I["n3"]; H = I["H"]
    culprit = rng.choice([a, b, c])
    return [
     ("The Crime", f"In {I['place']}, {I['obj']} is gone and its keeper is found unconscious. The question: who took it, and why now?"),
     ("The Suspects", f"{npc_s(a)}, with a debt. {npc_s(b)}, with a grudge. {npc_s(c)}, with a key. Each has a secret, but only one is guilty."),
     ("The Investigation", f"Three scenes with clues: the scene of the crime ({H('know')}), a questioning ({H('social')}), "
                           f"and a records search ({H('know')}). A Fail delays; it never closes the case."),
     ("The Red Herring", f"Evidence points at the innocent suspect, who lies because of an unrelated secret tied to {I['threat']}."),
     ("The Reveal", f"**The truth (Session Master only):** {culprit[0]} did it, to keep {I['threat']} from finding the item first. "
                    f"The confrontation: {H('move')} to corner them before they run."),
    ]

def apply_three_clue(rng, I):
    a, b, c = I["n1"], I["n2"], I["n3"]; H = I["H"]
    return [
     ("Conclusion 1: something was stolen, not lost", f"(a) a pried window frame ({H('know')}); (b) {a[0]} heard boots at midnight; (c) a pawn ticket for {I['obj']} in the wrong name."),
     ("Conclusion 2: the thief works for " + I["threat"], f"(a) the thief's token, stamped with its mark; (b) {npc_s(b)}, was paid to look away ({H('social')}); (c) the gang's ledger lists the job."),
     ("Conclusion 3: the item is hidden in " + I["place"], f"(a) mud on the thief's boots matches it; (b) a map scratched under the pawn ticket; (c) {c[0]} saw a crate carried there ({H('social')})."),
     ("Backup: a proactive clue", f"If the players still stall, the clue comes to them: someone tries to sell {I['obj']} back to its owner, or {I['threat']} sends a warning."),
    ]

def apply_heist(rng, I):
    a, b, c = I["n1"], I["n2"], I["n3"]; H = I["H"]
    return [
     ("The Job", f"{npc_s(a)}, hires the crew to {I['goal']}. The key to it is {I['obj']}, locked in a vault in {I['place']}, and {I['threat']} moves it in two days."),
     ("The Crew", f"Each character gets a role: face, infiltrator, muscle, specialist. {cap(I['party'])} fill them; an NPC specialist, {b[0]}, covers any gap."),
     ("The Plan", "The players plan out loud for up to 20 minutes. Note the plan's assumptions; the complication will break one."),
     ("The Setup", f"Before the night: forged papers, a bribed guard, a distraction. Check: {H('social')}."),
     ("The Execution", f"Cut straight to the job. Checks: {H('move')}, then {H('move')}."),
     ("The Complication", f"One assumption fails: the vault was moved, the bribed guard was replaced, or {c[0]} shows up early."),
     ("The Twist", f"{a[0]} set the crew up to draw the attention of {I['threat']}, or the item is a fake and the real one was never in the vault."),
     ("The Getaway", f"A chase through {I['place']} ({I['feel']}). Check: {H('move')}. Allow one flashback per player to reveal a prepared escape."),
    ]

def apply_gothic(rng, I):
    a, b, c = I["n1"], I["n2"], I["n3"]; H = I["H"]
    return [
     ("The Isolated Place", f"The party came to {I['place']} to {I['goal']}; now a storm cuts it off. Describe sound and smell first: {I['feel']}, and under it, something sweet and rotten."),
     ("Unease", f"Small wrong things: {I['obj']} keeps turning up where no one left it; {npc_s(a)}, will not say the old family name. Check: {H('know')} to notice the pattern."),
     ("The Secret Past", f"Records and rumors ({H('know')}) reveal an old crime: someone was walled up, or a bargain was made with {I['threat']}."),
     ("Escalation", f"The signs turn terrible: a door that was bricked is open; {b[0]} is gone, leaving only wet footprints. Check: {H('nerve')} to keep their nerve."),
     ("The Revelation", f"The truth is worse than the rumor: {c[0]}, the kindly {c[1]} {c[2]}, has been keeping the thing fed."),
     ("The Confrontation or Escape", f"Face it or flee before dawn. Check: {H('move')}. Whatever they choose costs something they cannot get back."),
    ]

def apply_noir(rng, I):
    a, b, c = I["n1"], I["n2"], I["n3"]; H = I["H"]
    return [
     ("The Case Walks In", f"Rain on the shutters in {I['place']}. {npc_s(a)}, wants them to {I['goal']}, and pays too much, which is the first warning."),
     ("Into the Underside", f"The trail runs through dives and back rooms. Check: {H('social')} to find the right door."),
     ("Everyone Lies", f"{npc_s(b)}, lies to protect a lover; {c[0]} lies to protect themselves. Check: {H('social')} to see through one of them."),
     ("The Betrayal", f"The client was working with {I['threat']} all along, and {I['obj']} was the bait."),
     ("The Costly Truth", f"The party can prove it ({H('know')}), but the proof ruins someone who didn't deserve it."),
     ("The Bittersweet End", f"The case closes. The city doesn't change. One small thing does, and it cost more than the fee. Final check: {H('social')} to walk away clean, if anyone can."),
    ]

def apply_fail_forward(rng, I):
    H = I["H"]
    return [
     ("Success with a cost", f"{H('move')} fails: they get through, but lose gear, time or Hit Points, or are seen."),
     ("A complication", f"{H('social')} fails: it works, but {I['threat']} learns the party is in {I['place']}."),
     ("A partial success", f"{H('wild')} fails: they get half of it: the location of {I['obj']} but not the way in."),
     ("Information at a price", f"{H('social')} fails: {I['n1'][0]} tells them, but now wants a favor they won't like."),
     ("A hard choice", f"A failed escape: they can save {I['obj']} or {I['n2'][0]}, not both."),
    ]

def apply_clocks(rng, I):
    a, b, c = I["n1"], I["n2"], I["n3"]; H = I["H"]
    return [
     ("The Front", f"{cap(I['threat'])}, moving to take control of {I['place']} while the party tries to {I['goal']}. Its agents: {npc_s(a)}, and {npc_s(b)}."),
     ("The Clock (six segments)", f"1: rumors and missing people. 2: {I['obj']} is stolen. 3: {a[0]} buys the watch captain. "
                                  f"4: the market closes at night. 5: {c[0]} is taken. 6: the doom."),
     ("The Doom", f"{cap(I['place'])} falls under the open rule of {I['threat']}; prices double, and the party is wanted."),
     ("What advances it", f"A session spent elsewhere, a loud failure ({H('move')} on a Fail), or the party helping the wrong person."),
     ("What sets it back", f"Exposing {a[0]} ({H('social')}), protecting {c[0]}, or winning the market's guilds over ({H('know')}). Each success erases one segment."),
    ]

APPLY = {"hero": apply_hero, "three_act": apply_three_act, "circle": apply_circle, "five_room": apply_five_room,
         "kisho": apply_kisho, "mystery": apply_mystery, "three_clue": apply_three_clue, "heist": apply_heist,
         "gothic": apply_gothic, "noir": apply_noir, "fail_forward": apply_fail_forward, "clocks": apply_clocks}
TITLES = ["The {o}", "Night of the {o}", "What the {o} Remembers", "A Debt in {p}", "Lanterns over {p}", "The Long Way Out of {p}", "The {o} of {p}"]

KISHO_Q = ["Outline a quiet, conflict-free session using kishōtenketsu. Setting: {place}. The party is {party}.",
           "Use kishōtenketsu to plan a gentle downtime session for {party} in {place}.",
           "Plan a festival-day session with no fighting, in kishōtenketsu form, set in {place}.",
           "Give me a kishōtenketsu outline set in {place}.",
           "Build me an IPRPS downtime session in kishōtenketsu style. Party: {party}."]
def gen_apply(rng, key, variant):
    s = STYLES[key]; I = ingredients(rng)
    if key in ("mystery", "three_clue"): I["goal"] = f"find out who stole {I['obj']}"
    Q = KISHO_Q if key == "kisho" else APPLY_Q
    q = Q[variant % len(Q)].format(name=s["name"], name_short=SHORT[key], place=I["place"], party=I["party"],
                                                goal=I["goal"], threat=I["threat"])
    beats = APPLY[key](rng, I)
    p = PLACE_TITLE[[x[0] for x in PLACES].index(I["place"])]
    title = rng.choice(TITLES).format(o=TITLE_NOUN[I["obj"]], p=p)
    title = title[0].upper() + title[1:]
    lines = [f"## {title}", f"*{cap(s['name'])}, set in {I['place']}. Party: {I['party']}." + ("" if key == "kisho" else f" Goal: {I['goal']}.") + "*", ""]
    if key == "fail_forward":
        lines = [f"## Failing forward in {I['place']}", f"*The party: {I['party']}. The goal: {I['goal']}. Every failed roll below still moves the story.*", ""]
    for h, txt in beats:
        lines.append(f"**{h}.** {txt}")
        lines.append("")
    lines.append(f"Checks are First Edition skill checks: d20 + Skill Shift + Attribute Shift ({BANDS_TXT}).")
    lines.append(f"**Session Master tip:** {s['tip']}")
    return q, "\n".join(lines)

# ------------------------------------------------------------------ scene examples (a roll resolved, narrated in the style)
SCENE_OPEN = {
 "gothic": ["The candles gutter though no window is open.", "Somewhere above, a floorboard settles under a weight that should not be there.",
            "The wallpaper is damp to the touch, and warm, like skin.", "The portraits in the hall all face the same way: toward the cellar door."],
 "noir": ["The rain came down like it had a grudge against the whole district.", "The place smelled like cheap ale and expensive lies.",
          "I've seen honest faces before. This wasn't one of them.", "The lamp buzzed like it knew something it wasn't telling."],
 "hero": ["This is the moment the songs will skip, the one where the hero almost turns back.", "The old world is behind you now; the path ahead does not know your name."],
 "three_act": ["Everything you've done tonight has led here.", "This is the turn: after this, there's no going back to how the evening started."],
 "kisho": ["The afternoon is slow and golden, and nobody is in a hurry.", "Nothing here is dangerous. It is only unfamiliar."],
 "heist": ["Twelve minutes until the guard change. You have eleven.", "The plan was perfect. The plan was always perfect, until now."],
 "mystery": ["Every room tells a story, if you know where to look.", "The scene is quiet. The evidence is not."],
 "fail_forward": ["The dice say no. The story says: not like that."],
}
SCENE_RESULT = {
 "gothic": {"Success": ["You keep your nerve and {task}. Behind you, very softly, something sighs, disappointed.",
                        "You {task}. Only later do you notice the second set of footprints beside your own, small and bare."],
            "Uncertain": ["You {task}, almost. A cold hand closes on your wrist for one heartbeat, then lets go. You have the feeling it will remember you.",
                          "It half works: you {task}, but the candle dies, and in the dark you hear your own name, spoken by a voice you buried."],
            "Fail": ["You cannot {task}. The house has decided you will stay a while longer.",
                     "The attempt to {task} fails, and the walls answer with a long, wet laugh that seems to come from inside the plaster."]},
 "noir": {"Success": ["I managed to {task}. It went smooth. Too smooth, the way things do right before they go wrong.",
                      "I {task}, quick and quiet. Nobody saw me, and in this town that's worth more than a pardon."],
          "Uncertain": ["I got halfway to {task_ing} before somebody noticed. Halfway is what passes for luck around here.",
                        "I managed to {task}, but I paid for it, and the bill wasn't in silver."],
          "Fail": ["I tried to {task}. The city had other plans. It usually does.",
                   "I didn't {task}. I got a split lip and a name instead, and the name was worth more."]},
 "hero": {"Success": ["You {task}, and for a moment you feel the story turn toward you.", "You {task}. Somewhere, a mentor would be proud."],
          "Uncertain": ["You {task}, but the trial leaves a mark you will carry into the next stage.", "You manage it, barely: you {task}, and learn what it costs."],
          "Fail": ["You cannot {task}. This is the test the hero fails first, so the second attempt means something.", "You fail to {task}, and the road ahead gets harder."]},
 "three_act": {"Success": ["You {task}, and the scene tips into the next act.", "You {task}; the plan holds, for now."],
               "Uncertain": ["You {task}, but a complication raises the stakes for the next act.", "It half works: you {task}, and the clock starts running."],
               "Fail": ["You fail to {task}, and the story's low point arrives early.", "You don't {task}; the opposition takes the lead."]},
 "kisho": {"Success": ["You {task}, and the afternoon carries on, a little brighter.", "You {task}; someone nearby smiles as if they had hoped you would."],
           "Uncertain": ["You {task}, though not quite as you meant to. Nobody minds.", "It takes two tries, but you {task}."],
           "Fail": ["You don't {task}, and that's all right; the moment simply goes another way.", "You fail to {task}. An old neighbor laughs and shows you how it's done."]},
 "heist": {"Success": ["You {task}. On schedule. Nobody look at anybody.", "Clean: you {task}, and the crew moves on to the next phase."],
           "Uncertain": ["You {task}, but you're thirty seconds behind, and in this job thirty seconds is a lifetime.", "You {task}; something clinks that shouldn't have."],
           "Fail": ["You don't {task}. Somewhere above, a bell starts ringing.", "You fail to {task}, and the plan just became a suggestion."]},
 "mystery": {"Success": ["You {task}, and a detail that didn't fit now fits.", "You {task}; write this down, because it matters later."],
             "Uncertain": ["You {task}, but the answer raises a second question.", "Partly: you {task}, and someone noticed you doing it."],
             "Fail": ["You don't {task}. The clue is still there; you just haven't seen it yet.", "You fail to {task}, and the trail goes cold here, though not everywhere."]},
 "fail_forward": {"Success": ["You {task}."], "Uncertain": ["You {task}, with a cost the Session Master names."],
                  "Fail": ["You don't {task}, not the way you planned."]},
 "default": {"Success": ["You {task}.", "It works: you {task}."],
             "Uncertain": ["You {task}, but with a complication of the Session Master's choosing.", "Partly: you {task}, at a cost."],
             "Fail": ["You fail to {task}, and the situation changes.", "You don't {task}, but the story moves on."]},
}
FORWARD = ["**Fail forward:** the failure still moves the story: {cost}.",
           "**Failing forward:** no dead end; instead, {cost}."]
COSTS = ["the way opens, but the noise brings the guards early", "you get the information, but the informant now wants a dangerous favor",
         "you get through, but drop {obj} on the way", "you get there, but {threat} now knows your face",
         "you reach the goal, but lose an hour, and the storm arrives first", "you get half of it, and must choose which half to keep",
         "you get through, but take 1d6 damage scraping past", "you succeed, but an ally is left exposed and must act next"]
CRIT = {"critical success": ["**Critical success:** the result is better than hoped: add a bonus detail, an ally's admiration, or time saved."],
        "critical failure": ["**Critical failure:** add a serious complication on top of the result."]}

def ing(task):
    w, rest = (task.split(" ", 1) + [""])[:2]
    w2 = w + "ing" if not w.endswith("e") else w[:-1] + "ing"
    if w in ("slip", "spot", "stop", "swim", "shut", "get"): w2 = w + w[-1] + "ing"
    return f"{w2} {rest}".strip()

SCENE_Q = ["Run this moment in a {name_short} tone: {who} tries to {task}. {stats}.",
           "Narrate it as {name}: {who} wants to {task}. {stats}.",
           "{who} attempts to {task} ({stats}). Describe what happens in {name} style.",
           "Using {name}, resolve and describe: {who} tries to {task}; {stats}."]
WHO = ["my Catfolk thief", "our Dwarf priest", "the Rabbitfolk courier", "my Elf archivist", "the Bearfolk bodyguard",
       "my Orc bard", "our Goblin tinker", "the Lamia diviner", "my Human duelist", "our Birdfolk scout"]

def gen_scene(rng, key, variant):
    s = STYLES[key]; t = rng.choice(TASKS); who = rng.choice(WHO)
    stats, lines, band, c = check_block(rng, t)
    q = SCENE_Q[variant % len(SCENE_Q)].format(name=s["name"], name_short=SHORT[key], who=cap(who) if variant % 4 == 2 else who, task=t[2], stats=stats)
    voice = key if key in SCENE_RESULT else "default"
    out = list(lines) + [""]
    op = SCENE_OPEN.get(key)
    if op: out.append(rng.choice(op))
    res = rng.choice(SCENE_RESULT[voice][band]).format(task=t[2], task_ing=ing(t[2]))
    out.append(res)
    if c: out += ["", rng.choice(CRIT[c])]
    if key == "fail_forward":
        if band == "Fail":
            cost = rng.choice(COSTS).format(obj=rng.choice(OBJECTS), threat=rng.choice(THREATS))
            out += ["", rng.choice(FORWARD).format(cost=cost)]
        elif band == "Uncertain":
            out += ["", "**Uncertain (7–12):** the IPRPS band already leans forward: you get what you wanted, and the Session Master adds a cost or complication."]
        else:
            out += ["", "No cost this time: a success is a success. Fail forward only changes what a failure does."]
    elif band == "Fail" and key in ("three_act", "heist", "mystery") and rng.random() < 0.6:
        cost = rng.choice(COSTS).format(obj=rng.choice(OBJECTS), threat=rng.choice(THREATS))
        out += ["", rng.choice(FORWARD).format(cost=cost)]
    if key == "noir": out += ["", "*(Noir voice: first person, hard similes, nobody fully innocent.)*"]
    if key == "gothic": out += ["", "*(Gothic voice: sound and smell before sight, dread over shock.)*"]
    return q, "\n".join(out)

SCENE_STYLES = ["gothic", "noir", "fail_forward", "heist", "mystery", "kisho", "hero", "three_act"]

# ------------------------------------------------------------------ choose examples
CHOOSE = [
 ("I have one four-hour session and five players who've never played. Which storytelling structure should I use?", "three_act",
  "it gives a clear beginning, middle and end inside one evening, and the turning points tell you when to move on"),
 ("My group loves planning and arguing over maps. What structure fits a session where they rob a noble's vault?", "heist",
  "planners get their planning scene, every specialist gets a moment, and the complication rewards improvising"),
 ("I want a quiet festival session with no fighting at all. Is there a structure for that?", "kisho",
  "it needs no conflict: the twist changes the meaning of what came before instead of starting a fight"),
 ("My players keep missing the one clue the whole adventure depends on. How do I fix that?", "three_clue",
  "three clues per conclusion means a missed or misread clue no longer stops the story"),
 ("The players wandered somewhere I didn't prepare. What can I build in five minutes?", "five_room",
  "five quick scenes (guardian, puzzle, setback, climax, reward) cover a full adventure and are easy to improvise"),
 ("I'm starting a long campaign around one character who doesn't want to be a hero. Which structure?", "hero",
  "its Refusal of the Call and Return with the Elixir are built for a reluctant hero who changes over many sessions"),
 ("I run short weekly episodes, about two hours each. What keeps each one satisfying?", "circle",
  "one circle fits one episode, and step 6, the price, gives every short session a real turn"),
 ("The villains in my sandbox feel static. How do I make them act when the players aren't looking?", "clocks",
  "each threat advances visibly when ignored, so the world moves and the players' choices matter"),
 ("My group stalls every time someone fails a roll. What technique helps?", "fail_forward",
  "every failure still moves the story through a cost or complication, so a bad roll never stops play"),
 ("I want a smoky city investigation with a corrupt watch captain and a client who lies. What style?", "noir",
  "its beats (everyone lies, the betrayal, the costly truth) match corrupt cities and clients with secrets"),
 ("We're playing a one-shot in a cursed manor during a storm. How should I pace it?", "gothic",
  "it builds dread from small wrong things to a revelation, which suits an isolated, haunted place"),
 ("My players love taking notes and naming suspects. What structure should the next adventure use?", "mystery",
  "a whodunit gives note-takers suspects, clues and a fair reveal they can solve themselves"),
 ("What's the best structure for a convention game with strangers and a hard time limit?", "three_act",
  "strangers need clear goals, and three acts with timed turning points keep a convention slot on schedule"),
 ("A player wants their character's story to be about going home changed. Which structure?", "hero",
  "the journey ends with the Return, and the Elixir is the change they bring home"),
 ("I need a side quest for tonight that fits between two big story sessions.", "five_room",
  "it is short, self-contained, and the twist in Room 5 can hint at the next big session"),
 ("How do I make an IPRPS horror game scary without killing the party in the first hour?", "gothic",
  "gothic horror holds the monster back and builds dread from signs, so the threat is felt long before it fights"),
 ("We want a downtime session about the party's hometown, gentle and a little surprising.", "kisho",
  "its twist brings surprise without violence, and the reconciliation ties the hometown threads together"),
 ("I'm planning a mystery but worried it'll fall apart. What should I prepare?", "three_clue",
  "prepare three clues for every conclusion, behind different skills, plus one clue that can come to the players"),
 ("The party is in a city with three gangs fighting. How do I track what the gangs do between sessions?", "clocks",
  "give each gang its own front and clock; fill segments as time passes and show their effects in the streets"),
 ("A heist went badly because one Stealth roll failed and everyone got bored. What should I have done?", "fail_forward",
  "the failed Stealth roll should have raised an alarm, cost time or split the crew, not ended the heist"),
 ("I want a story about smugglers where nobody is a clean hero. What tone?", "noir",
  "noir is built on compromise: every NPC hides something, and the hero's choices cost them too"),
 ("Our group plays one evening a week and I want each night to feel like a full episode with a turn in the middle.", "circle",
  "the circle's halfway point (Find) and its price (Take) give each night a turn and a consequence"),
 ("My players are planners, but I want a betrayal they don't see coming. Which structure?", "heist",
  "the heist's Twist beat is built for it, and the crew's own plan sets up the surprise"),
 ("I need a structure for a murder at a magic academy.", "mystery",
  "suspects among teachers and students, clues behind Lore and Investigation checks, and a fair reveal"),
]

def gen_choose(rng, i):
    q, key, why = CHOOSE[i]
    s = STYLES[key]
    alt = rng.choice([k for k in ORDER if k != key])
    lines = [f"Use **{s['name']}**: {why}.", "", f"**The {'beats' if s['kind'] != 'structure' else 'parts'}:** " + "; ".join(b.split(" (")[0] for b in s["beats"]) + ".",
             "", f"**At the table:** {s['tip']}"]
    if rng.random() < 0.6:
        lines += ["", f"If it doesn't fit your group, {STYLES[alt]['name']} is another option: best for {STYLES[alt]['best']}."]
    return q, "\n".join(lines)

# ------------------------------------------------------------------ plain voice (no style named)
PLAIN_Q = ["Describe {place} for my players.", "Give me an NPC for {place}.", "What's happening in {place} tonight?",
           "My {who} wants to {task}. {stats}. What happens?", "Give me a plot hook involving {obj}.",
           "The party arrives at {place}. What do they see?"]
def gen_plain(rng, variant):
    I = ingredients(rng); kind = variant % len(PLAIN_Q); a = I["n1"]
    if kind == 3:
        t = rng.choice(TASKS); stats, lines, band, c = check_block(rng, t)
        q = PLAIN_Q[kind].format(who=rng.choice(WHO).replace("my ", "").replace("our ", "").replace("the ", ""), task=t[2], stats=stats)
        res = {"Success": f"You {t[2]}.", "Uncertain": f"It could go either way: you {t[2]}, but the Session Master adds a complication or a cost.",
               "Fail": f"You don't manage to {t[2]} this time."}[band]
        return q, "\n".join(lines + ["", res])
    q = PLAIN_Q[kind].format(place=I["place"], obj=I["obj"])
    if kind == 0:
        ans = (f"**{cap(I['place'])}.** {cap(I['feel'])}. {npc_s(a)}, watches newcomers from a doorway. "
               f"Ask about {I['obj']} and people go quiet; the name they won't say is tied to {I['threat']}.")
    elif kind == 1:
        ans = (f"**{a[0]}**, {a[1]} {a[2]}.\n\n- **Wants:** to {I['goal']}, without anyone knowing it was them.\n"
               f"- **Fears:** {I['threat']}.\n- **Carries:** {I['obj']}.\n- **At the table:** polite, quick to change the subject, "
               f"and helpful if the party shows respect (a Good reaction or better).")
    elif kind == 2:
        ans = (f"Tonight in {I['place']}: {I['feel']}. {npc_s(a)}, is hiring help quietly, and {I['threat']} "
               f"has people asking about {I['obj']}. Anyone who asks the wrong question is followed home.")
    elif kind == 4:
        ans = (f"**Hook:** {npc_s(a)}, offers the party good silver to find {I['obj']}, last seen in {I['place']}. "
               f"The catch: {I['threat']} wants it too, and {a[0]} hasn't said why it matters.")
    else:
        ans = (f"{cap(I['feel'])}. Three things stand out: {npc_s(a)}, arguing with a guard; a notice about {I['obj']}; "
               f"and a door marked with the sign of {I['threat']}.")
    return q, ans

# ------------------------------------------------------------------ build
def ex(q, a): return {"messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": q}, {"role": "assistant", "content": a}]}

def generate(seed=5151):
    rng = random.Random(seed)
    rows, seen = [], set()
    def add(cat, style_key, q, a):
        if q in seen: return False
        seen.add(q); rows.append((cat, style_key, ex(q, a))); return True
    for key in ORDER:
        n = 0
        for v in range(5): add("explain", key, *gen_explain(rng, key, v)); n += 1
        target_apply = 22
        v = 0
        while sum(1 for r in rows if r[1] == key and r[0] == "outline") < target_apply:
            add("outline", key, *gen_apply(rng, key, v)); v += 1
        if key in SCENE_STYLES:
            v = 0
            while sum(1 for r in rows if r[1] == key and r[0] == "scene") < (10 if key in ("gothic", "noir", "fail_forward") else 6):
                add("scene", key, *gen_scene(rng, key, v)); v += 1
    for i in range(len(CHOOSE)): add("choose", "", *gen_choose(rng, i))
    v = 0
    while sum(1 for r in rows if r[0] == "plain") < 48:
        add("plain", "", *gen_plain(rng, v)); v += 1
    return rows

def main(out):
    rows = generate()
    rng = random.Random(77)
    os.makedirs(out, exist_ok=True)
    by = {}
    for r in rows: by.setdefault((r[0], r[1]), []).append(r)
    train, ev = [], []
    for k, rs in by.items():
        rng.shuffle(rs); n_ev = max(1, round(len(rs) * 0.1)) if len(rs) >= 5 else 0
        ev += rs[:n_ev]; train += rs[n_ev:]
    rng.shuffle(train); rng.shuffle(ev)
    for name, rs in (("iprps_story_train.jsonl", train), ("iprps_story_eval.jsonl", ev)):
        with open(os.path.join(out, name), "w", encoding="utf-8") as f:
            for _, _, e in rs: f.write(json.dumps(e, ensure_ascii=False) + "\n")
    with open(os.path.join(out, "story_manifest.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["split", "type", "style", "count"])
        for split, rs in (("train", train), ("eval", ev)):
            cnt = {}
            for c, s, _ in rs: cnt[(c, s)] = cnt.get((c, s), 0) + 1
            for (c, s), n in sorted(cnt.items()): w.writerow([split, c, STYLES[s]["name"] if s else "(none)", n])
    return train, ev

if __name__ == "__main__":
    tr, ev = main(sys.argv[1] if len(sys.argv) > 1 else "out_story")
    print(len(tr), "train,", len(ev), "eval")
