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

/// The terms a run has met, per engine (its symbol table): made (functor code, arguments ->
/// id), taken apart (id -> functor code and arguments, or not a term) and their kinds - asked of
/// the engine once each (pdl/core.py's Host). Forgotten when the integer offset changes (the
/// arguments' ids shift).
#[pyclass(module = "pdl_core")]
pub struct CoreTerms {
    off: i64,
    made: FxHashMap<(u32, Vec<Id>), Id>,
    parts: FxHashMap<Id, Option<(u32, Vec<Id>)>>,
    kinds: FxHashMap<Id, i64>,
}

#[pymethods]
impl CoreTerms {
    #[new]
    fn new() -> Self {
        CoreTerms { off: 0, made: FxHashMap::default(), parts: FxHashMap::default(), kinds: FxHashMap::default() }
    }

    fn __len__(&self) -> usize {
        self.made.len() + self.parts.len()
    }
}

/// The host of a run: the term cache, then the engine (a Python object with make, apart, kind
/// and call - pdl/core.py's Host); its first error ends the run.
struct PyHost<'a, 'py> {
    py: Python<'py>,
    obj: &'a Bound<'py, PyAny>,
    terms: &'a mut CoreTerms,
    err: Option<PyErr>,
}

impl<'a, 'py> PyHost<'a, 'py> {
    fn fail<T>(&mut self, e: PyErr) -> Option<T> {
        if self.err.is_none() {
            self.err = Some(e);
        }
        None
    }
}

impl<'a, 'py> Host for PyHost<'a, 'py> {
    fn make(&mut self, code: u32, args: &[Id]) -> Option<Id> {
        let key = (code, args.to_vec());
        if let Some(&i) = self.terms.made.get(&key) {
            return Some(i);
        }
        let a: Vec<i64> = args.iter().map(|&x| x as i64).collect();
        match self.obj.call_method1("make", (code, a)).and_then(|r| r.extract::<i64>()) {
            Ok(i) => {
                let i = i as Id;
                self.terms.parts.insert(i, Some((code, args.to_vec())));
                self.terms.made.insert(key, i);
                Some(i)
            }
            Err(e) => self.fail(e),
        }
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
        match self.obj.call_method1("kind", (id as i64,)).and_then(|r| r.extract::<i64>()) {
            Ok(k) => {
                self.terms.kinds.insert(id, k);
                Some(k)
            }
            Err(e) => self.fail(e),
        }
    }

