"""Lydia's teacher tasks (llm/bench/talk_train.py `tasks`, for one character file): each line of
Lydia's training conversations (llm/bench/talk_characters_lydia.json) read as the teacher read it, and
the context the rules build for the model there - its messages and the moves it may make - for the
teacher to answer (llm/bench/talk_answers_lydia.json, keyed "lydia.<conversation>.<line>"; appended to
talk_characters.json as character C, the keys become "C.<conversation>.<line>").

    PDL_LLM=off python llm/bench/talk_tasks_lydia.py tasks     # -> bench/talk_tasks_lydia.jsonl
    PDL_LLM=off python llm/bench/talk_tasks_lydia.py check     # the answers through the rules
"""
import json
import os
import random
import sys
from pathlib import Path

os.environ["PDL_LLM"] = "off"
os.environ["PDL_LLM_ADAPTER"] = "off"
sys.path.insert(0, str(Path(__file__).parent))
import talk_train as T  # noqa: E402

DATA = Path(__file__).parent
CHARS, TASKS, ANSWERS = DATA / "talk_characters_lydia.json", DATA / "talk_tasks_lydia.jsonl", DATA / "talk_answers_lydia.json"


def run(stage):
    agent, stand = T.Agent(), T.StandIn()
    T.llm_module().model = lambda: stand
    rng = random.Random(1)
    answers = json.loads(ANSWERS.read_text()) if stage == "check" else {}
    n = bad = kept = failed = missing = 0
    faults = {}
    out = open(TASKS, "w") if stage == "tasks" else None
    for c in json.loads(CHARS.read_text()):
        agent.become(c)
        for vi, conv in enumerate(c["conversations"]):
            given = lambda li, ms, lines, vi=vi: list(answers.get(f"lydia.{vi}.{li}", []))
            for li, step, ctx, info in T.replay(agent, stand, conv, rng.choice(T.PURSES), given):
                if ctx is None:
                    bad += 1
                    continue
                ms, lines = ctx
                if out:
                    out.write(json.dumps({"id": f"lydia.{vi}.{li}", "character": c["name"], "line": step["line"],
                                          "reading": step["reading"], "messages": T.flat_msgs(ms), "moves": lines}) + "\n")
                    n += 1
                    continue
                ok = {T.text(t) for _, t in agent.e.tuples("llm_ok")}
                got = [a for a in given(li, ms, lines) if any(a.startswith(x) for x in lines)]
                if not got:
                    missing += 1
                for a in got:
                    if a in ok:
                        kept += 1
                    else:
                        failed += 1
                        why = [T.text(w)[:70] for _, t, w in agent.e.tuples("llm_fault") if T.text(t) == a]
                        faults[why[0] if why else "?"] = faults.get(why[0] if why else "?", 0) + 1
                        print("refused", f"lydia.{vi}.{li}", repr(a[:90]), why[:1])
    if out:
        print(f"{n} tasks ({bad} lines whose reading the rules do not list) -> {TASKS}")
    else:
        print(f"kept {kept}, refused {failed}, lines with no answer that fits {missing}, unread {bad}")
        for k, v in sorted(faults.items(), key=lambda x: -x[1])[:12]:
            print(f"  {v:4d}  {k}")


if __name__ == "__main__":
    run(sys.argv[1] if len(sys.argv) > 1 else "tasks")
