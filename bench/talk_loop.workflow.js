export const meta = {
  name: 'talk-loop',
  description: 'One cycle of the talk loop for a character: a stress round\'s breaks become memory groups, the memory is retrained, and fresh players test it',
  phases: [{ title: 'Convert' }, { title: 'Retrain' }, { title: 'Play' }],
}
// One cycle of improving a character's case memory (examples/games/vaults/talk_mem.lp) from what broke:
//   Convert  the breaks of round FROM (the character's stress folder, FROM/*.jsonl) become groups of lines
//            that mean the same thing, with the reply it should have given, checked against its facts
//            (its memory folder, FROM.jsonl); an extra area may be named to fill a known gap
//   Retrain  bench/talk_mem_train.py on its memory folder (and bench/talk_mem_scene.py if it has scenes), the talk tests
//   Play     four fresh players (the character's personas) log what breaks in round TO
// Run with the Workflow tool: scriptPath bench/talk_loop.workflow.js, args {char, from, to, extra, root}
// (char: brannoc, the default, or another in CHARS below - add an entry for a new character).
const ROOT = (args && args.root) || '.'   // (the repository: the session's working directory, else args.root)
const G = ROOT + '/examples/games'
const PY = '~/.venvs/gpu-datalog/bin/python'
const CHAR = (args && args.char) || 'brannoc'
const SAFE = '(plain words, death and danger fine; nothing gory or extreme)'

