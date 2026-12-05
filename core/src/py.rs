//! The Python module `pdl_core` (pdl/core.py drives it): a stratum compiled from its IR, run on
//! relations kept here between runs (CoreRel: the engine keeps one per relation it reads, while
//! that relation is unchanged). Rows go in and out as int64 numpy arrays of ids (n x arity).

use std::collections::HashMap;
use std::time::{Duration, Instant};

use numpy::{PyArray1, PyArray2, PyArrayMethods, PyReadonlyArray2};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;

use rustc_hash::FxHashMap;

use crate::eval::{Host, Limits, Out, Stop, Stratum};
use crate::rel::{hash_vals, Rel};
use crate::value::{Arith, Id};

fn ids<'a>(a: &'a PyReadonlyArray2<'_, i64>) -> PyResult<&'a [Id]> {
    let s = a.as_slice().map_err(|_| PyValueError::new_err("rows must be a contiguous int64 array"))?;
    // (ids are non-negative: the same bits as u64)
    Ok(unsafe { std::slice::from_raw_parts(s.as_ptr() as *const Id, s.len()) })
}

fn array<'py>(py: Python<'py>, flat: Vec<Id>, arity: usize) -> PyResult<Bound<'py, PyArray2<i64>>> {
    let n = if arity == 0 { 0 } else { flat.len() / arity };
    let v: Vec<i64> = unsafe {
        let mut flat = std::mem::ManuallyDrop::new(flat);
        Vec::from_raw_parts(flat.as_mut_ptr() as *mut i64, flat.len(), flat.capacity())
    };
    PyArray1::from_vec(py, v).reshape([n, arity])
}

/// A relation the engine's stratum reads, here with its hash set and indexes.
#[pyclass(module = "pdl_core")]
pub struct CoreRel {
    rel: Rel,
}

#[pymethods]
impl CoreRel {
    #[new]
    fn new(arity: usize, rows: PyReadonlyArray2<'_, i64>) -> PyResult<Self> {
        Ok(CoreRel { rel: Rel::from_flat(arity, ids(&rows)?) })
    }

    fn __len__(&self) -> usize {
        self.rel.n
    }

    #[getter]
    fn arity(&self) -> usize {
        self.rel.arity
    }

    /// Its rows, a copy (n x arity int64).
    fn rows<'py>(&self, py: Python<'py>) -> PyResult<Bound<'py, PyArray2<i64>>> {
        array(py, self.rel.rows[..self.rel.n * self.rel.arity].to_vec(), self.rel.arity)
    }

    /// Its rows with no copy: an n x arity int64 array over this relation's own memory, which
    /// it keeps alive (and so never cleared for reuse: CoreProgram's pool takes only relations
    /// nothing else holds). Never written to (the engine never writes into facts in place).
    fn view<'py>(slf: Bound<'py, Self>) -> PyResult<Bound<'py, PyArray2<i64>>> {
        let py = slf.py();
        let (n, a, ptr) = {
            let r = slf.borrow();
            (r.rel.n, r.rel.arity, r.rel.rows.as_ptr())
        };
        if n == 0 || a == 0 {
            return array(py, Vec::new(), a);
        }
        // (ids are u64 here and int64 there: the same bits)
        let data: &[i64] = unsafe { std::slice::from_raw_parts(ptr as *const i64, n * a) };
        let v = numpy::ndarray::ArrayView2::from_shape((n, a), data)
            .map_err(|e| PyValueError::new_err(e.to_string()))?;
        Ok(unsafe { PyArray2::borrow_from_array(&v, slf.into_any()) })
    }

    /// Its rows' statistics, as Engine._note_base takes them: per column, may it hold a float,
    /// its largest id that is not a float, its largest id; and its largest integer value (off:
    /// the run's integer offset) - a carried state's, with no tensor made to find them.
    fn stats(&self, off: i64) -> (Vec<bool>, Vec<i64>, Vec<i64>, i64) {
        let a = self.rel.arity;
        let (mut isf, mut top_nf, mut top) = (vec![false; a], vec![-1i64; a], vec![-1i64; a]);
        let mut ints: Option<i64> = None;
        for i in 0..self.rel.n {
            for (c, &v) in self.rel.row(i).iter().enumerate() {
                let v = v as i64;
                if v & 3 == 3 {
                    isf[c] = true;
                } else if v > top_nf[c] {
                    top_nf[c] = v;
                }
                if v > top[c] {
                    top[c] = v;
                }
                if v & 1 == 0 {
                    let x = (v >> 1) - off;
                    ints = Some(ints.map_or(x, |m| m.max(x)));
                }
            }
        }
        (isf, top_nf, top, ints.unwrap_or(0))
    }

    /// Its rows as a page's values (a list of lists - pdl/web/server.py's rows_json): numbers made
    /// here, strings and terms encoded once (enc: id -> value) and kept in cache.
    fn encoded<'py>(&self, py: Python<'py>, cache: &mut EncCache, enc: Bound<'py, PyAny>) -> PyResult<Bound<'py, pyo3::types::PyList>> {
        cache.rows(py, &self.rel, 0..self.rel.n, &enc)
    }

    /// What changed since old, as a page's values: (its rows old lacks, old's rows it lacks) -
    /// diff and rows_json in one, no rows copied out. None: as many changed as are here, or
    /// more than half as many (2 x changes >= its rows: the whole answer is sent instead).
    #[allow(clippy::type_complexity)]
    fn diff_encoded<'py>(&self, py: Python<'py>, old: &CoreRel, cache: &mut EncCache, enc: Bound<'py, PyAny>)
                         -> PyResult<Option<(Bound<'py, pyo3::types::PyList>, Bound<'py, pyo3::types::PyList>)>> {
        if old.rel.arity != self.rel.arity {
            return Ok(None);
        }
        let new: Vec<usize> = (0..self.rel.n).filter(|&i| !old.rel.contains(self.rel.row(i))).collect();
        let gone: Vec<usize> = (0..old.rel.n).filter(|&i| !self.rel.contains(old.rel.row(i))).collect();
        if 2 * (new.len() + gone.len()) >= self.rel.n.max(1) && !(new.is_empty() && gone.is_empty()) {
            return Ok(None);
        }
        Ok(Some((cache.rows(py, &self.rel, new.into_iter(), &enc)?, cache.rows(py, &old.rel, gone.into_iter(), &enc)?)))
    }

    /// The same rows as another (as sets)?
    fn same_set(&self, other: &CoreRel) -> bool {
        self.rel.same_set(&other.rel)
    }

    /// What changed since an earlier version of it: (its rows that old lacks, old's rows it
    /// lacks), each n x arity - a page's scene sent as a difference, a hash lookup a row.
    fn diff<'py>(&self, py: Python<'py>, old: &CoreRel) -> PyResult<(Bound<'py, PyArray2<i64>>, Bound<'py, PyArray2<i64>>)> {
        let a = self.rel.arity;
        let side = |x: &Rel, y: &Rel| -> Vec<Id> {
            let mut out = Vec::new();
            for i in 0..x.n {
                let t = x.row(i);
                if !y.contains(t) {
                    out.extend_from_slice(t);
                }
            }
            out
        };
        let (new, gone) = if old.rel.arity == a { (side(&self.rel, &old.rel), side(&old.rel, &self.rel)) } else {
            (self.rel.rows[..self.rel.n * a].to_vec(), Vec::new())
        };
        Ok((array(py, new, a)?, array(py, gone, a)?))
    }
}

/// A page's values of ids, as pdl/web/server.py's enc makes them: integers and floats made here,
/// a string's or a term's asked of the engine once (enc) and kept - per engine and integer offset
/// (a new offset changes the integers inside terms).
#[pyclass(module = "pdl_core")]
pub struct EncCache {
    off: i64,
    map: FxHashMap<Id, Py<PyAny>>,
}

#[pymethods]
impl EncCache {
    #[new]
    fn new(off: i64) -> Self {
        EncCache { off, map: FxHashMap::default() }
    }

    #[getter]
    fn off(&self) -> i64 {
        self.off
    }

    fn __len__(&self) -> usize {
        self.map.len()
    }
}

impl EncCache {
    fn value<'py>(&mut self, py: Python<'py>, v: Id, enc: &Bound<'py, PyAny>) -> PyResult<Py<PyAny>> {
        let i = v as i64;
        if i & 1 == 0 {
            return Ok(((i >> 1) - self.off).into_pyobject(py)?.into_any().unbind());
        }
        if i & 3 == 3 {
            let d = pyo3::types::PyDict::new(py);
            d.set_item("f", crate::value::f32_of_key(v >> 2) as f64)?;
            return Ok(d.into_any().unbind());
        }
        if let Some(o) = self.map.get(&v) {
            return Ok(o.clone_ref(py));
        }
        let o = enc.call1((i,))?.unbind();
        self.map.insert(v, o.clone_ref(py));
        Ok(o)
    }

    fn rows<'py>(&mut self, py: Python<'py>, rel: &Rel, which: impl Iterator<Item = usize>, enc: &Bound<'py, PyAny>)
                 -> PyResult<Bound<'py, pyo3::types::PyList>> {
        let out = pyo3::types::PyList::empty(py);
        for i in which {
            let row = pyo3::types::PyList::empty(py);
            for &v in rel.row(i) {
                row.append(self.value(py, v, enc)?)?;
            }
            out.append(row)?;
        }
        Ok(out)
    }
}

