"""A stand-in for the part of PyTorch that pdl uses on the CPU, written with NumPy.

pdl evaluates programs on PyTorch tensors. In a web browser (Pyodide) there is no PyTorch, but
there is NumPy, and on the CPU the engine needs only array operations that NumPy has. This
module provides them under PyTorch's names and semantics, so the engine runs unchanged:

    import sys, pdl.numpy_torch
    sys.modules["torch"] = pdl.numpy_torch     # before anything imports pdl.engine
    from pdl import Engine

Only the CPU device exists (torch.backends.mps.is_available() is False), so the GPU-resident
loop and the Metal kernels are never used. Tensors are an ndarray subclass; methods whose
PyTorch semantics differ from NumPy's (sort, split, nonzero, max with a dimension, reductions
returning 0-d tensors, scatter and index_add, squeeze) are redefined. tests/test_numpy_torch.py
runs the engine's tests on it.
"""
from __future__ import annotations

from collections import namedtuple

import numpy as np

__version__ = "numpy-stand-in"
np.seterr(all="ignore")   # (PyTorch does not warn on overflow, division by zero or NaN)

# ---------------------------------------------------------------- dtypes and devices
bool = np.dtype(np.bool_)          # noqa: A001 (PyTorch's names)
uint8 = np.dtype(np.uint8)
int8 = np.dtype(np.int8)
int16 = np.dtype(np.int16)
int32 = np.dtype(np.int32)
int64 = long = np.dtype(np.int64)
float32 = float = np.dtype(np.float32)   # noqa: A001
float64 = double = np.dtype(np.float64)
_DTYPES = {bool, uint8, int8, int16, int32, int64, float32, float64}


class device:
    def __init__(self, kind="cpu", index=None):
        kind = getattr(kind, "type", kind)
        if str(kind).split(":")[0] != "cpu":
            raise RuntimeError(f"only the CPU exists here, not {kind}")
        self.type, self.index = "cpu", None

    def __eq__(self, other):
        return getattr(other, "type", other) == "cpu"

    def __hash__(self):
        return hash("cpu")

    def __repr__(self):
        return "device(type='cpu')"

    __str__ = lambda self: "cpu"   # noqa: E731


_CPU = device("cpu")


class _Unavailable:
    """torch.backends.mps / torch.mps / torch.cuda: there is no GPU here."""
    @staticmethod
    def is_available():
        return False

    def __getattr__(self, name):
        return lambda *a, **k: 0


class backends:
    mps = _Unavailable()
    cuda = _Unavailable()


mps = _Unavailable()
cuda = _Unavailable()

# ---------------------------------------------------------------- tensors
_Sorted = namedtuple("sort", ["values", "indices"])
_MinMax = namedtuple("minmax", ["values", "indices"])


def _t(a):
    """An array (or a NumPy scalar) as a Tensor."""
    return np.asarray(a).view(Tensor)


def _i64(a):
    """Index results as int64, as PyTorch gives them (NumPy's are intp: int32 in a browser,
    where WebAssembly is 32-bit)."""
    return np.asarray(a).astype(np.int64, copy=False)


def _intp(a):
    """Counts and indices NumPy wants as intp (it refuses int64 on a 32-bit platform)."""
    return np.asarray(a).astype(np.intp, copy=False) if isinstance(a, np.ndarray) else a


def _dt(dtype):
    return None if dtype is None else np.dtype(dtype)


def _default_dtype(a: np.ndarray, ints: bool = True) -> np.ndarray:
    """PyTorch's defaults: Python floats are float32 (NumPy's are float64), and Python integers
    int64 (NumPy's are intp: int32 in a browser, where WebAssembly is 32-bit - and 2^61 - 1, the
    bound an overflow check compares with, wrapped round there, failing every product). ints:
    False for an array's own integers, which keep their type, as in PyTorch."""
    if a.dtype == np.float64:
        return a.astype(np.float32)
    if ints and a.dtype.kind == "i" and a.dtype.itemsize < 8:
        return a.astype(np.int64)
    return a


class _Size(int):
    """An element count that, called, gives the shape (PyTorch's size())."""
    def __new__(cls, n, shape):
        x = super().__new__(cls, n)
        x.shape = shape
        return x

    def __call__(self, dim=None):
        return self.shape if dim is None else self.shape[dim]


