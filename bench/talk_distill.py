"""Distillation for the talk model (examples/games/vaults/talk_core.lp): what language models wrote -
players' lines with their intents, words with their senses, a character's voice and knowledge
(JSON lines in a folder) - checked and written as facts the model reads.

    python bench/talk_distill.py DIR            # DIR: corpus_general.jsonl, lexicon.jsonl,
                                                #      brannoc_voice.jsonl, brannoc_corpus.jsonl,
                                                #      brannoc_knows.jsonl (any of them)

Writes examples/games/vaults/talk_corpus_distilled.lp and talk_lexicon_distilled.lp (the general
model) and brannoc_distilled.lp (the fine-tune); a fifth of the general corpus is held out
(bench/talk_heldout.jsonl) for bench/talk_eval.py.
"""
import json
import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GAMES = ROOT / "examples" / "games" / "vaults"   # (Ember Vaults: its talking characters' files)
INTENTS = {"greet", "bye", "thanks", "ask_name", "ask_how", "ask_self", "ask_wares", "ask_price", "buy", "haggle",
           "accept", "decline", "ask_about", "ask_help", "ask_why", "insult", "praise", "small_talk",
           "tell_self", "feeling", "sympathy", "boast", "promise", "offworld"}
SLOTS = {"price", "qty", "item", "gold", "topic", "pname", "pclass"}
DROP = {"puzzled"}   # (his distilled "I don't follow" lines were too sharp: brannoc.lp has gentler ones)
RISKY = {"rest", "deep", "light", "shop", "store", "dark", "gold", "coin", "coins", "down"}   # (common words: no topic)


def rows(path):
    if not path.exists():
        return []
    out = []
    for line in path.read_text().splitlines():
        line = line.strip()
        if line:
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    return out


def text_ok(t):
    return isinstance(t, str) and 0 < len(t) <= 240 and '"' not in t and "\\" not in t and "\n" not in t


def atom(w):
    return w if re.fullmatch(r"[a-z][a-z0-9_]*", w) else "'" + w.replace("'", "\\'") + "'"


def senses_known():
    """The senses the lexicons use: lex(Word, Sense) facts' second argument, as written."""
    out = set()
    for f in ("talk_lexicon.lp", "brannoc.lp"):
        for m in re.finditer(r"lex\([^,]+,\s*([a-z_]+(?:\([^)]*\))?)\)", (GAMES / f).read_text()):
            out.add(m.group(1))
    return out


def write(path, head, facts):
    lines, line = [head], ""
    for r in facts:
        if len(line) + len(r) + 1 > 100:
            lines.append(line.rstrip())
            line = ""
        line += r + " "
    if line:
        lines.append(line.rstrip())
    path.write_text("\n".join(lines) + "\n")
    return len(facts)


