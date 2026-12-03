"""Prolog's evaluable functions beyond + - * / min max div mod: their scalar semantics (constant
folding, the small path, the reference evaluator) and their tensor semantics (the engine).

    abs sign neg (unary -) float integer float_integer_part float_fractional_part
    floor ceiling round truncate msb  sqrt sin cos tan asin acos atan exp log log2
    sinh cosh tanh asinh acosh atanh                        (unary)
    ** ^ atan2 logb (log/2) gcd << >> xor                   (binary)

As everywhere in pdl, a value is an integer -2^61 <= n < 2^61 or a finite float32, and an
operation whose result is not one fails (the binding has no result) rather than raising an
error. Types follow ISO / SWI-Prolog: floor, ceiling, round, truncate and integer give
integers; ** and the transcendental functions give floats (** as in ISO: 2 ** 3 is 8.0); ^ gives
an integer for integers (2 ^ 10 is 1024), a float otherwise; abs, sign and unary minus keep the
type. An Expr of a unary function repeats its operand (Expr("sqrt", (x, x))).
"""
from __future__ import annotations

import math

import numpy as np
import torch

LIM = 1 << 61      # integers are -2^61 <= n < 2^61

FLOAT1 = {"sqrt": (math.sqrt, torch.sqrt), "sin": (math.sin, torch.sin), "cos": (math.cos, torch.cos),
          "tan": (math.tan, torch.tan), "asin": (math.asin, torch.asin), "acos": (math.acos, torch.acos),
          "atan": (math.atan, torch.atan), "exp": (math.exp, torch.exp), "log": (math.log, torch.log),
          "log2": (math.log2, torch.log2), "sinh": (math.sinh, torch.sinh), "cosh": (math.cosh, torch.cosh),
          "tanh": (math.tanh, torch.tanh), "asinh": (math.asinh, torch.asinh), "acosh": (math.acosh, torch.acosh),
          "atanh": (math.atanh, torch.atanh)}
_NP = {"asin": "arcsin", "acos": "arccos", "atan": "arctan", "asinh": "arcsinh", "acosh": "arccosh",
       "atanh": "arctanh"}
TO_INT = {"floor", "ceiling", "round", "truncate", "integer"}
KEEP1 = {"abs", "sign", "neg"}
OTHER1 = {"float", "float_integer_part", "float_fractional_part", "msb"}
UNARY = set(FLOAT1) | TO_INT | KEEP1 | OTHER1
BINARY = {"**", "^", "atan2", "logb", "gcd", "<<", ">>", "xor", "//", "rem"}
OPS = UNARY | BINARY
# result type: always a float / always an integer / that of the operands
FLOAT_RESULT = set(FLOAT1) | {"float", "float_integer_part", "float_fractional_part", "**", "atan2", "logb"}
INT_RESULT = TO_INT | {"msb", "gcd", "<<", ">>", "xor", "//", "rem"}
CONSTANTS = {"pi": float(np.float32(math.pi)), "e": float(np.float32(math.e)), "max_tagged_integer": LIM - 1,
             "epsilon": float(np.finfo(np.float32).eps)}   # (floats are float32)

# how Prolog writes them: name / arity (unary ones that clash with binary ones renamed here)
SOURCE = {**{op: (op, 1) for op in UNARY}, **{op: (op, 2) for op in BINARY},
          "neg": ("-", 1), "atan2": ("atan2", 2), "logb": ("log", 2)}
FROM_SOURCE = {(name, n): op for op, (name, n) in SOURCE.items()}
FROM_SOURCE[("atan", 2)] = "atan2"


def _f32(x) -> float | None:
    with np.errstate(all="ignore"):
        v = np.float32(x)
    return float(v) + 0.0 if np.isfinite(v) else None


def _int(r):
    return r if isinstance(r, int) and -LIM <= r < LIM else None