class Tensor(np.ndarray):
    """A NumPy array with PyTorch's tensor methods (CPU only)."""

    def __array_finalize__(self, obj):
        pass

    def __getattr__(self, name):
        """PyTorch's out-of-place twins of in-place methods: t.index_add(...) is
        t.clone().index_add_(...)."""
        if not name.endswith("_") and hasattr(Tensor, name + "_"):
            return lambda *a, **k: getattr(self.copy(), name + "_")(*a, **k)
        raise AttributeError(f"'Tensor' object has no attribute {name!r}")

    def __getitem__(self, key):
        r = super().__getitem__(key)
        return _t(r) if isinstance(r, np.generic) else r

    # (devices and dtypes)
    @property
    def device(self):
        return _CPU

    @property
    def is_cuda(self):
        return False

    def to(self, *args, **kw):
        dtype = kw.get("dtype")
        for a in args:
            if isinstance(a, np.dtype) or a in _DTYPES:
                dtype = a
        return self if dtype is None or np.dtype(dtype) == self.dtype else self.astype(dtype)

    def cpu(self):
        return self

    def cuda(self):
        raise RuntimeError("no CUDA here")

    def numpy(self):
        return np.asarray(self)

    def contiguous(self):
        return self if self.flags.c_contiguous else np.ascontiguousarray(self).view(Tensor)

    def clone(self):
        return self.copy()

    def detach(self):
        return self

    def long(self):
        return self.astype(np.int64).view(Tensor)

    def int(self):
        return self.astype(np.int32).view(Tensor)

    def bool(self):
        return self.astype(np.bool_).view(Tensor)

    def float(self):
        return self.astype(np.float32).view(Tensor)

    def numel(self):
        return int(np.ndarray.size.__get__(self))

    def dim(self):
        return self.ndim

    @property
    def size(self):
        """NumPy's element count, which is also PyTorch's size(): t.size == n, t.size(0)."""
        return _Size(np.ndarray.size.__get__(self), self.shape)

    def element_size(self):
        return self.itemsize

    def data_ptr(self):
        return self.__array_interface__["data"][0]

    def view(self, *args, **kw):
        if kw or len(args) == 0 or (len(args) == 1 and isinstance(args[0], type) and issubclass(args[0], np.ndarray)):
            return np.ndarray.view(self, *args, **kw)    # (NumPy's own uses)
        if len(args) == 1 and (isinstance(args[0], (np.dtype, type)) or args[0] in _DTYPES):
            return np.ndarray.view(self, args[0])         # (reinterpret the bits)
        shape = args[0] if len(args) == 1 and isinstance(args[0], (tuple, list)) else args
        return self.reshape(shape)

    # (reductions: 0-d tensors, PyTorch's dim= keyword)
    def _reduce(self, f, dim, keepdim):
        return _t(f(np.asarray(self), axis=tuple(dim) if isinstance(dim, list) else dim, keepdims=keepdim))

    def sum(self, dim=None, keepdim=False, dtype=None, axis=None, keepdims=False, out=None, **_):
        dim, keepdim = dim if axis is None else axis, keepdim or keepdims
        if isinstance(dim, list):   # (PyTorch: several dims as a list; NumPy: a tuple)
            dim = tuple(dim)
        r = np.asarray(self).sum(axis=dim, keepdims=keepdim, dtype=dtype)
        if dtype is None and self.dtype == np.bool_ or (dtype is None and self.dtype.kind in "iu"):
            r = np.asarray(r).astype(np.int64)
        return _t(r)

    def any(self, dim=None, keepdim=False, axis=None, keepdims=False, out=None, **_):
        return self._reduce(np.any, dim if axis is None else axis, keepdim or keepdims)

    def all(self, dim=None, keepdim=False, axis=None, keepdims=False, out=None, **_):
        return self._reduce(np.all, dim if axis is None else axis, keepdim or keepdims)

    def amax(self, dim=None, keepdim=False, axis=None, keepdims=False, out=None, **_):
        return self._reduce(np.max, dim if axis is None else axis, keepdim or keepdims)

    def amin(self, dim=None, keepdim=False, axis=None, keepdims=False, out=None, **_):
        return self._reduce(np.min, dim if axis is None else axis, keepdim or keepdims)

    def max(self, dim=None, keepdim=False, axis=None, keepdims=False, out=None, **_):
        if axis is not None or keepdims:   # (NumPy calling: NumPy's meaning)
            return self._reduce(np.max, axis, keepdims)
        if dim is None:
            return _t(np.asarray(self).max())
        return _MinMax(self._reduce(np.max, dim, keepdim), _t(_i64(self._reduce(np.argmax, dim, keepdim))))

    def min(self, dim=None, keepdim=False, axis=None, keepdims=False, out=None, **_):
        if axis is not None or keepdims:
            return self._reduce(np.min, axis, keepdims)
        if dim is None:
            return _t(np.asarray(self).min())
        return _MinMax(self._reduce(np.min, dim, keepdim), _t(_i64(self._reduce(np.argmin, dim, keepdim))))

    def cumsum(self, dim=0, dtype=None, axis=None, out=None):
        return cumsum(self, dim if axis is None else axis, dtype=dtype)

    def abs(self):
        return _t(np.abs(np.asarray(self)))

    def sign(self):
        return _t(np.sign(np.asarray(self)))

    # (a one-element tensor as a Python number, whatever its shape - as PyTorch allows; NumPy 2
    # only for 0-d arrays)
    def __int__(self):
        import builtins
        return builtins.int(np.asarray(self).reshape(-1)[0]) if self.size == 1 else builtins.int(np.asarray(self))

    def __float__(self):
        import builtins   # (float here is PyTorch's dtype)
        return builtins.float(np.asarray(self).reshape(-1)[0]) if self.size == 1 else builtins.float(np.asarray(self))

    def is_floating_point(self):
        return np.issubdtype(self.dtype, np.floating)

    def permute(self, *dims):
        if len(dims) == 1 and isinstance(dims[0], (list, tuple)):
            dims = dims[0]
        return _t(np.transpose(np.asarray(self), dims))

    # (PyTorch's versions of methods NumPy has with other meanings)
    def sort(self, dim=-1, descending=False, stable=False):
        return sort(self, dim=dim, descending=descending, stable=stable)

    def argsort(self, dim=-1, descending=False, stable=False):
        return argsort(self, dim=dim, descending=descending, stable=stable)

    def unique(self, **kw):
        return unique(self, **kw)

    def split(self, size, dim=0):
        return split(self, size, dim)

    def nonzero(self, as_tuple=False):
        return nonzero(self, as_tuple=as_tuple)

    def repeat_interleave(self, repeats, dim=None):
        return repeat_interleave(self, repeats, dim)

    def squeeze(self, dim=None, axis=None):
        dim = dim if axis is None else axis
        a = np.asarray(self)   # (NumPy functions on self would call these methods again)
        if dim is None:
            return _t(np.squeeze(a))
        return _t(np.squeeze(a, axis=dim)) if self.shape[dim] == 1 else self

    def repeat(self, *sizes):
        """PyTorch's repeat tiles the tensor (NumPy's repeat repeats each element)."""
        sizes = sizes[0] if len(sizes) == 1 and isinstance(sizes[0], (tuple, list)) else sizes
        return _t(np.tile(np.asarray(self), sizes))

    def unsqueeze(self, dim):
        return _t(np.expand_dims(np.asarray(self), dim))

    def expand(self, *sizes):
        sizes = sizes[0] if len(sizes) == 1 and isinstance(sizes[0], (tuple, list)) else sizes
        sizes = tuple(s if s != -1 else self.shape[i - len(sizes) + self.ndim] for i, s in enumerate(sizes))
        return _t(np.broadcast_to(np.asarray(self), sizes))

    def expand_as(self, other):
        return self.expand(other.shape)

    def narrow(self, dim, start, length):
        """A view of length entries along dim, from start (as PyTorch's)."""
        idx = [slice(None)] * self.ndim
        idx[dim] = slice(int(start), int(start) + int(length))
        return self[tuple(idx)]

    def clamp(self, min=None, max=None):   # noqa: A002
        return clamp(self, min, max)

    def clamp_(self, min=None, max=None):  # noqa: A002
        np.clip(np.asarray(self), min, max, out=np.asarray(self))
        return self

    def bincount(self, weights=None, minlength=0):
        return bincount(self, weights, minlength)

    # (in place)
    def fill_(self, v):
        self[...] = v
        return self

    def zero_(self):
        self[...] = 0
        return self

    def copy_(self, src):
        self[...] = np.asarray(src)
        return self

    def add_(self, other):
        self += other
        return self

    def masked_fill_(self, mask, v):
        self[np.asarray(mask)] = v
        return self

    def index_add_(self, dim, index, source):
        source, index = np.asarray(source), np.asarray(index)
        idx = list(np.indices(source.shape, sparse=True))   # (index picks positions along dim)
        idx[dim] = index.reshape([-1 if d == dim else 1 for d in range(source.ndim)])
        np.add.at(np.asarray(self), tuple(idx), source)
        return self

    def _along(self, dim, index):
        """Target positions of scatter: self[..., index[i, j], ...] with index along dim."""
        if index.ndim == 1 and dim == 0 and self.ndim == 1:
            return index
        idx = list(np.indices(index.shape, sparse=True))
        idx[dim] = index
        return tuple(idx)

    def scatter_(self, dim, index, src):
        index = np.asarray(index)
        if isinstance(src, np.ndarray):
            src = np.asarray(src)[tuple(slice(0, n) for n in index.shape)]
        np.asarray(self)[self._along(dim, index)] = src
        return self

    def scatter(self, dim, index, src):
        return self.copy().scatter_(dim, index, src)

    def scatter_reduce_(self, dim, index, src, reduce, include_self=True):
        index = np.asarray(index)
        src = np.asarray(src)[tuple(slice(0, n) for n in index.shape)]
        ufunc = {"sum": np.add, "prod": np.multiply, "amax": np.maximum, "amin": np.minimum}[reduce]
        at, a = self._along(dim, index), np.asarray(self)
        if not include_self and index.size:   # (targets that receive a value forget theirs)
            ident = {"sum": 0, "prod": 1}.get(reduce)
            if ident is None:
                info = np.iinfo(a.dtype) if a.dtype.kind in "iu" else np.finfo(a.dtype)
                ident = info.min if reduce == "amax" else info.max
            a[at] = ident
        ufunc.at(a, at, src)
        return self

    def scatter_reduce(self, dim, index, src, reduce, include_self=True):
        return self.copy().scatter_reduce_(dim, index, src, reduce, include_self)

    def scatter_add_(self, dim, index, src):
        return self.scatter_reduce_(dim, index, src, "sum")

    def scatter_add(self, dim, index, src):
        return self.copy().scatter_add_(dim, index, src)

    def __repr__(self):
        return f"tensor({np.asarray(self)!r})"


