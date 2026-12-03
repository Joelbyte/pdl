"""A language model as external predicates (pdl/external.py), loaded once per process and
shared by every program that loads this file: each character of a game, each feature, the
same model given other contexts.

    :- use_python('llm_external.py').
    :- external chat(+list, -string).                         % chat(+Messages, -Reply)
    :- external pick(+list, +list, -string, -float).          % pick(+Messages, +Lines, -Line, -LogP)
    :- external propose(+list, +list, +int, -string, -float). % propose(+Messages, +Lines, +K, -Text, -LogP)
    :- external judge(+list, -float).                         % judge(+Messages, -P)
    :- external choose(+list, +list, -term, -float).          % choose(+Messages, +Options, -Option, -P)

Messages are a list of role(Text) terms - system("..."), user("..."), assistant("...") -
written into the model's chat template; the program builds them (who speaks, what is known,
what may be done), so one model serves any use. A last assistant("...") is the reply begun:
the model goes on from it.

  chat/2     the model's reply, greedy.
  pick/4     which of the lines the program gives the reply begins with: the likeliest few
             (a beam search over the lines' pieces: the model can write no other), each with
             its log probability - a reading of what was said, say, as one of the readings
             the program can act on.
  propose/5  up to K replies, each beginning with one of the lines (the model choosing among
             them, piece by piece) and going on in its own words to the end of the line; each
             with its mean log probability per piece. The first greedy, the others sampled
             (temperature 0.8, from the 40 likeliest pieces) with a seed taken from the input -
             a function of its input, as an external must be. The program gives the moves it
             allows; the words it checks (the model proposes, the logic verifies:
             examples/games/talk_llm.lp).
  judge/2    the model's probability of "yes" as the reply (to a question the program asks of
             it: does this reply say only what the notes say?).
  choose/4   a neural predicate in DeepProbLog's sense: each option the program offers, with
             the model's probability that it is the reply when the last message asks for one
             of them - the options listed in every cyclic order and averaged (small models
             favour a place in the list), each divided by its probability for an empty
             message (Zhao et al. 2021, contextual calibration).

The model: PDL_LLM_MODEL (a directory, or a name under ~/.cache/pdl-models), else the first of
CHOICES downloaded there (Qwen3-4B-Instruct-2507, Apache 2.0, the one trained for Ember Vaults;
SmolLM2-Instruct, Apache 2.0, smaller). Its adapter (bench/talk_train.py): PDL_LLM_ADAPTER (a
directory, or off), else <model>-talk beside it. Run by MLX on Apple GPUs (PDL_LLM_BACKEND=mlx,
the default where it is installed: the weights quantized to PDL_LLM_BITS = 4, converted once
beside the model's files) or by PyTorch through transformers elsewhere (PDL_LLM_BACKEND=torch;
PDL_LLM_DEVICE cuda, mps or cpu; the adapter merged into the weights). It starts loading when
this file is read (in the background) and stays. PDL_LLM=off - or in the browser (Pyodide), or
no model downloaded: no model, the predicates have no solutions, and a program falls back on
its rules - as when the model fails to load, or fails while it runs (said once on stderr).
"""
from __future__ import annotations

import collections
import contextlib
import json
import os
import sys
import threading
import zlib
from pathlib import Path

import numpy as np

from pdl.external import Atom, Term, external, resident

MODELS = Path(os.environ.get("PDL_MODELS", "~/.cache/pdl-models")).expanduser()
CHOICES = ("Qwen3-4B-Instruct-2507", "SmolLM2-1.7B-Instruct", "SmolLM2-360M-Instruct", "SmolLM2-135M-Instruct")
MOST = 64       # pieces of the model's own words at most (to the end of the line)
PENALTY = 1.1   # a piece already said in its own words: its logit divided (above 0) or multiplied by this
TEMPERATURE, TOP_K = 0.8, 40
BEAM = 2        # readings kept by pick/4 (the program acts on the likeliest; the next shows the margin)
PREFIXES = 4    # prompts whose caches are kept (a prompt that begins as one did is read from where it ended)
CACHE_MB = 768  # MLX's freed buffers kept for reuse at most (unbounded, they grew to 13 GB in a game), and
                # what is kept handed back after each call: a call's own scratch is well under it