/// The terms a run has met, per engine (its symbol table): made (functor code, arguments ->
/// id), taken apart (id -> functor code and arguments, or not a term) and their kinds - asked of
/// the engine once each (pdl/core.py's Host). Forgotten when the integer offset changes (the
/// arguments' ids shift).
///
/// New terms are made here: the symbol table's terms are mirrored (sync: its entries since the
/// last look, the table only grows), so a term is found here if the engine has it, and a new one
/// is numbered here - the next entries after the table's last, in order (pending) - and written
/// to the table in one batch (take, Host.write_terms) before Python reads anything: a built-in
/// call, a stratum of the engine's, the run's end. (pdl/small.py's Terms, in Rust.)
#[pyclass(module = "pdl_core")]
pub struct CoreTerms {
    off: i64,
    made: FxHashMap<(u32, Vec<Id>), Id>,
    parts: FxHashMap<Id, Option<(u32, Vec<Id>)>>,
    kinds: FxHashMap<Id, i64>,
    /// the symbol table's entries mirrored: 0..synced (pending ones numbered from synced)
    synced: usize,
    pending: Vec<(u32, Vec<Id>)>,
    /// atoms' and strings' texts (1 atom, 2 string) and the functors' names: the standard order
    texts: FxHashMap<Id, (u8, String)>,
    fnames: Vec<String>,
    arities: Vec<usize>,
    /// built-in calls' solutions from run to run (pdl/builtins.py's are functions of their
    /// arguments: the same ids in, the same out - while the integer offset is the same): per
    /// (built-in name, arity, arguments)
    calls: FxHashMap<(String, usize, Vec<Option<Id>>), Vec<Vec<Id>>>,
}

#[pymethods]
impl CoreTerms {
    #[new]
    fn new() -> Self {
        CoreTerms { off: 0, made: FxHashMap::default(), parts: FxHashMap::default(), kinds: FxHashMap::default(),
                    synced: 0, pending: Vec::new(), texts: FxHashMap::default(), fnames: Vec::new(), arities: Vec::new(),
                    calls: FxHashMap::default() }
    }

    fn __len__(&self) -> usize {
        self.made.len() + self.parts.len()
    }

    /// The symbol table's entries mirrored so far.
    #[getter]
    fn synced(&self) -> usize {
        self.synced
    }

    #[getter]
    fn off(&self) -> i64 {
        self.off
    }

    /// New terms not written to the symbol table yet.
    fn pending(&self) -> usize {
        self.pending.len()
    }

    /// Forget everything (a new integer offset: the arguments' ids are not what they were).
    fn reset(&mut self, off: i64) {
        *self = CoreTerms::new();
        self.off = off;
    }

    /// The symbol table's entries start.. (their functor codes; their arguments, a row each,
    /// -1 padded; the arity of each functor code): its terms mirrored.
    #[pyo3(signature = (start, fun, args, arity, names=Vec::new(), texts=Vec::new()))]
    fn sync(&mut self, start: usize, fun: numpy::PyReadonlyArray1<'_, i64>, args: PyReadonlyArray2<'_, i64>,
            arity: Vec<usize>, names: Vec<String>, texts: Vec<(usize, u8, String)>) -> PyResult<()> {
        if !self.pending.is_empty() || start != self.synced {
            return Err(PyValueError::new_err("CoreTerms.sync: terms pending, or not where it left off"));
        }
        if names.len() > self.fnames.len() {
            self.fnames = names;
        }
        if arity.len() > self.arities.len() {
            self.arities = arity.clone();
        }
        for (j, k, t) in texts {
            self.texts.insert(4 * j as Id + 1, (k, t));
        }
        let fun = fun.as_slice()?;
        let a = args.as_array();
        for (r, &code) in fun.iter().enumerate() {
            if code < 0 {
                continue;   // (a string's or an atom's entry)
            }
            let k = arity.get(code as usize).copied().unwrap_or(0);
            let row: Vec<Id> = (0..k).map(|p| a[[r, p]] as Id).collect();
            let id = 4 * (start + r) as Id + 1;
            self.parts.insert(id, Some((code as u32, row.clone())));
            self.made.insert((code as u32, row), id);
        }
        self.synced = start + fun.len();
        Ok(())
    }

    /// The new terms, to be written to the symbol table at entry `first` on: (first, codes,
    /// arguments) - taken: from here on they count as the table's.
    fn take(&mut self) -> (usize, Vec<u32>, Vec<Vec<i64>>) {
        let first = self.synced;
        let p = std::mem::take(&mut self.pending);
        self.synced += p.len();
        let (codes, args) = p.into_iter().map(|(c, a)| (c, a.into_iter().map(|x| x as i64).collect())).unzip();
        (first, codes, args)
    }
}

impl CoreTerms {
    /// The standard order of two ids (pdl/order.py: numbers by value, an integer after an equal
    /// float; atoms and strings by text; compound terms by arity, name, then arguments left to
    /// right) - None if an id is not one the mirror knows.
    fn std_cmp(&self, a: Id, b: Id) -> Option<std::cmp::Ordering> {
        use std::cmp::Ordering::*;
        let kind = |v: Id| -> Option<u8> {
            let i = v as i64;
            if i & 1 == 0 || i & 3 == 3 {
                return Some(0);
            }
            if let Some(Some((_, args))) = self.parts.get(&v) {
                return Some(if args.is_empty() { 1 } else { 3 });
            }
            self.texts.get(&v).map(|t| t.0)
        };
        let text = |v: Id| -> Option<&str> {
            if let Some(Some((code, _))) = self.parts.get(&v) {
                return self.fnames.get(*code as usize).map(|s| s.as_str());
            }
            self.texts.get(&v).map(|t| t.1.as_str())
        };
        let value = |v: Id| -> f64 {
            let i = v as i64;
            if i & 1 == 0 { ((i >> 1) - self.off) as f64 } else { crate::value::f32_of_key(v >> 2) as f64 }
        };
        let mut stack = vec![(a, b)];
        while let Some((x, y)) = stack.pop() {
            if x == y {
                continue;
            }
            let (kx, ky) = (kind(x)?, kind(y)?);
            if kx != ky {
                return Some(kx.cmp(&ky));
            }
            match kx {
                0 => {
                    let (fx, fy) = (x & 3 == 3, y & 3 == 3);
                    let o = if !fx && !fy { x.cmp(&y) } else { value(x).partial_cmp(&value(y))? };
                    if o != Equal {
                        return Some(o);
                    }
                    if fx != fy {
                        return Some(if fx { Less } else { Greater });   // (an equal float first)
                    }
                }
                1 | 2 => {
                    let o = text(x)?.cmp(text(y)?);
                    if o != Equal {
                        return Some(o);
                    }
                }
                _ => {
                    let (Some(Some((cx, ax))), Some(Some((cy, ay)))) = (self.parts.get(&x), self.parts.get(&y)) else { return None };
                    if ax.len() != ay.len() {
                        return Some(ax.len().cmp(&ay.len()));
                    }
                    let o = self.fnames.get(*cx as usize)?.as_str().cmp(self.fnames.get(*cy as usize)?.as_str());
                    if o != Equal {
                        return Some(o);
                    }
                    for (p, q) in ax.iter().zip(ay.iter()).rev() {
                        stack.push((*p, *q));
                    }
                }
            }
        }
        Some(Equal)
    }

    /// The code of functor name/k, if the table has it.
    fn code_of(&self, name: &str, k: usize) -> Option<u32> {
        self.fnames.iter().zip(&self.arities).position(|(n, &a)| n == name && a == k).map(|c| c as u32)
    }

