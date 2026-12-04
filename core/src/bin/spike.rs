//! M1 spike: run the strata of dumped Vaults moves (core_spike/dump.py) in Rust, check every
//! relation against Python's, and time them.
use std::collections::{HashMap, HashSet};
use std::time::Instant;

use pdl_core::eval::{Limits, NoHost, Stratum};
use pdl_core::rel::Rel;
use pdl_core::value::Arith;
use serde_json::Value;

struct Store {
    rels: Vec<Rel>,
    slot: HashMap<String, usize>,
}

fn flat(v: &Value) -> Vec<u64> {
    v.as_array().unwrap().iter().map(|x| x.as_u64().unwrap()).collect()
}

fn main() {
    let path = std::env::args().nth(1).expect("dump.json");
    let reps: usize = std::env::args().nth(2).map(|s| s.parse().unwrap()).unwrap_or(200);
    let d: Value = serde_json::from_str(&std::fs::read_to_string(path).unwrap()).unwrap();
    let moves = d["moves"].as_u64().unwrap() as usize;

    let t = Instant::now();
    let mut store = Store { rels: Vec::new(), slot: HashMap::new() };
    for (k, s) in d["snap"].as_object().unwrap() {
        let a = s["arity"].as_u64().unwrap() as usize;
        store.slot.insert(k.clone(), store.rels.len());
        store.rels.push(Rel::from_flat(a, &flat(&s["rows"])));
    }
    let load = t.elapsed();

    struct R {
        mv: usize,
        st: Stratum,
        slots: Vec<usize>,
        in_ix: Vec<Vec<usize>>,
        own: Vec<Vec<u64>>,
        expect: Vec<HashSet<Vec<u64>>>,
        off: i64,
        py: f64,
        name: String,
    }
    let t = Instant::now();
    let mut runs = Vec::new();
    let mut failed = 0;
    for r in d["runs"].as_array().unwrap() {
        if r["ir"].is_null() {
            continue;
        }
        let own_obj = r["own"].as_object().unwrap();
        let imap = r["inputs"].as_object().unwrap();
        let arity = |p: &str| -> Option<usize> {
            if let Some(o) = own_obj.get(p) { return Some(o["arity"].as_u64().unwrap() as usize) }
            imap.get(p).map(|k| store.rels[store.slot[k.as_str().unwrap()]].arity)
        };
        match Stratum::compile(&r["ir"], &arity) {
            Ok(st) => {
                let slots: Vec<usize> = st.inputs.iter().map(|p| store.slot[imap[p].as_str().unwrap()]).collect();
                let in_ix: Vec<Vec<usize>> = slots.iter().enumerate()
                    .map(|(k, &s)| st.in_ix[k].iter().map(|c| store.rels[s].index(c)).collect()).collect();
                let own = st.own.iter().map(|p| flat(&own_obj[p]["rows"])).collect();
                let expect = st
                    .own
                    .iter()
                    .enumerate()
                    .map(|(k, p)| {
                        let a = st.own_arity[k];
                        flat(&r["expect"][p]).chunks_exact(a.max(1)).map(|c| c.to_vec()).collect()
                    })
                    .collect();
                runs.push(R {
                    mv: r["move"].as_u64().unwrap() as usize,
                    st,
                    slots,
                    in_ix,
                    own,
                    expect,
                    off: r["off"].as_i64().unwrap(),
                    py: r["py_s"].as_f64().unwrap(),
                    name: format!("{}:{}", r["engine"].as_str().unwrap(), r["scc"]),
                });
            }
            Err(e) => {
                failed += 1;
                eprintln!("not compiled: {:?}", e);
            }
        }
    }
    let compile = t.elapsed();
    let lim = Limits { limit: None, deadline: None };
    let go = |r: &R| {
        let refs: Vec<&Rel> = r.slots.iter().map(|&s| &store.rels[s]).collect();
        let ar = Arith::new(r.off);
        let own: Vec<&[u64]> = r.own.iter().map(|v| v.as_slice()).collect();
        r.st.run_full(&ar, &mut NoHost, &refs, &r.in_ix, &own, &[], false, usize::MAX, &lim, false).ok().map(|o| {
            // (the stratum's relations: base facts and new rows)
            o.new.into_iter().enumerate().map(|(k, n)| { let mut v = r.own[k].clone(); v.extend(n); v }).collect::<Vec<_>>()
        })
    };

    // check
    let mut wrong = 0;
    for r in &runs {
        match go(r) {
            None => {
                wrong += 1;
                println!("STOPPED {}", r.name)
            }
            Some(rels) => {
                for (k, flat) in rels.iter().enumerate() {
                    let a = r.st.own_arity[k].max(1);
                    let got: HashSet<Vec<u64>> = flat.chunks_exact(a).map(|c| c.to_vec()).collect();
                    if got != r.expect[k] {
                        wrong += 1;
                        let extra: Vec<_> = got.difference(&r.expect[k]).take(3).collect();
                        let missing: Vec<_> = r.expect[k].difference(&got).take(3).collect();
                        println!("WRONG {} {}: rust {} python {}; extra {:?} missing {:?}", r.name, r.st.own[k], got.len(), r.expect[k].len(), extra, missing);
                    }
                }
            }
        }
    }

    // time
    let mut per = vec![0f64; runs.len()];
    for _ in 0..reps {
        for (i, r) in runs.iter().enumerate() {
            let t = Instant::now();
            let out = go(r);
            per[i] += t.elapsed().as_secs_f64();
            std::hint::black_box(out);
        }
    }
    let rust: f64 = per.iter().sum::<f64>() / reps as f64;
    let py: f64 = runs.iter().map(|r| r.py).sum();
    println!(
        "{} strata compiled ({} not), {} wrong; load {:.1} ms, compile+input indexes {:.2} ms (all {} moves)",
        runs.len(), failed, wrong, load.as_secs_f64() * 1e3, compile.as_secs_f64() * 1e3, moves
    );
    println!(
        "a move: python {:.3} ms, rust {:.4} ms  ({:.0}x)  [same strata]",
        py * 1e3 / moves as f64, rust * 1e3 / moves as f64, py / rust
    );
    let mut idx: Vec<usize> = (0..runs.len()).collect();
    idx.sort_by(|&a, &b| per[b].partial_cmp(&per[a]).unwrap());
    for &i in idx.iter().take(8) {
        let r = &runs[i];
        println!("  rust {:8.2} us  python {:8.1} us  move {} {}", per[i] / reps as f64 * 1e6, r.py * 1e6, r.mv, r.name);
    }
}