def model_dir() -> Path | None:
    v = os.environ.get("PDL_LLM_MODEL")
    if v:
        p = Path(v).expanduser()
        return p if p.exists() else MODELS / v
    return next((MODELS / n for n in CHOICES if (MODELS / n / "config.json").exists()), None)


def adapter_dir(d: Path) -> Path | None:
    """The adapter trained for this model (bench/talk_train.py), if any."""
    v = os.environ.get("PDL_LLM_ADAPTER")
    if v == "off":
        return None
    p = Path(v).expanduser() if v else d.parent / f"{d.name}-talk"
    return p if (p / "adapters.safetensors").exists() else None


def quantized(d: Path) -> bool:
    """Already an MLX model with quantized weights (as downloaded: mlx-community/...)."""
    return "quantization" in json.loads((d / "config.json").read_text())


def mlx_dir(d: Path, bits: int) -> Path:
    """The model converted for MLX, its weights quantized: made once, kept beside its files."""
    if quantized(d):
        return d
    out = d.parent / f"{d.name}-mlx{bits}"
    if not (out / "config.json").exists():
        from mlx_lm import convert
        print(f"llm_external: converting {d.name} for MLX ({bits} bits) ...", file=sys.stderr)
        convert(hf_path=str(d), mlx_path=str(out), quantize=True, q_bits=bits, q_group_size=64)
    return out


# ---------------------------------------------------------------- the backends: logits, caches
class Mlx:
    """MLX (Apple's array framework: fused Metal kernels, quantized weights), through mlx_lm;
    the adapter applied as it runs. MLX's streams belong to the thread that made them, so the
    model is loaded and run on a thread of its own, whichever thread asks (the server answers on
    several; the model loads in the background)."""

    def __init__(self, d: Path, bits: int, adapter: Path | None, model=None):
        import mlx.core as mx
        from concurrent.futures import ThreadPoolExecutor
        self.mx = mx
        if model is not None:   # (a model already made, run on the caller's thread: training)
            self.pool, self.model = None, model
            return
        self.pool = ThreadPoolExecutor(1, thread_name_prefix="mlx")

        def load():
            from mlx_lm import load
            model = load(str(mlx_dir(d, bits)), adapter_path=str(adapter) if adapter else None)[0]
            if adapter is not None:
                fuse(model, FUSED_BITS)
            mx.set_cache_limit(CACHE_MB << 20)
            return model
        self.model = self.pool.submit(load).result()

    def release(self):
        """What MLX keeps of freed buffers, handed back (after a call)."""
        if self.pool is not None:
            self.run(self.mx.clear_cache)

    def run(self, fn, *args):
        return fn(*args) if self.pool is None else self.pool.submit(fn, *args).result()

    @contextlib.contextmanager
    def plain(self):
        """The model without its adapter, for a while (the judge: what the model was, not what it
        was trained to say) - where the adapter runs as layers of its own (training); fused into
        the weights (the game), the judge is the adapted model."""
        from mlx_lm.tuner.lora import LoRALinear
        if not hasattr(self, "_lora"):
            self._lora = [m for _, m in self.model.named_modules() if isinstance(m, LoRALinear)]
        scales = [m.scale for m in self._lora]
        for m in self._lora:
            m.scale = 0.0
        try:
            yield
        finally:
            for m, sc in zip(self._lora, scales):
                m.scale = sc

    def head(self, h):
        m = self.model
        if hasattr(m, "lm_head"):
            return m.lm_head(h)
        return m.model.embed_tokens.as_linear(h)

    def new_cache(self):
        from mlx_lm.models.cache import make_prompt_cache
        return self.run(make_prompt_cache, self.model)

    def forward(self, rows, cache, keep=1) -> np.ndarray:
        """rows: a batch of sequences of one length, read after the cache. The logits at the last
        `keep` positions of each (batch, keep, vocabulary), float32; the cache extended."""
        def go():
            mx = self.mx
            h = self.model.model(mx.array(rows), cache=cache)
            lg = self.head(h[:, -keep:, :]).astype(mx.float32)   # (the vocabulary's projection at those positions only)
            return np.array(lg)
        return self.run(go)

    def step(self, pieces, cache, want, top=TOP_K) -> Step:
        """One piece more for each row: of the next piece's distribution, only what decoding
        needs - the log normalizer, the `top` likeliest pieces and their logits, and the logits of
        the pieces each row asks for (`want`: those that keep it on a line) - worked out on the
        GPU; the cache extended."""
        def go():
            mx = self.mx
            h = self.model.model(mx.array([[t] for t in pieces]), cache=cache)
            lg = self.head(h[:, -1, :]).astype(mx.float32)
            return _summary(mx, lg, want, top)
        return self.run(go)

    def length(self, cache) -> int:
        return cache[0].offset

    def take(self, cache, rows, n=None):
        """A new cache: these rows of it (again and again, as listed), its first n positions."""
        def go():
            from mlx_lm.models.cache import KVCache
            mx = self.mx
            m = cache[0].offset if n is None else n
            idx = mx.array(rows)
            out = []
            for c in cache:
                c2 = KVCache()
                c2.keys, c2.values, c2.offset = c.keys[idx, :, :m, :], c.values[idx, :, :m, :], m
                out.append(c2)
            mx.eval([x for c in out for x in (c.keys, c.values)])
            return out
        return self.run(go)