// per character: who (for the prompts), the files to read, the topics, the voice, the chat command's
// options, whether it has scenes (bench/talk_mem_scene.py), its tests, and its four players
const CHARS = {
  brannoc: {
    name: 'Brannoc Ashby',
    who: `the one-eyed shopkeeper of a dungeon crawl ${SAFE}`,
    read: `${G}/brannoc.lp, ${G}/brannoc_world.lp (the canonical facts), ${G}/brannoc_distilled.lp`,
    topics: 'warden, ember, brother, cat, village, shop, self, player, potion, blade, kobold, ...',
    voice: 'in his voice: dry, wry, warm under it',
    noTrade: 'No trade (buying, prices, haggling, gold): the rules handle it.',
    chat: '',
    scened: false,
    tests: 'tests/test_talk.py',
    from: 'stress6', to: 'stress7',
    about: `Brannoc Ashby, the one-eyed shopkeeper beside the first room of a dungeon crawl ${SAFE} (Ember Vaults). He sells healing potions and finer blades, haggles, and knows the lore of the vaults (five levels under a ruined keep; the ember on the fifth level, guarded by the warden, which kept his brother Corwin; kobolds, rats, spiders, skeletons, ghouls, ogres, wraiths). He also has a life: a cat named Wick, the village of Hollin up the road, a shop that was the keep's old storeroom, and twenty years as a delver until a wraith took his eye.`,
    options: 'Options: --gold N (default 50), --hp N --max N.',
    players: [
      { key: 'A', file: 'A_lore.jsonl', persona: 'a curious lore-seeker and role-player (sometimes thee/thou) asking about the vaults, monsters, the warden, the ember, Lord Hathe and the keep, with follow-ups: why, how, where, which is worst, comparisons, pronouns.' },
      { key: 'B', file: 'B_personal.jsonl', persona: 'a warm, chatty player getting to know Brannoc as a person (his life, feelings, family, Corwin, the cat, the village, his past, opinions), sharing things about themselves and expecting empathy and memory, with small talk and jokes.' },
      { key: 'C', file: 'C_trade.jsonl', persona: 'a customer mixing trade with talk: what the wares do, buying, haggling with and without numbers, changing their mind, things he does not sell, being poor or hurt (--gold, --hp), chatting mid-deal.' },
      { key: 'D', file: 'D_chaos.jsonl', persona: 'a chaotic mix: a child with spelling mistakes, a non-native speaker, a terse speed-runner, a rude teenager, several sentences in a line, off-topic or meta questions, slang.' },
    ],
  },
  lydia: {
    name: 'Lydia',
    who: `the samurai met fighting on the second level of a dungeon crawl ${SAFE}; Lydia's gender is never said: no he or she for Lydia`,
    read: `${G}/lydia.lp (its header first), ${G}/lydia_world.lp, ${G}/kb/lydia.json (the records: canon), ${G}/vaults_lore.md (section 3)`,
    topics: 'treasure, oath, homeland, sea, lord, teacher, sword, shuriken, stance, brannoc, corwin, warden, ember, vaults, hathe, fear, family, self, player, ...',
    voice: "in Lydia's voice: short, effective sentences; never wastes time; cautious",
    noTrade: 'No trade, and no orders (wait here, follow me, leave): the rules handle them.',
    chat: '--file lydia.lp --scene ally --fact met=lydia --fact depth=2',
    scened: true,
    tests: 'tests/test_vaults_lydia.py',
    from: 'round1', to: 'round2',
    about: `Lydia, a samurai of Oshiren met fighting on the vaults' second level of a dungeon crawl ${SAFE} (Ember Vaults), hunting the Rain Bell of House Ensai, which Lord Hathe carried down to the ember; an oath bound to a stick of incense makes it Lydia's last quest. Lydia does not trade; as an ally Lydia takes orders (wait here, follow me, leave). Whether Lydia is a man or a woman is never said.`,
    options: 'Options: --scene S (wait, fight, alone, ally, part; ally by default here), --trust N, --fact KEY=VALUE.',
    players: [
      { key: 'A', file: 'A_lore.jsonl', persona: 'a curious lore-seeker and role-player (sometimes thee/thou) asking about the bell, the oath, Oshiren, Master Hoyu, the swords and the star, Lord Hathe, the warden and the ember, with follow-ups: why, how, where, pronouns.' },
      { key: 'B', file: 'B_personal.jsonl', persona: 'a warm, curious player getting to know Lydia as a person (home, family, fear, the mask, the oath, what Lydia thinks of Brannoc), sharing things about themselves and expecting memory, with small talk and the odd question Lydia will not answer.' },
      { key: 'C', file: 'C_fight.jsonl', persona: 'a companion in the fight: asking for advice, giving orders (wait here, follow me, leave me be - and yes or no when asked), talking in each scene (--scene fight, alone, ally, part), at different trust (--trust).' },
      { key: 'D', file: 'D_chaos.jsonl', persona: 'a chaotic mix: a child with spelling mistakes, a non-native speaker, a terse speed-runner, a rude teenager, trying to buy things, several sentences in a line, off-topic or meta questions, slang.' },
    ],
  },
}
const C = CHARS[CHAR]
if (!C) throw new Error(`no entry for ${CHAR} in CHARS (bench/talk_loop.workflow.js)`)
const MEM = ROOT + (CHAR === 'brannoc' ? '/bench/talk_memory' : `/bench/talk_memory_${CHAR}`)
const STRESS = ROOT + (CHAR === 'brannoc' ? '/bench/talk_stress' : `/bench/talk_stress_${CHAR}`)
const FROM = (args && args.from) || C.from
const TO = (args && args.to) || C.to
const EXTRA = (args && args.extra) || ''

const GROUPS = `The case memory of ${C.name} (${C.who}) is groups of player lines that MEAN THE SAME THING, each with the character's replies; at play the nearest group answers. READ FIRST and stay consistent with: ${C.read}, and the existing groups in ${MEM}/*.jsonl (their format; do not duplicate a group that already exists - if one exists but answered badly, write a better, more specific group). Do not modify any project file except the one output file named below.
Format, one group per line: {"group": "<unique snake_case id with your prefix>", "topic": "<entity id: ${C.topics}>", "prev": null or "<topic it follows>", "trust": 0 or 1-5,${C.scened ? ' "scene": null or [the scenes it fits only: wait, fight, alone, ally, part],' : ''} "lines": [10-14 player lines, varied: plain, terse, slang, child spelling (~1 in 8), non-native, thee/thou, pronoun-heavy for follow-ups], "replies": [2-3 replies ${C.voice}; at most 220 characters; answering exactly what the lines ask: yes/no first for a yes/no question, a reason for why, a description for "what is X like"; true to the facts; {pname} only in groups about the player]}.
No double quotes or backslashes anywhere; lines at most 120 characters. ${C.noTrade} Check your file with a script (valid JSON, fields, 10-14 lines, 2-3 replies, lengths, no duplicate lines within the file or with ${MEM}/*.jsonl ignoring case and punctuation, group ids unique across all files) and report counts and examples.`

