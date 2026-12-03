"""SmolLM2-135M-Instruct (https://huggingface.co/HuggingFaceTB/SmolLM2-135M-Instruct, Apache
2.0) run by smollm.lp: the model's files read into the engine, and a conversation.

    python examples/gpu/smollm/smollm.py DIR                 chat (DIR: the downloaded model.safetensors,
                                                      tokenizer.json, config.json)
    python examples/gpu/smollm/smollm.py DIR --check         smollm.lp against the references below:
                                                      its pieces and its logits on a prompt
    python examples/gpu/smollm/smollm.py DIR --say "Hi!"     one reply, then the time it took

The weights are bfloat16 in model.safetensors (read here without the safetensors package: a
header of JSON, then the arrays) and become float32 tables (Engine.set_table) - no row of ids
each, no text to parse. The vocabulary: each piece a string of GPT-2's byte-level characters
(a byte as a printable character: the space is "Ġ"), the merges by rank.

The references: Hugging Face's tokenizer (its split into words, ASCII only, and byte-pair
merges by rank) in Python, and its Llama forward pass (the halves of each head turned, as
rope_interleaved false says) in NumPy, float64.
"""
from __future__ import annotations

import json
import re
import struct
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SYSTEM = "You are a helpful AI assistant named SmolLM, trained by Hugging Face"
IM_START, IM_END = 1, 2


# ---------------------------------------------------------------- the model's files
def tensors(d: Path) -> dict:
    """model.safetensors' arrays, as float32."""
    b = np.memmap(d / "model.safetensors", dtype=np.uint8, mode="r")   # (mapped: read as converted)
    n = struct.unpack("<Q", bytes(b[:8]))[0]
    head = json.loads(bytes(b[8:8 + n]))
    head.pop("__metadata__", None)
    out = {}
    for name, h in head.items():
        lo, hi = h["data_offsets"]
        raw = b[8 + n + lo:8 + n + hi]
        if h["dtype"] == "BF16":
            a = (raw.view(np.uint16).astype(np.uint32) << 16).view(np.float32)
        elif h["dtype"] == "F32":
            a = np.array(raw.view(np.float32))
        else:
            raise ValueError(f"{name}: {h['dtype']}")
        out[name] = a.reshape(h["shape"])
    return out


def load(d: Path) -> dict:
    """The configuration, the weights (stacked by layer) and the vocabulary."""
    cfg = json.loads((d / "config.json").read_text())
    t = tensors(d)
    L = cfg["num_hidden_layers"]
    lay = lambda part: np.stack([t.pop(f"model.layers.{i}.{part}.weight") for i in range(L)])   # (each layer's
    # arrays dropped once stacked: one copy of the weights at a time, 6.8 GB for 1.7B parameters)
    m = {"cfg": cfg, "emb": t["model.embed_tokens.weight"], "rms_final": t["model.norm.weight"],
         "rms_att": lay("input_layernorm"), "rms_ffn": lay("post_attention_layernorm"),
         "wq": lay("self_attn.q_proj"), "wk": lay("self_attn.k_proj"), "wv": lay("self_attn.v_proj"),
         "wo": lay("self_attn.o_proj"), "w1": lay("mlp.gate_proj"), "w3": lay("mlp.up_proj"),
         "w2": lay("mlp.down_proj")}
    tok = json.loads((d / "tokenizer.json").read_text())
    m["vocab"] = tok["model"]["vocab"]                       # piece -> id
    m["merges"] = [tuple(x.split(" ")) if isinstance(x, str) else tuple(x) for x in tok["model"]["merges"]]
    return m


def byte_chars() -> dict:
    """GPT-2's bytes_to_unicode: each byte a printable character (the printable ones themselves)."""
    bs = list(range(33, 127)) + list(range(161, 173)) + list(range(174, 256))
    cs, n = bs[:], 0
    for b in range(256):
        if b not in bs:
            bs.append(b)
            cs.append(256 + n)
            n += 1
    return {b: chr(c) for b, c in zip(bs, cs)}