FUSED_BITS = 8   # (the adapter fused into the weights, kept at this precision)


def fuse(model, bits):
    """The adapter added into the weights of each layer it adapts, and those weights quantized to
    `bits`: as fast as no adapter (applied as it runs, its 252 small layers more than double a
    step), and at 8 bits nearly all of what was trained is kept (at the base's 4 the rounding
    undoes most of it)."""
    import mlx.core as mx
    import mlx.nn as nn
    from mlx.utils import tree_unflatten
    from mlx_lm.tuner.lora import LoRALinear
    for name in [n for n, m in model.named_modules() if isinstance(m, LoRALinear)]:   # (a layer at a time: one layer's full weights at most)
        m = dict(model.named_modules())[name]
        lin = m.linear
        w = mx.dequantize(lin.weight, lin.scales, lin.biases, lin.group_size, lin.bits) if isinstance(lin, nn.QuantizedLinear) else lin.weight
        w = w + (m.scale * (m.lora_a @ m.lora_b)).T.astype(w.dtype)
        f = nn.Linear(w.shape[1], w.shape[0], bias="bias" in lin)
        f.weight = w
        if "bias" in lin:
            f.bias = lin.bias
        q = nn.QuantizedLinear.from_linear(f, group_size=64, bits=bits)
        mx.eval(q.parameters())
        model.update_modules(tree_unflatten([(name, q)]))
        del m, lin, w, f, q


class Torch:
    """PyTorch, through transformers: any model it reads; the adapter (trained by MLX) merged
    into the weights when it loads."""

    def __init__(self, d: Path, device: str, adapter: Path | None):
        import torch
        from transformers import AutoModelForCausalLM
        self.torch = torch
        self.dev = torch.device(device)
        dtype = torch.float32 if self.dev.type == "cpu" else torch.bfloat16
        self.model = AutoModelForCausalLM.from_pretrained(str(d), dtype=dtype).to(self.dev).eval()
        if adapter is not None:
            self.merge(adapter)

    def merge(self, adapter: Path):
        """W += scale (A B)^T for each adapted projection (mlx_lm's LoRA: y = x W^T + scale (x A) B)."""
        from safetensors.numpy import load_file
        torch = self.torch
        scale = json.loads((adapter / "adapter_config.json").read_text())["lora_parameters"]["scale"]
        w = load_file(str(adapter / "adapters.safetensors"))
        mods = dict(self.model.named_modules())
        with torch.no_grad():
            for k in w:
                if k.endswith(".lora_a"):
                    name = k[:-len(".lora_a")]
                    a, b = torch.from_numpy(w[k].astype(np.float32)), torch.from_numpy(w[name + ".lora_b"].astype(np.float32))
                    lin = mods[name]
                    lin.weight += (scale * (a @ b).T).to(lin.weight.dtype).to(self.dev)

    @contextlib.contextmanager
    def plain(self):   # (the adapter is merged into the weights: the judge is the adapted model here)
        yield

    def release(self):
        import torch
        if self.dev.type == "mps":
            torch.mps.empty_cache()
        elif self.dev.type == "cuda":
            torch.cuda.empty_cache()

    def step(self, pieces, cache, want, top=TOP_K) -> Step:
        torch = self.torch
        with torch.no_grad():
            lg = self.model(torch.tensor([[t] for t in pieces], device=self.dev), past_key_values=cache, use_cache=True,
                            logits_to_keep=1).logits[:, -1].float()
            return _summary(torch, lg, want, top)

    def new_cache(self):
        from transformers import DynamicCache
        return DynamicCache()

    def forward(self, rows, cache, keep=1) -> np.ndarray:
        torch = self.torch
        with torch.no_grad():
            out = self.model(torch.tensor(rows, device=self.dev), past_key_values=cache, use_cache=True, logits_to_keep=keep)
        return out.logits.float().cpu().numpy()

    def length(self, cache) -> int:
        return cache.get_seq_length()

    def take(self, cache, rows, n=None):
        import copy
        c = copy.deepcopy(cache)
        if n is not None:
            c.crop(n)
        c.batch_select_indices(self.torch.tensor(rows, device=self.dev))
        return c


