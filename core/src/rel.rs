//! Relations: rows of ids, stored flat (row i is rows[i*arity .. (i+1)*arity]), append-only,
//! with a hash set of row numbers (no duplicates) and hash indexes on sets of columns, kept up
//! to date as rows are added. No allocation per row beyond the vectors' growth: an index's
//! groups are chains through one array (a row's next row of its group), not a vector each.

use hashbrown::HashTable;
use rustc_hash::FxHasher;
use std::hash::Hasher;

use crate::value::Id;

#[inline]
pub fn hash_vals<I: Iterator<Item = Id>>(it: I) -> u64 {
    let mut h = FxHasher::default();
    for v in it {
        h.write_u64(v);
    }
    h.finish()
}

/// The rows with given values in some columns: groups of row numbers, found by hash.
pub struct Index {
    pub cols: Vec<usize>,
    table: HashTable<u32>,      // group numbers
    first: Vec<u32>,            // per group its first row (it gives the key)
    last: Vec<u32>,             // per group its last row
    next: Vec<u32>,             // per row (by number) the next row of its group, END after the last
}

const END: u32 = u32::MAX;

/// A group's rows, in the order they came: an index's chain.
#[derive(Clone, Copy)]
pub struct Group<'a> {
    next: &'a [u32],
    at: u32,
}

impl<'a> Group<'a> {
    #[inline]
    pub fn is_empty(&self) -> bool {
        self.at == END
    }
}

impl<'a> Iterator for Group<'a> {
    type Item = u32;
    #[inline]
    fn next(&mut self) -> Option<u32> {
        if self.at == END {
            return None;
        }
        let i = self.at;
        self.at = self.next[i as usize];
        Some(i)
    }
}

pub struct Rel {
    pub arity: usize,
    pub n: usize,
    pub rows: Vec<Id>,
    set: HashTable<u32>,
    pub ixs: Vec<Index>,
    /// a min / max head: the best row per group (the other columns), by value in column pos
    best: Option<Best>,
}

struct Best {
    pos: usize,
    min: bool,
    table: HashTable<u32>,   // group -> its best row's number
}

impl Rel {
    pub fn new(arity: usize) -> Rel {
        Rel { arity, n: 0, rows: Vec::new(), set: HashTable::new(), ixs: Vec::new(), best: None }
    }

    /// A relation of a min / max head: rows come in through offer.
    pub fn with_best(arity: usize, pos: usize, min: bool) -> Rel {
        let mut r = Rel::new(arity);
        r.best = Some(Best { pos, min, table: HashTable::new() });
        r
    }

    /// Empty again, its memory kept (its vectors' and tables' capacity, its indexes' columns):
    /// a stratum's relation reused the next time it runs (a game's step).
    pub fn clear(&mut self) {
        self.n = 0;
        self.rows.clear();
        self.set.clear();
        for ix in self.ixs.iter_mut() {
            ix.table.clear();
            ix.first.clear();
            ix.last.clear();
            ix.next.clear();
        }
        if let Some(b) = self.best.as_mut() {
            b.table.clear();
        }
    }

    pub fn has_best(&self) -> bool {
        self.best.is_some()
    }

    /// A row for a min / max head: added if it is its group's first or strictly better than the
    /// group's best (ids compared, as the engine's tensors compare them); then it is the best.
    pub fn offer(&mut self, t: &[Id]) -> bool {
        let mut b = self.best.take().expect("offer: not a min / max relation");
        let (a, pos) = (self.arity, b.pos);
        let h = hash_vals(t.iter().enumerate().filter(|(c, _)| *c != pos).map(|(_, &v)| v));
        let rows = &self.rows;
        let same = |i: u32| (0..a).all(|c| c == pos || rows[i as usize * a + c] == t[c]);
        let old = b.table.find(h, |&i| same(i)).copied();
        let better = match old {
            None => true,
            Some(i) => {
                let v = self.rows[i as usize * a + pos];
                if b.min { t[pos] < v } else { t[pos] > v }
            }
        };
        let mut added = false;
        if better {
            if self.insert(t) {
                added = true;
            }
            let i = match self.find(t) {
                Some(i) => i,
                None => unreachable!(),
            };
            let rows = &self.rows;
            match old {
                Some(_) => {
                    let slot = b.table.find_mut(h, |&j| (0..a).all(|c| c == pos || rows[j as usize * a + c] == t[c])).unwrap();
                    *slot = i;
                }
                None => {
                    b.table.insert_unique(h, i, |&j| hash_vals((0..a).filter(|&c| c != pos).map(|c| rows[j as usize * a + c])));
                }
            }
        }
        self.best = Some(b);
        added
    }

    /// The same rows as another relation (as sets)?
    pub fn same_set(&self, other: &Rel) -> bool {
        self.arity == other.arity && self.n == other.n && (0..other.n).all(|i| self.contains(other.row(i)))
    }

