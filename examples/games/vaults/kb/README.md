# The knowledge the characters talk from

> Where this fits in a character, and every step of adding one: [../CHARACTERS.md](../CHARACTERS.md).

Characters do not talk from lines alone: they talk from **records** - what happened, what is true,
who said what - each with an ID, so that "who told you that?", "did you see it?", "was that
before the warden came?" and "you said you saw it" refer to something specific, and are answered
from it. Written by hand or by agents from `../vaults_lore.md`, reviewed, then compiled to facts
(`python bench/talk_kb.py`: `world_kb.lp`, `<character>_kb.lp`).

Two layers:

- **`world.json`** - the world, shared by every character: entities and records. What is true,
  with no voice and no point of view.
- **`<character>.json`** - one character: which records it knows, how it came to know each, what
  it takes for it to tell it, and its own words for it. Two characters may know the same record
  in different ways (Brannoc was told of the bell by Corwin; Lydia by Brannoc).

## world.json

```json
{
  "entities": [
    {"id": "corwin", "kind": "person", "gender": "male", "names": ["corwin"], "say": "Corwin"},
    {"id": "warden", "kind": "monster", "names": ["warden", "guardian"], "say": "the warden"},
    {"id": "kobold", "kind": "monster", "plural": true, "names": ["kobold", "kobolds"], "say": "kobolds"}
  ],
  "records": [
    {"id": "corwin_kept", "kind": "event", "about": ["corwin", "warden", "fifth_level"],
     "aspect": ["fate"], "when": {"years_ago": 12}, "say": "the warden kept Corwin",
     "because": ["corwin_went_for_ember"], "lore": "2. Characters / Corwin Ashby"}
  ]
}
```

**Entity**: `id` (lower case, underscores; a person by name: `corwin`, `wick`, `hathe`, `brannoc`,
`lydia`), `kind` (person, animal, monster, place, thing, group, time), `gender` (male, female;
for persons and animals spoken of as he/she), `plural`, `names` (the words players use for it,
lower case, single words: they are matched in the player's line), `say` (how it is named in a
sentence).

**Record**: one fact, event, claim or belief of the world.

| field | meaning |
|---|---|
| `id` | unique, lower case with underscores, says what it is (`corwin_kept`, `ember_never_cools`) |
| `kind` | `event` (it happened), `fact` (it is so), `claim` (someone said it; true or not - see `claimant`), `legend` (folk say it; unconfirmed) |
| `about` | the entities it concerns, the main one first |
| `aspect` | what question it answers about its first entity: `what` (what it is), `looks`, `where`, `when`, `why` (cause, motive), `how` (manner), `who` (who did it / who it is), `fate` (what became of it), `strength`, `weakness`, `habit` (how it behaves), `origin`, `feeling` (someone's feeling about it), `advice` (what to do about it) - one or more |
| `say` | the record as a short clause, no capital, no full stop, for joining into sentences ("the warden kept Corwin", "Corwin heard a bell on the fifth level") |
| `when` | `{"years_ago": N}` or `{"age": "<text>"}` (e.g. "before the keep fell") when the lore says; else leave out |
| `before`, `after` | ids of records this one is before / after in time, when the lore says |
| `because` | ids of records that explain this one (its cause or motive), when the lore says |
| `claimant` | for `claim`: who made the claim (an entity id) |
| `unknown` | aspects the lore says are not known (e.g. `["why"]` for who made the ember) |
| `lore` | the section of vaults_lore.md it comes from |

Only what the lore supports. Where it leaves something open, say so with `unknown` rather than
inventing it; a `legend` is what folk say and may be wrong.

## <character>.json

```json
{
  "character": "brannoc",
  "self": "brannoc",
  "topics": {"brother": "corwin", "cat": "wick", "lord": "hathe", "self": "brannoc"},
  "knows": [
    {"rec": "corwin_kept", "how": "found", "needs": {},
     "tell": ["The warden kept him. I went down after; I found his lantern on the stairs, and nothing else.", "..."]},
    {"rec": "corwin_heard_bell", "how": "told:corwin", "needs": {"trust": 3},
     "tell": ["Corwin swore he heard a bell down there, under the warden's hall. I put it down to the heat."]}
  ],
  "phrases": {"attribute": ["{who} told me.", "That's {who}'s word, not mine."], "...": []}
}
```

- `self`: the character's own entity; `topics`: its topic words (the case memory's, the lexicon's)
  and the entities they stand for.
- `knows`: the records it knows; `how` it knows: `seen` (it saw it itself), `told:<entity>` (that
  one told it), `found` (it found the signs itself), `heard` (rumour, folk talk), `own` (its own
  life or feeling); `needs`: what it takes for it to tell it - `trust` (at least), `told` (records
  it must have told first), `fact` (a game fact: `depth>=3`, `has:ember`, `met:lydia`); `tell`: its
  own words for the record, several, each able to stand alone as an answer (its voice: see its
  spec in `bench/talk_pools/<character>/spec.md`).
- `phrases`: its words for the moves the planner joins to a record (below), with `{who}`,
  `{what}`, `{when}`, `{a}`, `{b}` filled in.
- `agenda`: what it raises itself when the player gives it nothing to answer ("ok", "hmm", small
  talk): `{"rec": <a record it knows>, "salience": 1-10, "when": ["depth>=3", ...]}` - the most
  salient one whose facts hold and that it has not told yet.
- `reactions`: its first words when the talk opens, keyed on the game:
  `{"id": "back_from_four", "when": ["depth>=4"], "lines": ["...", "..."]}` - the one whose facts
  all hold with the most facts wins; with none, its plain opener.

Game facts (`when`, `needs.fact`): `depth` (the deepest level reached), `slain_<kind>` (how many of
a monster kind slain: `slain_rat`, `slain_warden`), `has:<thing>` (`has:ember`), `met:<character>`,
`ally:<character>`, `hp_low:yes`, `class:<knight|wizard|barbarian>`, `level` (the hero's).

| phrase | when |
|---|---|
| `attribute` | asked who told it: `{who}` told me |
| `seen` | asked if it saw it, and it did |
| `not_seen` | asked if it saw it, and it did not (then how it knows) |
| `found` | it found the signs itself |
| `heard` | it is rumour |
| `unknown` | asked what it does not know: `{what}` (an aspect: why, how, who) |
| `ask_back` | it does not know, and asks what the player thinks |
| `correct` | the player says it said something it did not |
| `before`, `after` | asked about the order of two things |
| `when` | asked when: `{when}` |
| `no_more` | asked for more, and it has told all it knows of it |
| `locked` | asked for something it will not tell yet (trust) |
| `player_claim` | the player tells it something it did not know |
| `agree`, `disagree` | the player says something it knows to be so, or not so |
