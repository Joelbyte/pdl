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
}

#[pymethods]
impl CoreTerms {
    #[new]
    fn new() -> Self {
        CoreTerms { off: 0, made: FxHashMap::default(), parts: FxHashMap::default(), kinds: FxHashMap::default(),
                    synced: 0, pending: Vec::new() }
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
    fn sync(&mut self, start: usize, fun: numpy::PyReadonlyArray1<'_, i64>, args: PyReadonlyArray2<'_, i64>,
            arity: Vec<usize>) -> PyResult<()> {
        if !self.pending.is_empty() || start != self.synced {
            return Err(PyValueError::new_err("CoreTerms.sync: terms pending, or not where it left off"));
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
        let (start, fun, args, arity): (usize, numpy::PyReadonlyArray1<'_, i64>, PyReadonlyArray2<'_, i64>, Vec<usize>) = got.extract()?;
        self.terms.sync(start, fun, args, arity)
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

    fn call(&mut self, site: usize, args: &[Option<Id>]) -> Option<Vec<Vec<Id>>> {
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
            return Err(PyValueError::new_err("CoreTerms: another integer offset (core.sync_terms first)"));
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
    /// per predicate: a relation of its stratum's that nobody holds any more, cleared and reused
    /// when the stratum next runs (a game's steps: no allocation)
    pool: Vec<Option<Rel>>,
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
                    Some(Member { st, host, inputs, narrow, rows_max: lim })
                }
            };
            out.push(Entry { own, rust });
        }
        let n = names.len();
        Ok(CoreProgram { names, ids, strata: out, readers, store: (0..n).map(|_| None).collect(), base: vec![false; n], rows_max,
                         pool: (0..n).map(|_| None).collect() })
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
            match &self.strata[k].rust {
                None => return true,
                Some(m) if m.inputs.iter().any(|&q| self.names[q].starts_with("@collect/")) => return true,
                _ => {}
            }
            for &q in &self.strata[k].own {
                stack.extend(self.readers[q].iter().copied());
            }
        }
        false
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
        use std::cmp::Reverse;
        use std::collections::{BTreeMap, BinaryHeap};
        if terms.borrow().off != off {
            return Err(PyValueError::new_err("CoreTerms: another integer offset (core.sync_terms first)"));
        }
        let lim = CoreStratum::limits(limit, timeout);
        let none = py.None().into_bound(py);   // (no events wait: eval never hands any over)
        let mut last: BTreeMap<usize, (u64, f64, Vec<(i64, usize)>)> = BTreeMap::new();
        let mut done_steps = 0usize;
        let mut given = Some(given);
        'steps: for _ in 0..n {
            let snap: Vec<Option<Py<CoreRel>>> = self.store.iter().map(|r| r.as_ref().map(|h| h.clone_ref(py))).collect();
            let mut heap: BinaryHeap<Reverse<usize>> = BinaryHeap::new();
            let mut ok = true;
            for (p, h) in given.take().unwrap_or_default() {   // (facts changed since the last run: the first step's)
                self.store[p] = Some(h);
                heap.extend(self.readers[p].iter().map(|&j| Reverse(j)));
            }
            let mut moved = Vec::with_capacity(moves.len());
            for &(_, q) in &moves {
                match &self.store[q] {
                    Some(h) => moved.push(h.clone_ref(py)),
                    None => {
                        ok = false;
                        break;
                    }
                }
            }
            if ok {
                for (&(p, _), h) in moves.iter().zip(moved) {
                    self.store[p] = Some(h);
                    heap.extend(self.readers[p].iter().map(|&j| Reverse(j)));
                }
            }
            let mut seen = vec![false; self.strata.len()];
            let mut step_ev: Vec<(usize, u64, f64, Vec<(i64, usize)>)> = Vec::new();
            while ok {
                let Some(Reverse(k)) = heap.pop() else { break };
                if seen[k] {
                    continue;
                }
                seen[k] = true;
                if needed.as_ref().is_some_and(|w| !w[k]) {
                    continue;   // (not wanted: not evaluated - as run leaves it)
                }
                if self.strata[k].rust.as_ref().is_none_or(|m| m.inputs.iter().any(|&q| self.names[q].starts_with("@collect/"))) {
                    ok = false;   // (a stratum of the engine's, or one reading a collect table: the engine folds
                    break;        //  those from relations this step may have changed - it must be told first)
                }
                let (mut evs, mut more) = (Vec::new(), Vec::new());
                let res = self.eval(py, k, off, &lim, budget, &rel_of, &base_of, &terms, &none, &mut evs, &mut more, false);
                let got = match res {
                    Ok(g) => g,
                    Err(e) if e.is_instance_of::<pyo3::exceptions::PyArithmeticError>(py) => None,   // (rebias: the engine's)
                    Err(e) => {
                        self.store = snap;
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
                self.store = snap;
                break 'steps;
            }
            for (k, levels, secs, tops) in step_ev {
                last.insert(k, (levels, secs, tops));
            }
            done_steps += 1;
            // (the relations this step replaced, if nothing else holds them: their memory for the
            // strata that made them - a state's, for its next state's stratum)
            for (q, old) in snap.into_iter().enumerate() {
                let Some(old) = old else { continue };
                if self.store[q].as_ref().is_some_and(|h| h.as_ptr() == old.as_ptr()) || old.get_refcnt(py) != 1 {
                    continue;
                }
                let to = moves.iter().find(|&&(p, _)| p == q).map_or(q, |&(_, src)| src);
                if self.pool[to].is_none() {
                    let mut b = old.bind(py).borrow_mut();
                    self.pool[to] = Some(std::mem::replace(&mut b.rel, Rel::new(0)));
                }
            }
        }
        let mut events = Vec::with_capacity(last.len());
        for (k, (levels, secs, tops)) in last {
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
                 events: &mut Vec<Event>, more: &mut Vec<usize>, full: bool) -> PyResult<Option<(RawEvent, Vec<usize>)>> {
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
        let mut pool: Vec<Option<Rel>> = own.iter().map(|&q| self.pool[q].take()).collect();
        let mut t = terms.borrow_mut();
        let mut h = PyHost { py, obj: &host, terms: &mut t, err: None };
        let res = st.st.run_full_reusing(&ar, &mut h, &inp, &in_ix, &own_rows, &[], false, budget, lim, true, &mut pool);
        if let Some(e) = h.err.take() {
            return Err(e);
        }
        drop(h);
        drop(t);   // (the terms free again: the engine is asked for relations below - and writes Rust's terms first)
        drop(refs);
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
                let h = Py::new(py, CoreRel { rel })?;
                self.store[q] = Some(h.clone_ref(py));
                preds.push((q, Some(h), top, gained));
                changed.push(q);
            }
        }
        Ok(Some(((k, preds, out.levels, t0.elapsed().as_secs_f64()), changed)))
    }
}
