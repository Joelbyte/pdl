"""The weights of llm.lp: Karpathy's stories260K (a 260K-parameter Llama trained on
TinyStories, https://huggingface.co/karpathy/tinyllamas, MIT licence) as Datalog facts.

    python examples/gpu/llm/llm_weights.py DIR            writes llm_weights.lp from DIR's
                                                      stories260K.bin and tok512.bin
    python examples/gpu/llm/llm_weights.py DIR --check    the reference: llama2.c's forward pass in
                                                      NumPy, a greedy story (its readme's)

The files are llama2.c's: a header of 7 int32 (dim, hidden, layers, heads, kv heads, vocab,
context), then float32 arrays (each matrix out x in, row by row); the vocabulary: the longest
piece's length, then per token its score, its length and its bytes.
"""
import struct
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent


def load(d: Path):
    b = (d / "stories260K.bin").read_bytes()
    dim, hidden, layers, heads, kv, vocab, ctx = struct.unpack("7i", b[:28])
    a = np.frombuffer(b, dtype=np.float32, offset=28)
    hs = dim // heads
    shapes = [("emb", (vocab, dim)), ("rms_att", (layers, dim)), ("wq", (layers, dim, dim)),
              ("wk", (layers, kv * hs, dim)), ("wv", (layers, kv * hs, dim)), ("wo", (layers, dim, dim)),
              ("rms_ffn", (layers, dim)), ("w1", (layers, hidden, dim)), ("w2", (layers, dim, hidden)),
              ("w3", (layers, hidden, dim)), ("rms_final", (dim,))]
    m, o = {}, 0
    for name, shape in shapes:
        n = int(np.prod(shape))
        m[name] = a[o:o + n].reshape(shape)
        o += n
    m["cfg"] = dict(dim=dim, hidden=hidden, layers=layers, heads=heads, kv=kv, vocab=abs(vocab), ctx=ctx)
    t = (d / "tok512.bin").read_bytes()
    o, pieces = 4, []
    while o < len(t):
        sc, n = struct.unpack("fi", t[o:o + 8])
        pieces.append((t[o + 8:o + 8 + n].decode("utf-8"), sc))
        o += 8 + n
    m["pieces"] = pieces
    return m


def from_facts(path: Path = HERE / "llm_weights.lp"):
    """The model as load() gives it, read back from the facts (what llm.lp computes with)."""
    import re
    text = path.read_text()
    cfg = {k: int(v) for k, v in re.findall(r"\b(dim|hidden|layers|heads|kv_heads|vocab)\((\d+)\)\.", text)}
    c = dict(dim=cfg["dim"], hidden=cfg["hidden"], layers=cfg["layers"], heads=cfg["heads"], kv=cfg["kv_heads"],
             vocab=cfg["vocab"])
    hs, L = c["dim"] // c["heads"], c["layers"]
    m = {"cfg": c, "emb": np.zeros((c["vocab"], c["dim"]), np.float32), "rms_final": np.zeros(c["dim"], np.float32)}
    for name in ("rms_att", "rms_ffn"):
        m[name] = np.zeros((L, c["dim"]), np.float32)
    for name, shape in (("wq", (c["dim"], c["dim"])), ("wk", (c["kv"] * hs, c["dim"])), ("wv", (c["kv"] * hs, c["dim"])),
                        ("wo", (c["dim"], c["dim"])), ("w1", (c["hidden"], c["dim"])), ("w3", (c["hidden"], c["dim"])),
                        ("w2", (c["dim"], c["hidden"]))):
        m[name] = np.zeros((L,) + shape, np.float32)
    for name, args in re.findall(r"^(emb|rms_att|rms_ffn|rms_final|wq|wk|wv|wo|w1|w2|w3)\(([^)]*)\)\.", text, re.M):
        *ix, v = args.split(",")
        ix = [int(i) for i in ix]
        if name in ("rms_att", "rms_ffn") or name[0] == "w":
            ix[0] -= 1   # (layers from 1)
        m[name][tuple(ix)] = float(v)
    unescape = {"\\n": "\n", '\\"': '"', "\\\\": "\\"}
    pieces = sorted((int(t), p, float(s)) for t, p, s in
                    re.findall(r'^piece\((\d+), "((?:[^"\\]|\\.)*)", ([-0-9.]+)\)\.', text, re.M))
    m["pieces"] = [(re.sub(r'\\[n"\\]', lambda e: unescape[e.group(0)], p), s) for _, p, s in pieces]
    return m


def encode(m, text):
    """llama2.c's encode: BOS, a space, the characters, then the best-scoring merge (the first
    of equals) until none is left."""
    ids = {p: i for i, (p, _) in enumerate(m["pieces"])}
    toks = [1, ids[" "]] + [ids[c] for c in text]
    while True:
        best = None
        for i in range(1, len(toks) - 1):
            t = ids.get(m["pieces"][toks[i]][0] + m["pieces"][toks[i + 1]][0])
            if t is not None and (best is None or m["pieces"][t][1] > best[0]):
                best = (m["pieces"][t][1], i, t)
        if best is None:
            return toks
        _, i, t = best
        toks[i:i + 2] = [t]