# ---------------------------------------------------------------- the engine
def engine(m, device="cpu"):
    """smollm.lp with the model given: its tables and facts."""
    sys.path.insert(0, str(ROOT))
    from pdl.engine import Engine
    from pdl.parser import String
    from pdl.program import read
    e = Engine(read((HERE / "smollm.lp").read_text(), base=str(HERE)).text, device=device)
    c = m["cfg"]
    for name, v in (("dim", c["hidden_size"]), ("hidden", c["intermediate_size"]), ("layers", c["num_hidden_layers"]),
                    ("heads", c["num_attention_heads"]), ("kv_heads", c["num_key_value_heads"]),
                    ("rope_theta", int(c["rope_theta"]))):
        e.set_facts(name, [(v,)])
    e.set_table("emb", m["emb"])
    e.set_table("rms_final", m["rms_final"])
    for name in ("rms_att", "rms_ffn"):
        e.set_table(name, m[name], lo=(1, 0))
    for name in ("wq", "wk", "wv", "wo", "w1", "w2", "w3"):
        e.set_table(name, m[name], lo=(1, 0, 0))
    e.set_facts("piece", [(i, String(p)) for p, i in m["vocab"].items()])
    e.set_facts("merge", [(String(a), String(b), r) for r, (a, b) in enumerate(m["merges"])])
    e.set_facts("byte_char", [(b, String(c)) for b, c in byte_chars().items()])
    for p, k in (("seq", 2), ("kcache", 5), ("vcache", 5), ("part", 2), ("special", 2)):
        e.set_facts(p, [], arity=k)
    return e


def template(messages, first=True):
    """The chat template's parts: (special id) or (text), in order. A conversation going on
    (first False) starts after the <|im_end|> of the last reply."""
    out = []
    for i, (role, text) in enumerate(messages):
        if out or not first:
            out.append("\n")
        out += [IM_START, f"{role}\n{text}", IM_END]
    return out + ["\n", IM_START, "assistant\n"]


def give(e, parts):
    """The new parts of the conversation, as part/2 and special/2 facts."""
    from pdl.parser import String
    e.set_facts("part", [(k, String(p)) for k, p in enumerate(parts) if isinstance(p, str)], arity=2)
    e.set_facts("special", [(k, p) for k, p in enumerate(parts) if isinstance(p, int)], arity=2)


def step(e):
    """One run: the next piece and its text; the sequence and the cache carried on."""
    e.run()
    (t,), = e.tuples("next")
    said = [s.text for (s,) in e.tuples("said")]
    e.carry({"seq": "seq1", "kcache": "kcache1", "vcache": "vcache1"})
    give(e, [])
    return t, said[0] if said else ""


def reply(e, messages, first=True, most=120, out=None):
    """The assistant's reply to the new messages (greedy: the likeliest piece each time)."""
    give(e, template(messages, first))
    text = ""
    for _ in range(most):
        t, s = step(e)
        if t == IM_END:
            break
        text += s
        if out:
            out(s)
    return text


# ---------------------------------------------------------------- the references
_WORD = re.compile(r"""'s|'t|'re|'ve|'m|'ll|'d| ?[A-Za-z\x80-￿]+| ?[0-9]+| ?[^\sA-Za-z0-9\x80-￿]+|\s+(?!\S)|\s+""")


def ref_tokens(m, parts):
    """Hugging Face's tokenizing of the template's parts: digits split off one by one, the
    rest into GPT-2's words, each word's bytes merged by rank."""
    rank = {pair: r for r, pair in enumerate(m["merges"])}
    bc = byte_chars()
    out = []
    for p in parts:
        if isinstance(p, int):
            out.append(p)
            continue
        for chunk in re.split(r"(\d)", p):
            for w in _WORD.findall(chunk):
                s = [bc[b] for b in w.encode("utf-8") if b < 128]
                while len(s) > 1:
                    best = min(range(len(s) - 1), key=lambda i: rank.get((s[i], s[i + 1]), 1 << 30))
                    if (s[best], s[best + 1]) not in rank:
                        break
                    s[best:best + 2] = [s[best] + s[best + 1]]
                out += [m["vocab"][x] for x in s]
    return out