Step = collections.namedtuple("Step", "norm top_pieces top_logits wanted")


def _summary(xp, lg, want, top) -> Step:
    """Of logits (rows, vocabulary) on the device (MLX or PyTorch: xp), what decoding needs, as
    NumPy: each row's log normalizer, its `top` likeliest pieces and their logits, the logits of
    the pieces it wants (padded)."""
    if xp is np:
        norm = np.logaddexp.reduce(lg, axis=-1)
        ti = np.argpartition(-lg, top - 1, axis=-1)[:, :top] if top else None
        tv = np.take_along_axis(lg, ti, axis=-1) if top else None
        n = max((len(w) for w in want), default=0)
        wv = np.take_along_axis(lg, np.array([list(w) + [0] * (n - len(w)) for w in want]), axis=-1) if n else None
    elif xp.__name__.startswith("mlx"):
        norm = xp.logsumexp(lg, axis=-1)
        ti = xp.argpartition(-lg, top - 1, axis=-1)[:, :top] if top else None
        tv = xp.take_along_axis(lg, ti, axis=-1) if top else None
        n = max((len(w) for w in want), default=0)
        wv = xp.take_along_axis(lg, xp.array([list(w) + [0] * (n - len(w)) for w in want]), axis=-1) if n else None
        xp.eval([x for x in (norm, ti, tv, wv) if x is not None])
    else:
        norm = xp.logsumexp(lg, -1)
        tv, ti = lg.topk(top, -1) if top else (None, None)
        n = max((len(w) for w in want), default=0)
        wv = lg.gather(-1, xp.tensor([list(w) + [0] * (n - len(w)) for w in want], device=lg.device)) if n else None
        norm, ti, tv, wv = (x.cpu() if x is not None else None for x in (norm, ti, tv, wv))
    a = lambda x: None if x is None else np.array(x)
    return Step(a(norm), a(ti), a(tv), a(wv))


def log_softmax(x: np.ndarray) -> np.ndarray:
    m = x.max(-1, keepdims=True)
    return x - m - np.log(np.exp(x - m).sum(-1, keepdims=True))