def scalar(op: str, a, b=None):
    """op on Python values (int, float; anything else fails): the value, or None."""
    if not (isinstance(a, (int, float)) and not isinstance(a, bool)):
        return None
    if op in BINARY and not (isinstance(b, (int, float)) and not isinstance(b, bool)):
        return None
    ints = type(a) is int and (op in UNARY or type(b) is int)
    try:
        if op in FLOAT1:   # (in float32, as the tensors compute it)
            with np.errstate(all="ignore"):
                return _f32(getattr(np, _NP.get(op, op))(np.float32(a)))
        if op in TO_INT:
            if type(a) is int:
                return _int(a)
            x = float(np.float32(a))
            if not math.isfinite(x):
                return None
            r = {"floor": math.floor, "ceiling": math.ceil, "truncate": math.trunc,
                 "round": lambda v: int(math.floor(abs(v) + 0.5)) * (1 if v >= 0 else -1),
                 "integer": lambda v: int(math.floor(abs(v) + 0.5)) * (1 if v >= 0 else -1)}[op](x)
            return _int(r)
        if op == "abs":
            return abs(a) if type(a) is int else _f32(abs(a))
        if op == "sign":
            return (1 if a > 0 else -1 if a < 0 else 0) if type(a) is int else _f32(math.copysign(1.0, a) if a != 0 else 0.0)
        if op == "neg":
            return _int(-a) if type(a) is int else _f32(-a)
        if op == "float":
            return _f32(a)
        if op == "float_integer_part":
            return _f32(math.trunc(float(a)))
        if op == "float_fractional_part":
            return _f32(float(np.float32(a)) - math.trunc(float(np.float32(a))))
        if op == "msb":
            return a.bit_length() - 1 if type(a) is int and a > 0 else None
        if op == "//":
            return _int(int(a / b) if abs(a) < 1 << 52 and abs(b) < 1 << 52 else
                        (abs(a) // abs(b)) * (1 if (a >= 0) == (b >= 0) else -1)) if ints and b != 0 else None
        if op == "rem":
            return a - b * (abs(a) // abs(b)) * (1 if (a >= 0) == (b >= 0) else -1) if ints and b != 0 else None
        if op == "**":
            with np.errstate(all="ignore"):
                return _f32(np.float32(a) ** np.float32(b))
        if op == "^":
            if ints:
                if b < 0 or (abs(a) > 1 and b * math.log2(abs(a)) >= 62):
                    return None
                return _int(a ** b)
            with np.errstate(all="ignore"):
                return _f32(np.float32(a) ** np.float32(b))
        if op == "atan2":
            return _f32(math.atan2(float(np.float32(a)), float(np.float32(b))))
        if op == "logb":
            return _f32(math.log(float(np.float32(b))) / math.log(float(np.float32(a))))
        if not ints:
            return None   # (gcd, shifts, xor: integers only)
        if op == "gcd":
            return math.gcd(a, b)
        if op == "<<":
            return (_int(a << b) if b < 64 else (0 if a == 0 else None)) if b >= 0 else None
        if op == ">>":
            return (a >> b if b < 64 else (0 if a >= 0 else -1)) if b >= 0 else None
        if op == "xor":
            return a ^ b
    except (ValueError, ZeroDivisionError, OverflowError):
        return None
    raise KeyError(op)


def float_result(op: str, args_floaty: list[bool]) -> bool:
    """Can op's result be a float, given which operands can be?"""
    if op in FLOAT_RESULT:
        return True
    if op in INT_RESULT:
        return False
    return any(args_floaty)


# ----------------------------------------------------------------------------- tensors
def ids(op: str, a: torch.Tensor, b: torch.Tensor, off: int = 0, need: list | None = None) -> torch.Tensor:
    """op on columns of value ids (integers 2(n + off), float ids 4k+3; -1: a failed value):
    result ids, -1 where the operation fails (need: see engine._int_ids)."""
    from .engine import _int_ids, float_of_ids, ids_of_float, is_float_id
    ia, fa = ((a & 1) == 0) & (a >= 0), is_float_id(a) & (a >= 0)
    ib, fb = ((b & 1) == 0) & (b >= 0), is_float_id(b) & (b >= 0)
    xa, xb = (a >> 1) - off, (b >> 1) - off        # (integer values, where ia / ib)
    fva, fvb = float_of_ids(a, off), float_of_ids(b, off)   # (float32 values of numbers)
    num_a, num_b = ia | fa, ib | fb

    def as_float(r, ok):
        ok = ok & torch.isfinite(r)
        return torch.where(ok, ids_of_float(torch.where(ok, r, 0.0)), -1)

    def as_int(r, ok):
        return _int_ids(torch.where(ok, r, 0), ok, off, need)

    if op in FLOAT1:
        return as_float(FLOAT1[op][1](fva), num_a)
    if op in TO_INT:
        r = {"floor": torch.floor, "ceiling": torch.ceil, "truncate": torch.trunc,
             "round": lambda v: torch.sign(v) * torch.floor(torch.abs(v) + 0.5),
             "integer": lambda v: torch.sign(v) * torch.floor(torch.abs(v) + 0.5)}[op](fva)
        okf = fa & torch.isfinite(r) & (r >= -float(LIM)) & (r < float(LIM))
        fint = as_int(torch.where(okf, r, 0.0).to(torch.int64), okf)
        return torch.where(ia, a, fint)
    if op in ("abs", "sign", "neg"):
        if op == "abs":
            ri, rf = torch.abs(xa), torch.abs(fva)
        elif op == "sign":
            ri, rf = (xa > 0).to(torch.int64) - (xa < 0).to(torch.int64), torch.sign(fva)
        else:
            ri, rf = -xa, -fva
        return torch.where(ia, as_int(ri, ia), as_float(rf, fa))
    if op == "float":
        return as_float(fva, num_a)
    if op == "float_integer_part":
        return as_float(torch.trunc(fva), num_a)
    if op == "float_fractional_part":
        return as_float(fva - torch.trunc(fva), num_a)
    if op == "msb":
        ok = ia & (xa > 0)
        r = torch.zeros_like(xa)
        v = torch.where(ok, xa, 1)
        for s in (32, 16, 8, 4, 2, 1):      # (the highest set bit, by halving)
            big = (v >> s) > 0
            r = r + torch.where(big, s, 0)
            v = torch.where(big, v >> s, v)
        return as_int(r, ok)
    if op == "**":
        return as_float(torch.pow(fva, fvb), num_a & num_b)
    if op == "^":
        both = ia & ib
        base, ex = torch.where(both, xa, 0), torch.where(both, xb, 0)
        mag = torch.abs(base)
        est = torch.where(mag > 1, ex.to(torch.float64) * torch.log2(mag.to(torch.float64).clamp(min=1)), 0.0)
        oki = both & (est < 61) & (ex >= 0)
        ri = torch.pow(torch.where(oki, base, 0), torch.where(oki, ex, 0))
        out_i = as_int(ri, oki)
        return torch.where(both, out_i, as_float(torch.pow(fva, fvb), num_a & num_b & ~both))
    if op == "atan2":
        return as_float(torch.atan2(fva, fvb), num_a & num_b)
    if op == "logb":
        return as_float(torch.log(fvb) / torch.log(fva), num_a & num_b)
    both = ia & ib
    if op == "gcd":
        return as_int(torch.gcd(torch.where(both, xa, 0), torch.where(both, xb, 0)), both)
    if op in ("//", "rem"):   # (truncating toward zero; rem takes the dividend's sign)
        okd = both & (xb != 0)
        q = torch.div(xa, torch.where(okd, xb, 1), rounding_mode="trunc")
        return as_int(q if op == "//" else xa - q * torch.where(okd, xb, 1), okd)
    if op == "<<":
        sh = torch.where(both, xb, 0).clamp(min=0, max=63)
        mag = torch.abs(xa)
        ok = both & (xb >= 0) & ((xa == 0) | ((xb < 61) & ((mag >> (61 - sh).clamp(min=0)) == 0)))
        return as_int(torch.where(ok, xa << sh, 0), ok)
    if op == ">>":
        okr = both & (xb >= 0)
        return as_int(torch.where(okr, xa >> torch.where(okr, xb, 0).clamp(max=63), 0), okr)
    if op == "xor":
        return as_int(torch.bitwise_xor(torch.where(both, xa, 0), torch.where(both, xb, 0)), both)
    raise KeyError(op)
