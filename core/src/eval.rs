//! A stratum compiled from the IR (pdl/core_ir.py) and run a tuple at a time, as pdl/small.py's
//! Stratum: `run_full` - each rule's first pass over the full relations, then every new tuple
//! expanded through the rule variants that read it (a FIFO worklist) to the fixpoint - and
//! `run_delta` - a recursive stratum's tiny delta expanded, until the work grows past `exit`.
//!
//! A tuple carries its depth (the iteration it would have been derived in), so the engine's
//! iteration limit still stops programs that never reach a fixpoint.

use std::cell::{Cell, RefCell};
use std::collections::VecDeque;
use std::rc::Rc;
use std::time::Instant;

use rustc_hash::FxHashMap;

use serde_json::Value;

use crate::rel::Rel;
use crate::value::{Arith, Cmp, Id, Op};

pub const MAXKEY: usize = 16;
pub const MAXREG: usize = 64;
pub const MAX_SOLUTIONS: i64 = 1 << 24;   // (pdl/builtins.py's: one call's solutions)

#[derive(Debug)]
pub enum E {
    R(usize),
    K(Id),
    F(Op, Box<E>, Box<E>),
    /// a term: functor code, arguments (made through the host if new)
    Make(u32, Vec<E>),
    /// typeof: 0 integer, 1 atom, 2 compound term, 3 float, 4 string
    Typeof(Box<E>),
}

/// What a run asks of the engine around it (pdl/core.py): terms and built-in calls. None: an
/// error, kept by the host (the run stops; the engine raises it).
pub trait Host {
    /// the id of the term (functor code, argument ids), made if new
    fn make(&mut self, code: u32, args: &[Id]) -> Option<Id>;
    /// a term's functor code and arguments (Some(None): not a term)
    fn apart(&mut self, id: Id) -> Option<Option<(u32, Vec<Id>)>>;
    /// typeof of an id that is not a number: 1 atom, 2 compound term, 4 string
    fn kind(&mut self, id: Id) -> Option<i64>;
    /// a built-in call's solutions: per solution, the values of its free arguments in order
    fn call(&mut self, site: usize, args: &[Option<Id>]) -> Option<Vec<Vec<Id>>>;
    /// the standard order of two ids (pdl/order.py: numbers < atoms < strings < compound terms)
    fn order(&mut self, _a: Id, _b: Id) -> Option<std::cmp::Ordering> {
        None
    }
}

/// A host for runs without terms or calls.
pub struct NoHost;

impl Host for NoHost {
    fn make(&mut self, _: u32, _: &[Id]) -> Option<Id> { None }
    fn apart(&mut self, _: Id) -> Option<Option<(u32, Vec<Id>)>> { None }
    fn kind(&mut self, _: Id) -> Option<i64> { None }
    fn call(&mut self, _: usize, _: &[Option<Id>]) -> Option<Vec<Vec<Id>>> { None }
}

#[derive(Debug)]
pub enum CArg {
    Bound(E),
    Free(usize),
}

/// A built-in call done here, not through the host: between/3 on integers; compare/3 (the ids
/// of <, = and >); msort/2, sort/2 and keysort/2 on lists (the list cell's code, [], and -/2's
/// code) - in the standard order (Host::order). A case it does not cover goes to the host.
#[derive(Debug, Clone, Copy, PartialEq)]
pub enum Native {
    No,
    Between,
    Compare([Id; 3]),
    MSort(u32, Id),
    Sort(u32, Id),
    KeySort(u32, Id, u32),
}

/// A run's link to its host: the host, the calls' solutions so far (per site and input), and
/// whether the host failed.
pub struct RunCx<'h> {
    host: RefCell<&'h mut dyn Host>,
    memo: RefCell<FxHashMap<(usize, Vec<Option<Id>>), Rc<Vec<Vec<Id>>>>>,
    err: Cell<bool>,
}

impl<'h> RunCx<'h> {
    pub fn new(host: &'h mut dyn Host) -> Self {
        RunCx { host: RefCell::new(host), memo: RefCell::new(FxHashMap::default()), err: Cell::new(false) }
    }
}

#[derive(Debug)]
pub enum M {
    Bind(usize, usize),
    Eq(usize, E),
}

/// A relation: the stratum's own k, or input slot k. With an index: its number among the own
/// relation's indexes, or among the input slot's (resolved to the input relation's at a run).
#[derive(Clone, Copy, Debug)]
pub enum Src {
    Own(usize),
    In(usize),
}

#[derive(Debug)]
pub enum Step {
    Delta(Vec<M>),
    Scan(Src, Vec<M>),
    Probe(Src, usize, Vec<E>, Vec<M>),
    NegAll(Src, Vec<E>),
    NegIx(Src, usize, Vec<E>),
    Test(Cmp, E, E),
    /// the standard order: @< (0), @=< (1), @> (2), @>= (3)
    STest(u8, E, E),
    Let(usize, E),
    /// a term of this functor code, its arguments matched
    Apart(E, u32, Vec<M>),
    /// a built-in call: site, between in Rust, arguments, negated
    Call(usize, Native, Vec<CArg>, bool),
    /// findall & co: the folded table (an input), its index on the k keys, keys, the other
    /// columns matched, the row when no group (count 0: [keys.., default])
    Collect(Src, usize, Vec<E>, Vec<M>, Option<Id>),
    Head(usize, Vec<E>),
}

pub struct Variant {
    pub steps: Vec<Step>,
}

pub struct Rule {
    pub head: usize,
    pub full: Variant,
    /// it reads a predicate of the stratum (its variants start from new tuples)
    pub rec: bool,
}

pub struct Stratum {
    pub calls: Vec<(String, usize)>,
    /// per call site: ids and functor codes its native form needs (Native)
    pub call_consts: Vec<Vec<Id>>,
    /// per own predicate: a min / max head's (column, min?)
    pub agg: Vec<Option<(usize, bool)>>,
    /// per own predicate: a sum head's (column, a float column?) - its base facts and every
    /// derivation's value summed per group (sum_rows); in a recursion, increments iterated
    /// to the fixpoint (run_sums)
    pub sums: Vec<Option<(usize, bool)>>,
    /// float sums in a recursion: an increment at most tol x its group's total (or at most
    /// abs) is added but not propagated (Engine._sum_cut)
    pub tol: (f64, f64),
    /// a recursive sum's rounds at most (Engine.max_iterations, else 10000)
    pub sum_cap: u64,
    /// per own predicate: the columns that may hold floats (an integer there is stored as a
    /// float, as the engine's tensors store it: Engine._floatify)
    pub floats: Vec<Vec<usize>>,
    pub own: Vec<String>,
    pub own_arity: Vec<usize>,
    pub own_ix: Vec<Vec<Vec<usize>>>,
    /// the input relations, by slot: their names and arities (as the IR uses them)
    pub inputs: Vec<String>,
    pub in_arity: Vec<usize>,
    /// per input slot, the index columns its steps use
    pub in_ix: Vec<Vec<Vec<usize>>>,
    pub rules: Vec<Rule>,
    pub variants: Vec<Vec<Variant>>,
}

