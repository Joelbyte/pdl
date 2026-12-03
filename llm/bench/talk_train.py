"""Train the talker's language model (llm/talk/talk_llm.lp) for any character, the rules
as the judge.

The model does two things each line: it reads the line as an intent (one of the readings the
rules list) and answers with a move (one of those that fit the reading) and words. Both are
trained, on made-up characters - many trades, each with its goods, prices and lore - read by the
same rules as any character (llm/talk/talk_agent.lp: the talk model with no character of
its own), so that it learns the protocol, not one character's lines. Characters held out (other
trades, other names, and Brannoc) measure what carries over.

The characters and their customers' lines, each with its correct reading, were written by a
larger model (Claude, as the teacher: llm/bench/talk_characters.json, talk_characters_eval.json);
so were answers to the contexts the rules build for those lines - checked by the rules like any
reply, the ones that fail left out (llm/bench/talk_answers.json). Then:

  1. supervised fine-tuning: the readings and the teacher's answers that passed, learned as
     they are (the model starts from good examples, not from what is merely safe);
  2. reinforcement learning (GRPO, Shao et al. 2024): for each line, a group of answers
     sampled from the model, each given the rules' reward (llm_reward/3: it passes - the
     judge's belief that it says only what the character knows, more for telling more of
     it - or each fault costs), the model moved towards the better than the group's mean and
     kept near the model before this stage (a KL penalty per piece). The judge is the model
     without its adapter (in the game too), so it cannot learn to please itself.

Only low-rank adapters are trained (LoRA, Hu et al. 2021), on MLX, the model's weights quantized
as the game runs them; the adapter is saved beside the model (<model>-talk), where
llm/neurosym/llm_external.py finds it.

    python llm/bench/talk_train.py tasks             # the contexts for the teacher's answers
    python llm/bench/talk_train.py check             # the teacher's answers, checked by the rules
    python llm/bench/talk_train.py sft               # 1.
    python llm/bench/talk_train.py rl --steps 200    # 2.
    python llm/bench/talk_train.py eval              # on the held-out characters (and Brannoc)
"""
import argparse
import json
import os
import random
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]   # (gpu_datalog: this is llm/bench/, parked with the model)
LLM = ROOT / "llm"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "bench"))
sys.path.insert(0, str(LLM / "neurosym"))

from pdl.external import to_python  # noqa: E402
from pdl.parser import Compound, String  # noqa: E402
from talk_chat import Character  # noqa: E402

DATA = LLM / "bench"
CHARS, EVAL_CHARS = DATA / "talk_characters.json", DATA / "talk_characters_eval.json"
ANSWERS = DATA / "talk_answers.json"
# what is made from those (the contexts, the checked examples, the log): beside the models, not in a
# synced folder (one held open long is locked by the sync)
WORK = Path(os.environ.get("PDL_MODELS", "~/.cache/pdl-models")).expanduser() / "talk-work"
TASKS, EXAMPLES, LOG = WORK / "talk_tasks.jsonl", WORK / "talk_examples.jsonl", WORK / "talk_train.jsonl"
KEYS = ["self_attn.q_proj", "self_attn.k_proj", "self_attn.v_proj", "self_attn.o_proj", "mlp.gate_proj", "mlp.up_proj", "mlp.down_proj"]
LORA = {"rank": 16, "scale": 2.0, "dropout": 0.0, "keys": KEYS}
PURSES = [0, 3, 8, 15, 30, 50, 90]


def record(rec):
    """A line of the training log; a log that cannot be written (a synced folder busy) does not
    stop training."""
    try:
        LOG.parent.mkdir(parents=True, exist_ok=True)
        with open(LOG, "a") as f:
            f.write(json.dumps(rec) + "\n")
    except OSError as x:
        print(f"talk_train: the log could not be written ({x})", file=sys.stderr)


def text(x) -> str:
    return x.text if hasattr(x, "text") else str(x)