    /// A collect table (pdl/core.py's fold_table, builtins.fold): the aux relation's rows grouped
    /// by keys and free variables (the first k + f columns), each group folded - count, sum, a
    /// list in the standard order (bag), without repeats (set), the least or greatest (with its
    /// first witness in the standard order: max_w, min_w) - rows (keys.., free.., result). None:
    /// a group this does not fold here (an id the mirror does not know, an integer too large).
    fn fold(&mut self, off: i64, rel: &Rel, kind: &str, k: usize, f: usize) -> Option<Rel> {
        use std::cmp::Ordering::*;
        let width = k + f;
        let ar = Arith::new(off);
        let mut ix: FxHashMap<&[Id], usize> = FxHashMap::default();
        let mut groups: Vec<Vec<usize>> = Vec::new();
        for i in 0..rel.n {
            let key = &rel.row(i)[..width];
            let g = *ix.entry(key).or_insert_with(|| {
                groups.push(Vec::new());
                groups.len() - 1
            });
            groups[g].push(i);
        }
        let is_num = |v: Id| v & 1 == 0 || v & 3 == 3;
        let value = |v: Id| -> f64 { if v & 1 == 0 { ((v as i64 >> 1) - off) as f64 } else { crate::value::f32_of_key(v >> 2) as f64 } };
        let (cons, nil) = match self.code_of("[|]", 2) {
            Some(c) => (Some(c), self.code_of("[]", 0).and_then(|n| self.made.get(&(n, Vec::new())).copied())),
            None => (None, None),
        };
        let mut out = Rel::new(width + 1);
        for rows in groups {
            let vals: Vec<Id> = rows.iter().map(|&i| rel.row(i)[width]).collect();
            let res: Id = match kind {
                "count" => ar.iid(vals.len() as i128)?,
                "sum" => {
                    if !vals.iter().all(|&v| is_num(v)) {
                        continue;   // (no result: the group fails)
                    }
                    let (mut i, mut fl): (i128, Option<f64>) = (0, None);
                    for &v in &vals {   // (as Python adds: integers until the first float)
                        match fl {
                            None if v & 1 == 0 => i += ((v as i64 >> 1) - off) as i128,
                            None => fl = Some(i as f64 + value(v)),
                            Some(x) => fl = Some(x + value(v)),
                        }
                    }
                    match fl {
                        None => ar.iid(i)?,
                        Some(x) => {
                            let x = x as f32;
                            if !x.is_finite() {
                                return None;
                            }
                            (crate::value::f32_key(x) << 2) | 3
                        }
                    }
                }
                "bag" | "bagof" | "set" | "setof" => {
                    let mut xs = vals.clone();
                    let mut ok = true;
                    xs.sort_by(|a, b| self.std_cmp(*a, *b).unwrap_or_else(|| { ok = false; Equal }));
                    if !ok {
                        return None;
                    }
                    if kind.starts_with("set") {
                        let mut u: Vec<Id> = Vec::with_capacity(xs.len());
                        for x in xs {
                            if u.last().map_or(true, |&l| self.std_cmp(l, x) != Some(Equal)) {
                                u.push(x);
                            }
                        }
                        xs = u;
                    }
                    let (c, n) = (cons?, nil?);
                    let mut acc = n;
                    for &x in xs.iter().rev() {
                        acc = self.make(c, &[x, acc]);
                    }
                    acc
                }
                "max" | "min" | "max_w" | "min_w" => {
                    let num = vals.iter().all(|&v| is_num(v));
                    let want = if kind.starts_with("max") { Greater } else { Less };
                    let cmp = |s: &Self, a: Id, b: Id| -> Option<std::cmp::Ordering> {
                        if num { value(a).partial_cmp(&value(b)) } else { s.std_cmp(a, b) }
                    };
                    let mut best = vals[0];
                    for &v in &vals[1..] {   // (the first of equal ones, as Python's max and min keep)
                        if cmp(self, v, best)? == want {
                            best = v;
                        }
                    }
                    if kind.ends_with("_w") {
                        let mut ws: Vec<Id> = Vec::new();
                        for &i in &rows {
                            let r = rel.row(i);
                            if r.len() > width + 1 && cmp(self, r[width], best)? == Equal {
                                ws.push(r[width + 1]);
                            }
                        }
                        let mut w = *ws.first()?;
                        for &x in &ws[1..] {
                            if self.std_cmp(x, w)? == Less {
                                w = x;
                            }
                        }
                        let code = self.code_of(&kind[..3], 2)?;
                        self.make(code, &[best, w])
                    } else {
                        best
                    }
                }
                _ => return None,
            };
            let mut row: Vec<Id> = rel.row(rows[0])[..width].to_vec();
            row.push(res);
            out.insert(&row);
        }
        Some(out)
    }

    /// A term's id: found, or numbered as the next new one.
    fn make(&mut self, code: u32, args: &[Id]) -> Id {
        let key = (code, args.to_vec());
        if let Some(&i) = self.made.get(&key) {
            return i;
        }
        let id = 4 * (self.synced + self.pending.len()) as Id + 1;
        self.pending.push((code, args.to_vec()));
        self.parts.insert(id, Some((code, args.to_vec())));
        self.made.insert(key, id);
        id
    }
}

/// The host of a run: the term cache, then the engine (a Python object with make, apart, kind
/// and call - pdl/core.py's Host); its first error ends the run.
struct PyHost<'a, 'py> {
    py: Python<'py>,
    obj: &'a Bound<'py, PyAny>,
    terms: &'a mut CoreTerms,
    err: Option<PyErr>,
    /// the stratum's call sites: (built-in name, arity)
    calls: &'a [(String, usize)],
}

impl<'a, 'py> PyHost<'a, 'py> {
    fn fail<T>(&mut self, e: PyErr) -> Option<T> {
        if self.err.is_none() {
            self.err = Some(e);
        }
        None
    }

    /// The new terms into the symbol table (Host.write_terms).
    fn write_terms(&mut self) -> PyResult<()> {
        if self.terms.pending.is_empty() {
            return Ok(());
        }
        let (first, codes, args) = self.terms.take();
        self.obj.call_method1("write_terms", (first, codes, args))?;
        Ok(())
    }

    /// The symbol table's entries made since (by a call) mirrored (Host.entries_since).
    fn read_terms(&mut self) -> PyResult<()> {
        let got = self.obj.call_method1("entries_since", (self.terms.synced,))?;
        if got.is_none() {
            return Ok(());
        }
        #[allow(clippy::type_complexity)]
        let (start, fun, args, arity, names, texts): (usize, numpy::PyReadonlyArray1<'_, i64>, PyReadonlyArray2<'_, i64>,
                                                      Vec<usize>, Vec<String>, Vec<(usize, u8, String)>) = got.extract()?;
        self.terms.sync(start, fun, args, arity, names, texts)
    }
}

impl<'a, 'py> Host for PyHost<'a, 'py> {
    fn make(&mut self, code: u32, args: &[Id]) -> Option<Id> {
        Some(self.terms.make(code, args))
    }

    fn apart(&mut self, id: Id) -> Option<Option<(u32, Vec<Id>)>> {
        if let Some(p) = self.terms.parts.get(&id) {
            return Some(p.clone());
        }
        match self.obj.call_method1("apart", (id as i64,)).and_then(|r| r.extract::<Option<(u32, Vec<i64>)>>()) {
            Ok(p) => {
                let p = p.map(|(c, a)| (c, a.into_iter().map(|x| x as Id).collect::<Vec<Id>>()));
                if let Some((c, a)) = &p {
                    self.terms.made.insert((*c, a.clone()), id);
                }
                self.terms.parts.insert(id, p.clone());
                Some(p)
            }
            Err(e) => self.fail(e),
        }
    }

    fn kind(&mut self, id: Id) -> Option<i64> {
        if let Some(&k) = self.terms.kinds.get(&id) {
            return Some(k);
        }
        if let Some(Some(_)) = self.terms.parts.get(&id) {
            return Some(2);   // (a compound term - one made here perhaps, not in the table yet)
        }
        match self.obj.call_method1("kind", (id as i64,)).and_then(|r| r.extract::<i64>()) {
            Ok(k) => {
                self.terms.kinds.insert(id, k);
                Some(k)
            }
            Err(e) => self.fail(e),
        }
    }

    fn order(&mut self, a: Id, b: Id) -> Option<std::cmp::Ordering> {
        if let Some(o) = self.terms.std_cmp(a, b) {
            return Some(o);
        }
        // (an id the mirror does not know: the engine's order - the new terms written first)
        if let Err(e) = self.write_terms() {
            return self.fail(e);
        }
        match self.obj.call_method1("order", (a as i64, b as i64)).and_then(|r| r.extract::<i64>()) {
            Ok(c) => Some(c.cmp(&0)),
            Err(e) => self.fail(e),
        }
    }

    fn call(&mut self, site: usize, args: &[Option<Id>]) -> Option<Vec<Vec<Id>>> {
        let Some((name, k)) = self.calls.get(site) else { return self.call_py(site, args) };
        let key = (name.clone(), *k, args.to_vec());
        if let Some(rows) = self.terms.calls.get(&key) {
            return Some(rows.clone());   // (asked before, in an earlier run: the same answer)
        }
        let got = self.call_py(site, args);
        if let Some(rows) = &got {
            if self.terms.calls.len() > 200_000 {
                self.terms.calls.clear();
            }
            self.terms.calls.insert(key, rows.clone());
        }
        got
    }
}

impl<'a, 'py> PyHost<'a, 'py> {
    fn call_py(&mut self, site: usize, args: &[Option<Id>]) -> Option<Vec<Vec<Id>>> {
        let a: Vec<Option<i64>> = args.iter().map(|x| x.map(|v| v as i64)).collect();
        let _ = self.py;
        // (the terms made so far written first - the call decodes its arguments - and what the
        // call interned mirrored after)
        if let Err(e) = self.write_terms() {
            return self.fail(e);
        }
        let res = self.obj.call_method1("call", (site, a)).and_then(|r| r.extract::<Vec<Vec<i64>>>());
        if let Err(e) = self.read_terms() {
            return self.fail(e);
        }
        match res {
            Ok(rows) => Some(rows.into_iter().map(|r| r.into_iter().map(|x| x as Id).collect()).collect()),
            Err(e) => self.fail(e),
        }
    }
}

/// A stratum compiled from its IR (pdl/core_ir.py: JSON) for the arities given.
#[pyclass(module = "pdl_core")]
pub struct CoreStratum {
    st: Stratum,
}

type Status<'py> = (&'static str, Option<i64>, Option<Vec<Bound<'py, PyArray2<i64>>>>, Option<Vec<Option<Bound<'py, PyArray2<i64>>>>>,
                    Option<Vec<Py<CoreRel>>>, Option<Vec<(i64, usize)>>);

impl CoreStratum {
    fn limits(limit: Option<u64>, timeout: Option<f64>) -> Limits {
        Limits { limit, deadline: timeout.map(|s| Instant::now() + Duration::from_secs_f64(s.max(0.0))) }
    }

    fn prepare_py(&self, py: Python<'_>, inputs: &[Py<CoreRel>]) -> PyResult<Vec<Vec<usize>>> {
        let bound: Vec<Bound<'_, CoreRel>> = inputs.iter().map(|r| r.bind(py).clone()).collect();
        self.prepare(&bound)
    }