#[derive(Debug)]
pub struct Unsupported(pub String);

/// Why a run stopped short.
#[derive(Debug)]
pub enum Stop {
    /// more new rows than the budget (the engine: tensors)
    Budget,
    /// an integer below the run's offset (the engine starts over with a larger one)
    Rebias(i128),
    /// past the iteration limit, at this depth
    Limit(u64),
    /// a recursive sum past the iteration limit (cyclic derivations: an infinite count)
    Cycle(u64),
    /// past the deadline
    Timeout,
    /// the host failed (its error is the run's)
    Host,
}

fn num(v: &Value) -> Result<u64, Unsupported> {
    v.as_u64().ok_or_else(|| Unsupported(format!("not an id: {v}")))
}

fn cols_of(v: &Value) -> Result<Vec<usize>, Unsupported> {
    let c: Vec<usize> = v.as_array().unwrap().iter().map(|c| c.as_u64().unwrap() as usize).collect();
    if c.len() > MAXKEY {
        return Err(Unsupported("key too wide".into()));
    }
    Ok(c)
}

fn find_or_push(l: &mut Vec<Vec<usize>>, cols: Vec<usize>) -> usize {
    match l.iter().position(|c| *c == cols) {
        Some(i) => i,
        None => {
            l.push(cols);
            l.len() - 1
        }
    }
}

struct Compiler<'a> {
    st: Stratum,
    arity: &'a dyn Fn(&str) -> Option<usize>,
    regs: usize,
}

impl<'a> Compiler<'a> {
    fn src(&mut self, pred: &str) -> Result<Src, Unsupported> {
        if let Some(k) = self.st.own.iter().position(|p| p == pred) {
            return Ok(Src::Own(k));
        }
        if let Some(k) = self.st.inputs.iter().position(|p| p == pred) {
            return Ok(Src::In(k));
        }
        let a = (self.arity)(pred).ok_or_else(|| Unsupported(format!("no arity for {pred}")))?;
        self.st.inputs.push(pred.to_string());
        self.st.in_arity.push(a);
        self.st.in_ix.push(Vec::new());
        Ok(Src::In(self.st.inputs.len() - 1))
    }

    fn arity_of(&self, s: Src) -> usize {
        match s {
            Src::Own(k) => self.st.own_arity[k],
            Src::In(k) => self.st.in_arity[k],
        }
    }

    fn index(&mut self, s: Src, cols: Vec<usize>) -> usize {
        match s {
            Src::Own(k) => find_or_push(&mut self.st.own_ix[k], cols),
            Src::In(k) => find_or_push(&mut self.st.in_ix[k], cols),
        }
    }

    fn reg(&mut self, r: usize) -> Result<usize, Unsupported> {
        if r >= MAXREG {
            return Err(Unsupported(format!("more than {MAXREG} variables")));
        }
        self.regs = self.regs.max(r + 1);
        Ok(r)
    }

    fn e(&mut self, v: &Value) -> Result<E, Unsupported> {
        if let Some(r) = v.get("r") {
            return Ok(E::R(self.reg(num(r)? as usize)?));
        }
        if let Some(k) = v.get("k") {
            return Ok(E::K(num(k)?));
        }
        if let Some(t) = v.get("t") {
            return Ok(E::Make(num(t)? as u32, self.es(&v["args"])?));
        }
        let f = v["f"].as_str().unwrap_or("");
        if f == "typeof" {
            return Ok(E::Typeof(Box::new(self.e(&v["a"])?)));
        }
        let op = Op::parse(f).ok_or_else(|| Unsupported(format!("op {f}")))?;
        Ok(E::F(op, Box::new(self.e(&v["a"])?), Box::new(self.e(&v["b"])?)))
    }

    fn es(&mut self, v: &Value) -> Result<Vec<E>, Unsupported> {
        v.as_array().unwrap().iter().map(|x| self.e(x)).collect()
    }

    fn m(&mut self, v: &Value) -> Result<Vec<M>, Unsupported> {
        let mut out = Vec::new();
        for x in v.as_array().unwrap() {
            let col = num(&x[0])? as usize;
            if x[1] == "bind" {
                let r = self.reg(num(&x[2])? as usize)?;
                out.push(M::Bind(col, r));
            } else {
                let e = self.e(&x[2])?;
                out.push(M::Eq(col, e));
            }
        }
        Ok(out)
    }

    fn variant(&mut self, ops: &Value, head: usize) -> Result<Variant, Unsupported> {
        self.regs = 0;
        let mut steps = Vec::new();
        for o in ops.as_array().unwrap() {
            let pred = o.get("pred").and_then(|p| p.as_str());
            let step = match o["op"].as_str().unwrap() {
                "delta" => Step::Delta(self.m(&o["m"])?),
                "scan" => {
                    let s = self.src(pred.unwrap())?;
                    Step::Scan(s, self.m(&o["m"])?)
                }
                "probe" => {
                    let s = self.src(pred.unwrap())?;
                    let ix = self.index(s, cols_of(&o["cols"])?);
                    Step::Probe(s, ix, self.es(&o["key"])?, self.m(&o["m"])?)
                }
                "neg" => {
                    let s = self.src(pred.unwrap())?;
                    let cols = cols_of(&o["cols"])?;
                    if cols.len() == self.arity_of(s) && cols.iter().enumerate().all(|(i, &c)| i == c) {
                        Step::NegAll(s, self.es(&o["key"])?)
                    } else {
                        let ix = self.index(s, cols);
                        Step::NegIx(s, ix, self.es(&o["key"])?)
                    }
                }
                "test" => {
                    let s = o["cmp"].as_str().unwrap();
                    if let Some(k) = ["@<", "@<=", "@>", "@>="].iter().position(|&x| x == s) {
                        Step::STest(k as u8, self.e(&o["a"])?, self.e(&o["b"])?)
                    } else {
                        let c = Cmp::parse(s).ok_or_else(|| Unsupported("cmp".into()))?;
                        Step::Test(c, self.e(&o["a"])?, self.e(&o["b"])?)
                    }
                }
                "let" => {
                    let r = self.reg(num(&o["reg"])? as usize)?;
                    Step::Let(r, self.e(&o["e"])?)
                }
                "apart" => {
                    let e = self.e(&o["e"])?;
                    Step::Apart(e, num(&o["code"])? as u32, self.m(&o["m"])?)
                }
                "call" => {
                    let site = num(&o["site"])? as usize;
                    let mut args = Vec::new();
                    for a in o["args"].as_array().unwrap() {
                        args.push(match a.get("free") {
                            Some(r) => CArg::Free(self.reg(num(r)? as usize)?),
                            None => CArg::Bound(self.e(a)?),
                        });
                    }
                    if args.len() > MAXKEY {
                        return Err(Unsupported("call too wide".into()));
                    }
                    let consts = &self.st.call_consts[site.min(self.st.call_consts.len().saturating_sub(1))];
                    let k = |i: usize| consts.get(i).copied();
                    let native = match self.st.calls.get(site).map(|(n, a)| (n.as_str(), *a)) {
                        Some(("between", 3)) => Native::Between,
                        Some(("compare", 3)) => match (k(0), k(1), k(2)) {
                            (Some(a), Some(b), Some(c)) => Native::Compare([a, b, c]),
                            _ => Native::No,
                        },
                        Some(("msort", 2)) => k(0).zip(k(1)).map_or(Native::No, |(c, n)| Native::MSort(c as u32, n)),
                        Some(("sort", 2)) => k(0).zip(k(1)).map_or(Native::No, |(c, n)| Native::Sort(c as u32, n)),
                        Some(("keysort", 2)) => match (k(0), k(1), k(2)) {
                            (Some(c), Some(n), Some(m)) => Native::KeySort(c as u32, n, m as u32),
                            _ => Native::No,
                        },
                        _ => Native::No,
                    };
                    Step::Call(site, native, args, o["neg"].as_bool().unwrap_or(false))
                }
                "collect" => {
                    let s = self.src(pred.unwrap())?;
                    let k = num(&o["k"])? as usize;
                    if k > MAXKEY {
                        return Err(Unsupported("collect: too many keys".into()));
                    }
                    let ix = self.index(s, (0..k).collect());
                    let key = self.es(&o["key"])?;
                    let m = self.m(&o["m"])?;
                    Step::Collect(s, ix, key, m, o["default"].as_u64())
                }
                "head" => Step::Head(head, self.es(&o["args"])?),
                x => return Err(Unsupported(format!("step {x}"))),
            };
            steps.push(step);
        }
        Ok(Variant { steps })
    }
}