# ---------------------------------------------------------------- characters as facts
class Agent(Character):
    """The talk model with the language model as its agent, given a character as facts (or
    Brannoc, as the game has him)."""

    def __init__(self, brannoc=False):
        super().__init__(LLM / "talk" / ("brannoc_llm.lp" if brannoc else "talk_agent.lp"))
        self.brannoc = brannoc
        if not brannoc:
            self.no_memory()
            self.e.set_facts("heard", [(String("hello"),)], arity=1)   # (run once: the lexicon is there to read only then)
            self.e.set_facts("pc", [self.pc], arity=5)
            self.e.run()
            self.core_lex = sorted(self.e.tuples("lex"), key=str)

    def become(self, c):
        if self.brannoc:
            return
        e = self.e
        facts = {"persona": [("name", String(c["name"])), ("about", String(c["about"]))],
                 "ware": [(g["id"],) for g in c["goods"]],
                 "base_price": [(g["id"], int(g["price"])) for g in c["goods"]],
                 "item_name": [(g["id"], String(g["one"]), String(g["many"])) for g in c["goods"]],
                 "knows": [(t["id"], String(t["lore"])) for t in c["topics"]] + [("self", String(c["self"]))],
                 "char_tpl": [("name", 1, 1, String(f"{c['name']}, the {c['trade']}.")), ("farewell", 1, 1, String(c["farewell"]))],
                 "char_opener": [(String(c["opener"]),)]}
        for p, rows in facts.items():
            e.set_facts(p, rows, arity=e.arity[p])
        words = [(w.lower(), Compound("item", (g["id"],))) for g in c["goods"] for w in g["words"]]
        words += [(w.lower(), Compound("topic", (t["id"],))) for t in c["topics"] for w in t["words"]]
        words += [(c["name"].split()[0].lower(), Compound("topic", ("self",)))]
        e.set_facts("lex", self.core_lex + words, arity=2)

    def line(self, s):
        """A line through the rules and the model - asked afresh (the model's answers are
        remembered by context, a stratum's result by its inputs: neither knows the model changed)."""
        self.e._external_memo = {}
        self.e._run_cache = None
        return self.say(String(s))


def llm_module():
    return next(m for k, m in sys.modules.items() if k.startswith("pdl_external_") and hasattr(m, "answers"))


class StandIn:
    """What the rules call for the model (pick/4, propose/5, judge/2), here: the reading given
    (the correct one), answers given (the teacher's) or the model's own, and a judge."""

    def __init__(self, lm=None, judge=None, sample=None):
        self.lm, self.judge_lm, self.sample = lm, judge, sample
        self.reading, self.answers, self.calls = None, None, []

    def pick(self, ms, lines, k=4):
        if self.reading is not None:
            return [(self.reading, 0.0)] if self.reading in lines else []
        return self.lm.pick(ms, lines, k)

    def generate(self, ms, lines, k=1, **kw):
        self.calls.append((ms, lines))
        if self.answers is not None:
            return [(a, -0.5) for a in self.answers if any(a.startswith(x) for x in lines)]
        if self.sample is not None:
            return self.sample(ms, lines)
        return self.lm.generate(ms, lines, k, **kw) if self.lm else []

    def judge(self, ms):
        return self.judge_lm.judge(ms) if self.judge_lm else 0.0


def load_chars(path):
    """Characters and their conversations - with more conversations for the same characters
    added after theirs, when there are (llm/bench/talk_characters_more.json: lines after a price is
    named, for reading)."""
    chars = json.loads(Path(path).read_text())
    more = Path(path).with_name(Path(path).stem + "_more.json")
    if more.exists():
        extra = {c["name"]: c["conversations"] for c in json.loads(more.read_text())}
        for c in chars:
            c["conversations"] = c["conversations"] + extra.get(c["name"], [])
    return chars


def flat_msgs(ms) -> list:
    return [[r, t] for r, t in ms]