    fn call(&mut self, site: usize, args: &[Option<Id>]) -> Option<Vec<Vec<Id>>> {
        let a: Vec<Option<i64>> = args.iter().map(|x| x.map(|v| v as i64)).collect();
        let _ = self.py;
        match self.obj.call_method1("call", (site, a)).and_then(|r| r.extract::<Vec<Vec<i64>>>()) {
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

    fn prepare(&self, inputs: &[Bound<'_, CoreRel>]) -> PyResult<Vec<Vec<usize>>> {
        if inputs.len() != self.st.inputs.len() {
            return Err(PyValueError::new_err("one CoreRel per input, in the order of .inputs"));
        }
        let mut refs: Vec<PyRefMut<'_, CoreRel>> = inputs.iter().map(|r| r.borrow_mut()).collect();
        let mut rels: Vec<&mut Rel> = refs.iter_mut().map(|r| &mut r.rel).collect();
        Ok(self.st.prepare(&mut rels))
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
            *terms = CoreTerms::new();
            terms.off = off;
        }
        let mut h = PyHost { py, obj: &host, terms: &mut terms, err: None };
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
            *terms = CoreTerms::new();
            terms.off = off;
        }
        let mut h = PyHost { py, obj: &host, terms: &mut terms, err: None };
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

#[pymodule]
fn pdl_core(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(next_state, m)?)?;
    m.add_class::<CoreRel>()?;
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
    inputs: Vec<usize>,
    narrow: Vec<Vec<usize>>,
    rows_max: Option<usize>,   // (its own limit: a counting stratum the dense path does better on a grid)
}

struct Entry {
    own: Vec<usize>,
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
}

type Event = (usize, Vec<(String, Option<Py<CoreRel>>, i64, usize)>, u64, f64);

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
                    Some(Member { st, host, inputs, narrow, rows_max: lim })
                }
            };
            out.push(Entry { own, rust });
        }
        let n = names.len();
        Ok(CoreProgram { names, ids, strata: out, readers, store: (0..n).map(|_| None).collect(), base: vec![false; n], rows_max })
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
        {
            let mut t = terms.borrow_mut();
            if t.off != off {
                *t = CoreTerms::new();
                t.off = off;
            }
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
                    Some((ev, changed)) => {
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
                for &q in &self.strata[k].own {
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
}

impl CoreProgram {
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
    fn rel_told<'py>(&mut self, py: Python<'py>, q: usize, rel_of: &Bound<'py, PyAny>, apply: &Bound<'py, PyAny>,
                     events: &mut Vec<Event>, more: &mut Vec<usize>) -> PyResult<Option<Py<CoreRel>>> {
        if self.store[q].is_none() && self.names[q].starts_with("@collect/") {
            more.extend(self.flush(py, apply, events)?);
        }
        self.rel(py, q, rel_of)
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
                self.store[q] = Some(r.clone_ref(py));
            }
        }
        Ok(r)
    }

    /// Evaluate Rust stratum k: Some((its event, its predicates whose rows changed)), or None if
    /// it is the engine's this time (reads too many rows, or derived more than budget).
    #[allow(clippy::too_many_arguments)]
    fn eval<'py>(&mut self, py: Python<'py>, k: usize, off: i64, lim: &Limits, budget: usize, rel_of: &Bound<'py, PyAny>,
                 base_of: &Bound<'py, PyAny>, terms: &Bound<'py, CoreTerms>, apply: &Bound<'py, PyAny>,
                 events: &mut Vec<Event>, more: &mut Vec<usize>, full: bool) -> PyResult<Option<(Event, Vec<usize>)>> {
        let t0 = Instant::now();
        let (inputs, own, rows_max) = {
            let m = self.strata[k].rust.as_ref().unwrap();
            (m.inputs.clone(), self.strata[k].own.clone(), m.rows_max.unwrap_or(self.rows_max))
        };
        let mut rels: Vec<Py<CoreRel>> = Vec::with_capacity(inputs.len());
        let mut rows = 0usize;
        for &q in &inputs {
            let Some(r) = self.rel_told(py, q, rel_of, apply, events, more)? else {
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
        for &q in &own {
            if let Some(r) = &self.store[q] {
                last += r.borrow(py).rel.n;
            }
        }
        if last > rows_max / 2 {
            return Ok(None);
        }
        let mut base: Vec<Vec<Id>> = Vec::with_capacity(own.len());
        for &q in &own {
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
        let bound: Vec<Bound<'py, CoreRel>> = rels.iter().map(|r| r.bind(py).clone()).collect();
        let in_ix = st.prepare(&bound)?;
        let refs: Vec<PyRef<'py, CoreRel>> = bound.iter().map(|r| r.borrow()).collect();
        let inp: Vec<&Rel> = refs.iter().map(|r| &r.rel).collect();
        let own_rows: Vec<&[Id]> = base.iter().map(|v| v.as_slice()).collect();
        let ar = Arith::new(off);
        let host = m.host.bind(py).clone();
        let mut t = terms.borrow_mut();
        let mut h = PyHost { py, obj: &host, terms: &mut t, err: None };
        let res = st.st.run_full(&ar, &mut h, &inp, &in_ix, &own_rows, &[], false, budget, lim, true);
        if let Some(e) = h.err.take() {
            return Err(e);
        }
        drop(refs);
        let out = match res {
            Ok(o) => o,
            Err(Stop::Budget) => return Ok(None),
            Err(Stop::Rebias(v)) => return Err(pyo3::exceptions::PyArithmeticError::new_err(("rebias", v as i64))),
            Err(Stop::Limit(d)) => return Err(PyValueError::new_err(("limit", d as i64))),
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
                preds.push((self.names[q].clone(), None, top, gained));
            } else {
                let h = Py::new(py, CoreRel { rel })?;
                self.store[q] = Some(h.clone_ref(py));
                preds.push((self.names[q].clone(), Some(h), top, gained));
                changed.push(q);
            }
        }
        Ok(Some(((k, preds, out.levels, t0.elapsed().as_secs_f64()), changed)))
    }
}
