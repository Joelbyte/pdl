"""What the talk tools share (bench/talk_*.py): the engine's tokens, the shared stop words, and
where each character's files are.

    tokens(text)        the words of a line as talk_core.lp's tok/2 makes them: lower case, cut at
                        . , ! ? ; : and at spaces and tabs, " ( ) stripped from each end, hyphens
                        joined ("herb-wife": herbwife), apostrophes kept ("wasn't" is one word)
    stop_words()        talk_words.lp's stop_w/2 (every kind, or one: "dull"), parsed from the file
    characters()        the programs that include talk_core.lp (brannoc, lydia, ...)
    lex_words(...)      the words a lex/2 fact names (and world_w/1), in the shared files or a character's
    mem_dir(char)       a character's case memory groups: bench/talk_memory (Brannoc's, the first),
                        else bench/talk_memory_NAME
    stress_dir(char)    its stress rounds: bench/talk_stress (Brannoc's), else bench/talk_stress_NAME
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GAMES = ROOT / "examples" / "games" / "vaults"   # (Ember Vaults: its talking characters' files)
BENCH = ROOT / "bench"

ATOM = r"('(?:[^'\\]|\\.)*'|[a-z][a-zA-Z0-9_]*)"


def unquote(a):
    """A Datalog atom as Python text ('wasn\\'t' -> wasn't)."""
    if a.startswith("'") and a.endswith("'"):
        return re.sub(r"\\(.)", r"\1", a[1:-1])
    return a


def tokens(text):
    """talk_core.lp's tok/2, in order (clause_text/2, raw/2: split_string's separators and pads)."""
    for cl in re.split(r"[.,!?;:]", text.lower()):
        for w in re.split(r"[ \t]", cl):
            w = w.strip('"()').replace("-", "")
            if w:
                yield w


def stop_words(kind=None, path=GAMES / "talk_words.lp"):
    """stop_w(W, Kind) of talk_words.lp: the words k_cw/1 and a memory group's gword/2 leave out."""
    t = Path(path).read_text()
    return {unquote(w) for w, k in re.findall(r"\bstop_w\(\s*" + ATOM + r"\s*,\s*([a-z_]+)\s*\)", t)
            if kind is None or k == kind}


def characters():
    """Every character: a program that includes the talk core (brannoc, lydia, ...)."""
    return sorted(f.stem for f in GAMES.glob("*.lp") if "include('talk_core.lp')" in f.read_text())


def lex_words(shared_only=False, skip=("talk_english.lp",)):
    """The words named by lex/2 facts (and talk_words.lp's world_w/1, known as they are): in the shared
    talk_*.lp files, and - unless shared_only - in every character's own files (NAME*.lp)."""
    chars = characters()
    out = set()
    for f in GAMES.glob("*.lp"):
        if not (f.name.startswith("talk") or (not shared_only and any(f.name.startswith(c) for c in chars))):
            continue
        if f.name in skip or f.name.endswith("_memory.lp"):
            continue
        t = f.read_text()
        out |= {unquote(m) for m in re.findall(r"\blex\(\s*" + ATOM, t)}
        out |= {unquote(m) for m in re.findall(r"\bworld_w\(\s*" + ATOM + r"\s*\)", t)}
    return out


def mem_dir(char):
    return BENCH / ("talk_memory" if char == "brannoc" else f"talk_memory_{char}")


def stress_dir(char):
    return BENCH / ("talk_stress" if char == "brannoc" else f"talk_stress_{char}")