# ---------------------------------------------------------------- 0. the teacher's tasks, checked
def tasks(args):
    """The contexts the rules build for each line of the training conversations, read as the
    teacher read it: what the model is told, and the moves it may make - for the teacher to answer."""
    agent = Agent()
    stand = StandIn()
    llm_module().model = lambda: stand
    rng = random.Random(1)
    n = bad = 0
    with open(TASKS, "w") as out:
        for ci, c in enumerate(load_chars(CHARS)):
            agent.become(c)
            for vi, conv in enumerate(c["conversations"]):
                for li, step, ctx, info in replay(agent, stand, conv, rng.choice(PURSES), lambda *a: []):
                    if ctx is None:
                        bad += 1   # (a reading the rules do not list for this line: the teacher's slip)
                        continue
                    ms, lines = ctx
                    out.write(json.dumps({"id": f"{ci}.{vi}.{li}", "character": c["name"], "messages": flat_msgs(ms),
                                          "moves": lines}) + "\n")
                    n += 1
    print(f"{n} tasks ({bad} lines whose reading the rules do not list) -> {TASKS}")


def context(agent, stand, line):
    """What the rules would ask the model for this line (its messages and the moves it may make),
    the state left as it was: None if the line's reading is not one they list."""
    stand.answers, stand.calls = [], []
    e = agent.e
    e._external_memo, e._run_cache = {}, None
    e.set_facts("heard", [(String(line),)], arity=1)
    e.set_facts("pc", [agent.pc], arity=5)
    e.run()
    return stand.calls[0] if e.tuples("llm_reading") and stand.calls else None


def replay(agent, stand, conv, purse, answer_of):
    """A conversation through the rules, each line read as the teacher read it and answered with
    `answer_of(i, messages, moves)`: the context of each line, and what the rules made of it."""
    agent.reset(("knight", 12, 12, purse, 1))
    for li, step in enumerate(conv):
        stand.reading = step["reading"]
        ctx = context(agent, stand, step["line"])
        stand.answers = answer_of(li, *ctx) if ctx else []
        info = agent.line(step["line"])
        yield li, step, ctx, info


def check(args):
    """The teacher's answers through the rules, in the conversations they answer: those that
    pass (and their reading) are the examples for fine-tuning."""
    answers = json.loads(ANSWERS.read_text())
    agent = Agent()
    stand = StandIn()
    llm_module().model = lambda: stand
    rng = random.Random(1)
    kept = refused = missing = reads = 0
    faults: dict = {}
    with open(EXAMPLES, "w") as out:
        for ci, c in enumerate(load_chars(CHARS)):
            agent.become(c)
            for vi, conv in enumerate(c["conversations"]):
                purse = rng.choice(PURSES)
                given = lambda li, ms, lines, ci=ci, vi=vi: list(answers.get(f"{ci}.{vi}.{li}", []))
                for li, step, ctx, info in replay(agent, stand, conv, purse, given):
                    rmsgs = agent.e.tuples("llm_read_msgs")
                    if rmsgs:
                        (rm,), = rmsgs
                        out.write(json.dumps({"messages": [[t.name, str(t.args[0])] for t in to_python(rm)], "reply": step["reading"]}) + "\n")
                        reads += 1
                    if ctx is None:
                        continue
                    ms, lines = ctx
                    ok = {text(t) for _, t in agent.e.tuples("llm_ok")}
                    got = [a for a in given(li, ms, lines) if any(a.startswith(x) for x in lines)]
                    if not got:
                        missing += 1
                    for a in got:
                        if a in ok:
                            out.write(json.dumps({"messages": flat_msgs(ms), "reply": a}) + "\n")
                            kept += 1
                        else:
                            refused += 1
                            for _, t, w in agent.e.tuples("llm_fault"):
                                if text(t) == a:
                                    k = text(w)[:60]
                                    faults[k] = faults.get(k, 0) + 1
    print(f"examples: {reads} readings, {kept} answers kept, {refused} refused, {missing} lines with no answer that fits -> {EXAMPLES}")
    for k, v in sorted(faults.items(), key=lambda x: -x[1])[:12]:
        print(f"  {v:4d}  {k}")