    /// prepare, for handles as the Rust loop keeps them, into out (its vectors reused).
    fn prepare_into(&self, py: Python<'_>, inputs: &[Py<CoreRel>], out: &mut Vec<Vec<usize>>) -> PyResult<()> {
        if inputs.len() != self.st.inputs.len() {
            return Err(PyValueError::new_err("one CoreRel per input, in the order of .inputs"));
        }
        out.resize_with(inputs.len(), Vec::new);
        out.truncate(inputs.len());
        for o in out.iter_mut() {
            o.clear();
        }
        if inputs.len() > 128 {
            let got = self.prepare_py(py, inputs)?;
            *out = got;
            return Ok(());
        }
        let mut done: u128 = 0;   // (slots filled)
        for k in 0..inputs.len() {
            if done >> k & 1 == 1 || self.st.in_ix[k].is_empty() {
                continue;
            }
            let mut r = inputs[k].borrow_mut(py);   // (a relation in several slots: borrowed once)
            for j in k..inputs.len() {
                if j == k || inputs[j].as_ptr() == inputs[k].as_ptr() {
                    out[j].extend(self.st.in_ix[j].iter().map(|c| r.rel.index(c)));
                    done |= 1 << j;
                }
            }
        }
        Ok(())
    }

    fn prepare(&self, inputs: &[Bound<'_, CoreRel>]) -> PyResult<Vec<Vec<usize>>> {
        if inputs.len() != self.st.inputs.len() {
            return Err(PyValueError::new_err("one CoreRel per input, in the order of .inputs"));
        }
        // (one relation may stand in several slots - a state and the next state it was carried
        // from are one relation: Engine.carry - borrowed once, each slot's indexes made on it)
        let mut out: Vec<Vec<usize>> = vec![Vec::new(); inputs.len()];
        let mut done = vec![false; inputs.len()];
        for k in 0..inputs.len() {
            if done[k] {
                continue;
            }
            let mut r = inputs[k].borrow_mut();
            for j in k..inputs.len() {
                if j == k || inputs[j].as_ptr() == inputs[k].as_ptr() {
                    out[j] = self.st.in_ix[j].iter().map(|c| r.rel.index(c)).collect();
                    done[j] = true;
                }
            }
        }
        Ok(out)
    }

    fn status<'py>(&self, py: Python<'py>, res: Result<Out, Stop>, full: bool, narrow: &[Vec<usize>]) -> PyResult<Status<'py>> {
        Ok(match res {
            Ok(o) if !o.rels.is_empty() => {
                // (the relations themselves, as handles: their largest narrow id and rows gained)
                let ar = &self.st.own_arity;
                let heads: Vec<usize> = self.st.rules.iter().map(|r| ar[r.head]).collect();
                let extra = o.rule_rows.into_iter().enumerate()
                    .map(|(i, v)| v.map(|v| array(py, v, heads[i])).transpose())
                    .collect::<PyResult<Vec<_>>>()?;
                let tops: Vec<(i64, usize)> = o.rels.iter().enumerate()
                    .map(|(k, r)| (r.top(narrow.get(k).map(|c| c.as_slice()).unwrap_or(&[])), o.gained[k])).collect();
                let handles = o.rels.into_iter().map(|rel| Py::new(py, CoreRel { rel })).collect::<PyResult<Vec<_>>>()?;
                ("ok", Some(o.levels as i64), None, Some(extra), Some(handles), Some(tops))
            }
            Ok(o) => {
                let ar = &self.st.own_arity;
                let new = o.new.into_iter().enumerate().map(|(k, v)| array(py, v, ar[k])).collect::<PyResult<Vec<_>>>()?;
                let extra = if full {
                    let heads: Vec<usize> = self.st.rules.iter().map(|r| ar[r.head]).collect();
                    o.rule_rows.into_iter().enumerate()
                        .map(|(i, v)| v.map(|v| array(py, v, heads[i])).transpose())
                        .collect::<PyResult<Vec<_>>>()?
                } else {
                    o.left.into_iter().enumerate().map(|(k, v)| array(py, v, ar[k]).map(Some)).collect::<PyResult<Vec<_>>>()?
                };
                ("ok", Some(o.levels as i64), Some(new), Some(extra), None, None)
            }
            Err(Stop::Budget) => ("budget", None, None, None, None, None),
            Err(Stop::Rebias(v)) => ("rebias", Some(v as i64), None, None, None, None),
            Err(Stop::Limit(d)) => ("limit", Some(d as i64), None, None, None, None),
            Err(Stop::Cycle(d)) => ("cycle", Some(d as i64), None, None, None, None),
            Err(Stop::Timeout) => ("timeout", None, None, None, None, None),
            Err(Stop::Host) => ("host", None, None, None, None, None),
        })
    }
}

#[pymethods]
impl CoreStratum {
    #[new]
    fn new(ir: &str, arities: HashMap<String, usize>) -> PyResult<Self> {
        let v: serde_json::Value = serde_json::from_str(ir).map_err(|e| PyValueError::new_err(e.to_string()))?;
        let st = Stratum::compile(&v, &|p: &str| arities.get(p).copied()).map_err(|e| PyValueError::new_err(e.0))?;
        Ok(CoreStratum { st })
    }

    /// The relations it reads (not its own), in the order run_* take them.
    #[getter]
    fn inputs(&self) -> Vec<String> {
        self.st.inputs.clone()
    }

    #[getter]
    fn recursive(&self) -> bool {
        self.st.recursive()
    }

    /// From the base facts (own: per own predicate) to the fixpoint. Returns (status, value,
    /// new rows per own predicate, rows per rule): status "ok" (value: the levels), "budget",
    /// "rebias" (value: the integer), "limit" (value: the depth), "timeout".
    #[pyo3(signature = (inputs, own, off, limit, timeout, budget, kept, keep, host, terms, give=false, narrow=Vec::new()))]
    #[allow(clippy::too_many_arguments)]
    fn run_full<'py>(&self, py: Python<'py>, inputs: Vec<Bound<'py, CoreRel>>, own: Vec<PyReadonlyArray2<'py, i64>>, off: i64,
                     limit: Option<u64>, timeout: Option<f64>, budget: usize, kept: Vec<Option<PyReadonlyArray2<'py, i64>>>,
                     keep: bool, host: Bound<'py, PyAny>, terms: Bound<'py, CoreTerms>, give: bool,
                     narrow: Vec<Vec<usize>>) -> PyResult<Status<'py>> {
        let in_ix = self.prepare(&inputs)?;
        let refs: Vec<PyRef<'py, CoreRel>> = inputs.iter().map(|r| r.borrow()).collect();
        let rels: Vec<&Rel> = refs.iter().map(|r| &r.rel).collect();
        let own: Vec<&[Id]> = own.iter().map(ids).collect::<PyResult<_>>()?;
        let kept: Vec<Option<&[Id]>> = kept.iter().map(|k| k.as_ref().map(ids).transpose()).collect::<PyResult<_>>()?;
        let ar = Arith::new(off);
        let mut terms = terms.borrow_mut();
        if terms.off != off {
            return Err(PyValueError::new_err("CoreTerms: another integer offset (core.sync_terms first)"));
        }
        let mut h = PyHost { py, obj: &host, terms: &mut terms, err: None, calls: &self.st.calls };
        let res = self.st.run_full(&ar, &mut h, &rels, &in_ix, &own, &kept, keep, budget, &Self::limits(limit, timeout), give);
        if let Some(e) = h.err.take() {
            return Err(e);
        }
        drop(refs);
        self.status(py, res, true, &narrow)
    }

    /// A recursive stratum's delta expanded (own: its relations now; delta: per own predicate)
    /// until done or more than `exit` tuples wait. Returns (status, value, new rows, rows left)
    /// - value: the levels.
    #[pyo3(signature = (inputs, own, delta, off, depth0, exit, limit, timeout, host, terms))]
    #[allow(clippy::too_many_arguments)]
    fn run_delta<'py>(&self, py: Python<'py>, inputs: Vec<Bound<'py, CoreRel>>, own: Vec<PyReadonlyArray2<'py, i64>>,
                      delta: Vec<PyReadonlyArray2<'py, i64>>, off: i64, depth0: u64, exit: usize, limit: Option<u64>,
                      timeout: Option<f64>, host: Bound<'py, PyAny>, terms: Bound<'py, CoreTerms>) -> PyResult<Status<'py>> {
        let in_ix = self.prepare(&inputs)?;
        let refs: Vec<PyRef<'py, CoreRel>> = inputs.iter().map(|r| r.borrow()).collect();
        let rels: Vec<&Rel> = refs.iter().map(|r| &r.rel).collect();
        let own: Vec<&[Id]> = own.iter().map(ids).collect::<PyResult<_>>()?;
        let delta: Vec<&[Id]> = delta.iter().map(ids).collect::<PyResult<_>>()?;
        let ar = Arith::new(off);
        let mut terms = terms.borrow_mut();
        if terms.off != off {
            return Err(PyValueError::new_err("CoreTerms: another integer offset (core.sync_terms first)"));
        }
        let mut h = PyHost { py, obj: &host, terms: &mut terms, err: None, calls: &self.st.calls };
        let res = self.st.run_delta(&ar, &mut h, &rels, &in_ix, &own, &delta, depth0, exit, &Self::limits(limit, timeout));
        if let Some(e) = h.err.take() {
            return Err(e);
        }
        self.status(py, res, false, &[])
    }
}

