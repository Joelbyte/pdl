"""Host <-> device traffic of the tensor path, batched.

On a GPU every read of a device value (a count that sizes the next step, a maximum, term
arguments to intern on the host) waits for all queued work: ~0.3 ms on MPS, and a boolean
mask index (rows[keep]) is such a read too; so is a plain host-to-device copy. Rule
evaluation and the inserts after it are therefore generators that yield the device values
they need next (`got = yield [t, ...]` receives them as numpy arrays) and index with counts
they were given (compact); `drive` runs several in lockstep and reads what all of them need
in one transfer, so an iteration waits about as often as its longest rule does, not as often
as all of its rules together. Copies to the device go without waiting (upload).
"""
from __future__ import annotations

import torch

I64 = torch.int64
_IN_FLIGHT: list = []   # sources of copies to the device not known to be done yet
STATS = {"reads": 0}     # batched reads from the device (see pdl/usage.py)


def upload(t: torch.Tensor, device) -> torch.Tensor:
    """t (on the host) on `device`, without waiting for the queued work. The copy reads t
    when it runs, so t is kept (and must not change) until the next read from the device."""
    if device.type == "cpu":
        return t
    _IN_FLIGHT.append(t)
    if len(_IN_FLIGHT) > 4096:     # (a bound on what is kept: wait for the queue now)
        if device.type == "mps":
            torch.mps.synchronize()
        _IN_FLIGHT.clear()
        return t.to(device)
    return t.to(device, non_blocking=True)


def fetch(ts: list) -> list:
    """Host copies (numpy) of device tensors, in one transfer (all flattened into one int64
    tensor, so integer and boolean values come back as int64 arrays of their shapes)."""
    if not ts:
        return []
    if all(t.device.type == "cpu" for t in ts):
        return [t.numpy() for t in ts]
    flat = torch.cat([t.reshape(-1).to(I64) for t in ts]).cpu().numpy()
    STATS["reads"] += 1
    _IN_FLIGHT.clear()   # (that read waited for every copy queued before it)
    out, k = [], 0
    for t in ts:
        m = t.numel()
        out.append(flat[k:k + m].reshape(t.shape))
        k += m
    return out


def run1(gen):
    """Run one such generator to its end, answering each request with its own transfer;
    its return value."""
    got = None
    try:
        while True:
            got = fetch(gen.send(got))
    except StopIteration as stop:
        return stop.value


def drive(gens: list, device) -> list:
    """Run generators in lockstep (one transfer per round for all of them); their results."""
    if device.type == "cpu":   # (reads cost nothing there: one at a time keeps memory low)
        return [run1(g) for g in gens]
    return run1(gather(gens))


def compact(keep: torch.Tensor, k: int) -> torch.Tensor:
    """Positions of the k true entries of a mask, without a device read (k is known)."""
    k = int(k)
    if keep.device.type == "cpu":
        return torch.nonzero(keep).reshape(-1)
    n = len(keep)
    if k == n:
        return torch.arange(n, device=keep.device)
    dest = torch.where(keep, torch.cumsum(keep.to(I64), 0) - 1, torch.full((n,), k, dtype=I64, device=keep.device))
    buf = torch.empty(k + 1, dtype=I64, device=keep.device)
    buf.scatter_(0, dest, torch.arange(n, dtype=I64, device=keep.device))
    return buf[:k]


def gather(gens: list):
    """Run sub-generators in lockstep inside a generator: one request per round for all of
    them (yield from gather([...]) returns their results)."""
    out, got, live = [None] * len(gens), [None] * len(gens), list(range(len(gens)))
    while live:
        reqs = []
        for i in live:
            try:
                reqs.append((i, gens[i].send(got[i])))
            except StopIteration as stop:
                out[i] = stop.value
        live = [i for i, _ in reqs]
        if not reqs:
            break
        vals, k = (yield [t for _, r in reqs for t in r]), 0
        for i, r in reqs:
            got[i] = vals[k:k + len(r)]
            k += len(r)
    return out