# ---------------------------------------------------------------- the model, trainable
def load_model():
    """The model as the game runs it (MLX, quantized) with fresh LoRA adapters, and its tokenizer
    wrapper (llm_external.LM over the same weights: the game's decoding)."""
    import mlx.core as mx
    import mlx.nn as nn  # noqa: F401
    from mlx_lm import load
    from mlx_lm.tuner.utils import linear_to_lora_layers
    L = llm_module() if any(k.startswith("pdl_external_") for k in sys.modules) else __import__("llm_external")
    model, _ = load(str(L.mlx_dir(L.DIR, L.BITS)))
    model.freeze()
    linear_to_lora_layers(model, len(model.layers), LORA)
    b = L.Mlx(L.DIR, L.BITS, None, model=model)   # (the model being trained, run on this thread)
    lm = L.LM(L.DIR, b, L.DIR.name + " (training)")
    return L, model, lm


def head(model, h):
    """The vocabulary's projection (tied to the embeddings, or its own)."""
    return model.lm_head(h) if hasattr(model, "lm_head") else model.model.embed_tokens.as_linear(h)


def lora_layers(model):
    from mlx_lm.tuner.lora import LoRALinear
    return [m for _, m in model.named_modules() if isinstance(m, LoRALinear)]


class Base:
    """The model without its adapters, for a while (the reference, the judge)."""

    def __init__(self, model):
        self.layers = lora_layers(model)

    def __enter__(self):
        self.scales = [m.scale for m in self.layers]
        for m in self.layers:
            m.scale = 0.0

    def __exit__(self, *a):
        for m, s in zip(self.layers, self.scales):
            m.scale = s


def save_adapter(L, model, out=None):
    import mlx.core as mx
    from mlx.utils import tree_flatten
    out = Path(out) if out else L.DIR.parent / f"{L.DIR.name}-talk"
    out.mkdir(parents=True, exist_ok=True)
    mx.save_safetensors(str(out / "adapters.safetensors"), dict(tree_flatten(model.trainable_parameters())))
    (out / "adapter_config.json").write_text(json.dumps({"fine_tune_type": "lora", "num_layers": len(model.layers),
                                                         "lora_parameters": LORA}, indent=1))
    print("saved", out)
    return out


def load_adapter(model, path):
    import mlx.core as mx
    model.load_weights(list(mx.load(str(Path(path) / "adapters.safetensors")).items()), strict=False)


def encode_example(lm, ex):
    """An example's pieces: the prompt, then the reply and the end of the turn (learned)."""
    prompt = lm.prompt([tuple(m) for m in ex["messages"]])
    reply = lm.encode(ex["reply"]) + [lm.end]
    return prompt, reply