Size = tuple

# ---------------------------------------------------------------- creating tensors


def _shape(size):
    return tuple(size[0]) if len(size) == 1 and isinstance(size[0], (tuple, list)) else tuple(size)


def tensor(data, dtype=None, device=None, **_):
    a = np.array(np.asarray(data) if isinstance(data, np.ndarray) else data, dtype=_dt(dtype))
    return (a if dtype is not None else _default_dtype(a, not isinstance(data, np.ndarray))).view(Tensor)


def as_tensor(data, dtype=None, device=None):
    if isinstance(data, Tensor) and (dtype is None or np.dtype(dtype) == data.dtype):
        return data
    a = np.asarray(data, dtype=_dt(dtype))
    return (a if dtype is not None or isinstance(data, np.ndarray) else _default_dtype(a)).view(Tensor)


def from_numpy(a):
    return np.asarray(a).view(Tensor)


def is_tensor(x):
    return isinstance(x, Tensor)


def zeros(*size, dtype=None, device=None):
    return np.zeros(_shape(size), dtype=_dt(dtype) or np.float32).view(Tensor)


def ones(*size, dtype=None, device=None):
    return np.ones(_shape(size), dtype=_dt(dtype) or np.float32).view(Tensor)


def empty(*size, dtype=None, device=None):
    return np.empty(_shape(size), dtype=_dt(dtype) or np.float32).view(Tensor)