/// The output of a run: per own predicate, its new rows (flat).
pub struct Out {
    pub levels: u64,
    pub new: Vec<Vec<Id>>,
    /// run_delta: per own predicate, the rows left to expand (flat)
    pub left: Vec<Vec<Id>>,
    /// run_full with keep: per rule, the rows its first pass gave (None: it was given them)
    pub rule_rows: Vec<Option<Vec<Id>>>,
    /// run_full with give: the stratum's relations themselves (a min / max head's: its bests)
    pub rels: Vec<Rel>,
    /// per own predicate, the rows it gained
    pub gained: Vec<usize>,
}

/// Limits of a run.
pub struct Limits {
    pub limit: Option<u64>,
    pub deadline: Option<Instant>,
}

impl Stratum {
    /// Compile a stratum's IR ({"preds", "rules": [{"head", "full", "deltas"}]}). arity: of
    /// any predicate it names (its own and its inputs). calls: per site, (name, arity).
    pub fn compile(ir: &Value, arity: &dyn Fn(&str) -> Option<usize>) -> Result<Stratum, Unsupported> {
        let own: Vec<String> = ir["preds"].as_array().unwrap().iter().map(|p| p.as_str().unwrap().to_string()).collect();
        let n = own.len();
        let mut own_arity = Vec::new();
        for p in &own {
            let a = arity(p).ok_or_else(|| Unsupported(format!("no arity for {p}")))?;
            if a > 256 {
                return Err(Unsupported("arity over 256".into()));
            }
            own_arity.push(a);
        }
        let calls: Vec<(String, usize)> = ir.get("calls").and_then(|c| c.as_array()).map(|c| c.iter()
            .map(|x| (x["name"].as_str().unwrap_or("").to_string(), x["arity"].as_u64().unwrap_or(0) as usize)).collect())
            .unwrap_or_default();
        let call_consts: Vec<Vec<Id>> = ir.get("calls").and_then(|c| c.as_array()).map(|c| c.iter()
            .map(|x| x.get("consts").and_then(|k| k.as_array())
                .map(|k| k.iter().filter_map(|v| v.as_i64().map(|v| v as Id)).collect()).unwrap_or_default()).collect())
            .unwrap_or_default();
        let agg = own.iter().map(|p| ir.get("agg").and_then(|a| a.get(p)).and_then(|x| {
            Some((x[0].as_u64()? as usize, x[1].as_str()? == "min"))
        })).collect();
        let sums = own.iter().map(|p| ir.get("sums").and_then(|a| a.get(p)).and_then(|x| {
            Some((x[0].as_u64()? as usize, x[1].as_bool()?))
        })).collect();
        let floats = own.iter().map(|p| ir.get("floats").and_then(|f| f.get(p)).and_then(|c| c.as_array())
            .map(|c| c.iter().filter_map(|x| x.as_u64().map(|v| v as usize)).collect()).unwrap_or_default()).collect();
        let tol = ir.get("tolerance").and_then(|t| t.as_array()).map(|t| (
            t.first().and_then(|x| x.as_f64()).unwrap_or(1e-6), t.get(1).and_then(|x| x.as_f64()).unwrap_or(0.0)))
            .unwrap_or((1e-6, 0.0));
        let sum_cap = ir.get("sum_cap").and_then(|x| x.as_u64()).unwrap_or(10_000);
        let st = Stratum {
            call_consts: if call_consts.is_empty() { vec![Vec::new()] } else { call_consts },
            sum_cap,
            tol,
            floats,
            agg,
            sums,
            calls,
            own,
            own_arity,
            own_ix: vec![Vec::new(); n],
            inputs: Vec::new(),
            in_arity: Vec::new(),
            in_ix: Vec::new(),
            rules: Vec::new(),
            variants: (0..n).map(|_| Vec::new()).collect(),
        };
        let mut c = Compiler { st, arity, regs: 0 };
        for r in ir["rules"].as_array().unwrap() {
            let head = c.st.own.iter().position(|p| p == r["head"].as_str().unwrap()).unwrap();
            let full = c.variant(&r["full"], head)?;
            let rec = !r["deltas"].as_array().unwrap().is_empty();
            c.st.rules.push(Rule { head, full, rec });
            for d in r["deltas"].as_array().unwrap() {
                let p = c.st.own.iter().position(|q| q == d["pred"].as_str().unwrap()).unwrap();
                let v = c.variant(&d["ops"], head)?;
                c.st.variants[p].push(v);
            }
        }
        Ok(c.st)
    }

    pub fn recursive(&self) -> bool {
        self.variants.iter().any(|v| !v.is_empty())
    }

    /// The input relations' indexes this stratum uses, made on them if missing: per slot, the
    /// relation's index numbers (pass to the runs).
    pub fn prepare(&self, inputs: &mut [&mut Rel]) -> Vec<Vec<usize>> {
        inputs.iter_mut().enumerate().map(|(k, r)| self.in_ix[k].iter().map(|c| r.index(c)).collect()).collect()
    }