# ---------------------------------------------------------------- 1. supervised fine-tuning
def sft(args):
    import mlx.core as mx
    from mlx.utils import tree_map
    import mlx.optimizers as optim
    import mlx.nn as nn
    L, model, lm = load_model()
    exs = [json.loads(x) for x in EXAMPLES.read_text().splitlines()]
    held = [ex for i, ex in enumerate(exs) if i % 20 == 0]   # (held back: what was learned, measured on what was not seen)
    data = [encode_example(lm, ex) for i, ex in enumerate(exs) if i % 20]
    rng = random.Random(args.seed)
    order = [i for _ in range(args.epochs) for i in rng.sample(range(len(data)), len(data))]
    steps = max(1, len(order) // args.batch)
    warm = min(50, steps // 10)   # (the rate warmed up, then decayed on a cosine: a steady end, not the last examples')
    lr = optim.join_schedules([optim.linear_schedule(args.lr / 10, args.lr, warm), optim.cosine_decay(args.lr, steps - warm, args.lr / 10)], [warm])
    opt = optim.AdamW(learning_rate=lr, weight_decay=0.0)

    def loss_fn(model, toks, start):
        h = model.model(toks[None, :-1])[:, start:, :]   # (the reply's positions only: the vocabulary's projection there)
        lg = head(model, h).astype(mx.float32)
        return nn.losses.cross_entropy(lg, toks[None, start + 1:], reduction="mean")

    step_fn = nn.value_and_grad(model, loss_fn)
    t0, run = time.perf_counter(), []
    for k in range(1, steps + 1):
        grads = None   # (a batch: each example's gradient, averaged - one reply each, whatever its length)
        for i in order[(k - 1) * args.batch:k * args.batch]:
            p, r = data[i]
            loss, g = step_fn(model, mx.array(p + r), len(p) - 1)
            grads = g if grads is None else tree_map(mx.add, grads, g)
            mx.eval(grads, loss)
            run.append(float(loss))
        opt.update(model, tree_map(lambda x: x / args.batch, grads))
        mx.eval(model.trainable_parameters(), opt.state)
        if k % 10 == 0:
            rec = {"stage": "sft", "step": k, "loss": round(sum(run) / len(run), 4), "t": round(time.perf_counter() - t0, 1)}
            run = []
            record(rec)
            print(f"sft {k:5d}/{steps}  loss {rec['loss']:.4f}  {rec['t']:7.1f} s", flush=True)
        if k % 100 == 0:   # (a checkpoint: what was learned is kept, whatever stops the run)
            save_adapter(L, model, args.out)
    reads = [ex for ex in held if not ex["reply"].startswith("move:")]
    right = sum((lm.generate([tuple(m) for m in ex["messages"]], None, k=1, most=16) or [("",)])[0][0] == ex["reply"] for ex in reads)
    print(f"held-back readings read right: {right} of {len(reads)}", flush=True)
    record({"stage": "sft", "held_back_readings": right, "of": len(reads)})
    save_adapter(L, model, args.out)


# ---------------------------------------------------------------- 2. reinforcement learning
KL_WEIGHT = 0.05


def seq_logprob(model, prompt_cache, last, samples):
    """Each sample's log probabilities per piece under the model now (gradients through the
    adapters on the sample's pieces; the prompt's keys and values as they were), and the mask."""
    import mlx.core as mx
    from mlx_lm.models.cache import KVCache
    B = len(samples)
    n = max(len(s) for s in samples)
    seqs = [[last] + s + [0] * (n - len(s)) for s in samples]
    mask = [[1] * len(s) + [0] * (n - len(s)) for s in samples]
    caches = []
    for c in prompt_cache:
        c2 = KVCache()
        c2.keys = mx.repeat(c.keys[:, :, :c.offset], B, axis=0)
        c2.values = mx.repeat(c.values[:, :, :c.offset], B, axis=0)
        c2.offset = c.offset
        caches.append(c2)
    x = mx.array(seqs)
    lg = model(x[:, :-1], cache=caches).astype(mx.float32)
    lp = lg - mx.logsumexp(lg, axis=-1, keepdims=True)
    lp = mx.take_along_axis(lp, x[:, 1:, None], axis=-1)[..., 0]
    return lp, mx.array(mask, dtype=mx.float32)


def rl(args):
    import mlx.core as mx
    import mlx.nn as nn
    import mlx.optimizers as optim
    from mlx_lm.models.cache import make_prompt_cache
    L, model, lm = load_model()
    if args.start:
        load_adapter(model, args.start)
    samples_of = []

    def sampled(ms, lines):   # (a group, all sampled: remembered for the update)
        toks, out = lm.generate(ms, lines, args.group, greedy=False, tokens=True, seed=rng.random())
        samples_of.append((toks, out))
        best = {}
        for t, _, m in out:
            t = t.strip()
            if t and (t not in best or m > best[t]):
                best[t] = m
        return list(best.items())

    agent = Agent()
    stand = StandIn(lm, lm, sample=sampled)   # (the judge: the model without its adapter - llm_external's LM.judge)
    llm_module().model = lambda: stand
    chars = load_chars(CHARS)
    rng = random.Random(args.seed)
    opt = optim.AdamW(learning_rate=args.lr, weight_decay=0.0)
    step, t0 = 0, time.perf_counter()
    while step < args.steps:
        c = rng.choice(chars)
        agent.become(c)
        conv = rng.choice(c["conversations"])
        agent.reset(("knight", 12, 12, rng.choice(PURSES), 1))
        for st in conv:
            if step >= args.steps:
                break
            samples_of.clear()
            stand.reading = st["reading"]
            agent.line(st["line"])
            rw = {}
            for _, t, v in agent.e.tuples("llm_reward"):
                rw.setdefault(text(t).strip(), float(v))
            used, means = 0, []
            for toks, out in samples_of:
                r = [rw.get(t.strip()) for t, _, _ in out]
                if any(x is None for x in r):
                    continue   # (a group the rules did not judge whole)
                r = mx.array(r)
                means.append(float(r.mean()))
                sd = float(mx.sqrt(((r - r.mean()) ** 2).mean()))
                if sd < 1e-6:
                    continue   # (all alike: nothing to learn from)
                adv = (r - r.mean()) / (sd + 1e-4)
                pieces = [p if p and "\n" in lm.text(p[-1:]) else p + [lm.end] for _, p, _ in out]   # (as it ended: the line's end, or the turn's)
                cache = make_prompt_cache(model)
                model.model(mx.array(toks[:-1])[None], cache=cache)
                mx.eval([x for c in cache for x in (c.keys, c.values)])
                with Base(model):
                    ref = mx.stop_gradient(seq_logprob(model, cache, toks[-1], pieces)[0])
                    mx.eval(ref)

                def loss_fn(model):
                    lp, mask = seq_logprob(model, cache, toks[-1], pieces)
                    kl = mx.exp(ref - lp) - (ref - lp) - 1      # (per piece: the k3 estimate of KL(policy || reference))
                    per = ((adv[:, None] * lp - KL_WEIGHT * kl) * mask).sum(1) / mx.maximum(mask.sum(1), 1)
                    return -per.mean()

                loss, grads = nn.value_and_grad(model, loss_fn)(model)
                opt.update(model, grads)
                mx.eval(model.trainable_parameters(), opt.state, loss)
                lm.prefixes = []   # (the adapters changed: what was read with the old ones is stale)
                used += 1
            step += 1
            rec = {"stage": "rl", "step": step, "line": st["line"], "reward": round(sum(means) / max(1, len(means)), 3),
                   "rounds": len(samples_of), "updated": used, "t": round(time.perf_counter() - t0, 1)}
            record(rec)
            print(f"rl {step:4d}  reward {rec['reward']:+.2f}  rounds {rec['rounds']}  {rec['t']:7.1f} s  {st['line'][:60]}", flush=True)
            if step % 50 == 0:
                save_adapter(L, model, args.out)
    save_adapter(L, model, args.out)


# ---------------------------------------------------------------- evaluation
def evaluate(args):
    """The model as the game runs it, on characters it never met: how often it reads a line as
    the teacher did, a reply passes in the first round, the rules answer alone (none passed),
    the judge's belief in the chosen reply, how much of what is asked it tells, the time."""
    L = __import__("llm_external")
    if args.adapter:
        os.environ["PDL_LLM_ADAPTER"] = args.adapter
    out = {}
    for c in load_chars(EVAL_CHARS)[: args.chars]:
        brannoc = c["name"].startswith("Brannoc")
        agent = Agent(brannoc=brannoc)
        mod = llm_module()
        m = mod.model()
        agent.become(c)
        rng = random.Random(7)
        st = {"lines": 0, "read_right": 0, "first_round": 0, "rules_alone": 0, "judge": 0.0, "info": 0.0, "lore_lines": 0, "seconds": 0.0}
        for conv in c["conversations"]:
            agent.reset(("knight", 12, 12, rng.choice(PURSES), 1))
            for step in conv:
                t = time.perf_counter()
                info = agent.line(step["line"])
                st["seconds"] += time.perf_counter() - t
                e = agent.e
                st["lines"] += 1
                reading = [str(i) for (i,) in e.tuples("llm_reading")]
                st["read_right"] += reading == [step["reading"]]
                st["first_round"] += any(r == 1 for r, _ in e.tuples("llm_ok"))
                st["rules_alone"] += not e.tuples("llm_move")
                chosen = {text(t) for (t,) in e.tuples("llm_chosen")}
                js = [p for _, t, p in e.tuples("llm_judged") if text(t) in chosen]
                st["judge"] += max(js, default=0.0)
                if e.tuples("llm_note") and chosen:
                    st["lore_lines"] += 1
                    st["info"] += max([v for _, t, v in e.tuples("llm_info") if text(t) in chosen], default=0.0)
                if args.show:
                    print(f"  [{c['name']}] {step['line']!r} ({step['reading']}) read {reading} -> "
                          f"{[str(x) for x in info['move']]} {text(info['reply'][0]) if info['reply'] else ''!r}")
        n = max(1, st["lines"])
        out[c["name"]] = {"lines": st["lines"], "read_right": round(st["read_right"] / n, 3), "first_round_pass": round(st["first_round"] / n, 3),
                          "rules_alone": round(st["rules_alone"] / n, 3), "judge": round(st["judge"] / n, 3),
                          "informative": round(st["info"] / max(1, st["lore_lines"]), 3), "seconds_per_line": round(st["seconds"] / n, 2)}
        print(c["name"], out[c["name"]], flush=True)
    record({"eval": args.adapter or "default", **out})


def guard(limit_gb: float):
    """This process kept within limit_gb (the machine is shared): MLX's allocations capped there, and
    a watchdog that stops the process - said on stderr - if its memory grows past it anyway."""
    import subprocess
    import threading
    limit = int(limit_gb * 2 ** 30)
    try:
        import mlx.core as mx
        mx.set_memory_limit(limit)
        mx.set_cache_limit(2 ** 30)
    except ImportError:
        mx = None

    def watch():
        while True:
            rss = int(subprocess.run(["ps", "-o", "rss=", "-p", str(os.getpid())], capture_output=True, text=True).stdout or 0) * 1024
            gpu = mx.get_active_memory() + mx.get_cache_memory() if mx else 0
            if max(rss, gpu) > limit:
                print(f"talk_train: {max(rss, gpu) / 2 ** 30:.1f} GB is past the limit of {limit_gb} GB - stopping", file=sys.stderr, flush=True)
                os._exit(3)
            time.sleep(2)
    threading.Thread(target=watch, daemon=True).start()


def main():
    WORK.mkdir(parents=True, exist_ok=True)
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", choices=["tasks", "check", "sft", "rl", "eval"])
    ap.add_argument("--steps", type=int, default=200)
    ap.add_argument("--group", type=int, default=8)
    ap.add_argument("--lr", type=float, default=1e-4)
    ap.add_argument("--epochs", type=int, default=2)
    ap.add_argument("--batch", type=int, default=8)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--start", default=None, help="rl: the adapter to start from (the fine-tuned one)")
    ap.add_argument("--out", default=None, help="the adapter's directory (default: <model>-talk beside the model)")
    ap.add_argument("--adapter", default=None, help="eval: the adapter (a directory, or off)")
    ap.add_argument("--chars", type=int, default=99)
    ap.add_argument("--show", action="store_true")
    ap.add_argument("--max-gb", type=float, default=12.0, help="the memory this process may use (it stops past it)")
    ap.add_argument("--data", default=None, help="the directory of the characters, answers and examples (default: llm/bench/)")
    a = ap.parse_args()
    if a.data:
        global CHARS, EVAL_CHARS, TASKS, ANSWERS, EXAMPLES, LOG
        d = Path(a.data)
        CHARS, EVAL_CHARS, TASKS, ANSWERS, EXAMPLES, LOG = (d / CHARS.name, d / EVAL_CHARS.name, d / TASKS.name, d / ANSWERS.name,
                                                            d / EXAMPLES.name, d / LOG.name)
    if a.stage != "eval":
        os.environ["PDL_LLM"] = "off"            # (no model loaded with the rules: this file's own, or none)
        os.environ["PDL_LLM_ADAPTER"] = "off"
    guard(a.max_gb)
    {"tasks": tasks, "check": check, "sft": sft, "rl": rl, "eval": evaluate}[a.stage](a)


if __name__ == "__main__":
    main()