def forward(m, toks):
    """Logits at every position (the whole sequence at once, as llm.lp computes it)."""
    c = m["cfg"]
    hs, rep = c["dim"] // c["heads"], c["heads"] // c["kv"]
    n = len(toks)
    x = m["emb"][toks].astype(np.float64)

    def rms(x, w):
        return x / np.sqrt((x * x).mean(-1, keepdims=True) + 1e-5) * w

    pos = np.arange(n)[:, None]
    freq = 1.0 / 10000 ** (np.arange(0, hs, 2) / hs)
    cos, sin = np.cos(pos * freq), np.sin(pos * freq)

    def rope(v):   # (n, heads, hs): pairs (2i, 2i + 1) turned by pos * freq_i
        a, b = v[..., 0::2], v[..., 1::2]
        out = np.empty_like(v)
        out[..., 0::2] = a * cos[:, None] - b * sin[:, None]
        out[..., 1::2] = a * sin[:, None] + b * cos[:, None]
        return out

    for l in range(c["layers"]):
        h = rms(x, m["rms_att"][l])
        q = rope((h @ m["wq"][l].T).reshape(n, c["heads"], hs))
        k = rope((h @ m["wk"][l].T).reshape(n, c["kv"], hs))
        v = (h @ m["wv"][l].T).reshape(n, c["kv"], hs)
        k, v = np.repeat(k, rep, 1), np.repeat(v, rep, 1)
        s = np.einsum("phd,qhd->hpq", q, k) / np.sqrt(hs)
        s = np.where(np.tril(np.ones((n, n), bool)), s, -np.inf)
        p = np.exp(s - s.max(-1, keepdims=True))
        p /= p.sum(-1, keepdims=True)
        x = x + np.einsum("hpq,qhd->phd", p, v).reshape(n, c["dim"]) @ m["wo"][l].T
        h = rms(x, m["rms_ffn"][l])
        g, u = h @ m["w1"][l].T, h @ m["w3"][l].T
        x = x + (g / (1 + np.exp(-g)) * u) @ m["w2"][l].T
    return rms(x, m["rms_final"]) @ m["emb"].T


def story(m, prompt, n):
    toks = encode(m, prompt)
    for _ in range(n):
        toks.append(int(forward(m, toks)[-1].argmax()))
    return decode(m, toks)


def decode(m, toks):
    out = "".join(m["pieces"][t][0] for t in toks[1:])
    return out[1:] if out.startswith(" ") else out


def num(v) -> str:
    """the shortest decimal that is this float32 (pdl's floats are float32)"""
    return np.format_float_positional(np.float32(v), unique=True, trim="0")


def write(m, out: Path):
    c = m["cfg"]
    lines = [f"% The weights of stories260K (https://huggingface.co/karpathy/tinyllamas, MIT licence),",
             "% written by llm_weights.py: a Llama of 260K parameters trained on TinyStories.",
             "% Matrices are out x in: w(..., Out, In, W) is the weight from input In to output Out.",
             f"dim({c['dim']}). hidden({c['hidden']}). layers({c['layers']}). heads({c['heads']}). kv_heads({c['kv']}).",
             f"vocab({c['vocab']}).", ""]
    esc = {"\\": "\\\\", '"': '\\"', "\n": "\\n"}
    lines.append("% piece(T, Text, Score): token T's text and its merge score (higher merges first)")
    for i, (p, s) in enumerate(m["pieces"]):
        lines.append(f'piece({i}, "{"".join(esc.get(ch, ch) for ch in p)}", {num(s)}).')
    lines.append("% emb(T, D, W): token T's embedding (and, the classifier being tied, its logit's weights)")
    lines += [f"emb({t}, {d}, {num(m['emb'][t, d])})." for t in range(c["vocab"]) for d in range(c["dim"])]
    lines.append("% rms_att(L, D, W), rms_ffn(L, D, W), rms_final(D, W): the RMSNorms' gains (layers from 1)")
    for name in ("rms_att", "rms_ffn"):
        lines += [f"{name}({l + 1}, {d}, {num(m[name][l, d])})." for l in range(c["layers"]) for d in range(c["dim"])]
    lines += [f"rms_final({d}, {num(m['rms_final'][d])})." for d in range(c["dim"])]
    lines.append("% wq, wk, wv, wo (attention), w1, w3 (the gate and the up projection), w2 (down): (L, Out, In, W)")
    for name in ("wq", "wk", "wv", "wo", "w1", "w3", "w2"):
        a = m[name]
        lines += [f"{name}({l + 1}, {i}, {j}, {num(a[l, i, j])})." for l in range(a.shape[0])
                  for i in range(a.shape[1]) for j in range(a.shape[2])]
    out.write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    d = Path(sys.argv[1]).expanduser()
    m = load(d)
    if "--check" in sys.argv:
        print(story(m, "Once upon a time", 60))
    else:
        write(m, HERE / "llm_weights.lp")
        print(f"wrote {HERE / 'llm_weights.lp'}")