# ---------------------------------------------------------------- the model: decoding
class LM:
    """A model, a backend and its tokenizer: the chat template, a prefix cache, and the decoding
    every predicate uses - lines chosen among those given (letter by letter), then words of
    its own (greedy and seeded samples, a repetition penalty, log probabilities under the model)."""

    def __init__(self, d: Path, backend, name: str):
        from transformers import AutoTokenizer
        self.tk = AutoTokenizer.from_pretrained(str(d))
        self.b, self.name = backend, name
        ids = [self.tk.eos_token_id] + [self.tk.convert_tokens_to_ids(t) for t in ("<|im_end|>", "<|endoftext|>", "<|eot_id|>")]
        self.eos = {i for i in ids if isinstance(i, int) and i >= 0 and i != self.tk.unk_token_id}
        im_end = self.tk.convert_tokens_to_ids("<|im_end|>")
        self.end = im_end if im_end in self.eos else self.tk.eos_token_id   # (the end of a turn)
        self.lock = threading.Lock()   # (one call at a time: engines in several threads share it)
        self.prefixes: list = []
        self.plain_prefixes: list = []   # (the judge's: read without the adapter)
        self._pieces = None

    def encode(self, s: str) -> list:
        return self.tk.encode(s, add_special_tokens=False)

    def text(self, toks) -> str:
        return self.tk.decode(toks, skip_special_tokens=True)

    @staticmethod
    def begun(messages, lines):
        """A reply begun with a space ("intent: "): the space moved to the start of each line (as
        the tokenizer reads the words: " ask", not " " and "ask")."""
        if lines and messages and messages[-1][0] == "assistant":
            b = messages[-1][1]
            gap = b[len(b.rstrip(" ")):]
            if gap:
                return messages[:-1] + [("assistant", b.rstrip(" "))], [gap + x for x in lines]
        return messages, lines

    def prompt(self, messages) -> list:
        """The chat template's pieces for these (role, text) messages, the reply begun (with a
        last assistant message's text, when there is one)."""
        begun = ""
        if messages and messages[-1][0] == "assistant":
            begun, messages = messages[-1][1], messages[:-1]
        s = self.tk.apply_chat_template([{"role": r, "content": c} for r, c in messages], tokenize=False,
                                        add_generation_prompt=True, enable_thinking=False)
        return self.encode(s) + (self.encode(begun) if begun else [])

    def start(self, toks):
        """The prompt read - from where a recent prompt that began the same way left off (a
        character's persona and rules are read once, not every line). Its last logits, its cache."""
        best, n = None, 0
        for i, (t0, _) in enumerate(self.prefixes):
            m = next((j for j, (a, b) in enumerate(zip(t0, toks)) if a != b), min(len(t0), len(toks)))
            if m > n:
                best, n = i, m
        n = min(n, len(toks) - 1)   # (at least one piece read: its logits)
        if best is not None and n >= 16:
            cache = self.b.take(self.prefixes[best][1], [0], n)
            lg = self.b.forward([toks[n:]], cache)
        else:
            cache = self.b.new_cache()
            lg = self.b.forward([toks], cache)
        self.prefixes = [(tuple(toks), self.b.take(cache, [0]))] + [x for x in self.prefixes if x[0] != tuple(toks)][:PREFIXES - 1]
        return lg[0, -1], cache

    def pieces(self) -> dict:
        """Each text a piece can bring, and the pieces that bring it (the special ones aside): to
        hold the reply to lines letter by letter, however the model would split them."""
        if self._pieces is None:
            special = set(self.tk.all_special_ids) | self.eos
            texts = self.tk.batch_decode([[i] for i in range(len(self.tk))])
            by: dict = {}
            for i, t in enumerate(texts):
                if t and i not in special and "\ufffd" not in t:
                    by.setdefault(t, []).append(i)
            self._pieces, self._longest = by, max(map(len, by))
            self._newline = [i for t in ("\n", "\n\n") for i in by.get(t, [])]
            self._ends = [self.end] + self._newline   # (a reply's end: the turn's, or the line's)
            self._text_of = texts
        return self._pieces

    def onward(self, said: str, lines) -> dict:
        """The pieces that keep a reply begun with `said` on one of the lines: each, and the text
        it brings."""
        by, out = self.pieces(), {}
        for x in lines:
            if len(x) > len(said) and x.startswith(said):
                r = x[len(said):]
                for n in range(1, min(len(r), self._longest) + 1):
                    for t in by.get(r[:n], ()):
                        out[t] = r[:n]
        return out

    def pick(self, messages, lines, k=BEAM) -> list:
        """The likeliest of the lines as the reply (a beam search over the pieces that keep it on
        one of them: twice k kept), each with its log probability - its pieces', the end included.
        Each step asks the model only for the logits of the pieces that go on (Step)."""
        with self.lock:
            messages, spelt = self.begun(messages, lines)
            given = dict(zip(spelt, lines))
            ended = {x + "\n": g for x, g in given.items()}   # (the line's end written as a piece of it: ")\n")
            lines = spelt + list(ended)
            self.pieces()
            lg, cache = self.start(self.prompt(messages))
            beams = [(0.0, "")]
            onward = [self.onward("", lines)]
            st = _summary(np, lg[None], [list(onward[0]) + self._ends], 0)
            done: dict = {}
            while beams:
                cand = []
                for b, (s, said) in enumerate(beams):
                    ids, w, norm = list(onward[b]), st.wanted[b], st.norm[b]
                    if said in given:   # (it may end here)
                        end = float(np.logaddexp.reduce(w[len(ids):len(ids) + len(self._ends)])) - norm
                        done[given[said]] = np.logaddexp(done.get(given[said], -np.inf), s + end)
                    if said in ended:
                        done[ended[said]] = np.logaddexp(done.get(ended[said], -np.inf), s)
                    cand += [(s + float(w[j]) - norm, b, t, said + onward[b][t]) for j, t in enumerate(ids)]
                cand.sort(key=lambda x: -x[0])
                live, seen = [], set()
                for c in cand:   # (one way of writing each text: the likeliest)
                    if c[3] not in seen and len(live) < 2 * k:
                        seen.add(c[3])
                        live.append(c)
                best = sorted(done.values(), reverse=True)
                if len(best) >= k:   # (a line's probability only falls as it goes on)
                    live = [c for c in live if c[0] > best[k - 1]]
                if not live:
                    break
                cache = self.b.take(cache, [c[1] for c in live])
                onward = [self.onward(c[3], lines) for c in live]
                st = self.b.step([c[2] for c in live], cache, [list(o) + self._ends for o in onward], top=0)
                beams = [(c[0], c[3]) for c in live]
            return [(x, float(v)) for x, v in sorted(done.items(), key=lambda x: -x[1])[:k]]

    def generate(self, messages, lines=None, k: int = 1, greedy: bool = True, tokens: bool = False, seed=None, most: int = MOST):
        """k replies: each begins with one of the lines (none given: anything) - the model choosing
        among the pieces that keep it on one - then goes on in its own words to the end of the
        line; with its mean log probability per piece (under the model). The first greedy (unless
        greedy is False: all sampled, for training), the others sampled from the TOP_K likeliest
        pieces - with a seed from the prompt, so the same messages give the same replies. Each step
        asks the model only for what it needs (Step: the top pieces, the normalizer, the pieces on
        a line). Distinct replies only (tokens: every sample, and the prompt's pieces)."""
        with self.lock:
            messages, lines = self.begun(messages, lines)
            lines = list(lines or [])
            self.pieces()
            toks = self.prompt(messages)
            lg, cache = self.start(toks)
            cache = self.b.take(cache, [0] * k)
            rng = np.random.default_rng(zlib.crc32(repr((toks, lines, k, seed)).encode()))
            said = [""] * k               # (the line begun, while it is not done)
            free = [not lines] * k        # (in its own words)
            onward = [self.onward("", lines) if lines else {}] * k
            got = [[] for _ in range(k)]
            own = [0] * k                 # (where its own words begin)
            words = [""] * k              # (its own words, as text)
            lp = np.zeros(k)
            done = [False] * k
            s0 = 1 if greedy else 0
            want = lambda i: [] if free[i] or done[i] else list(onward[i])
            st = _summary(np, np.repeat(lg[None], k, 0), [want(i) for i in range(k)], TOP_K)

            def choose(i, z):
                if i < s0:
                    return int(np.argmax(z))
                top = np.argpartition(-z, TOP_K - 1)[:TOP_K] if len(z) > TOP_K else np.arange(len(z))
                p = np.exp((z[top] - z[top].max()) / TEMPERATURE)
                return int(top[rng.choice(len(top), p=p / p.sum())])

            for _ in range(max((len(x) for x in lines), default=0) + most):
                pick = []
                for i in range(k):
                    if done[i]:
                        pick.append(self.end)
                        continue
                    if not free[i]:
                        ids = list(onward[i])
                        z = st.wanted[i][:len(ids)]
                        j = choose(i, z)
                        t = ids[j]
                        lp[i] += z[j] - st.norm[i]
                        got[i].append(t)
                        said[i] += onward[i][t]
                        if said[i] in lines:
                            free[i], own[i] = True, len(got[i])
                    else:
                        ids, z0 = st.top_pieces[i], st.top_logits[i]
                        z = z0.copy()
                        mine = set(got[i][own[i]:])
                        if mine:   # (a piece already said made less likely; one outside the top only falls further)
                            hit = np.array([int(t) in mine for t in ids])
                            z[hit] = np.where(z[hit] > 0, z[hit] / PENALTY, z[hit] * PENALTY)
                        j = choose(i, z)
                        t = int(ids[j])
                        lp[i] += z0[j] - st.norm[i]
                        if t in self.eos:
                            done[i] = True
                        else:
                            got[i].append(t)
                            words[i] += self._text_of[t]
                            if "\n" in words[i].lstrip("\n"):
                                done[i] = True
                    pick.append(t)
                if all(done):
                    break
                for i in range(k):
                    if not free[i] and not done[i]:
                        onward[i] = self.onward(said[i], lines)
                st = self.b.step(pick, cache, [want(i) for i in range(k)], TOP_K)
            out = []
            for i in range(k):
                w = self.text(got[i][own[i]:]).strip("\n").split("\n")[0]
                out.append((self.text(got[i][:own[i]]) + w, got[i], float(lp[i]) / (len(got[i]) + 1)))
            if tokens:
                return toks, out
            best = {}
            for x, _, m in out:
                x = x.strip()
                if x and (x not in best or m > best[x]):
                    best[x] = m
            return list(best.items())

    def judge(self, messages) -> float:
        """The probability of yes, against no, as the reply's first word - asked of the model
        without its adapter (on MLX), so that a model trained against the judge does not judge
        itself; its own prefix cache (what was read with the adapter is not what is read without)."""
        with self.lock, self.b.plain():
            mine, self.prefixes = self.prefixes, self.plain_prefixes
            try:
                lg, _ = self.start(self.prompt(messages))
            finally:
                self.plain_prefixes, self.prefixes = self.prefixes, mine
            p = np.exp(log_softmax(lg[None])[0])
            ids = lambda ws: {t for w in ws for t in self.encode(w)[:1]}
            yes, no = p[list(ids(["Yes", "yes", " Yes"]))].sum(), p[list(ids(["No", "no", " No"]))].sum()
            return float(yes / (yes + no)) if yes + no > 0 else 0.5

    def reply(self, messages) -> str:
        r = self.generate(messages, k=1, most=96)
        return r[0][0] if r else ""

    def scores(self, messages, listed, options) -> np.ndarray:
        """Each option's log probability as the reply (its pieces, then the end of the turn)
        when the last message asks for one of the options, listed in this order."""
        role, last = messages[-1]
        lg, cache = self.start(self.prompt(messages[:-1] + [(role, last + "\nAnswer with one of: " + "; ".join(listed) + ".")]))
        first = log_softmax(lg[None])[0]
        end = next(iter(self.eos))
        out = []
        for o in options:
            seq = self.encode(o) + [end]
            s = float(first[seq[0]])
            if len(seq) > 1:
                lps = log_softmax(self.b.forward([seq[:-1]], self.b.take(cache, [0]), keep=len(seq) - 1)[0])
                s += float(lps[np.arange(len(seq) - 1), seq[1:]].sum())
            out.append(s)
        return np.array(out)

    def rank(self, messages, options, permute=True, calibrate=True) -> list:
        """Each option's probability as the reply, normalized over the options. Small models
        favour an option for where it is listed, and some options whatever is asked; so
        (permute) the options are listed in every cyclic order and their log probabilities
        averaged, and (calibrate, Zhao et al. 2021) each is divided by its probability when the
        last message says nothing ("N/A")."""
        with self.lock:
            orders = [options[i:] + options[:i] for i in range(len(options))] if permute else [options]
            lp = sum(self.scores(messages, o, options) for o in orders) / len(orders)
            if calibrate:
                role, _ = messages[-1]
                blank = messages[:-1] + [(role, "N/A")]
                lp = lp - sum(self.scores(blank, o, options) for o in orders) / len(orders)
            p = np.exp(lp - lp.max())
            return list(zip(options, (p / p.sum()).tolist()))