def full(size, fill_value, dtype=None, device=None):
    if dtype is None:
        dtype = np.bool_ if isinstance(fill_value, (np.bool_, type(True))) else \
            np.int64 if isinstance(fill_value, (int, np.integer)) else np.float32
    return np.full(_shape((size,)) if isinstance(size, int) else tuple(size), fill_value, dtype=dtype).view(Tensor)


def zeros_like(t, dtype=None, device=None):
    return np.zeros_like(t, dtype=_dt(dtype)).view(Tensor)


def ones_like(t, dtype=None, device=None):
    return np.ones_like(t, dtype=_dt(dtype)).view(Tensor)


def full_like(t, fill_value, dtype=None, device=None):
    return np.full_like(t, fill_value, dtype=_dt(dtype)).view(Tensor)


def empty_like(t, dtype=None, device=None):
    return np.empty_like(t, dtype=_dt(dtype)).view(Tensor)


def arange(start, end=None, step=1, dtype=None, device=None):
    if end is None:
        start, end = 0, start
    a = np.arange(start, end, step, dtype=_dt(dtype))
    return (a if dtype is not None else _default_dtype(a)).view(Tensor)


# ---------------------------------------------------------------- operations


def where(cond, a=None, b=None):
    if a is None:
        return tuple(_t(_i64(i)) for i in np.nonzero(cond))
    return _t(np.where(cond, a, b))