/// A page's state after a run (pdl/web/server.py's _next_state): cur's rows less gone's, plus
/// add's that it does not hold - None if that is cur as it is; else (the rows: cur's kept, in
/// their order, then the new ones; a fingerprint of the set - its size and two sums of row
/// hashes, the same for the same rows in any order: the facts' version).
#[pyfunction]
#[pyo3(signature = (arity, cur, add=None, gone=None))]
#[allow(clippy::type_complexity)]
fn next_state<'py>(py: Python<'py>, arity: usize, cur: PyReadonlyArray2<'py, i64>, add: Option<PyRef<'py, CoreRel>>,
                   gone: Option<PyRef<'py, CoreRel>>) -> PyResult<Option<(Bound<'py, PyArray2<i64>>, (usize, i64, i64))>> {
    let c = ids(&cur)?;
    let n = if arity == 0 { 0 } else { c.len() / arity };
    let mut out: Vec<Id> = Vec::with_capacity(c.len());
    let mut kept = Rel::new(arity);
    let mut dropped = false;
    for i in 0..n {
        let t = &c[i * arity..(i + 1) * arity];
        if gone.as_ref().is_some_and(|g| g.rel.arity == arity && g.rel.contains(t)) {
            dropped = true;
            continue;
        }
        if kept.insert(t) {
            out.extend_from_slice(t);
        }
    }
    let mut grew = false;
    if let Some(a) = add.as_ref().filter(|a| a.rel.arity == arity) {
        for i in 0..a.rel.n {
            let t = a.rel.row(i);
            if kept.insert(t) {
                out.extend_from_slice(t);
                grew = true;
            }
        }
    }
    if !dropped && !grew {
        return Ok(None);
    }
    let rows = out.len() / arity.max(1);
    let (mut s1, mut s2) = (0u64, 0u64);
    for i in 0..rows {
        let h = hash_vals(out[i * arity..(i + 1) * arity].iter().copied());
        s1 = s1.wrapping_add(h);
        s2 = s2.wrapping_add((h ^ (h >> 29)).wrapping_mul(0xBF58476D1CE4E5B9));
    }
    Ok(Some((array(py, out, arity)?, (rows, s1 as i64, s2 as i64))))
}

/// Ids of one symbol table as another's (pdl/engine.py's set_from: a view and a program beside):
/// a string's or a term's, met once - their ids never change, so the map stays good.
#[pyclass(module = "pdl_core")]
pub struct IdMap {
    map: FxHashMap<Id, Id>,
}

#[pymethods]
impl IdMap {
    #[new]
    fn new() -> Self {
        IdMap { map: FxHashMap::default() }
    }

    fn add(&mut self, from: Vec<i64>, to: Vec<i64>) {
        for (a, b) in from.into_iter().zip(to) {
            self.map.insert(a as Id, b as Id);
        }
    }

    fn __len__(&self) -> usize {
        self.map.len()
    }
}

/// A relation's rows in another engine's ids: integers moved from offset from_off to to_off,
/// floats as they are, strings and terms by the map. (the relation, [], None); or (None, the ids
/// the map lacks - the engine interns them and adds them - , None); or (None, [], the smallest
/// integer) when one is below -to_off (the engine takes a larger offset first).
#[pyfunction]
#[allow(clippy::type_complexity)]
fn translate<'py>(py: Python<'py>, rel: PyRef<'py, CoreRel>, from_off: i64, to_off: i64, map: PyRef<'py, IdMap>)
                  -> PyResult<(Option<Py<CoreRel>>, Vec<i64>, Option<i64>)> {
    let r = &rel.rel;
    let mut missing: Vec<i64> = Vec::new();
    let mut seen: rustc_hash::FxHashSet<Id> = rustc_hash::FxHashSet::default();
    let mut low: Option<i64> = None;
    for &v in &r.rows[..r.n * r.arity] {
        let i = v as i64;
        if i & 1 == 0 {
            let n = (i >> 1) - from_off;
            if n < -to_off {
                low = Some(low.map_or(n, |l| l.min(n)));
            }
        } else if i & 3 != 3 && !map.map.contains_key(&v) && seen.insert(v) {
            missing.push(i);
        }
    }
    if !missing.is_empty() {
        return Ok((None, missing, None));
    }
    if low.is_some() {
        return Ok((None, Vec::new(), low));
    }
    let mut out = Rel::new(r.arity);
    out.rows.reserve(r.n * r.arity);
    let mut row = vec![0 as Id; r.arity];
    for i in 0..r.n {
        for (c, &v) in r.row(i).iter().enumerate() {
            let x = v as i64;
            row[c] = if x & 1 == 0 { (2 * ((x >> 1) - from_off + to_off)) as Id } else if x & 3 == 3 { v } else { map.map[&v] };
        }
        out.insert(&row);
    }
    let _ = py;
    Ok((Some(Py::new(py, CoreRel { rel: out })?), Vec::new(), None))
}

/// A collect table folded in Rust (CoreTerms.fold) - None: the engine folds it.
#[pyfunction]
fn fold_collect<'py>(py: Python<'py>, rel: PyRef<'py, CoreRel>, kind: &str, k: usize, f: usize, off: i64,
                     terms: Bound<'py, CoreTerms>) -> PyResult<Option<Py<CoreRel>>> {
    let got = terms.borrow_mut().fold(off, &rel.rel, kind, k, f);
    got.map(|r| Py::new(py, CoreRel { rel: r })).transpose()
}

/// next_state with the new state as a relation (pdl/web/server.py's _next_state): cur's rows (a
/// relation - none: empty) less gone's, plus add's - None if that is cur as it is; else (the new
/// state, its fingerprint). The state stays in Rust: the engine's facts view it (CoreRel.view).
#[pyfunction]
#[pyo3(signature = (arity, cur=None, add=None, gone=None))]
#[allow(clippy::type_complexity)]
fn next_state_rel<'py>(py: Python<'py>, arity: usize, cur: Option<PyRef<'py, CoreRel>>, add: Option<PyRef<'py, CoreRel>>,
                       gone: Option<PyRef<'py, CoreRel>>) -> PyResult<Option<(Py<CoreRel>, (usize, i64, i64))>> {
    let mut kept = Rel::new(arity);
    let mut dropped = false;
    if let Some(c) = cur.as_ref().filter(|c| c.rel.arity == arity) {
        kept.rows.reserve(c.rel.n * arity);
        for i in 0..c.rel.n {
            let t = c.rel.row(i);
            if gone.as_ref().is_some_and(|g| g.rel.arity == arity && g.rel.contains(t)) {
                dropped = true;
                continue;
            }
            kept.insert(t);
        }
    }
    let mut grew = false;
    if let Some(a) = add.as_ref().filter(|a| a.rel.arity == arity) {
        for i in 0..a.rel.n {
            if kept.insert(a.rel.row(i)) {
                grew = true;
            }
        }
    }
    if !dropped && !grew {
        return Ok(None);
    }
    let (mut s1, mut s2) = (0u64, 0u64);
    for i in 0..kept.n {
        let h = hash_vals(kept.row(i).iter().copied());
        s1 = s1.wrapping_add(h);
        s2 = s2.wrapping_add((h ^ (h >> 29)).wrapping_mul(0xBF58476D1CE4E5B9));
    }
    let n = kept.n;
    Ok(Some((Py::new(py, CoreRel { rel: kept })?, (n, s1 as i64, s2 as i64))))
}

#[pymodule]
fn pdl_core(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(next_state, m)?)?;
    m.add_function(wrap_pyfunction!(next_state_rel, m)?)?;
    m.add_function(wrap_pyfunction!(translate, m)?)?;
    m.add_function(wrap_pyfunction!(fold_collect, m)?)?;
    m.add_class::<IdMap>()?;
    m.add_class::<CoreRel>()?;
    m.add_class::<EncCache>()?;
    m.add_class::<CoreStratum>()?;
    m.add_class::<CoreTerms>()?;
    m.add_class::<CoreProgram>()?;
    Ok(())
}

// ----------------------------------------------------------------------------- the run's loop
/// A Rust stratum of a program: its compiled stratum, its host (terms, calls), its inputs' and
/// own predicates' ids, and the narrow columns of its own predicates (the key-width check).
struct Member {
    st: Py<CoreStratum>,
    host: Py<PyAny>,
    inputs: std::sync::Arc<[usize]>,
    narrow: std::sync::Arc<Vec<Vec<usize>>>,
    rows_max: Option<usize>,   // (its own limit: a counting stratum the dense path does better on a grid)
}

struct Entry {
    own: std::sync::Arc<[usize]>,
    rust: Option<Member>,
}