# ---------------------------------------------------------------- which model, loaded once
def _mlx_ok() -> bool:
    try:
        import mlx.core  # noqa: F401
        import mlx_lm  # noqa: F401
        return True
    except ImportError:
        return False


def _device() -> str:
    if os.environ.get("PDL_LLM_DEVICE"):
        return os.environ["PDL_LLM_DEVICE"]
    import torch
    return "cuda" if torch.cuda.is_available() else "mps" if torch.backends.mps.is_available() else "cpu"


DIR = model_dir()
BITS = int(os.environ.get("PDL_LLM_BITS", "4"))   # (the adapter is trained on the weights as quantized here)
BROWSER = sys.platform == "emscripten"   # (Pyodide: no model in the browser - the rules answer)


def available() -> bool:
    return (os.environ.get("PDL_LLM", "on") != "off" and not BROWSER and DIR is not None
            and (DIR / "config.json").exists())


def backend_name() -> str:
    return os.environ.get("PDL_LLM_BACKEND") or ("mlx" if _mlx_ok() else "torch")


def key():
    return ("llm", str(DIR), backend_name(), BITS, str(adapter_dir(DIR)) if DIR else None)


def _make() -> LM:
    adapter = adapter_dir(DIR)
    b = Mlx(DIR, BITS, adapter) if backend_name() == "mlx" else Torch(DIR, _device(), adapter)
    return LM(DIR, b, DIR.name + (f" + {adapter.name}" if adapter else ""))