def cat(tensors, dim=0, out=None):
    return _t(np.concatenate([np.asarray(t) for t in tensors], axis=dim))


def stack(tensors, dim=0, out=None):
    return _t(np.stack([np.asarray(t) for t in tensors], axis=dim))


def sort(t, dim=-1, descending=False, stable=False):
    a = np.asarray(t)
    i = np.argsort(-a if descending and a.dtype != np.bool_ else a, axis=dim, kind="stable")
    if descending and a.dtype == np.bool_:
        i = np.argsort(~a, axis=dim, kind="stable")
    return _Sorted(_t(np.take_along_axis(a, i, axis=dim)), _t(_i64(i)))


def argsort(t, dim=-1, descending=False, stable=False):
    return sort(t, dim, descending, stable).indices


def searchsorted(sorted_sequence, values, right=False, side=None, out_int32=False):
    side = side or ("right" if right else "left")
    r = np.searchsorted(np.asarray(sorted_sequence), np.asarray(values), side=side)
    return _t(r.astype(np.int32 if out_int32 else np.int64))


def unique(t, sorted=True, return_inverse=False, return_counts=False, dim=None):  # noqa: A002
    a = np.asarray(t)
    r = np.unique(a, return_inverse=return_inverse, return_counts=return_counts, axis=dim)
    if not (return_inverse or return_counts):
        return _t(r)
    out = [_t(r[0])]
    k = 1
    if return_inverse:
        inv = r[k]
        out.append(_t(_i64(inv).reshape(a.shape if dim is None else a.shape[dim])))
        k += 1
    if return_counts:
        out.append(_t(_i64(r[k])))
    return tuple(out)


def nonzero(t, as_tuple=False):
    a = np.asarray(t)
    if a.ndim == 0:   # (a scalar: one row of no columns if it is nonzero, as PyTorch)
        n = 1 if a.item() else 0
        return tuple() if as_tuple else _t(np.zeros((n, 0), np.int64))
    idx = np.nonzero(a)
    if as_tuple:
        return tuple(_t(_i64(i)) for i in idx)
    return _t(_i64(np.stack(idx, axis=1)) if idx else np.zeros((0, 0), np.int64))


def minimum(a, b):
    return _t(np.minimum(a, b))


def maximum(a, b):
    return _t(np.maximum(a, b))


def isfinite(a):
    return _t(np.isfinite(a))


def clamp(t, min=None, max=None):   # noqa: A002
    return _t(np.clip(t, min, max))


def cumsum(t, dim=0, dtype=None):
    a = np.asarray(t)
    r = np.cumsum(a, axis=dim, dtype=dtype)
    return _t(r.astype(np.int64) if dtype is None and a.dtype.kind in "biu" else r)