    fn own_rels(&self, own: &[&[Id]], pool: &mut [Option<Rel>]) -> Vec<Rel> {
        // (a relation this stratum made before and nobody holds any more: cleared and reused -
        // no allocation; else a new one)
        let mut rels: Vec<Rel> = self.own_arity.iter().zip(&self.agg).enumerate().map(|(k, (&a, g))| {
            match pool.get_mut(k).and_then(|p| p.take()) {
                Some(mut r) if r.arity == a && r.has_best() == g.is_some() => {
                    r.clear();
                    r
                }
                _ => match g {
                    Some((pos, min)) => Rel::with_best(a, *pos, *min),
                    None => Rel::new(a),
                },
            }
        }).collect();
        for (k, r) in rels.iter_mut().enumerate() {
            for cols in &self.own_ix[k] {
                r.index(cols);
            }
            let a = self.own_arity[k];
            if a > 0 {
                for t in own[k].chunks_exact(a) {
                    if r.has_best() {
                        r.offer(t);
                    } else {
                        r.insert(t);
                    }
                }
            }
        }
        rels
    }

    /// The rows a run gives back per own predicate: the new ones; a min / max head's, the best
    /// row of every group (the relation's whole contents).
    fn give(&self, rels: &[Rel], base: &[usize]) -> Vec<Vec<Id>> {
        rels.iter().zip(base).map(|(r, &b)| if r.has_best() { r.best_rows() } else { r.rows[b * r.arity..].to_vec() }).collect()
    }

    /// The stratum from its base facts (own: per own predicate, flat rows) to the fixpoint.
    /// kept: per rule, rows its first pass gave last time (its inputs unchanged) - used instead
    /// of running it; keep: return each run rule's rows (to keep). budget: at most this many new
    /// rows (else Stop::Budget).
    fn floatify(&self, ar: &Arith, out: &mut [Vec<Id>]) {
        for (k, cols) in self.floats.iter().enumerate() {
            if cols.is_empty() || out[k].is_empty() {
                continue;
            }
            let a = self.own_arity[k];
            for row in out[k].chunks_exact_mut(a) {
                for &c in cols {
                    if row[c] & 1 == 0 {
                        let n = (row[c] >> 1) as i64 - ar.off;
                        row[c] = 4 * crate::value::f32_key(n as f32) + 3;
                    }
                }
            }
        }
    }

    pub fn run_full(&self, ar: &Arith, host: &mut dyn Host, inputs: &[&Rel], in_ix: &[Vec<usize>], own: &[&[Id]],
                    kept: &[Option<&[Id]>], keep: bool, budget: usize, lim: &Limits, give: bool) -> Result<Out, Stop> {
        self.run_full_reusing(ar, host, inputs, in_ix, own, kept, keep, budget, lim, give, &mut [], &mut Vec::new())
    }

    /// run_full, its relations made in pool's (per own predicate: an earlier result of this
    /// stratum's that nobody holds, or None).
    #[allow(clippy::too_many_arguments)]
    pub fn run_full_reusing(&self, ar: &Arith, host: &mut dyn Host, inputs: &[&Rel], in_ix: &[Vec<usize>], own: &[&[Id]],
                            kept: &[Option<&[Id]>], keep: bool, budget: usize, lim: &Limits, give: bool,
                            pool: &mut [Option<Rel>], outbuf: &mut Vec<Vec<Id>>) -> Result<Out, Stop> {
        let recursive = self.recursive();
        if recursive && self.sums.iter().any(|s| s.is_some()) {
            return self.run_sums(ar, host, inputs, in_ix, own, budget, lim, give);
        }
        let rc = RunCx::new(host);
        let mut rels = self.own_rels(own, pool);
        let mut base: Vec<usize> = rels.iter().map(|r| r.n).collect();
        let mut work: VecDeque<(u32, u32, u64)> = VecDeque::new();
        if recursive {
            for (k, r) in rels.iter().enumerate() {
                for i in 0..r.n {
                    work.push_back((k as u32, i as u32, 1));
                }
            }
        }
        // (as many rows as the relation reused had room for: the buffers grow no more than they did)
        // (the caller's buffers, their memory kept from the last run; else as many rows as the
        // relation reused had room for)
        let mut out: Vec<Vec<Id>> = std::mem::take(outbuf);
        out.resize_with(self.own.len(), Vec::new);
        for (o, r) in out.iter_mut().zip(&rels) {
            o.clear();
            o.reserve(r.rows.capacity());
        }
        let mut regs = [0u64; MAXREG];
        let mut rule_rows = Vec::with_capacity(if keep { self.rules.len() } else { 0 });
        let new_count = |rels: &[Rel], base: &[usize]| rels.iter().zip(base).map(|(r, b)| r.n - b).sum::<usize>();
        // (the first passes all read the base facts only - as a semi-naive iteration's rules
        // do - their rows added together after: tuples' depths are the iterations they would
        // have been derived in, and the levels the iterations)
        for (i, rule) in self.rules.iter().enumerate() {
            let start = out[rule.head].len();
            match kept.get(i).copied().flatten() {
                Some(rows) => {
                    out[rule.head].extend_from_slice(rows);
                    if keep {
                        rule_rows.push(None);
                    }
                }
                None => {
                    let cx = Cx { ar, own: &rels, inp: inputs, in_ix, rc: &rc };
                    cx.exec(&rule.full.steps, 0, &mut regs, &[], &mut out);
                    if keep {
                        rule_rows.push(Some(out[rule.head][start..].to_vec()));
                    }
                }
            }
            if let Some(v) = ar.rebias.get() {
                return Err(Stop::Rebias(v));
            }
            if rc.err.get() {
                return Err(Stop::Host);
            }
            let pending: usize = out.iter().zip(&self.own_arity).map(|(o, &a)| o.len() / a.max(1)).sum();
            if pending > budget.saturating_mul(4) {   // (rows not added yet: repeats among them)
                return Err(Stop::Budget);
            }
        }
        self.floatify(ar, &mut out);
        for (k, g) in self.sums.iter().enumerate() {   // (a sum head: its facts and derivations, one row a group)
            if let Some((pos, float)) = *g {
                let a = self.own_arity[k];
                let mut all = rels[k].rows[..rels[k].n * a].to_vec();
                all.extend_from_slice(&out[k]);
                out[k] = sum_rows(ar, a, pos, float, &all)?;
                let mut fresh = Rel::new(a);
                for cols in &self.own_ix[k] {
                    fresh.index(cols);
                }
                rels[k] = fresh;
                base[k] = 0;
            }
        }
        let base = base;
        flush(&mut rels, &mut out, &mut work, recursive, 1);
        if new_count(&rels, &base) > budget {
            return Err(Stop::Budget);
        }
        let mut top = 1;
        let mut expanded = false;
        let mut delta = [0u64; 256];
        while let Some((k, i, d)) = work.pop_front() {
            let vs = &self.variants[k as usize];
            if vs.is_empty() {
                continue;
            }
            expanded = true;
            if d > top {
                top = d;
                check(lim, d)?;
                if new_count(&rels, &base) > budget {
                    return Err(Stop::Budget);
                }
            }
            let a = self.own_arity[k as usize];
            delta[..a].copy_from_slice(rels[k as usize].row(i as usize));
            for v in vs {
                let cx = Cx { ar, own: &rels, inp: inputs, in_ix, rc: &rc };
                cx.exec(&v.steps, 0, &mut regs, &delta[..a], &mut out);
            }
            self.floatify(ar, &mut out);
            flush(&mut rels, &mut out, &mut work, true, d + 1);
            if let Some(v) = ar.rebias.get() {
                return Err(Stop::Rebias(v));
            }
            if rc.err.get() {
                return Err(Stop::Host);
            }
        }
        let levels = if expanded { top + 1 } else { top };   // (the iterations semi-naive would count: its last, empty one too)
        let gained: Vec<usize> = rels.iter().zip(&base).map(|(r, &b)| r.n - b).collect();
        for o in out.iter_mut() {
            o.clear();
        }
        *outbuf = out;   // (for the next run)
        if give {   // (the relations themselves: a min / max head's, its bests alone)
            let rels = rels.into_iter().map(|r| if r.has_best() { Rel::from_flat(r.arity, &r.best_rows()) } else { r }).collect();
            return Ok(Out { levels, new: Vec::new(), left: Vec::new(), rule_rows, rels, gained });
        }
        let new = self.give(&rels, &base);
        Ok(Out { levels, new, left: Vec::new(), rule_rows, rels: Vec::new(), gained })
    }