/// A program's run loop in Rust (pdl/engine.py: Engine._rust_loop): the strata in order, those
/// Rust runs compiled; which strata read each predicate; and a store of the relations as the
/// engine has them (each a CoreRel: a Rust stratum's result, or a copy of the engine's, asked for
/// once and kept until the engine says it changed). A run looks only at the strata it is given
/// and those reading what changed, in order: a Rust stratum it evaluates here, keeping the result
/// if its rows changed; any other stratum the engine looks at (visit), after it has been told
/// what the Rust strata did (apply).
#[pyclass(module = "pdl_core")]
pub struct CoreProgram {
    names: Vec<String>,
    ids: HashMap<String, usize>,
    strata: Vec<Entry>,
    readers: Vec<Vec<usize>>,
    store: Vec<Option<Py<CoreRel>>>,
    base: Vec<bool>,
    rows_max: usize,
    /// per predicate: a relation of its stratum's that nobody holds any more, cleared and reused
    /// when the stratum next runs (a game's steps: no allocation)
    pool: Vec<Option<Rel>>,
    /// per predicate: an emptied Python object of a relation nobody holds any more - the next
    /// result of its stratum goes in it (a game's steps: no object made or freed)
    pypool: Vec<Option<Py<CoreRel>>>,
    /// in steps: the engine is not told between strata - a collect table not folded here ends the step
    in_steps: bool,
    /// the last steps left a deferred stratum the engine must evaluate (Engine._rust_steps: a full run)
    stale: bool,
    /// an evaluation's vectors, kept for the next (a game's steps: none made); per stratum, its
    /// run's output buffers
    scratch_rels: Vec<Py<CoreRel>>,
    scratch_base: Vec<Vec<Id>>,
    scratch_pool: Vec<Option<Rel>>,
    scratch_ix: Vec<Vec<usize>>,
    outbufs: Vec<Vec<Vec<Id>>>,
    /// in steps: the store's entries as they were before this step changed them (undone if the
    /// step is the engine's; else their relations reused - the pool)
    undo: Option<Vec<(usize, Option<Py<CoreRel>>)>>,
    /// in steps: the strata seen in this step (stamp), the work in order (reused)
    seen: Vec<u32>,
    stamp: u32,
    heap: std::collections::BinaryHeap<std::cmp::Reverse<usize>>,
}

type Event = (usize, Vec<(String, Option<Py<CoreRel>>, i64, usize)>, u64, f64);
/// An event as eval makes it: predicates by id (named only when the engine is told: Event).
type RawEvent = (usize, Vec<(usize, Option<Py<CoreRel>>, i64, usize)>, u64, f64);

#[pymethods]
impl CoreProgram {
    /// names: every predicate; strata: per stratum (own ids, read ids, None | (CoreStratum, host,
    /// narrow columns per own predicate, its own rows_max or None)); rows_max: a Rust stratum
    /// reading more rows is the engine's (tensors).
    #[new]
    fn new(py: Python<'_>, names: Vec<String>, strata: Vec<(Vec<usize>, Vec<usize>, Option<(Py<CoreStratum>, Py<PyAny>, Vec<Vec<usize>>, Option<usize>)>)>,
           rows_max: usize) -> PyResult<Self> {
        let ids: HashMap<String, usize> = names.iter().enumerate().map(|(i, n)| (n.clone(), i)).collect();
        let mut readers = vec![Vec::new(); names.len()];
        let mut out = Vec::new();
        for (k, (own, reads, rust)) in strata.into_iter().enumerate() {
            for &q in &reads {
                readers[q].push(k);
            }
            let rust = match rust {
                None => None,
                Some((st, host, narrow, lim)) => {
                    let inputs = st.borrow(py).st.inputs.iter()
                        .map(|p| ids.get(p).copied().ok_or_else(|| PyValueError::new_err(format!("no id for {p}"))))
                        .collect::<PyResult<Vec<usize>>>()?;
                    Some(Member { st, host, inputs: inputs.into(), narrow: std::sync::Arc::new(narrow), rows_max: lim })
                }
            };
            out.push(Entry { own: own.into(), rust });
        }
        let n = names.len();
        let nstrata = out.len();
        Ok(CoreProgram { names, ids, strata: out, readers, store: (0..n).map(|_| None).collect(), base: vec![false; n], rows_max,
                         pool: (0..n).map(|_| None).collect(), pypool: (0..n).map(|_| None).collect(), in_steps: false,
                         stale: false,
                         scratch_rels: Vec::new(), scratch_base: Vec::new(), scratch_pool: Vec::new(), scratch_ix: Vec::new(),
                         outbufs: (0..nstrata).map(|_| Vec::new()).collect(),
                         undo: None, seen: Vec::new(), stamp: 0,
                         heap: std::collections::BinaryHeap::new() })
    }

    /// Does a change of these predicates reach a stratum not Rust's here (the engine's, or one
    /// reading a collect table, which the engine folds)? Over every stratum reading them,
    /// transitively - whether its inputs then change or not.
    fn reaches_engine(&self, preds: Vec<usize>) -> bool {
        let mut seen = vec![false; self.strata.len()];
        let mut stack: Vec<usize> = preds.iter().flat_map(|&p| self.readers[p].iter().copied()).collect();
        while let Some(k) = stack.pop() {
            if std::mem::replace(&mut seen[k], true) {
                continue;
            }
            if self.strata[k].rust.is_none() {
                return true;
            }
            for &q in self.strata[k].own.iter() {
                stack.extend(self.readers[q].iter().copied());
            }
        }
        false
    }

    /// Did the last steps leave a deferred stratum to the engine (it runs in full then)?
    #[getter]
    fn stale(&self) -> bool {
        self.stale
    }

    /// Forget every relation kept (the engine's relations are not what they were).
    fn reset(&mut self) {
        for s in self.store.iter_mut() {
            *s = None;
        }
    }

    /// The predicates that have base facts of their own (an own predicate's: given to the run).
    fn set_base(&mut self, preds: Vec<String>) {
        self.base.iter_mut().for_each(|b| *b = false);
        for p in preds {
            if let Some(&i) = self.ids.get(&p) {
                self.base[i] = true;
            }
        }
    }

    /// One run: start (strata to look at), dirty (predicates changed since the last run); visit(k)
    /// -> the predicates whose results the engine's look at k changed; apply(events) -> the
    /// predicates whose volatility changed; rel_of(name) -> its CoreRel as the engine has it;
    /// base_of(name) -> its base facts (rows). Returns the strata looked at, in order.
    #[pyo3(signature = (start, dirty, needed, off, limit, timeout, budget, visit, apply, rel_of, base_of, terms, full=false))]
    #[allow(clippy::too_many_arguments)]
    fn run<'py>(&mut self, py: Python<'py>, start: Vec<usize>, dirty: Vec<String>, needed: Option<Vec<bool>>, off: i64,
                limit: Option<u64>, timeout: Option<f64>, budget: usize, visit: Bound<'py, PyAny>, apply: Bound<'py, PyAny>,
                rel_of: Bound<'py, PyAny>, base_of: Bound<'py, PyAny>, terms: Bound<'py, CoreTerms>,
                full: bool) -> PyResult<Vec<usize>> {
        use std::cmp::Reverse;
        use std::collections::BinaryHeap;
        let mut heap: BinaryHeap<Reverse<usize>> = start.into_iter().map(Reverse).collect();
        for p in &dirty {
            if let Some(&i) = self.ids.get(p) {
                self.store[i] = None;
                heap.extend(self.readers[i].iter().map(|&k| Reverse(k)));
            }
        }
        let mut done = vec![false; self.strata.len()];
        let mut looked = Vec::new();
        let mut events: Vec<Event> = Vec::new();
        let lim = CoreStratum::limits(limit, timeout);
        if terms.borrow().off != off {
            return Err(PyValueError::new_err("CoreTerms: another integer offset (core.sync_terms first)"));
        }
        while let Some(Reverse(k)) = heap.pop() {
            if done[k] {
                continue;
            }
            done[k] = true;
            looked.push(k);
            let wanted = needed.as_ref().map_or(true, |n| n[k]);
            let mut python = self.strata[k].rust.is_none() || !wanted;
            if !python {
                let mut more = Vec::new();
                match self.eval(py, k, off, &lim, budget, &rel_of, &base_of, &terms, &apply, &mut events, &mut more, full)? {
                    Some(((k, preds, levels, secs), changed)) => {
                        let ev: Event = (k, preds.into_iter().map(|(q, h, top, gained)| (self.names[q].clone(), h, top, gained)).collect(),
                                         levels, secs);
                        for &q in changed.iter().chain(more.iter()) {
                            heap.extend(self.readers[q].iter().map(|&j| Reverse(j)));
                        }
                        events.push(ev);
                    }
                    None => {
                        for &q in &more {
                            heap.extend(self.readers[q].iter().map(|&j| Reverse(j)));
                        }
                        python = true   // (too large, or over its budget: the engine's)
                    }
                }
            }
            if python {
                for q in self.flush(py, &apply, &mut events)? {
                    heap.extend(self.readers[q].iter().map(|&j| Reverse(j)));
                }
                let changed: Vec<String> = visit.call1((k,))?.extract()?;
                for &q in self.strata[k].own.iter() {
                    self.store[q] = None;
                }
                for p in changed {
                    if let Some(&q) = self.ids.get(&p) {
                        self.store[q] = None;
                        heap.extend(self.readers[q].iter().map(|&j| Reverse(j)));
                    }
                }
            }
        }
        for q in self.flush(py, &apply, &mut events)? {
            // (volatility that changed at the end: its readers are the engine's next run's to look at)
            let _ = q;
        }
        Ok(looked)
    }

    /// Up to n steps of a simulation, the loop here (Engine.steps): each step the carried states
    /// move - moves: (state, next state) ids, the state's relation becoming the next state's
    /// relation itself - and the strata reading what changed are evaluated, as run evaluates
    /// them. A step that needs the engine (a stratum of its own, a relation too large here, a
    /// term id wider than bits, a negative integer below the offset) is undone, and the steps
    /// stop there. Returns (the steps done, per stratum evaluated its last event - its own
    /// predicates' relations as they are at the end - and each state's relation at the end).
    ///
    /// given: (predicate, its facts' relation) - facts changed since the last run, in place for
    /// the first step (n = 1 and no moves: a run of the engine's, the loop here - Engine._quick_run);
    /// needed: per stratum, is it wanted (the others are not evaluated, as run leaves them).
    #[pyo3(signature = (moves, n, off, limit, timeout, budget, bits, rel_of, base_of, terms, given=Vec::new(), needed=None))]
    #[allow(clippy::too_many_arguments, clippy::type_complexity)]
    fn steps<'py>(&mut self, py: Python<'py>, moves: Vec<(usize, usize)>, n: usize, off: i64, limit: Option<u64>,
                  timeout: Option<f64>, budget: usize, bits: u32, rel_of: Bound<'py, PyAny>, base_of: Bound<'py, PyAny>,
                  terms: Bound<'py, CoreTerms>, given: Vec<(usize, Py<CoreRel>)>,
                  needed: Option<Vec<bool>>) -> PyResult<(usize, Vec<Event>, Vec<(String, Py<CoreRel>)>)> {
        if terms.borrow().off != off {
            return Err(PyValueError::new_err("CoreTerms: another integer offset (core.sync_terms first)"));
        }
        let lim = CoreStratum::limits(limit, timeout);
        let none = py.None().into_bound(py);   // (no events wait: eval never hands any over)
        self.in_steps = true;
        let res = self.steps_here(py, moves, n, off, &lim, budget, bits, &rel_of, &base_of, &terms, given, needed, &none);
        self.in_steps = false;
        res
    }
}

