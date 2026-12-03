# Talking characters: the engine, and how to add one

The characters of Ember Vaults (Brannoc, Lydia) talk without a language model: each is a Datalog
program run beside the game. This file is the map of that engine and the **checklist for adding
or changing a character**. Follow it step by step; every generated file has a command that makes
it, and a stale one fails silently (the character just answers worse).

What is shared between characters (and what to abstract when a companion, class or mood is
added) is in [EXTENDING.md](EXTENDING.md).

Standing rules for any agent working here:

- Run the talk with `PDL_LLM=off` (the language model is parked in `llm/`; do not wire it back).
- One memory-heavy job at a time (a trainer, a full test suite, a stress round's players); never
  the full suite under `PDL_TORCH=numpy`.
- The shared files (`talk_core.lp`, `talk_qa.lp`, `talk_know.lp`, `talk_discourse.lp`,
  `talk_mem.lp`, `talk_words.lp`, the lexicons) are every character's - nothing of one character
  belongs in them (a character's ware, place or topic is its own data: step 3): after changing one, run every character's
  tests (step 10), not only the one you were working on.
- Ember Vaults is for adults: plain words about death are fine; no gore, nothing extreme.

## 1. The engine

### Files of a character

`NAME.lp` includes the shared core, then its own generated parts. Brannoc's header
([brannoc.lp](brannoc.lp)) and Lydia's ([lydia.lp](lydia.lp)) are the two examples.

| Part | Shared (all characters) | The character's own | Made by |
|---|---|---|---|
| Core model: words, senses, mending, intent, abduction, state, moves, templates | `talk_core.lp` (+ `talk_lexicon*.lp`, `talk_vocab.lp`, `talk_corpus*.lp`, `talk_english.lp`, `talk_common.lp`) | `NAME.lp`: persona, `lex/2` topics, `knows/2`, `char_tpl/4`, `ex/3` examples, prices, scene hooks | hand |
| Shared word lists: stop words (`stop_w/2`), the vaults' words never mended (`world_w/1`), aspect words (`aspect_w/1`), trade words (`trade_talk_w/1`) | `talk_words.lp` (the Python tools parse it: `bench/talk_lib.py`) | | hand |
| Intent reader (softmax over intents, on the engine's own features `lfeat/2`) | `talk_weights.lp` (`gb/2`, `gw/3`) | `NAME_weights.lp` (`cb/2`, `cw/3`) | `bench/talk_intents_char.py` |
| Case memory (retrieval as cosine attention) | `talk_mem.lp` | `NAME_memory.lp` (`pvec/3`, `key/3`, `gtopic/2`, `gprev/2`, `gtrust/2`, `greply/3`, `grate/3`, `gword/2`) | `bench/talk_mem_train.py` |
| Scene gating of memory groups, groups dropped, groups that give way to the records | rules: `talk_mem.lp`, `talk_know.lp` | `NAME_mem_scene.lp` (`gscene/2`, `gdrop/1`, `gdefer/1`) | `bench/talk_mem_scene.py NAME` |
| Rule answers to parsed questions (where, who lives on level N, compare, yes/no) | `talk_qa.lp` | `NAME_world.lp` (`f/1` facts, `name/3`, `plural/1`, `says/2`) | hand |
| Discourse: register, pronouns, "you said ..." | `talk_discourse.lp` | | |
| Knowledge: the world as records, what the character knows of it | `talk_know.lp`, `world_kb.lp` | `NAME_kb.lp` | `bench/talk_kb.py` from `kb/world.json`, `kb/NAME.json` |
| Attitude to the player: what a line does to it (events), how the level colours the talk (trust, prices, face, opener, jabs) | `talk_attitude.lp` | in `NAME.lp`: `att_dislike/2`, `att_like/2`, `att_opener/3`, `att_jab/2`, `insult_line/3`, `flattery_line/2` | hand |
| Distilled extras (optional) | `talk_corpus_distilled.lp`, `talk_lexicon_distilled.lp` | `NAME_distilled.lp` | `bench/talk_distill.py` |

A character's quests are rules of its own, by hand, beside the rest (Brannoc: `brannoc_quest.lp` -
the kobold gang and Corwin's body, and his life down here): they read the game's facts (`gfact/2`:
`stolen`, `q_kobolds`, `q_reward`, `has`, `gang`, `q_corwin`), answer at rank 0 with their own words
(`bt/3`, `{slots}`), carry their own state (`bq/3`, in the view's carry list) and tell the game what
happened (`quest_move/2`, read by vaults.view as `brannoc:deal/3` is). Tested in
`tests/test_vaults_brannoc_quest.py`; played with the game side simulated, as in that test's `Game`.

### One turn

The page gives the character's program `heard/1` (the line typed), `pc/5` (class, hit points,
max, gold, level), `gfact/2` (game facts: deepest level, kills, the ember, an ally ...),
`pheard/2` (what the player heard from the other characters), `chat_seed/1`, and for a
character with scenes `scene/1`. Then:

1. **Words** (`talk_core.lp`): lower case, clauses, tokens (`tok/2`; hyphens joined, apostrophes
   kept: "wasn't" is one word), one-letter typo mending to a known word (never to a word in
   `talk_english.lp`; never a known one - a lexicon's, `talk_vocab.lp`'s or `talk_words.lp`'s
   `world_w`), two- and three-word phrases (`words/3,4`). The trainers cut lines with
   `bench/talk_lib.py`'s `tokens()`, which mirrors `tok/2`: change both together, then retrain.
2. **Intent**: the reader scores each intent from `lfeat/2` with the character's weights
   (`cw` when fine-tuned); a pending offer tilts it.
3. **Discourse** (`talk_discourse.lp`, `talk_qa.lp`): pronouns resolved to the latest thing that
   fits by gender and number (`plural/1` matters for "they"), the player's own last subject
   first; back-references give `refers_to/1`.
4. **Candidates** `cand(Rank, Move)`; the lowest rank wins:
   - 1 `kb(...)` (`talk_know.lp`): source, seen, when, order, why, more, correct/confirm a
     misquote, locked, tell, gambit - only from a *solid* record (said in the last turns, or
     two words shared with the line); two records with different answers: no move.
   - 2 `mem(G)` (`talk_mem.lp`): the line as a vector (words, character trigrams, the topic
     just talked of) against each group's prototype; boosts for the referent and shared words;
     only when sure (`mem_sure`) and not about another named thing (`mem_off_topic`). The memory
     also gives way (core rules, every character) to a goodbye, a name told, a group listed in
     `gdefer/1`, and a plain question of a thing the records answer with no aspect word in it
     (`aspect_w/1`: where, why, who, many, think ...) unless the group is a follow-up.
   - 3-6 trade (quote, counter, sold ...), with abduction of what was meant but not said.
   - 4 `answer(F)` (`talk_qa.lp`): a parsed question answered from facts and rules.
   - 6-7 `tell(T)`, `personal`, `puzzled`: fallbacks.
5. **Words out**: the move's template, the memory group's reply or the record's telling, a
   variant not said lately.
6. **Attitude** (`talk_attitude.lp`): the line's `att_event(Reason, Delta)` - an insult,
   thanks, sympathy, the character's own `att_dislike`/`att_like`, a purchase, an insulting
   offer, the third failed line in a row, a line pushed a third time, his question (`asks/0`)
   answered or ignored, a game count it cares about (`att_game/2`) - summed by the character
   itself into its carried attitude `att(Seed, Level, H)` (below, "On the page").
7. **State** carried to the next turn: mood, trust, focus, offer, told, `said_rec/3` (records
   said), `qud/2`, `pclaim/3`.

### On the page

[vaults.view](vaults.view) hosts each character as a program beside the game, named after it
(`:- program(NAME, 'NAME.lp', mind, [heard, pc])` near the top; `mind` is the one carry list,
`:- carries(mind, [...])`, which bench/talk_chat.py reads too), and a member of the cast
(`:- cast(npc, [brannoc, lydia])`: a rule written once with `npc:p(W, Args)` is one rule per
character - pdl/view.py). Through the cast it reads every character the same way, in the
section "talking (to Brannoc, to Lydia)": `talker/3`, `t_opener`, `t_reply`, `t_move`, `t_lex`,
`t_lore`, `t_told`, `t_locked`, `t_face`, `t_heard`, `t_asks`, and gives it its inputs
(`npc:heard`, `npc:pc`, `npc:met`, `npc:chat_seed`, `npc:gfact`, `npc:pheard`, `run(W, 1, 0)`);
Lydia alone also gets `'lydia:scene'` and her thanks and orders. The page keeps the journal of what each character told you, padlocks lore
still locked, shows the portrait by mood (`slide_file/2`, `slide_geom/6`).

Not every one you can talk to is a character of this engine: the creatures the wizard summons (the
Summon spell, EXTENDING.md "Companions") say little, and answer from a small table in the view
(vaults.view "the summoned": `s_cue/3` over the line typed, `s_line/4`), in the same talk panel - a
`talker/3` row each, no program, no training. Use that for anyone who only grunts.

Each character keeps its own **attitude** to you, carried in its program as trust and mood are
(`talk_attitude.lp`): `att(Seed, Level, H)` - the level 1 enemy, 2 despises you, 3 slight dislike,
4 neutral (or `att_start/1`), 5 likes you, 6 friendship, 7 best friend (8 romantic: saved for
later), H from -1 to 1, how smoothly things go, and the game it belongs to (the game's seed: a new
game, a stranger again). A line's events and the growth of the game counts it cares about
(`att_game/2` over `gfact/2`: Lydia, fights won beside you) are summed into H (gains less the higher
the level, losses in full): past 1 a level up, past -1 a level down, the new level starting 0.2 up
or -0.3 down. The page only reads it (section "the attitude": `att1/3`, `att_shift1/3` of this
game's seed) and shows it: the level beside the name, and the curve drawn on the
portrait as a running curve (the slide styles `wave`, `wave_level`, `wave_shift` in `view.js`: a
sine when it goes well, a sawtooth and a jitter when it goes badly, beating with the music's
heartbeat; a throb, warm or red, when the level changes), and given to the music
(`music_level(talk, 1)`, `music_level(harmony, V)`; sounds `attitude_up`, `attitude_down`). A
line that asks you something (`t_asks/1`) shows its question in its own colour (span style
`ask`): answer it, or he minds. At level 1 the game makes them a foe (`'game:hostile'(Who)`,
vaults.lp) and the talk closes.

### Oaths (talk_swear.lp)

A character may swear: its lexicon file (Brannoc's [brannoc_swear.lp](brannoc_swear.lp), included
by `brannoc.lp`) includes `talk_swear.lp` and gives `swear(Id, Text, Kind, Level, Direct, Note)` -
authentic 17th-19th-century oaths, exclamations and insults with their source (Grose's 1811
dictionary, the plays and novels), kind `excl` / `oath` / `person` / `person_adj` / `thing`, level
0 (warm: "by thunder", "you old rogue") to 3 (mean: "you beslubbering lickspittle"), `yes` when
aimed at the player - and `swear_excluded(Id, Why)` for the authentic ones never said (they aim at a
group). `talk_core.lp`'s `reply/1` passes the finished reply (`plain_reply/1`) through
`swear_out/2`: unchanged for a character with no lexicon. Where an oath goes, by the reply's words:
before it ("Zounds! ..."), closing a statement ("..., confound it."), in place of ", friend" or after
the last sentence ("you scurvy knave", likelier when the sentence speaks to the player), before a
noun of the character's after "the" ("the blasted kobolds": `swear_noun/1`). Never in a trade
move but before it (prices, wares), never in a quotation or before a name, never in a reply that
already swears (`rebuke`, `flatter`, an oath of the lexicon or a `swear_marker/1` word in it), nor in
one with a sombre word of the character's (`swear_hush/1`: Brannoc's dead brother).
Deterministic per line (seed, turn); none said in the last ten turns again (`swore/2`, in the
carry list).

The two dials, in the lexicon file:

- `swear_density(P)` - per cent of replies with an oath at the neutral attitude (Brannoc: 30). The
  attitude scales it (`swear_level_density(Level, Pct)`, default 200/160/130/100/100/110/120 % for
  levels 1-7: cross swears most, glad a little more than neutral).
- `swear_insult(I)` - the meanest level said at the neutral attitude (Brannoc: 1). The attitude
  moves the ceiling (`swear_level_shift(Level, S)`, default +2/+2/+1/0/-1/-1/-2): glad, level 0
  only; cross, the floor rises with it (no terms of affection to an enemy) and the oaths aimed at
  the player come in. The top of the window is said 60 % of the time.

`bench/talk_swear_sample.py` talks a script at several attitudes and prints each reply with what
was put in (`--density`, `--insult`, `--levels`, `--seeds`, `--count`); `tests/test_talk_swear.py`
checks it. Speed: the module reads the reply by its words and cuts it with `string_concat`; never
`sub_string` with only the text bound (this engine then lists every substring: seconds a line).

## 2. Adding a character: the checklist

Do the steps in order; each ends with what to check. `NAME` is the character's id (lower case,
the program's name in the view). Data written by agents goes under `bench/`; generated `.lp`
under `examples/games/`.

### Step 1 - Lore and spec

- [ ] Write the character's section of `vaults_lore.md`: story, what they want, voice (sentence
      length, register), what they never say, what they keep secret until trusted.
- [ ] Write the header comment of `NAME.lp` from it (see `lydia.lp`): who, where in the game,
      the inputs the page gives (scenes, if any), whether they trade.

Check: an agent who reads only the header and the lore section could roleplay them.

### Step 2 - Knowledge (records)

- [ ] Add to `kb/world.json` any events or facts the character brings that are not there
      (ids, `about` with the main thing first, `aspect`, `when`, `before`/`after`, `because`,
      `unknown`, claims with their claimant). Format: [kb/README.md](kb/README.md).
- [ ] Write `kb/NAME.json` (roleplay agents, in parts, are fine): `knows` (per record: `how` -
      seen, told, found, heard, own; `needs` - trust, a story first, a game fact; three `tell`
      variants in their voice), `phrases` for every move, `agenda`, `reactions`, `classes`.
      Parts written by agents to `bench/talk_kb_work/NAME_knows_*.json` and
      `NAME_extras.json` are joined with `python bench/talk_kb.py assemble NAME`.
- [ ] `python bench/talk_kb.py --check` (ids, references, fields), then `python bench/talk_kb.py`
      (writes `world_kb.lp` and every `CHAR_kb.lp`).

Check: `--check` clean; the counts it prints include NAME.

### Step 3 - The character file

- [ ] `NAME.lp`: the includes (copy the block of `lydia.lp`; leave out what the character does
      not have yet - a missing include is an error), `lex/2` topics for every thing they talk
      about (`lex(word, topic(T))`), `knows/2` (a line per topic), `lore/1`, `char_tpl/4` (their
      own wording of the core's moves), `ex/3` example lines, persona and prices if they trade,
      scene hooks (`gfact(scene, S) :- scene(S)` as Lydia's).
- [ ] What the core takes from the character, not from itself (leave out what does not apply):
      `heal_ware(X)` - a ware that heals, offered unasked to the hurt (Brannoc: `potion`);
      `one_ware(X)` - a ware one is enough of, offered singly for a purse (Brannoc: `torch`);
      `ambient_topic(T)` - a topic always about, whose memory groups are not set back when the
      line points elsewhere (Brannoc: `shop`); `loose_said(W)` - a word of its replies that names
      one of its topics only loosely (Lydia: `shop`); `voice/3` for the rule answers' shrugs (its
      `personal` voice defaults to its one-part `char_tpl(personal, ...)` lines: do not repeat them).
      A character with no `ware/1` does not trade: the core answers trade talk (`trade_talk_w/1`)
      with its `wares` move and words of refusal (`no_trade_tpl/4`); write `char_tpl(wares|no_stock|
      no_buying|no_offer|not_for_sale, ...)` only to say it in its own voice (as Lydia does).
- [ ] `NAME_world.lp`: the facts the rule answers read (`f/1`, `name/3`, `plural/1`, `says/2`),
      `here_is(P)` (where it stands) and `here_w(W)` for a word that names that place
      (Brannoc: `here_w(shop)`; "here" and "place" are the core's).
      Every plural thing must be `plural/1` (or `kent_plural` in the records), or "they" cannot
      point to it.
- [ ] New words (names, places, monsters) must be in a lexicon, a record's names, or (a word of the
      vaults any character may hear) `talk_words.lp`'s `world_w/1`; then
      `python bench/talk_english.py` so real English words are not "mended" into others (it
      reads every program that includes `talk_core.lp`, and that program's parts; it writes the
      shared `talk_english.lp`, so run every character's talk tests after). Lydia's first round
      respelled "ghouls" and "skeletons": this step.

- [ ] The attitude (`talk_attitude.lp`): in `NAME.lp`, what they mind
      (`att_dislike(Name, Weight) :- ...`, by intent, topic or word; weights 0.08 to 0.4) and
      value (`att_like(Name, Weight) :- ...`, 0.04 to 0.1), their openers by level
      (`att_opener(Level, I, Text)`, levels 2, 3, 5, 6, 7; not over a scene's own opener) and the
      jabs they make when they despise you (`att_jab(I, Text)`), and how they answer insults -
      `insult_line(Stage, I, Text)`, eight or more for each of `first` (a warning), `again`
      (anger) and `last` (the end of patience), in their own way (Brannoc swears, Lydia threatens);
      add `insulted - insulted1` to the program's carry list in the view. And how they see through
      flattery (`flattery_line(I, Text)`, eight or more: the fourth compliment, thanks or sympathy
      in ten lines; `pleased - pleased1` in the carry list). See the end of `brannoc.lp` and
      `lydia.lp`; `tests/test_talk_attitude.py` shows how to test them.

Check: `PDL_LLM=off python bench/talk_chat.py --file NAME.lp --say "hello" "who are you?"` runs
and answers in character. A character with scenes is talked to as the page would: `--scene ally`
(also marks the talk as opened, so no greeting is glued onto the first answer), `--fact met=NAME`
and other game facts (`--fact depth=2`, `--fact hp_low=yes`), `--trust N`.

### Step 4 - Intent reader (weights)

- [ ] Labelled lines `bench/talk_NAME/*.jsonl`, `{"text", "intent"}` - what players say to this
      character, with the core's intents (see `talk_corpus.lp` for the list).
- [ ] `PDL_LLM=off python bench/talk_intents_char.py NAME bench/talk_NAME` (writes
      `NAME_weights.lp`; holds out a sixth of the character's lines and prints the accuracy).
- [ ] Include `NAME_weights.lp` in `NAME.lp` (in place of `talk_weights.lp`).

Re-run whenever `bench/talk_NAME/`, the character's `ex/3`, or the shared lexicon or features
change. Brannoc's reader is made by `bench/talk_intents_train.py` (it also rewrites the general
`talk_weights.lp` and `talk_vocab.lp` - do not run it for another character; `talk_vocab.lp` leaves
out only the words every character's shared lexicon has, so one only Brannoc's lexicon knows is still
known to the others).

### Step 5 - Case memory

- [ ] Groups `bench/talk_memory_NAME/*.jsonl` (Brannoc's: `bench/talk_memory/`), one per line:
      `{"group", "topic", "prev", "trust", "lines", "replies"}` (+ `"scene"` for a scened
      character). Lines: many ways players say one thing; replies: two or three, in voice,
      true to the records. Group ids carry a prefix per batch (`s8a_`, `lt_` ...).
- [ ] Batches written by several agents at once repeat each other's lines: run
      `python bench/talk_mem_dedupe.py NAME` (read-only, it lists what it would drop) and then
      with `--write`. It keeps a line in one group per `prev`, in the first file (the folder's
      `order.txt` first, then by name; `pool_*.jsonl` left out) and leaves a secret's
      guarded/trusted twins (groups with exactly the same lines) as they are. (Brannoc's folder
      was never deduplicated: it lists some 700 lines; do not `--write` it without a replay.)
- [ ] Train (one job, nothing else heavy running):
      `PDL_LLM=off python bench/talk_mem_train.py bench/talk_memory_NAME --char NAME --words-only --drop 0 --dims 32 --epochs 30`
      (writes `NAME_memory.lp` and the held-out lines `bench/talk_mem_heldout_NAME.jsonl`;
      prints right group / right topic on them). Brannoc's: `bench/talk_memory --char brannoc`.
      A group's words (`gword/2`) leave out `talk_words.lp`'s `stop_w/2`: retrain every memory
      after changing that list.
- [ ] Scened character, or one with `drop_*.txt` / `defer_*.txt` in its memory folder:
      `python bench/talk_mem_scene.py NAME` (writes `NAME_mem_scene.lp`; include it in `NAME.lp`)
      after every change to the groups, `scene_*.txt`, `drop_*.txt` or `defer_*.txt`.
- [ ] Where the memory gives way. A sure memory group answers *before* the records, so a lore
      question it catches is told without a source, the journal on the page misses it, and "who
      told you?" / "when?" have nothing to follow. The core already sends to the records a plain
      question of a thing with no aspect word (`aspect_w/1`), and any group listed in the memory
      folder's `defer_*.txt` (groups that only restate a record); and to the rules a goodbye (the
      page closes the talk on the rules' `farewell` move only), the player's name told or asked
      (the rules remember it, a group cannot), and "ok bye" / "cool thanks" (`k_idle`: farewell,
      welcome before the agenda). Add `mem_off_topic` clauses in `NAME.lp` only for what is the
      character's own.
- [ ] Link memory classes to the records their replies state (agents write
      `bench/talk_kb_work/cls_rec_*.jsonl`; `assemble NAME` and the compile of step 2 again), so
      a memory answer counts as a record said; then `python bench/talk_kb.py drift NAME` (years
      in replies the records do not have) must report 0.
- [ ] Optional, for freshness: answer pools (`bench/talk_pools.py split|select NAME ...`,
      `bench/talk_pools/NAME/`; the pool is written to the memory folder as `pool_NAME.jsonl`).

Re-train after **any** edit to the groups. A group edited but not retrained does nothing.

### Step 6 - The page

In [vaults.view](vaults.view):

- [ ] `:- program(NAME, 'NAME.lp', mind, [heard, pc]).` beside Brannoc's and Lydia's (the program
      named after the character; `mind` the shared carry list - a predicate the character must
      remember between lines goes into `:- carries(mind, [...])`, once, for all).
- [ ] NAME in the cast: `:- cast(npc, [brannoc, lydia, NAME]).` - every reader (`t_*`, `att_now`,
      `att_shift`, `t_asks`, `t_heard`) and every input (`npc:heard`, `npc:pc`, `npc:met`,
      `npc:chat_seed`, `npc:gfact`, `npc:pheard`, `run`, `respond_later`) then covers it.
- [ ] `talker(NAME, "Name", "Escape: ...")`, `npc_glyph(NAME, Glyph)` (its figure on the map) and
      `npc_plate(NAME, Plate)` (its plate when it turns foe). tests/test_view.py checks every cast
      member has a program and a talker row.
- [ ] Only what is the character's own, by name: a scene input (`'NAME:scene'`) if scened, a
      `held_back(NAME)` if its opener must wait for something.
- [ ] Where they stand and when T talks to them (`game:shown_npc/3` in `vaults.lp`, `next_to`).
- [ ] Portraits: `slide_NAME.png` and `_calm`, `_glad`, `_cross` (`imagegen.py`,
      `vaults_slides.py`), `slide_file/2` and `slide_geom/6` lines.
- [ ] Its figure on the map (`monsters/GLYPH.view`: rest, `_coil`, `_strike`, `_step`), its look
      and its moves (`npc_move`): follow [ART.md](ART.md).
- [ ] Sound or music, if they have a theme (`pdl/web/static/sound.js`, `music/1` in the view).
- [ ] The attitude: nothing on the page beyond the cast (the view reads `npc:att1` and
      `npc:att_shift1` for every member). A start other than neutral: `att_start(L)` in `NAME.lp`. Game counts the character warms or cools to: a game
      fact the page passes (`gfact_now/2`) and `att_game(Key, PerOne)` in `NAME.lp` (Lydia:
      `fights_won`, vaults.lp's `ally_wins(lydia, N)`). Level 1 makes the game treat them as a foe
      (`'game:hostile'(NAME)`, vaults.lp).

- [ ] A program beside keeps the facts it was last given when the view gives none: an input
      that must turn false (Lydia's thanks) is passed as a value - `'lydia:thanks'(yes)` /
      `'lydia:thanks'(no)` - never as a 0-arity fact that is simply no longer given.
- [ ] A talk the character opens itself (Lydia's thanks, the goodbye): give the program an input
      while the character is on the level (`'lydia:scene'`), so it is built before the talk opens
      and the opener shows at once; and read the opener only once the program has seen the inputs
      it depends on (`lyd_behind` in the view).

Check: open the game (`PDL_LLM=off pdl web`, then games/vaults), walk up, press T, talk; Escape closes.

### Step 7 - Tests

- [ ] A test file `tests/test_vaults_NAME.py` (see `tests/test_vaults_lydia.py`): the program
      loads, greets, answers its core questions, keeps its secrets until trusted, the page opens
      and closes the talk.
- [ ] Add probe conversations to `bench/talk_probe.py` (`PROBES[NAME]`): sources, seeing, when,
      misquotes, old topics after a digression.

### Step 8 - Stress rounds (where most of the quality comes from)

- [ ] Four agent players, each a persona (lore, personal, partner/trade, chaotic), talk to the
      character with `PDL_LLM=off` and log every break to
      `bench/talk_stress_NAME/roundK/<P>_<persona>.jsonl` with `{"persona", "scene", "trust",
      "context", "said", "reply", "debug", "problem", "category", "should"}`.
- [ ] Converter agents turn the breaks into memory groups (new file under
      `bench/talk_memory_NAME/`, checked against the records), or into rule fixes where the
      rules are at fault (misread intent, wrong pronoun, a word mended wrongly).
- [ ] Step 5 again (retrain), then replay the breaks
      (`PDL_LLM=off python bench/talk_replay.py roundK --char NAME [--changed] [--json]`: a
      record's `scene`, `trust` and `gfact` are given as the page would; the character's
      defaults - player, scene, game facts, how its context lines read - are `PRESETS` in that
      file: add one for NAME) and count what changed and what is now right.
      (`bench/talk_stress_lydia/replay.py roundK` is the old path: `--char lydia --json`.)
- [ ] Repeat while a round still finds many breaks. `bench/talk_loop.workflow.js` runs one
      cycle (convert, retrain, play) with args `{char, from, to, extra}`; add NAME to its
      `CHARS` table (who, files to read, topics, voice, chat options, scenes, tests, players).

### Step 9 - Measure

- [ ] Blind A/B on whole conversations: the same lines played by the old and the new version,
      shuffled, a fresh rater agent who sees neither the key nor the code
      (`bench/talk_kb_ab.py` pattern; the key file kept apart). Keep a change only if it wins.
- [ ] Held-out numbers: intent accuracy (step 4), memory right-group / right-topic (step 5).

### Step 10 - Before calling it done

- [ ] All talk tests, every character:
      `PDL_LLM=off python -m pytest -q tests/test_talk.py tests/test_talk_know.py tests/test_talk_discourse.py tests/test_talk_attitude.py tests/test_vaults_talk.py tests/test_vaults_lydia.py tests/test_vaults_NAME.py`
- [ ] The full suite once, in the background: `PDL_LLM=off python -m pytest -q tests` (no known
      failures).
- [ ] A short section in `docs/notes.md` (what was built, the measured results) and a line in
      `examples/games/README.md`.

## 3. When changing an existing character

| You changed | Run |
|---|---|
| `kb/world.json` or `kb/NAME.json` | `python bench/talk_kb.py --check`, `python bench/talk_kb.py`, `drift NAME` |
| memory groups (`bench/talk_memory*/`) | `talk_mem_dedupe.py NAME` if several agents wrote them, `talk_mem_train.py` (step 5), `talk_mem_scene.py NAME` if it has a `NAME_mem_scene.lp` |
| `scene_*.txt`, `drop_*.txt`, `defer_*.txt` | `talk_mem_scene.py NAME` |
| `talk_words.lp`'s `stop_w/2`, or `tok/2` (with `bench/talk_lib.py`'s `tokens()`) | every character's memory (`talk_mem_train.py`, step 5), and its talk tests |
| `talk_words.lp`'s `world_w/1` | `talk_english.py`; every character's talk tests |
| labelled lines or `ex/3` | `talk_intents_char.py NAME ...` (step 4) |
| a lexicon (new words) | `talk_english.py`; the intent reader (step 4) |
| a shared `talk_*.lp` | every character's talk tests (step 10), a replay of the last stress round of each |
| a character's oaths (`NAME_swear.lp`) or `talk_swear.lp` | `tests/test_talk_swear.py`; read `bench/talk_swear_sample.py` at three attitudes |
| a character's likes, dislikes, openers or jabs | `tests/test_talk_attitude.py`, and a talk in the browser (the curve on the portrait) |
| anything a player sees | the game in the browser, and the talk tests |