    /// A recursive stratum of sum heads (each rule linear: at most one atom of the stratum - the
    /// engine sends no other), as Engine._sum_fixpoint: V1 = the base facts and the rules
    /// without recursion, summed per group; then each round the recursive rules' variants run
    /// on the last round's increments (one row per group: its value the increment), and their
    /// derivations summed per group are the next increments, added to the totals - the product
    /// rule, linear: no derivation counted twice. A float increment at most tol x its group's
    /// new total is added but not propagated. More rounds than sum_cap: Stop::Cycle. The relations' rows: the totals, one per group (none for a total of 0).
    fn run_sums(&self, ar: &Arith, host: &mut dyn Host, inputs: &[&Rel], in_ix: &[Vec<usize>], own: &[&[Id]],
                budget: usize, lim: &Limits, give: bool) -> Result<Out, Stop> {
        use crate::value::{f32_key, Num};
        let rc = RunCx::new(host);
        let n = self.own.len();
        let none: Vec<&[Id]> = vec![&[]; n];
        let rels = self.own_rels(&none, &mut []);   // (the variants read no relation of the stratum but the new tuple)
        let mut out: Vec<Vec<Id>> = vec![Vec::new(); n];
        let mut regs = [0u64; MAXREG];
        let stop = |rc: &RunCx| -> Result<(), Stop> {
            if let Some(v) = ar.rebias.get() {
                return Err(Stop::Rebias(v));
            }
            if rc.err.get() {
                return Err(Stop::Host);
            }
            Ok(())
        };
        for rule in self.rules.iter().filter(|r| !r.rec) {
            let cx = Cx { ar, own: &rels, inp: inputs, in_ix, rc: &rc };
            cx.exec(&rule.full.steps, 0, &mut regs, &[], &mut out);
            stop(&rc)?;
        }
        self.floatify(ar, &mut out);
        // the totals: per own predicate, a group's key (the other columns) -> its index in vals
        let mut ix: Vec<FxHashMap<Vec<Id>, usize>> = vec![FxHashMap::default(); n];
        let mut keys: Vec<Vec<Vec<Id>>> = vec![Vec::new(); n];
        let mut ints: Vec<Vec<i128>> = vec![Vec::new(); n];
        let mut fls: Vec<Vec<f32>> = vec![Vec::new(); n];
        let mut delta: Vec<Vec<Id>> = vec![Vec::new(); n];
        let mut first = true;
        let cap = self.sum_cap;
        let mut iters: u64 = 1;
        loop {
            let mut any = false;
            for k in 0..n {
                let a = self.own_arity[k];
                let Some((pos, float)) = self.sums[k] else { out[k].clear(); continue };
                if first {
                    let mut all = own[k].to_vec();
                    all.extend_from_slice(&out[k]);
                    out[k] = all;
                }
                let d = sum_rows(ar, a, pos, float, &out[k])?;
                out[k].clear();
                let mut next = Vec::new();
                for t in d.chunks_exact(a) {
                    let key: Vec<Id> = (0..a).filter(|&c| c != pos).map(|c| t[c]).collect();
                    let j = match ix[k].get(&key) {
                        Some(&j) => j,
                        None => {
                            ix[k].insert(key.clone(), keys[k].len());
                            keys[k].push(key);
                            ints[k].push(0);
                            fls[k].push(0.0);
                            keys[k].len() - 1
                        }
                    };
                    let pass = match ar.num(t[pos]) {
                        Some(Num::F(f)) if float => {
                            fls[k][j] += f;
                            let tot = fls[k][j].abs() as f64;
                            first || (f.abs() as f64) > (self.tol.0 * tot).max(self.tol.1)   // (V1: all of it)
                        }
                        Some(Num::I(i)) => {
                            ints[k][j] += i as i128;
                            if float {
                                fls[k][j] += i as f32;
                            }
                            true
                        }
                        _ => false,
                    };
                    if pass {
                        next.extend_from_slice(t);
                    }
                }
                if keys[k].len() > budget {
                    return Err(Stop::Budget);
                }
                any |= !next.is_empty();
                delta[k] = next;
            }
            first = false;
            if !any {
                break;
            }
            if iters >= cap {
                return Err(Stop::Cycle(iters));
            }
            check(&Limits { limit: None, deadline: lim.deadline }, 0)?;
            for k in 0..n {
                let a = self.own_arity[k];
                if a == 0 || self.variants[k].is_empty() {
                    continue;
                }
                for row in delta[k].chunks_exact(a) {
                    for v in &self.variants[k] {
                        let cx = Cx { ar, own: &rels, inp: inputs, in_ix, rc: &rc };
                        cx.exec(&v.steps, 0, &mut regs, row, &mut out);
                    }
                }
                stop(&rc)?;
                let pending: usize = out.iter().zip(&self.own_arity).map(|(o, &a)| o.len() / a.max(1)).sum();
                if pending > budget.saturating_mul(4) {
                    return Err(Stop::Budget);
                }
            }
            self.floatify(ar, &mut out);
            iters += 1;
        }
        let mut rows: Vec<Vec<Id>> = vec![Vec::new(); n];
        for k in 0..n {
            let a = self.own_arity[k];
            let Some((pos, float)) = self.sums[k] else { continue };
            for (j, key) in keys[k].iter().enumerate() {
                let v = if float {
                    let x = fls[k][j];
                    if !x.is_finite() {
                        return Err(Stop::Budget);
                    }
                    if x == 0.0 {
                        continue;
                    }
                    (f32_key(x) << 2) | 3
                } else {
                    if ints[k][j] == 0 {
                        continue;
                    }
                    match ar.iid(ints[k][j]) {
                        Some(v) => v,
                        None => return Err(match ar.rebias.get() { Some(r) => Stop::Rebias(r), None => Stop::Budget }),
                    }
                };
                let mut it = key.iter();
                for c in 0..a {
                    rows[k].push(if c == pos { v } else { *it.next().unwrap() });
                }
            }
        }
        let gained: Vec<usize> = rows.iter().zip(&self.own_arity).map(|(r, &a)| r.len() / a.max(1)).collect();
        if give {
            let rels = rows.iter().zip(&self.own_arity).map(|(r, &a)| Rel::from_flat(a, r)).collect();
            return Ok(Out { levels: iters, new: Vec::new(), left: Vec::new(), rule_rows: Vec::new(), rels, gained });
        }
        Ok(Out { levels: iters, new: rows, left: Vec::new(), rule_rows: Vec::new(), rels: Vec::new(), gained })
    }