impl CoreProgram {
    #[allow(clippy::too_many_arguments, clippy::type_complexity)]
    fn steps_here<'py>(&mut self, py: Python<'py>, moves: Vec<(usize, usize)>, n: usize, off: i64, lim: &Limits, budget: usize,
                       bits: u32, rel_of: &Bound<'py, PyAny>, base_of: &Bound<'py, PyAny>, terms: &Bound<'py, CoreTerms>,
                       given: Vec<(usize, Py<CoreRel>)>, needed: Option<Vec<bool>>, none: &Bound<'py, PyAny>)
                       -> PyResult<(usize, Vec<Event>, Vec<(String, Py<CoreRel>)>)> {
        use std::cmp::Reverse;
        // (per stratum evaluated: its last levels, seconds and (top, gained) per own predicate)
        let mut last: Vec<Option<(u64, f64, Vec<(i64, usize)>)>> = (0..self.strata.len()).map(|_| None).collect();
        let mut undo_buf: Vec<(usize, Option<Py<CoreRel>>)> = Vec::new();
        let mut done_steps = 0usize;
        let mut given = Some(given);
        if self.seen.len() != self.strata.len() {
            self.seen = vec![0; self.strata.len()];
        }
        let mut heap = std::mem::take(&mut self.heap);
        let mut step_ev: Vec<(usize, u64, f64, Vec<(i64, usize)>)> = Vec::new();
        // (a stratum no other reads, none of whose predicates is a next state carried: its value at
        // the end alone matters - evaluated once, after the last step, not every step)
        let defer: Vec<bool> = (0..self.strata.len()).map(|k| {
            self.strata[k].rust.is_some() && self.strata[k].own.iter().all(|&q| {
                self.readers[q].iter().all(|&j| j == k) && !moves.iter().any(|&(_, src)| src == q)
            })
        }).collect();
        let mut pending = vec![false; self.strata.len()];
        'steps: for _ in 0..n {
            undo_buf.clear();
            self.undo = Some(std::mem::take(&mut undo_buf));
            heap.clear();
            step_ev.clear();
            self.stamp = self.stamp.wrapping_add(1);
            if self.stamp == 0 {
                self.seen.iter_mut().for_each(|x| *x = 0);
                self.stamp = 1;
            }
            let mut ok = true;
            for (p, h) in given.take().unwrap_or_default() {   // (facts changed since the last run: the first step's)
                self.put(p, Some(h));
                heap.extend(self.readers[p].iter().map(|&j| Reverse(j)));
            }
            for &(p, q) in &moves {
                match self.store[q].as_ref().map(|h| h.clone_ref(py)) {
                    Some(h) => {
                        self.put(p, Some(h));
                        heap.extend(self.readers[p].iter().map(|&j| Reverse(j)));
                    }
                    None => {
                        ok = false;
                        break;
                    }
                }
            }
            while ok {
                let Some(Reverse(k)) = heap.pop() else { break };
                if self.seen[k] == self.stamp {
                    continue;
                }
                self.seen[k] = self.stamp;
                if needed.as_ref().is_some_and(|w| !w[k]) {
                    continue;   // (not wanted: not evaluated - as run leaves it)
                }
                if self.strata[k].rust.is_none() {
                    ok = false;   // (a stratum of the engine's)
                    break;
                }
                if defer[k] && n > 1 {
                    pending[k] = true;   // (after the last step)
                    continue;
                }
                let (mut evs, mut more) = (Vec::new(), Vec::new());
                let res = self.eval(py, k, off, lim, budget, rel_of, base_of, terms, none, &mut evs, &mut more, false);
                let got = match res {
                    Ok(g) => g,
                    Err(e) if e.is_instance_of::<pyo3::exceptions::PyArithmeticError>(py) => None,   // (rebias: the engine's)
                    Err(e) => {
                        self.undo_step();
                        self.heap = heap;
                        return Err(e);
                    }
                };
                match got {
                    Some(((_, preds, levels, secs), changed)) => {
                        let tops: Vec<(i64, usize)> = preds.iter().map(|(_, _, top, gained)| (*top, *gained)).collect();
                        if tops.iter().any(|&(top, _)| top >= 0 && (top >> bits) != 0) {
                            ok = false;   // (term ids outgrew the keys: the engine widens them)
                            break;
                        }
                        for &q in changed.iter().chain(more.iter()) {
                            heap.extend(self.readers[q].iter().map(|&j| Reverse(j)));
                        }
                        step_ev.push((k, levels, secs, tops));
                    }
                    None => ok = false,
                }
            }
            if !ok {
                self.undo_step();
                break 'steps;
            }
            for (k, levels, secs, tops) in step_ev.drain(..) {
                last[k] = Some((levels, secs, tops));
            }
            done_steps += 1;
            // (the relations this step replaced, if nothing else holds them: their memory for the
            // strata that made them - a state's, for its next state's stratum)
            let mut log = self.undo.take().unwrap_or_default();
            for (q, old) in log.drain(..) {
                let Some(old) = old else { continue };
                if self.store[q].as_ref().is_some_and(|h| h.as_ptr() == old.as_ptr()) || old.get_refcnt(py) != 1 {
                    continue;
                }
                let to = moves.iter().find(|&&(p, _)| p == q).map_or(q, |&(_, src)| src);
                if self.pool[to].is_none() {
                    {
                        let mut b = old.bind(py).borrow_mut();
                        self.pool[to] = Some(std::mem::replace(&mut b.rel, Rel::new(0)));
                    }
                    if self.pypool[to].is_none() {
                        self.pypool[to] = Some(old);   // (the object too: emptied, for the next result)
                    }
                }
            }
            undo_buf = log;
        }
        self.undo = None;
        self.heap = heap;
        // (the deferred strata, on the state the steps ended with; one the engine must do: the
        // engine is told - stale - and runs in full)
        let mut stale = false;
        if done_steps > 0 {
            for k in 0..self.strata.len() {
                if !pending[k] {
                    continue;
                }
                let (mut evs, mut more) = (Vec::new(), Vec::new());
                match self.eval(py, k, off, lim, budget, rel_of, base_of, terms, none, &mut evs, &mut more, false) {
                    Ok(Some(((_, preds, levels, secs), _))) => {
                        last[k] = Some((levels, secs, preds.iter().map(|(_, _, top, gained)| (*top, *gained)).collect()));
                    }
                    Ok(None) => stale = true,
                    Err(e) if e.is_instance_of::<pyo3::exceptions::PyArithmeticError>(py) => stale = true,
                    Err(e) => return Err(e),
                }
            }
        }
        self.stale = stale;
        let mut events = Vec::new();
        for (k, l) in last.into_iter().enumerate() {
            let Some((levels, secs, tops)) = l else { continue };
            let preds = self.strata[k].own.iter().zip(tops)
                .map(|(&q, (top, gained))| (self.names[q].clone(), self.store[q].as_ref().map(|h| h.clone_ref(py)), top, gained))
                .collect();
            events.push((k, preds, levels, secs));
        }
        let mut states = Vec::new();
        if done_steps > 0 {
            for &(p, _) in &moves {
                if let Some(h) = &self.store[p] {
                    states.push((self.names[p].clone(), h.clone_ref(py)));
                }
            }
        }
        Ok((done_steps, events, states))
    }
}

impl CoreProgram {
    /// A step undone: the store as it was before it.
    fn undo_step(&mut self) {
        if let Some(u) = self.undo.take() {
            for (q, old) in u.into_iter().rev() {
                self.store[q] = old;
            }
        }
    }

    /// store[q] = h - logged while a step may still be undone (steps).
    #[inline]
    fn put(&mut self, q: usize, h: Option<Py<CoreRel>>) {
        let old = std::mem::replace(&mut self.store[q], h);
        if let Some(u) = self.undo.as_mut() {
            u.push((q, old));
        }
    }

