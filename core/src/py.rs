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
use crate::rel::Rel;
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

#[pymodule]
fn pdl_core(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_class::<CoreRel>()?;
    m.add_class::<CoreStratum>()?;
    m.add_class::<CoreTerms>()?;
    Ok(())
}
