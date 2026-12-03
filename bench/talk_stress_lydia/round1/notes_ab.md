# Round 1, A (lore) and B (personal): what the case memory cannot fix

Memory groups for the rest: `bench/talk_memory_lydia/round1_ab.jsonl` (+ `drop_ab.txt`, `defer_ab.txt`, `scene_ab.txt`).

## The records win where the memory knows better
- A record answers questions it does not fit. Question words: how far -> oshiren_looks (A9), where is it now -> bell_looks (A5),
  how long in the vaults -> vaults_warm (A40), how will you carry it -> bell_cools (A42). Opinions: what do you think of Brannoc /
  the vaults / Hathe -> brannoc_who, vaults_five_levels, hathe_bought_bell (A19, A23, A33, B43). Also what did he tell you ->
  brannoc_keeps_lamp (A18), what did he teach you -> hoyu_old (A14). Memory groups for most of these exist already (lp_home_fu_far,
  lp_bell_where, lp_brannoc_think, lp_vaults_think, lp_hathe_think, lp_hoyu_taught). Rule: a record gives way when the question word
  (where, how far, how long, when, why, how will you, think of) asks for something its kind does not say.
- The same record told again and again: oshiren_looks 4 times in one talk (A12), bell_looks 3 times, bell_in_shrine 3 times in 4 lines
  (A57-59). A record told once should not be told again. Go to a follow-up record, or give way to the memory.
- Lydia claims not to know Lydia's own life: no_idea(shuriken) twice (A15, A54), though hoyu_one_star, hoyu_star_saying and star_fetch
  exist (topic shuriken -> star: the records are not linked to it?); no_idea(family) for the mother (B30); no_idea(treasure) for why
  Hathe wanted the bell (A21). Lydia never says "I do not know" about Lydia's own things: give way to the memory.
  (lp_star_what is not on the defer list until this is fixed.)
- Sources: bell_in_shrine is marked heard, so Lydia calls the history of Lydia's own house "Folk say so. Folk are often wrong"
  (A56, A59). It should be own or seen (Lydia kept the shrine watch). Stacked source templates: "I did not see that. I heard it.
  I did not see it." (A57).
- Trust leaks in the records: "Nothing more on the Long Incense" at trust 1, when nothing was told (A7): no_more must not name a
  gated subject below its trust. ensai_invoked as a first line for "how did you come to serve Lord Ensai" (A60).
- For a who-question the first record should say who: "Who was Lord Hathe?" got hathe_bought_bell with a dangling "it" (A20). Put
  hathe_greedy / hathe_vanished first (lp_hathe_who is deferred to the records).

## Parsing
- who + another verb is not a name question: "who took it", "who betrayed you" -> "Lydia. It will do." (A2, A34). "What was his
  daughter's name" -> the lord's name (A61). "What did they call you at home" -> home records (A11, B15).
- Pronouns go to the last person or thing named, not to the vaults or keep or sword: he = the thief or Hathe (A4), the rival (A48,
  A49), Brannoc (B44); it = the warden (A24-26), the ember (A31), the bell (A45). "Who taught you to fight" got "He taught me to
  wait" with no name (B21).
- An order said of someone else is no order: "Did he ever come back up?" -> follow (A22): add he/she/they/it before the phrase to
  o_void. "Come on, just let me see your face" -> follow (B6): "come on" opening a longer line is an interjection.
- Shop paths catch ordinary words: "how much time" -> price (B20), "do you have any pets" -> wares (B38), "a drink with me at the inn"
  -> no_stock (B24), "sorry, I talk too much" -> haggle (B60), "what did you buy" (past, Lydia) -> no_buying (A17).
- Comparisons "which is better/worse, X or Y", "is X better than Y" describe only one side (A16, A52, A53).
- Compound lines answer the preamble: "We have fought well together. May I ask about thy oath?" -> praise (A27). Answer the question.
- Archaic forms (thou seekest, dost thou, art thou) need normalising (A0).
- Spell mending breaks real words: ball->balm, inn->in, safer->saber, paint->pain, sleep->steep, nightmare->nightmars,
  winter->winters, jokes->jooke, secret's->secret, travelling->traveling. Add them to the known words.

## Sentiment and the personal deflection
- Anything the player shares gets "Good to hear." (cheer) or "Good." (admire): "I miss my dog" (B37), a nightmare (B54), "my mother
  died" -> "That I cannot say" (B10), a favourite food -> praise (B25). Words of loss, fear, missing, dying, nightmares: comfort, not
  cheer. The memory has groups for these now (r1a_player_*).
- The personal deflection (char_tpl personal, "The sword does not ask. Why do you?") fires on harmless questions: how did you get here
  (A10), loneliness (B40), favourite season (B48), how did you sleep (B53), want the ember (A32), are we friends at trust 4 (B57).
  Keep it for gender, body, face and voice words; it also wastes the one "..." pause hint.
- Stray Yes./No. before a wh-question's answer: "No. Look at the room, not at me." for "Why do you wear that mask" (A46, B5).

## Openers and stitching
- First meeting: "That was well done ... You have my thanks" when the player did nothing yet (B0); "I am Lydia ... Lydia." twice (A43).
- A reaction glued before the answer: "Careful. Not every fight is yours." + two answers (B26); ally_hurt "You are hurt." when Lydia is
  the hurt one (B41). The puzzled fallback after a matched line: "... Live long, friend. Say it plainer." (B50).
- Farewell repeats the line given four lines before (B52): a no-repeat window for the farewell lines.
- describe(warden) says "The warden lies on level 5": say "the fifth floor" (A52).

## The player's name, home, pet and fear (the rules)
- "I'm terrified of the dark" stored as the name Terrified (B11): "I'm" + adjective is no name.
- Not stored: "it's me, Pell" (B53, B58), "I'm Kestrel, remember?" (B28, B32), "My name is Elin" answered "You did not say" (B33).
- "What's my name?" falls into Lydia's own name story (crew_named, lydia_kept_name: B3, B32, B35, B58): recall_name should take any
  question about "my name". The same for "what was my dog called" (B39): a pet's name ("His name is Biscuit") is the pet's, not the
  player's; store it apart.
- The player's home: "I'm from Saltmere" (B34) should be kept, and Saltmere noticed (the ship Lydia sailed on came from there);
  "Where did I say I was from?" (B36) should recall it.
- The player's fear: "And what am I afraid of?" (B12) answered with Lydia's own fear line: recall what the player said.
- The player's class, if said in passing (cleric, B8; ranger, B0): note it like the name.

## When the drops are applied
lp_bell_does, lp_hoyu_fu_alive and lp_oath_deadline keep their lines until dropped (dedupe.py does not read drop_*.txt), so the
replacements use other wordings. Once dropped, their lines can move into r1a_bell_rain_really / r1a_bell_what_for,
r1a_hoyu_fu_alive and r1a_oath_hurry_why / r1a_oath_deadline_yn.