_REPORTED: set = set()


def report(what, x):
    """A failure of the model's, said once (the rules answer without it)."""
    if what not in _REPORTED:
        _REPORTED.add(what)
        print(f"llm_external: {what} failed ({type(x).__name__}: {x}); the rules answer without the model",
              file=sys.stderr)


def model() -> LM | None:
    """The model, loaded once per process. None: no model - PDL_LLM=off, none downloaded, in the
    browser, or it failed to load (files missing or broken, no memory: said once, not tried again)."""
    if not available():
        return None
    try:
        return resident(key(), _make)
    except Exception as x:
        report(f"loading {DIR.name}", x)
        return None


def answers(what, m, fn) -> list:
    """The model's answers to one call - none if it fails while it runs (out of memory, ...):
    that call has no solutions, and the rules answer that line. Then the memory the call freed
    goes back."""
    try:
        return list(fn())
    except (RuntimeError, MemoryError, ValueError) as x:
        report(what, x)
        return []
    finally:
        with contextlib.suppress(Exception):
            m.b.release()


if available():   # (loading begins when the file is read: ready by the first call)
    resident(key(), _make, wait=False)
else:
    why = ("PDL_LLM=off" if os.environ.get("PDL_LLM") == "off" else "in the browser" if BROWSER else "none downloaded")
    print(f"llm_external: no language model ({why}): its predicates have no solutions", file=sys.stderr)


