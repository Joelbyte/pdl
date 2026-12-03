"""Words the talk model must not mend (examples/games/vaults/talk_english.lp): English words it does not
know, which are one letter from a word it does (worse - whose, swing - sing, means - meals).
A typo is mended to a known word; a real word, unknown, is left alone.

    python bench/talk_english.py            # reads /usr/share/dict/words, the lexicons and corpora
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GAMES = ROOT / "examples" / "games" / "vaults"   # (Ember Vaults: its talking characters' files)
sys.path.insert(0, str(ROOT / "bench"))
from talk_lib import characters, lex_words, tokens  # noqa: E402


def vocab(shared_only=False):
    """The words known: lex/2 and world_w/1 (talk_lib.lex_words), the corpus words (vocab_w/1), and the
    words of the examples (ex/3) - of every character (a program that includes the talk core: brannoc.lp,
    lydia.lp, ...) and its parts, or only of the shared files."""
    out = lex_words(shared_only)
    chars = characters()
    for f in GAMES.glob("*.lp"):
        if not (f.name.startswith("talk") or (not shared_only and any(f.name.startswith(c) for c in chars))):
            continue
        if f.name == "talk_english.lp" or f.name.endswith("_memory.lp"):
            continue
        t = f.read_text()
        out |= {m.strip("'") for m in re.findall(r"\bvocab_w\(\s*('[^']*'|[a-z][a-z0-9_']*)\)", t)}
        for m in re.findall(r'\bex\([^,]+,\s*"([^"]*)"', t):
            out |= set(tokens(m))
    return out


def near(w, v):
    """As talk_core.lp mends: a deletion either way, or one deletion from each (two letters
    changed, swapped or moved: serve and seven share 'seve')."""
    if w[0] != v[0] or abs(len(w) - len(v)) > 1:
        return False
    dw = {w[:i] + w[i + 1:] for i in range(len(w))}
    dv = {v[:i] + v[i + 1:] for i in range(len(v))}
    return v in dw or w in dv or bool(dw & dv)


def near_old(w, v):
    """One edit apart (a deletion either way, a change, two swapped) - as talk_core.lp mends."""
    if w[0] != v[0] or abs(len(w) - len(v)) > 1:
        return False
    if len(w) == len(v):
        d = [i for i in range(len(w)) if w[i] != v[i]]
        return len(d) == 1 or (len(d) == 2 and d[1] == d[0] + 1 and w[d[0]] == v[d[1]] and w[d[1]] == v[d[0]])
    a, b = (w, v) if len(w) > len(v) else (v, w)
    return any(a[:i] + a[i + 1:] == b for i in range(len(a)))


def main():
    known = vocab()                     # (near any character's word: kept from mending)
    shared = vocab(shared_only=True)    # (left out only when every character knows it: the core's lexicon)
    by = {}
    for v in known:
        if len(v) >= 3:
            by.setdefault((v[0], len(v)), []).append(v)
    words = {w.strip().lower() for w in Path("/usr/share/dict/words").read_text().splitlines()}
    words |= {w + "s" for w in list(words)} | {w + "ed" for w in list(words)} | {w + "ing" for w in list(words)}
    out = []
    for w in sorted(words):
        if len(w) < 5 or not w.isalpha() or w in shared:
            continue
        cands = by.get((w[0], len(w)), []) + by.get((w[0], len(w) - 1), []) + by.get((w[0], len(w) + 1), [])
        if any(near(w, v) for v in cands):
            out.append(w)
    lines = ["% talk_english.lp - English words the talk model does not know but must not mend: each is one",
             "% letter from a word it knows (bench/talk_english.py writes it, from /usr/share/dict/words)."]
    row = ""
    for w in out:
        f = f"english({w}). "
        if len(row) + len(f) > 100:
            lines.append(row.rstrip())
            row = ""
        row += f
    lines.append(row.rstrip())
    (GAMES / "talk_english.lp").write_text("\n".join(lines) + "\n")
    print(f"{len(known)} words known; {len(out)} English words kept from mending")


if __name__ == "__main__":
    main()