def main():
    d = Path(sys.argv[1])
    rng = random.Random(7)
    # the general corpus: four fifths taught, one held out
    corpus = [r for r in rows(d / "corpus_general.jsonl") + rows(d / "statements.jsonl") if text_ok(r.get("text")) and r.get("intent") in INTENTS]
    seen, uniq = set(), []
    for r in corpus:
        k = r["text"].lower().strip()
        if k not in seen:
            seen.add(k)
            uniq.append(r)
    rng.shuffle(uniq)
    held = uniq[: len(uniq) // 5]
    taught = uniq[len(uniq) // 5:]
    n = write(GAMES / "talk_corpus_distilled.lp",
              "% talk_corpus_distilled.lp - players' lines and what they mean, distilled (bench/talk_distill.py writes it):\n"
              "% language models played players of many kinds; four fifths are here, the rest held out.",
              [f'ex(d{i}, "{r["text"]}", {r["intent"]}).' for i, r in enumerate(taught)])
    (ROOT / "bench" / "talk_heldout.jsonl").write_text("".join(json.dumps(r) + "\n" for r in held))
    print(f"corpus: {n} taught, {len(held)} held out")
    # the lexicon: words for the senses there are
    known = senses_known()
    have = set(re.findall(r"lex\(([^,]+),\s*([^)]+\)?)\)", (GAMES / "talk_lexicon.lp").read_text()))
    lex, bad = [], 0
    for r in rows(d / "lexicon.jsonl"):
        w, s = str(r.get("word", "")).lower(), str(r.get("sense", "")).replace(" ", "")
        ok = re.fullmatch(r"[a-z][a-z']*", w) and (s in known or re.fullmatch(r"num\(\d+\)", s))
        if not ok:
            bad += 1
            continue
        if (atom(w), s) in have:
            continue
        have.add((atom(w), s))
        lex.append(f"lex({atom(w)}, {s}).")
    n = write(GAMES / "talk_lexicon_distilled.lp",
              "% talk_lexicon_distilled.lp - more words for the senses of talk_lexicon.lp: synonyms, slang, old forms,\n"
              "% misspellings - distilled (bench/talk_distill.py writes it).", lex)
    print(f"lexicon: {n} words ({bad} refused)")
    # the fine-tune: his voice, what players say to him, what he knows
    facts = []
    for i, r in enumerate(rows(d / "brannoc_voice.jsonl") + rows(d / "brannoc_voice2.jsonl")):
        mv, t = r.get("move"), r.get("text")
        if not (isinstance(mv, str) and re.fullmatch(r"[a-z_]+", mv) and text_ok(t)) or mv in DROP:
            continue
        parts = [p for p in re.split(r"(\{[a-z]+\})", t) if p]
        if any(p.startswith("{") and p[1:-1] not in SLOTS for p in parts):
            continue
        v = 100 + i
        if mv == "counter" and re.match(r"(too low|i'd starve|no\b)", t, re.I):   # (answers a sum named)
            facts.append(f"tpl_when(counter, {v}, bid).")
        for j, p in enumerate(parts, 1):
            facts.append(f"char_tpl({mv}, {v}, {j}, {p[1:-1] if p.startswith('{') else chr(34) + p + chr(34)}).")
    life = rows(d / "brannoc_life_corpus.jsonl")
    random.Random(11).shuffle(life)
    life_held, life = life[: len(life) // 6], life[len(life) // 6:]   # (a sixth held out: does he find the topic?)
    (ROOT / "bench" / "talk_heldout_brannoc.jsonl").write_text("".join(json.dumps(r) + "\n" for r in life_held))
    for i, r in enumerate(rows(d / "brannoc_corpus.jsonl") + life):
        if text_ok(r.get("text")) and r.get("intent") in INTENTS:
            facts.append(f'ex(bd{i}, "{r["text"]}", {r["intent"]}).')
    have_lex = set(re.findall(r"lex\(([a-z']+),", (GAMES / "talk_lexicon.lp").read_text() + (GAMES / "brannoc.lp").read_text()))
    topics = set()
    for r in rows(d / "brannoc_knows.jsonl") + rows(d / "brannoc_life_knows.jsonl"):
        tp, t = str(r.get("topic", "")), r.get("text")
        if not (re.fullmatch(r"[a-z_]+", tp) and text_ok(t)) or tp in topics:
            continue
        topics.add(tp)
        k, g = r.get("trust"), r.get("guarded")
        if isinstance(k, int) and 1 <= k <= 5 and text_ok(g):   # (a secret: to a stranger, something else)
            facts.append(f'knows({tp}, T) :- trust_now(K), K < {k}, T = "{g}".')
            facts.append(f'knows({tp}, T) :- trust_now(K), K >= {k}, T = "{t}".')
        else:
            facts.append(f'knows({tp}, "{t}").')
        for w in r.get("words", []):
            w = str(w).lower()
            if re.fullmatch(r"[a-z][a-z']*", w) and w not in RISKY and w not in have_lex:
                facts.append(f"lex({atom(w)}, topic({tp})).")
    n = write(GAMES / "brannoc_distilled.lp",
              "% brannoc_distilled.lp - Brannoc's fine-tune, distilled (bench/talk_distill.py writes it): more of his\n"
              "% voice (char_tpl, variants from 100), what players say to him (ex), what else he knows (knows, lex).", facts)
    print(f"brannoc: {n} facts")


if __name__ == "__main__":
    main()