    /// A recursive stratum's delta expanded (own: its relations now, the delta's rows among
    /// them; delta: per own predicate, flat rows) until no work is left or more than `exit`
    /// tuples wait. depth0: the delta's depth.
    pub fn run_delta(&self, ar: &Arith, host: &mut dyn Host, inputs: &[&Rel], in_ix: &[Vec<usize>], own: &[&[Id]],
                     delta: &[&[Id]], depth0: u64, exit: usize, lim: &Limits) -> Result<Out, Stop> {
        let rc = RunCx::new(host);
        let mut rels = self.own_rels(own, &mut []);
        let mut work: VecDeque<(u32, u32, u64)> = VecDeque::new();
        for (k, flat) in delta.iter().enumerate() {
            let a = self.own_arity[k];
            if a == 0 {
                continue;
            }
            for t in flat.chunks_exact(a) {
                let i = match rels[k].find(t) {
                    Some(i) => i,
                    None => {
                        rels[k].insert(t);
                        (rels[k].n - 1) as u32
                    }
                };
                work.push_back((k as u32, i, depth0));
            }
        }
        let base: Vec<usize> = rels.iter().map(|r| r.n).collect();   // (the delta is not new)
        let processed = !work.is_empty();
        let mut out: Vec<Vec<Id>> = vec![Vec::new(); self.own.len()];
        let mut regs = [0u64; MAXREG];
        let mut top = depth0;
        let mut row = [0u64; 256];
        while work.len() <= exit {
            let Some((k, i, d)) = work.pop_front() else { break };
            if d > top {
                top = d;
                check(lim, d)?;
            }
            let vs = &self.variants[k as usize];
            let a = self.own_arity[k as usize];
            row[..a].copy_from_slice(rels[k as usize].row(i as usize));
            for v in vs {
                let cx = Cx { ar, own: &rels, inp: inputs, in_ix, rc: &rc };
                cx.exec(&v.steps, 0, &mut regs, &row[..a], &mut out);
            }
            self.floatify(ar, &mut out);
            flush(&mut rels, &mut out, &mut work, true, d + 1);
            if let Some(v) = ar.rebias.get() {
                return Err(Stop::Rebias(v));
            }
            if rc.err.get() {
                return Err(Stop::Host);
            }
        }
        let new = self.give(&rels, &base);
        let mut left: Vec<Vec<Id>> = vec![Vec::new(); self.own.len()];
        for (k, i, _) in work {
            left[k as usize].extend_from_slice(rels[k as usize].row(i as usize));
        }
        let gained = vec![0; self.own.len()];
        Ok(Out { levels: if processed { top - depth0 + 1 } else { 0 }, new, left, rule_rows: Vec::new(), rels: Vec::new(), gained })
    }
}

fn check(lim: &Limits, d: u64) -> Result<(), Stop> {
    if let Some(l) = lim.limit {
        if d > l {
            return Err(Stop::Limit(d));
        }
    }
    if let Some(t) = lim.deadline {
        if Instant::now() > t {
            return Err(Stop::Timeout);
        }
    }
    Ok(())
}

/// A sum head's rows: per group (the other columns) the sum of the values in column pos - as
/// the engine's _sum_reduce: a float column sums integers and floats (in float32, summed here
/// in f64 and rounded once), an integer column integers only; values that are no numbers are
/// left out, and groups whose total is zero have no row. A total out of range (or not finite):
/// Stop::Budget - the engine's own path then raises as it does; one below -off: Stop::Rebias.
fn sum_rows(ar: &Arith, a: usize, pos: usize, float: bool, rows: &[Id]) -> Result<Vec<Id>, Stop> {
    use crate::value::{f32_key, Num};
    let mut ix: FxHashMap<Vec<Id>, usize> = FxHashMap::default();
    let mut acc: Vec<(Vec<Id>, f64, i128)> = Vec::new();
    if a == 0 {
        return Ok(Vec::new());
    }
    for t in rows.chunks_exact(a) {
        let (f, i) = match ar.num(t[pos]) {
            Some(Num::I(i)) => (i as f64, i as i128),
            Some(Num::F(f)) if float => (f as f64, 0),
            _ => continue,
        };
        let key: Vec<Id> = (0..a).filter(|&c| c != pos).map(|c| t[c]).collect();
        let j = *ix.entry(key.clone()).or_insert_with(|| {
            acc.push((key, 0.0, 0));
            acc.len() - 1
        });
        acc[j].1 += f;
        acc[j].2 += i;
    }
    let mut out = Vec::with_capacity(acc.len() * a);
    for (key, f, i) in acc {
        let v = if float {
            let x = f as f32;
            if !x.is_finite() {
                return Err(Stop::Budget);
            }
            if x == 0.0 {
                continue;
            }
            (f32_key(x) << 2) | 3
        } else {
            if i == 0 {
                continue;
            }
            match ar.iid(i) {
                Some(v) => v,
                None => return Err(match ar.rebias.get() { Some(r) => Stop::Rebias(r), None => Stop::Budget }),
            }
        };
        let mut k = key.into_iter();
        for c in 0..a {
            out.push(if c == pos { v } else { k.next().unwrap() });
        }
    }
    Ok(out)
}

fn flush(rels: &mut [Rel], out: &mut [Vec<Id>], work: &mut VecDeque<(u32, u32, u64)>, push: bool, depth: u64) {
    for (k, buf) in out.iter_mut().enumerate() {
        if buf.is_empty() {
            continue;
        }
        let a = rels[k].arity;
        let best = rels[k].has_best();
        if a > 0 {
            for t in buf.chunks_exact(a) {
                let added = if best { rels[k].offer(t) } else { rels[k].insert(t) };
                if added && push {
                    work.push_back((k as u32, (rels[k].n - 1) as u32, depth));
                }
            }
        }
        buf.clear();
    }
}