phase('Convert')
const conv = [() => agent(`${GROUPS}

YOUR TASK: the files ${STRESS}/${FROM}/*.jsonl hold what broke in the last round: JSON lines with "context" (the talk before), "said" (the player's line), "reply" (what was said), "problem" and "should" (what should have been said). Skip the trade ones. For the rest, write groups: the real "said" line plus paraphrases, the reply improved and checked against the facts, "prev" when the line depends on the topic before (infer it from the context), merging records that mean the same thing. Write ${MEM}/${FROM}.jsonl (prefix ${FROM}_).`, { label: 'convert:breaks', phase: 'Convert' })]
if (EXTRA) conv.push(() => agent(`${GROUPS}

YOUR TASK: fill a known gap: ${EXTRA}. About 120 groups. Write ${MEM}/${FROM}_extra.jsonl (prefix ${FROM}x_).`, { label: 'convert:extra', phase: 'Convert' }))
const made = await parallel(conv)

phase('Retrain')
const trained = await agent(`In ${ROOT}, run: cd "${ROOT}" && ${PY} bench/talk_mem_dedupe.py ${CHAR} | tail -2 (read-only: report what it would drop; do not --write) ; then PDL_LLM=off ${PY} bench/talk_mem_train.py ${MEM} --char ${CHAR} --words-only --drop 0 --dims 32 --epochs 30 2>&1 | grep -v Warn ;${C.scened ? ` then ${PY} bench/talk_mem_scene.py ${CHAR} ;` : ''} then PDL_LLM=off ${PY} -m pytest -q ${C.tests} 2>&1 | tail -3 . If the trainer fails on a malformed group, fix that line in the ${MEM}/*.jsonl file it came from (only that), and run again. Report the trainer's lines (groups, held-out accuracy) and the test result. Change nothing else.`, { label: 'retrain', phase: 'Retrain' })

phase('Play')
const OUT = `${STRESS}/${TO}`
const COMMON = `You are stress-testing a game character, ${C.about}

It is NOT a language model: it is a rule system in Datalog with a retrieval memory, and we want to find where it breaks so we can extend it. Talk to it like a real player would, and record every reply that breaks the illusion of a real conversation.

How to talk (each run is one conversation, its memory carried from line to line):
  cd "${ROOT}" && PDL_LLM=off ${PY} bench/talk_chat.py ${C.chat} --say "first line" "second line" "third line" 2>/dev/null
${C.options} Each reply is followed by a debug line - use it to understand the character, but judge only the reply text as a player would.

Play about 14 conversations of 5 to 10 lines each, as your persona. Follow up naturally (pronouns, "why?", "and the X?"). Plain words are fine; nothing gory or extreme.

A reply BREAKS the illusion when a player would notice: it misunderstood, answered a different question, ignored what was asked, said something false or contradicting itself, was garbled, repeated itself oddly, was tonally off, or made a trade mistake. Minor stylistic quibbles are not breaks.

Write every break as one JSON line to ${OUT}/BREAKS_FILE (create the folder; use only your own helper script named ${OUT}/helper_KEY.py): {"persona",${C.scened ? ' "scene", "trust",' : ''} "context": ["previous lines, short"], "said", "reply", "debug", "problem", "category": one of "misread", "wrong_subject", "missing_knowledge", "unknown_ok_but_bad", "contradiction", "grammar", "repetition", "tone", "trade", "followup", "other", "should": "what it should have said", "where": "general" or "${CHAR}"}. Count every line you send. Change no other file. Report: conversations, lines, breaks (and the rate), by category, the 5 most important patterns with examples, and what works well.`
const players = C.players
const played = await parallel(players.map(p => () => agent(
  COMMON.replaceAll('BREAKS_FILE', p.file).replaceAll('KEY', p.key) + `\n\nYour persona: ${p.persona}`,
  { label: `play:${p.key}`, phase: 'Play' })))
return [`== convert ==\n${made.map(r => String(r).slice(0, 1200)).join('\n')}`, `== retrain ==\n${trained}`,
        ...played.map((r, i) => `== ${players[i].key} ==\n${String(r).slice(0, 2500)}`)].join('\n\n')