# ---------------------------------------------------------------- the predicates
def messages_of(ms) -> list:
    """role(Text) terms as (role, text) pairs."""
    out = []
    for x in ms:
        if not (isinstance(x, Term) and len(x.args) == 1 and isinstance(x.args[0], str)):
            raise TypeError(f"a message is role(Text) - system(\"...\"), user(\"...\"): got {x!r}")
        out.append((x.name, str(x.args[0])))
    return out


def lines_of(ls) -> list:
    return [str(x) for x in ls]


def option_text(o) -> str:
    """An option's text for the model: a string as it is, an atom or a term in words
    (sell_potion and sell(potion): "sell potion")."""
    if isinstance(o, Term):
        return " ".join([option_text(Atom(o.name))] + [option_text(a) for a in o.args])
    return o.replace("_", " ") if isinstance(o, Atom) else str(o)


@external("chat/2")
def chat(messages):
    ms = messages_of(messages)
    if (m := model()) is not None:
        yield from answers("chat/2", m, lambda: [(m.reply(ms),)])


@external("pick/4")
def pick(messages, lines):
    ms, ls = messages_of(messages), lines_of(lines)
    if ls and (m := model()) is not None:
        yield from answers("pick/4", m, lambda: m.pick(ms, ls))


@external("propose/5")
def propose(messages, lines, k):
    ms, ls = messages_of(messages), lines_of(lines)
    if ls and (m := model()) is not None:
        yield from answers("propose/5", m, lambda: m.generate(ms, ls, max(1, min(int(k), 16))))


@external("judge/2")
def judge(messages):
    ms = messages_of(messages)
    if (m := model()) is not None:
        yield from answers("judge/2", m, lambda: [(m.judge(ms),)])


@external("choose/4")
def choose(messages, options):
    ms = messages_of(messages)
    if (m := model()) is not None:
        ranked = answers("choose/4", m, lambda: m.rank(ms, [option_text(o) for o in options]))
        for o, (_, p) in zip(options, ranked):
            yield (o, p)