def split(t, size, dim=0):
    a = np.asarray(t)
    n = a.shape[dim]
    sizes = [size] * (n // size) + ([n % size] if n % size else []) if isinstance(size, int) else list(size)
    cuts = np.cumsum(sizes)[:-1]
    return tuple(_t(p) for p in np.split(a, cuts, axis=dim))


def repeat_interleave(t, repeats=None, dim=None, output_size=None):
    if repeats is None:   # (one argument: the repeats; the result repeats each index)
        r = np.asarray(t)
        return _t(np.repeat(np.arange(len(r), dtype=np.int64), _intp(r)))
    return _t(np.repeat(np.asarray(t), _intp(repeats), axis=dim))


def div(a, b, rounding_mode=None):
    if rounding_mode == "floor":
        return _t(np.floor_divide(a, b))
    if rounding_mode == "trunc":
        q = np.asarray(a) / np.asarray(b)
        return _t(np.trunc(q).astype(np.result_type(a, b)))
    return _t(np.true_divide(a, b))


def remainder(a, b):
    return _t(np.remainder(a, b))


def fmod(a, b):   # (the remainder with the dividend's sign, as C's)
    return _t(np.fmod(a, b))


def _rounding(np_f):   # (an integer tensor stays as it is, as in PyTorch; NumPy would make it float)
    def g(t):
        a = np.asarray(t)
        return _t(a.copy() if a.dtype.kind in "biu" else np_f(a))
    g.__name__ = np_f.__name__
    return g


floor, ceil, trunc = _rounding(np.floor), _rounding(np.ceil), _rounding(np.trunc)


def sign(t):
    return _t(np.sign(np.asarray(t)))


def atan2(a, b):
    with np.errstate(all="ignore"):
        return _t(np.arctan2(np.asarray(a), np.asarray(b)))


def pow(a, b):   # noqa: A001
    return _t(np.power(np.asarray(a), np.asarray(b)))


def gcd(a, b):
    return _t(np.gcd(np.asarray(a), np.asarray(b)))


def bitwise_xor(a, b):
    return _t(np.bitwise_xor(np.asarray(a), np.asarray(b)))


def isin(elements, test_elements):
    return _t(np.isin(np.asarray(elements), np.asarray(test_elements)))


def meshgrid(*tensors, indexing="ij"):
    return tuple(_t(g) for g in np.meshgrid(*[np.asarray(t) for t in tensors], indexing=indexing))


def iinfo(dtype):
    return np.iinfo(_dt(dtype))


def equal(a, b):
    a, b = np.asarray(a), np.asarray(b)
    return a.shape == b.shape and builtins_bool(np.array_equal(a, b))


def gather(t, dim, index):
    return _t(np.take_along_axis(np.asarray(t), np.asarray(index), axis=dim))


def diagonal(t, offset=0, dim1=0, dim2=1):
    return _t(np.diagonal(np.asarray(t), offset, dim1, dim2))


def abs(t):   # noqa: A001
    return _t(np.abs(t))


def bincount(t, weights=None, minlength=0):
    return _t(_i64(np.bincount(_intp(np.asarray(t)), weights=weights, minlength=minlength)))


def manual_seed(_seed):
    pass


class no_grad:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def builtins_bool(x):
    import builtins
    return builtins.bool(x)


# float functions elementwise (pdl/arith.py's FLOAT1 names them): NumPy's, errors as NaN / inf
def _float1(np_name):
    f = getattr(np, np_name)

    def g(t):
        with np.errstate(all="ignore"):
            return _t(f(np.asarray(t)))
    g.__name__ = np_name
    return g


for _name, _np_name in (("sqrt", "sqrt"), ("sin", "sin"), ("cos", "cos"), ("tan", "tan"), ("asin", "arcsin"),
                        ("acos", "arccos"), ("atan", "arctan"), ("exp", "exp"), ("log", "log"), ("log2", "log2"),
                        ("sinh", "sinh"), ("cosh", "cosh"), ("tanh", "tanh"), ("asinh", "arcsinh"),
                        ("acosh", "arccosh"), ("atanh", "arctanh")):
    if _name not in globals():
        globals()[_name] = _float1(_np_name)


def add(a, b):
    return _t(np.add(np.asarray(a), np.asarray(b)))


def sub(a, b):
    return _t(np.subtract(np.asarray(a), np.asarray(b)))


def mul(a, b):
    return _t(np.multiply(np.asarray(a), np.asarray(b)))


def _binary(f):
    def g(a, b):
        return _t(f(np.asarray(a), np.asarray(b)))
    return g


for _name, _f in (("lt", np.less), ("le", np.less_equal), ("gt", np.greater), ("ge", np.greater_equal),
                  ("eq", np.equal), ("ne", np.not_equal)):
    if _name not in globals():
        globals()[_name] = _binary(_f)


def einsum(spec, *operands):
    return _t(np.einsum(spec, *[np.asarray(o) for o in operands]))