struct Cx<'a, 'h> {
    ar: &'a Arith,
    own: &'a [Rel],
    inp: &'a [&'a Rel],
    in_ix: &'a [Vec<usize>],
    rc: &'a RunCx<'h>,
}

impl<'a, 'h> Cx<'a, 'h> {
    #[inline]
    fn rel(&self, s: Src) -> &'a Rel {
        match s {
            Src::Own(k) => &self.own[k],
            Src::In(k) => self.inp[k],
        }
    }

    #[inline]
    fn ix(&self, s: Src, j: usize) -> usize {
        match s {
            Src::Own(_) => j,
            Src::In(k) => self.in_ix[k][j],
        }
    }

    #[inline]
    fn ev(&self, e: &E, regs: &[u64]) -> Option<Id> {
        match e {
            E::R(r) => Some(regs[*r]),
            E::K(k) => Some(*k),
            E::F(op, a, b) => {
                let x = self.ev(a, regs)?;
                let y = if op.unary() { x } else { self.ev(b, regs)? };
                self.ar.apply(*op, x, y)
            }
            E::Make(code, args) => {
                let mut buf = [0u64; MAXKEY];
                if args.len() > MAXKEY {
                    return None;
                }
                for (i, a) in args.iter().enumerate() {
                    buf[i] = self.ev(a, regs)?;
                }
                let got = self.rc.host.borrow_mut().make(*code, &buf[..args.len()]);
                if got.is_none() {
                    self.rc.err.set(true);
                }
                got
            }
            E::Typeof(a) => {
                let x = self.ev(a, regs)?;
                let t = if x & 1 == 0 {
                    0
                } else if x & 3 == 3 {
                    3
                } else {
                    match self.rc.host.borrow_mut().kind(x) {
                        Some(k) => k,
                        None => {
                            self.rc.err.set(true);
                            return None;
                        }
                    }
                };
                self.ar.iid(t as i128)
            }
        }
    }

    #[inline]
    fn matches(&self, m: &[M], row: &[Id], regs: &mut [u64]) -> bool {
        for x in m {
            match x {
                M::Bind(c, r) => regs[*r] = row[*c],
                M::Eq(c, e) => match self.ev(e, regs) {
                    Some(v) if v == row[*c] => {}
                    _ => return false,
                },
            }
        }
        true
    }

    #[inline]
    fn key(&self, es: &[E], regs: &[u64], buf: &mut [Id; MAXKEY]) -> bool {
        for (i, e) in es.iter().enumerate() {
            match self.ev(e, regs) {
                Some(v) => buf[i] = v,
                None => return false,
            }
        }
        true
    }

    /// A native built-in's answer: (the argument it gives, Some(Some(value)) | Some(None) - no
    /// solution - | None: not covered here, the host's).
    fn native_call(&self, nat: Native, vals: &[Option<Id>]) -> (usize, Option<Option<Id>>) {
        use std::cmp::Ordering;
        let mut h = self.rc.host.borrow_mut();
        let items = |h: &mut std::cell::RefMut<'_, &mut dyn Host>, lst: Id, cons: u32, nil: Id| -> Option<Vec<Id>> {
            let mut out = Vec::new();
            let mut id = lst;
            loop {
                if id == nil {
                    return Some(out);
                }
                match h.apart(id)? {
                    Some((c, a)) if c == cons && a.len() == 2 => {
                        out.push(a[0]);
                        id = a[1];
                    }
                    _ => return None,
                }
            }
        };
        let build = |h: &mut std::cell::RefMut<'_, &mut dyn Host>, xs: &[Id], cons: u32, nil: Id| -> Option<Id> {
            let mut acc = nil;
            for &x in xs.iter().rev() {
                acc = h.make(cons, &[x, acc])?;
            }
            Some(acc)
        };
        let sort_by = |h: &mut std::cell::RefMut<'_, &mut dyn Host>, xs: &mut Vec<(Id, Id)>| -> bool {
            let mut ok = true;
            xs.sort_by(|a, b| match h.order(a.0, b.0) {
                Some(o) => o,
                None => {
                    ok = false;
                    Ordering::Equal
                }
            });
            ok
        };
        match nat {
            Native::Compare(ids) => {
                let (Some(a), Some(b)) = (vals[1], vals[2]) else { return (0, None) };
                match h.order(a, b) {
                    Some(Ordering::Less) => (0, Some(Some(ids[0]))),
                    Some(Ordering::Equal) => (0, Some(Some(ids[1]))),
                    Some(Ordering::Greater) => (0, Some(Some(ids[2]))),
                    None => (0, None),
                }
            }
            Native::MSort(cons, nil) | Native::Sort(cons, nil) => {
                let Some(lst) = vals[0] else { return (1, None) };
                let Some(xs) = items(&mut h, lst, cons, nil) else { return (1, None) };
                let mut pairs: Vec<(Id, Id)> = xs.iter().map(|&x| (x, x)).collect();
                if !sort_by(&mut h, &mut pairs) {
                    return (1, None);
                }
                let mut srt: Vec<Id> = pairs.into_iter().map(|p| p.1).collect();
                if matches!(nat, Native::Sort(..)) {
                    let mut uniq: Vec<Id> = Vec::with_capacity(srt.len());
                    for x in srt {
                        match uniq.last() {
                            Some(&u) => match h.order(u, x) {
                                Some(Ordering::Equal) => {}
                                Some(_) => uniq.push(x),
                                None => return (1, None),
                            },
                            None => uniq.push(x),
                        }
                    }
                    srt = uniq;
                }
                (1, build(&mut h, &srt, cons, nil).map(Some))
            }
            Native::KeySort(cons, nil, minus) => {
                let Some(lst) = vals[0] else { return (1, None) };
                let Some(xs) = items(&mut h, lst, cons, nil) else { return (1, None) };
                let mut pairs = Vec::with_capacity(xs.len());
                for &x in &xs {
                    match h.apart(x) {
                        Some(Some((c, a))) if c == minus && a.len() == 2 => pairs.push((a[0], x)),
                        _ => return (1, None),
                    }
                }
                if !sort_by(&mut h, &mut pairs) {
                    return (1, None);
                }
                let srt: Vec<Id> = pairs.into_iter().map(|p| p.1).collect();
                (1, build(&mut h, &srt, cons, nil).map(Some))
            }
            _ => (0, None),
        }
    }

    fn exec(&self, steps: &[Step], pc: usize, regs: &mut [u64; MAXREG], delta: &[Id], out: &mut [Vec<Id>]) {
        match &steps[pc] {
            Step::Delta(m) => {
                if self.matches(m, delta, regs) {
                    self.exec(steps, pc + 1, regs, delta, out);
                }
            }
            Step::Scan(s, m) => {
                let rel = self.rel(*s);
                for i in 0..rel.n {
                    if self.rc.err.get() {
                        return;
                    }
                    if self.matches(m, rel.row(i), regs) {
                        self.exec(steps, pc + 1, regs, delta, out);
                    }
                }
            }
            Step::Probe(s, j, key, m) => {
                let rel = self.rel(*s);
                let mut buf = [0u64; MAXKEY];
                if !self.key(key, regs, &mut buf) {
                    return;
                }
                for i in rel.lookup(self.ix(*s, *j), &buf[..key.len()]) {
                    if self.matches(m, rel.row(i as usize), regs) {
                        self.exec(steps, pc + 1, regs, delta, out);
                    }
                }
            }
            Step::NegAll(s, key) => {
                let mut buf = [0u64; MAXKEY];
                if !self.key(key, regs, &mut buf) {
                    return;
                }
                if !self.rel(*s).contains(&buf[..key.len()]) {
                    self.exec(steps, pc + 1, regs, delta, out);
                }
            }
            Step::NegIx(s, j, key) => {
                let mut buf = [0u64; MAXKEY];
                if !self.key(key, regs, &mut buf) {
                    return;
                }
                if self.rel(*s).lookup(self.ix(*s, *j), &buf[..key.len()]).is_empty() {
                    self.exec(steps, pc + 1, regs, delta, out);
                }
            }
            Step::STest(k, a, b) => {
                if let (Some(x), Some(y)) = (self.ev(a, regs), self.ev(b, regs)) {
                    use std::cmp::Ordering::*;
                    let o = match self.rc.host.borrow_mut().order(x, y) {
                        Some(o) => o,
                        None => {
                            self.rc.err.set(true);
                            return;
                        }
                    };
                    if match k { 0 => o == Less, 1 => o != Greater, 2 => o == Greater, _ => o != Less } {
                        self.exec(steps, pc + 1, regs, delta, out);
                    }
                }
            }
            Step::Test(c, a, b) => {
                if let (Some(x), Some(y)) = (self.ev(a, regs), self.ev(b, regs)) {
                    if self.ar.cmp(*c, x, y) {
                        self.exec(steps, pc + 1, regs, delta, out);
                    }
                }
            }
            Step::Let(r, e) => {
                if let Some(v) = self.ev(e, regs) {
                    regs[*r] = v;
                    self.exec(steps, pc + 1, regs, delta, out);
                }
            }
            Step::Apart(e, code, m) => {
                let Some(x) = self.ev(e, regs) else { return };
                if x & 3 != 1 {
                    return;
                }
                let got = self.rc.host.borrow_mut().apart(x);
                match got {
                    None => self.rc.err.set(true),
                    Some(Some((c, args))) if c == *code => {
                        if self.matches(m, &args, regs) {
                            self.exec(steps, pc + 1, regs, delta, out);
                        }
                    }
                    _ => {}
                }
            }
            Step::Call(site, native, args, neg) => {
                let mut vals: [Option<Id>; MAXKEY] = [None; MAXKEY];
                for (i, a) in args.iter().enumerate() {
                    if let CArg::Bound(e) = a {
                        match self.ev(e, regs) {
                            Some(v) => vals[i] = Some(v),
                            None => return,
                        }
                    }
                }
                let vals = &vals[..args.len()];
                if !*neg && !matches!(native, Native::No | Native::Between) {
                    // (compare/3, msort/2, sort/2, keysort/2 here; a case not covered: the host's)
                    let (at, got) = self.native_call(*native, vals);
                    if let Some(res) = got {
                        if let Some(r) = res {
                            match &args[at] {
                                CArg::Free(reg) => {
                                    regs[*reg] = r;
                                    self.exec(steps, pc + 1, regs, delta, out);
                                }
                                CArg::Bound(_) => {
                                    if vals[at] == Some(r) {
                                        self.exec(steps, pc + 1, regs, delta, out);
                                    }
                                }
                            }
                        }
                        return;
                    }
                }
                if *native == Native::Between && !*neg {
                    // between(L, H, X), integers: here
                    if let (Some(lo), Some(hi)) = (vals[0], vals[1]) {
                        if lo & 1 == 0 && hi & 1 == 0 {
                            let (l, h) = ((lo >> 1) as i64 - self.ar.off, (hi >> 1) as i64 - self.ar.off);
                            match (&args[2], vals[2]) {
                                (_, Some(x)) => {
                                    if x & 1 == 0 {
                                        let v = (x >> 1) as i64 - self.ar.off;
                                        if l <= v && v <= h {
                                            self.exec(steps, pc + 1, regs, delta, out);
                                        }
                                    }
                                    return;
                                }
                                (CArg::Free(r), None) if h - l < MAX_SOLUTIONS => {
                                    for v in l..=h {
                                        if self.rc.err.get() {
                                            return;
                                        }
                                        match self.ar.iid(v as i128) {
                                            Some(id) => regs[*r] = id,
                                            None => return,
                                        }
                                        self.exec(steps, pc + 1, regs, delta, out);
                                    }
                                    return;
                                }
                                _ => {}
                            }
                        }
                    }
                }
                let key = (*site, vals.to_vec());
                let sols = {
                    let hit = self.rc.memo.borrow().get(&key).cloned();
                    match hit {
                        Some(s) => s,
                        None => {
                            let got = self.rc.host.borrow_mut().call(*site, vals);
                            match got {
                                Some(rows) => {
                                    let rows = Rc::new(rows);
                                    self.rc.memo.borrow_mut().insert(key, rows.clone());
                                    rows
                                }
                                None => {
                                    self.rc.err.set(true);
                                    return;
                                }
                            }
                        }
                    }
                };
                if *neg {
                    if sols.is_empty() {
                        self.exec(steps, pc + 1, regs, delta, out);
                    }
                    return;
                }
                for sol in sols.iter() {
                    let mut j = 0;
                    for a in args {
                        if let CArg::Free(r) = a {
                            regs[*r] = sol[j];
                            j += 1;
                        }
                    }
                    self.exec(steps, pc + 1, regs, delta, out);
                }
            }
            Step::Collect(s, j, key, m, default) => {
                let rel = self.rel(*s);
                let mut buf = [0u64; MAXKEY + 1];
                let k = key.len();
                for (i, e) in key.iter().enumerate() {
                    match self.ev(e, regs) {
                        Some(v) => buf[i] = v,
                        None => return,
                    }
                }
                let rows = rel.lookup(self.ix(*s, *j), &buf[..k]);
                if rows.is_empty() {
                    if let Some(d) = default {
                        buf[k] = *d;
                        if self.matches(m, &buf[..k + 1], regs) {
                            self.exec(steps, pc + 1, regs, delta, out);
                        }
                    }
                    return;
                }
                for i in rows {
                    if self.matches(m, rel.row(i as usize), regs) {
                        self.exec(steps, pc + 1, regs, delta, out);
                    }
                }
            }
            Step::Head(h, args) => {
                let o = &mut out[*h];
                let start = o.len();
                for e in args {
                    match self.ev(e, regs) {
                        Some(v) => o.push(v),
                        None => {
                            o.truncate(start);
                            return;
                        }
                    }
                }
            }
        }
    }
}