    /// The largest id in these columns, not counting floats (the engine's key-width check).
    pub fn top(&self, cols: &[usize]) -> i64 {
        let mut t: i64 = -1;
        for i in 0..self.n {
            let r = self.row(i);
            for &c in cols {
                let v = r[c];
                if v & 3 != 3 && v as i64 > t {
                    t = v as i64;
                }
            }
        }
        t
    }

    /// The best row of every group (flat), for a min / max head.
    pub fn best_rows(&self) -> Vec<Id> {
        let b = self.best.as_ref().expect("best_rows: not a min / max relation");
        let mut out = Vec::with_capacity(b.table.len() * self.arity);
        for &i in b.table.iter() {
            out.extend_from_slice(self.row(i as usize));
        }
        out
    }

    pub fn from_flat(arity: usize, flat: &[Id]) -> Rel {
        let mut r = Rel::new(arity);
        if arity > 0 {
            r.rows.reserve(flat.len());
            for t in flat.chunks_exact(arity) {
                r.insert(t);
            }
        }
        r
    }

    #[inline]
    pub fn row(&self, i: usize) -> &[Id] {
        &self.rows[i * self.arity..(i + 1) * self.arity]
    }

    #[inline]
    pub fn contains(&self, t: &[Id]) -> bool {
        self.find(t).is_some()
    }

    /// The row's number, if it is here.
    #[inline]
    pub fn find(&self, t: &[Id]) -> Option<u32> {
        let h = hash_vals(t.iter().copied());
        let (rows, a) = (&self.rows, self.arity);
        self.set.find(h, |&i| &rows[i as usize * a..(i as usize + 1) * a] == t).copied()
    }

    /// Add a row; false if it is there already.
    pub fn insert(&mut self, t: &[Id]) -> bool {
        debug_assert_eq!(t.len(), self.arity);
        let h = hash_vals(t.iter().copied());
        let a = self.arity;
        {
            let rows = &self.rows;
            if self.set.find(h, |&i| &rows[i as usize * a..(i as usize + 1) * a] == t).is_some() {
                return false;
            }
        }
        let i = self.n as u32;
        self.rows.extend_from_slice(t);
        self.n += 1;
        {
            let rows = &self.rows;
            self.set.insert_unique(h, i, |&j| hash_vals(rows[j as usize * a..(j as usize + 1) * a].iter().copied()));
        }
        for ix in self.ixs.iter_mut() {
            ix.add(&self.rows, a, i);
        }
        true
    }

    /// The index on these columns (made now if there is none): its number.
    pub fn index(&mut self, cols: &[usize]) -> usize {
        if let Some(k) = self.ixs.iter().position(|ix| ix.cols == cols) {
            return k;
        }
        let mut ix = Index { cols: cols.to_vec(), table: HashTable::new(), first: Vec::new(), last: Vec::new(),
                             next: Vec::with_capacity(self.n) };
        for i in 0..self.n as u32 {
            ix.add(&self.rows, self.arity, i);
        }
        self.ixs.push(ix);
        self.ixs.len() - 1
    }

    /// The rows whose index columns hold the key.
    #[inline]
    pub fn lookup(&self, ix: usize, key: &[Id]) -> Group<'_> {
        let ix = &self.ixs[ix];
        let h = hash_vals(key.iter().copied());
        let (rows, a, cols, first) = (&self.rows, self.arity, &ix.cols, &ix.first);
        match ix.table.find(h, |&g| {
            let f = first[g as usize] as usize * a;
            cols.iter().zip(key).all(|(&c, &k)| rows[f + c] == k)
        }) {
            Some(&g) => Group { next: &ix.next, at: ix.first[g as usize] },
            None => Group { next: &ix.next, at: END },
        }
    }
}

impl Index {
    fn add(&mut self, rows: &[Id], a: usize, i: u32) {
        let base = i as usize * a;
        let h = hash_vals(self.cols.iter().map(|&c| rows[base + c]));
        debug_assert_eq!(self.next.len(), i as usize);
        self.next.push(END);
        let (cols, first) = (&self.cols, &self.first);
        let found = self.table.find(h, |&g| {
            let f = first[g as usize] as usize * a;
            cols.iter().all(|&c| rows[f + c] == rows[base + c])
        }).copied();
        match found {
            Some(g) => {
                let l = self.last[g as usize];
                self.next[l as usize] = i;
                self.last[g as usize] = i;
            }
            None => {
                let g = self.first.len() as u32;
                self.first.push(i);
                self.last.push(i);
                let first = &self.first;
                self.table.insert_unique(h, g, |&q| {
                    let f = first[q as usize] as usize * a;
                    hash_vals(cols.iter().map(|&c| rows[f + c]))
                });
            }
        }
    }
}