    /// Hand the engine what the Rust strata did since it was last told; the predicates whose
    /// volatility changed (their readers to look at too).
    fn flush<'py>(&mut self, py: Python<'py>, apply: &Bound<'py, PyAny>, events: &mut Vec<Event>) -> PyResult<Vec<usize>> {
        if events.is_empty() {
            return Ok(Vec::new());
        }
        let evs = std::mem::take(events);
        let more: Vec<String> = apply.call1((evs,))?.extract()?;
        let _ = py;
        Ok(more.iter().filter_map(|p| self.ids.get(p).copied()).collect())
    }

    /// The relation of predicate q as the engine has it (kept, or asked for). A collect table is
    /// folded by the engine from its aux relation: the engine is told first what the Rust strata
    /// did (the aux relation may be one of theirs); more: the predicates whose volatility that
    /// changed.
    #[allow(clippy::too_many_arguments)]
    #[allow(clippy::too_many_arguments)]
    fn rel_told<'py>(&mut self, py: Python<'py>, q: usize, rel_of: &Bound<'py, PyAny>, apply: &Bound<'py, PyAny>,
                     events: &mut Vec<Event>, more: &mut Vec<usize>, terms: &Bound<'py, CoreTerms>, off: i64)
                     -> PyResult<Option<Py<CoreRel>>> {
        if self.store[q].is_none() && self.names[q].starts_with("@collect/") {
            // (folded here, from the aux relation as this run has it - else the engine folds it,
            // told first what the Rust strata did)
            if let Some(t) = self.fold_here(py, q, rel_of, terms, off)? {
                return Ok(Some(t));
            }
            if self.in_steps {
                return Ok(None);   // (the engine's - this step is undone)
            }
            more.extend(self.flush(py, apply, events)?);
        }
        self.rel(py, q, rel_of)
    }

    /// Collect table q (@collect/aux/kind/k/f) folded from its aux relation here (CoreTerms.fold);
    /// None: not here (no aux relation in Rust, or a group this does not fold).
    fn fold_here<'py>(&mut self, py: Python<'py>, q: usize, rel_of: &Bound<'py, PyAny>, terms: &Bound<'py, CoreTerms>,
                      off: i64) -> PyResult<Option<Py<CoreRel>>> {
        let name = self.names[q]["@collect/".len()..].to_string();
        let parts: Vec<&str> = name.rsplitn(4, '/').collect();
        if parts.len() != 4 {
            return Ok(None);
        }
        let (f, k, kind, aux) = (parts[0].parse::<usize>(), parts[1].parse::<usize>(), parts[2], parts[3]);
        let (Ok(f), Ok(k), Some(&a)) = (f, k, self.ids.get(aux)) else { return Ok(None) };
        let Some(arel) = self.rel(py, a, rel_of)? else { return Ok(None) };
        if terms.borrow().off != off {
            return Ok(None);
        }
        let got = terms.borrow_mut().fold(off, &arel.borrow(py).rel, kind, k, f);
        got.map(|r| Py::new(py, CoreRel { rel: r })).transpose()
    }

    /// The relation of predicate q as the engine has it (kept, or asked for); None: the engine
    /// keeps it as a dense table (a grid) - a stratum reading it is the engine's, a map over it.
    fn rel<'py>(&mut self, py: Python<'py>, q: usize, rel_of: &Bound<'py, PyAny>) -> PyResult<Option<Py<CoreRel>>> {
        if let Some(r) = &self.store[q] {
            return Ok(Some(r.clone_ref(py)));
        }
        let r: Option<Py<CoreRel>> = rel_of.call1((self.names[q].as_str(),))?.extract()?;
        if let Some(r) = &r {
            if !self.names[q].starts_with("@collect/") {   // (a collect table: asked for each time - the engine keeps it)
                self.put(q, Some(r.clone_ref(py)));
            }
        }
        Ok(r)
    }

    /// Evaluate Rust stratum k: Some((its event, its predicates whose rows changed)), or None if
    /// it is the engine's this time (reads too many rows, or derived more than budget).
    #[allow(clippy::too_many_arguments)]
    fn eval<'py>(&mut self, py: Python<'py>, k: usize, off: i64, lim: &Limits, budget: usize, rel_of: &Bound<'py, PyAny>,
                 base_of: &Bound<'py, PyAny>, terms: &Bound<'py, CoreTerms>, apply: &Bound<'py, PyAny>,
                 events: &mut Vec<Event>, more: &mut Vec<usize>, full: bool) -> PyResult<Option<(RawEvent, Vec<usize>)>> {
        let t0 = if self.in_steps { None } else { Some(Instant::now()) };   // (steps: no times kept)
        let (inputs, own, rows_max) = {
            let m = self.strata[k].rust.as_ref().unwrap();
            (m.inputs.clone(), self.strata[k].own.clone(), m.rows_max.unwrap_or(self.rows_max))
        };
        let mut rels: Vec<Py<CoreRel>> = std::mem::take(&mut self.scratch_rels);
        rels.clear();
        let mut rows = 0usize;
        for &q in inputs.iter() {
            let Some(r) = self.rel_told(py, q, rel_of, apply, events, more, terms, off)? else {
                return Ok(None);   // (a table: the engine's)
            };
            rows += r.borrow(py).rel.n;
            rels.push(r);
        }
        if rows > rows_max {
            return Ok(None);
        }
        // (a large result last time: the engine's - its incremental updates and kept results may
        // beat evaluating it again here)
        let mut last = 0usize;
        for &q in own.iter() {
            if let Some(r) = &self.store[q] {
                last += r.borrow(py).rel.n;
            }
        }
        if last > rows_max / 2 {
            return Ok(None);
        }
        let mut base: Vec<Vec<Id>> = std::mem::take(&mut self.scratch_base);
        base.clear();
        for &q in own.iter() {
            if self.base[q] {
                let a: Option<PyReadonlyArray2<'py, i64>> = base_of.call1((self.names[q].as_str(),))?.extract()?;
                base.push(match a {
                    Some(a) => ids(&a)?.to_vec(),
                    None => Vec::new(),
                });
            } else {
                base.push(Vec::new());
            }
        }
        let m = self.strata[k].rust.as_ref().unwrap();
        let st = m.st.borrow(py);
        let mut in_ix = std::mem::take(&mut self.scratch_ix);
        st.prepare_into(py, &rels, &mut in_ix)?;
        let refs: Vec<PyRef<'_, CoreRel>> = rels.iter().map(|r| r.borrow(py)).collect();
        let inp: Vec<&Rel> = refs.iter().map(|r| &r.rel).collect();
        let own_rows: Vec<&[Id]> = base.iter().map(|v| v.as_slice()).collect();
        let ar = Arith::new(off);
        let host = m.host.bind(py).clone();
        let mut pool: Vec<Option<Rel>> = std::mem::take(&mut self.scratch_pool);
        pool.clear();
        pool.extend(own.iter().map(|&q| self.pool[q].take()));
        let mut t = terms.borrow_mut();
        let mut h = PyHost { py, obj: &host, terms: &mut t, err: None, calls: &st.st.calls };
        let res = st.st.run_full_reusing(&ar, &mut h, &inp, &in_ix, &own_rows, &[], false, budget, lim, true, &mut pool,
                                         &mut self.outbufs[k]);
        if let Some(e) = h.err.take() {
            return Err(e);
        }
        drop(h);
        drop(t);   // (the terms free again: the engine is asked for relations below - and writes Rust's terms first)
        drop(inp);
        drop(own_rows);
        drop(refs);
        rels.clear();
        self.scratch_rels = rels;
        base.clear();
        self.scratch_base = base;
        pool.clear();
        self.scratch_pool = pool;
        self.scratch_ix = in_ix;
        let out = match res {
            Ok(o) => o,
            Err(Stop::Budget) => return Ok(None),
            Err(Stop::Rebias(v)) => return Err(pyo3::exceptions::PyArithmeticError::new_err(("rebias", v as i64))),
            Err(Stop::Limit(d)) => return Err(PyValueError::new_err(("limit", d as i64))),
            Err(Stop::Cycle(d)) => return Err(PyValueError::new_err(("cycle", d as i64))),
            Err(Stop::Timeout) => return Err(pyo3::exceptions::PyTimeoutError::new_err("timeout")),
            Err(Stop::Host) => return Err(PyValueError::new_err("host")),
        };
        let narrow = m.narrow.clone();
        drop(st);
        let mut changed = Vec::new();
        let mut preds = Vec::with_capacity(own.len());
        for (j, rel) in out.rels.into_iter().enumerate() {
            let q = own[j];
            let top = rel.top(&narrow[j]);
            let gained = out.gained[j];
            // (a full run: every result the engine's anew - it has no relation of its own for them yet)
            let same = !full && match self.rel(py, q, rel_of)? {
                Some(old) => old.borrow(py).rel.same_set(&rel),
                None => false,
            };
            if same {
                preds.push((q, None, top, gained));
                self.pool[q] = Some(rel);   // (the same rows as before: this one's memory for the next run)
            } else {
                let h = match self.pypool[q].take() {
                    Some(h) => {   // (an emptied object of this predicate's, held by nobody: refilled)
                        h.borrow_mut(py).rel = rel;
                        h
                    }
                    None => Py::new(py, CoreRel { rel })?,
                };
                self.put(q, Some(h.clone_ref(py)));
                preds.push((q, Some(h), top, gained));
                changed.push(q);
            }
        }
        Ok(Some(((k, preds, out.levels, t0.map_or(0.0, |t| t.elapsed().as_secs_f64())), changed)))
    }
}