def ref_logits(m, toks):
    """The logits after the last position: Hugging Face's Llama, in NumPy (float64)."""
    c = m["cfg"]
    H, K, D = c["num_attention_heads"], c["num_key_value_heads"], c["hidden_size"]
    hs = D // H
    n = len(toks)
    x = m["emb"][toks].astype(np.float64)
    rms = lambda x, w: x / np.sqrt((x * x).mean(-1, keepdims=True) + c["rms_norm_eps"]) * w
    freq = 1.0 / c["rope_theta"] ** (np.arange(0, hs, 2) / hs)
    ang = np.arange(n)[:, None] * freq
    cos, sin = np.cos(np.concatenate([ang, ang], -1)), np.sin(np.concatenate([ang, ang], -1))
    turn = lambda t: t * cos[:, None] + np.concatenate([-t[..., hs // 2:], t[..., :hs // 2]], -1) * sin[:, None]
    mask = np.triu(np.full((n, n), -np.inf), 1)
    for l in range(c["num_hidden_layers"]):
        h = rms(x, m["rms_att"][l])
        q = turn((h @ m["wq"][l].T).reshape(n, H, hs))
        k = turn((h @ m["wk"][l].T).reshape(n, K, hs))
        v = (h @ m["wv"][l].T).reshape(n, K, hs)
        k, v = np.repeat(k, H // K, 1), np.repeat(v, H // K, 1)
        s = np.einsum("phd,qhd->hpq", q, k) / np.sqrt(hs) + mask
        a = np.exp(s - s.max(-1, keepdims=True))
        a /= a.sum(-1, keepdims=True)
        x = x + np.einsum("hpq,qhd->phd", a, v).reshape(n, D) @ m["wo"][l].T
        h = rms(x, m["rms_ffn"][l])
        g, u = h @ m["w1"][l].T, h @ m["w3"][l].T
        x = x + (g / (1 + np.exp(-g)) * u) @ m["w2"][l].T
    return rms(x[-1], m["rms_final"]) @ m["emb"].T.astype(np.float64)


def check(m, e):
    msgs = [("system", "You are Brannoc, a gruff shopkeeper."), ("user", "What's for sale? I've 25 coins, it's late!")]
    parts = template(msgs)
    give(e, parts)
    t0 = time.time()
    e.run()
    got_toks = [t for _, t in sorted(e.tuples("token"))]
    want_toks = ref_tokens(m, parts)
    print(f"pieces: {len(got_toks)}, as the reference: {got_toks == want_toks} ({time.time() - t0:.1f} s)")
    if got_toks != want_toks:
        inv = {i: p for p, i in m["vocab"].items()}
        print(" got ", [inv[t] for t in got_toks])
        print(" want", [inv[t] for t in want_toks])
    want = ref_logits(m, want_toks)
    got = np.full_like(want, -np.inf)
    for t, s in e.tuples("logit"):
        got[t] = s
    err = np.abs(got - want).max() / np.abs(want).max()
    print(f"logits: relative error {err:.1e}; next piece {e.tuples('next')}, the reference's {int(want.argmax())}")
    return got_toks == want_toks and err < 1e-3


if __name__ == "__main__":
    d = Path(sys.argv[1]).expanduser()
    t0 = time.time()
    m = load(d)
    e = engine(m)
    print(f"(loaded in {time.time() - t0:.1f} s)", file=sys.stderr)
    if "--check" in sys.argv:
        sys.exit(0 if check(m, e) else 1)
    if "--say" in sys.argv:
        msg = sys.argv[sys.argv.index("--say") + 1]
        t0 = time.time()
        text = reply(e, [("system", SYSTEM), ("user", msg)], out=lambda s: print(s, end="", flush=True))
        n = len([1 for _ in e.tuples("seq")])
        print(f"\n({time.time() - t0:.1f} s, {n} positions)", file=sys.stderr)
        sys.exit(0)
    first = True
    msgs = [("system", SYSTEM)]
    while True:
        try:
            line = input("> ")
        except EOFError:
            break
        msgs.append(("user", line))
        reply(e, msgs, first, out=lambda s: print(s, end="", flush=True))
        print()
        msgs, first = [], False
