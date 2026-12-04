//! Values: the engine's ids (pdl/engine.py, Symbols). An integer n is 2(n + off) (even; `off`
//! fixed for a run), a string or term 4j+1, a float32 4k+3 with k its order-preserving key
//! (f32_key). Integers and floats each compare numerically by id. An operation whose result is
//! not a value (out of range, not finite, wrong type) has no result (None) - as in pdl/small.py
//! and pdl/arith.py, whose semantics these mirror.

pub type Id = u64;

pub const LIM: i128 = 1 << 61; // integers are -2^61 <= n < 2^61
pub const SET_MAX: i64 = 60;

#[inline]
pub fn f32_key(x: f32) -> u64 {
    let b = (x + 0.0).to_bits();
    (if b >> 31 == 1 { b ^ 0xFFFF_FFFF } else { b | 0x8000_0000 }) as u64
}

#[inline]
pub fn f32_of_key(k: u64) -> f32 {
    let k = k as u32;
    let b = if k >> 31 == 1 { k & 0x7FFF_FFFF } else { k ^ 0xFFFF_FFFF };
    f32::from_bits(b)
}

#[derive(Clone, Copy, Debug)]
pub enum Num {
    I(i64),
    F(f32),
}

impl Num {
    #[inline]
    fn f(self) -> f32 {
        match self {
            Num::I(i) => i as f32,
            Num::F(f) => f,
        }
    }
    #[inline]
    fn f64(self) -> f64 {
        match self {
            Num::I(i) => i as f64,
            Num::F(f) => f as f64,
        }
    }
}

/// Arithmetic on ids, for one run's integer offset. `rebias` is set when an integer result
/// falls below -off (the engine then starts the run over with a larger offset).
pub struct Arith {
    pub off: i64,
    pub rebias: std::cell::Cell<Option<i128>>,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Op {
    Add, Sub, Mul, Quot, Div, Mod, Min, Max,
    Bit, Range, Or, And, Andn, Card, Smin, Smax,
    Abs, Sign, Neg, Float, Integer, Floor, Ceiling, Round, Truncate, Msb,
    Sqrt, Sin, Cos, Tan, Atan, Exp, Log,
    Pow, Caret, Atan2, Gcd, Shl, Shr, Xor, IntDiv, Rem,
}

impl Op {
    pub fn parse(s: &str) -> Option<Op> {
        use Op::*;
        Some(match s {
            "+" => Add, "-" => Sub, "*" => Mul, "/" => Quot, "div" => Div, "mod" => Mod,
            "min" => Min, "max" => Max,
            "bit" => Bit, "range" => Range, "or" => Or, "and" => And, "andn" => Andn,
            "card" => Card, "smin" => Smin, "smax" => Smax,
            "abs" => Abs, "sign" => Sign, "neg" => Neg, "float" => Float, "integer" => Integer,
            "floor" => Floor, "ceiling" => Ceiling, "round" => Round, "truncate" => Truncate,
            "msb" => Msb, "sqrt" => Sqrt, "sin" => Sin, "cos" => Cos, "tan" => Tan,
            "atan" => Atan, "exp" => Exp, "log" => Log,
            "**" => Pow, "^" => Caret, "atan2" => Atan2, "gcd" => Gcd, "<<" => Shl, ">>" => Shr,
            "xor" => Xor, "//" => IntDiv, "rem" => Rem,
            _ => return None,
        })
    }
    pub fn unary(self) -> bool {
        use Op::*;
        matches!(self, Bit | Card | Smin | Smax | Abs | Sign | Neg | Float | Integer | Floor | Ceiling
            | Round | Truncate | Msb | Sqrt | Sin | Cos | Tan | Atan | Exp | Log)
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Cmp {
    Eq, Ne, Lt, Le, Gt, Ge,
}

impl Cmp {
    pub fn parse(s: &str) -> Option<Cmp> {
        Some(match s {
            "=" => Cmp::Eq, "!=" => Cmp::Ne, "<" => Cmp::Lt, "<=" => Cmp::Le, ">" => Cmp::Gt, ">=" => Cmp::Ge,
            _ => return None,
        })
    }
}

#[inline]
fn fid(x: f32) -> Option<Id> {
    if x.is_finite() { Some(4 * f32_key(x) + 3) } else { None }
}

fn round_half_away(x: f64) -> f64 {
    (x.abs() + 0.5).floor() * if x >= 0.0 { 1.0 } else { -1.0 }
}

impl Arith {
    pub fn new(off: i64) -> Arith {
        Arith { off, rebias: std::cell::Cell::new(None) }
    }

    #[inline]
    pub fn num(&self, i: Id) -> Option<Num> {
        if i & 1 == 0 {
            Some(Num::I((i >> 1) as i64 - self.off))
        } else if i & 3 == 3 {
            Some(Num::F(f32_of_key(i >> 2)))
        } else {
            None
        }
    }

    #[inline]
    pub fn iid(&self, r: i128) -> Option<Id> {
        if !(-LIM <= r && r < LIM) {
            return None;
        }
        if r < -(self.off as i128) {
            if self.rebias.get().map_or(true, |v| r < v) {
                self.rebias.set(Some(r));
            }
            return None;
        }
        Some(((r + self.off as i128) as u64) << 1)
    }

    #[inline]
    fn set_val(&self, i: Id) -> Option<i64> {
        if i & 1 != 0 {
            return None;
        }
        let x = (i >> 1) as i64 - self.off;
        if x < 0 { None } else { Some(x) }
    }

    #[inline]
    fn senc(&self, v: i64) -> Option<Id> {
        Some(((v + self.off) as u64) << 1)
    }

    pub fn apply(&self, op: Op, a: Id, b: Id) -> Option<Id> {
        use Op::*;
        match op {
            Add | Sub | Mul | Min | Max => {
                if (a | b) & 1 == 0 {
                    let (x, y) = ((a >> 1) as i128 - self.off as i128, (b >> 1) as i128 - self.off as i128);
                    let r = match op {
                        Add => x + y, Sub => x - y, Mul => x.checked_mul(y)?, Min => x.min(y), _ => x.max(y),
                    };
                    return self.iid(r);
                }
                let (x, y) = (self.num(a)?.f(), self.num(b)?.f());
                fid(match op {
                    Add => x + y, Sub => x - y, Mul => x * y,
                    Min => if y < x { y } else { x },
                    _ => if y > x { y } else { x },
                })
            }
            Div | Mod => {
                if (a | b) & 1 != 0 || (b >> 1) as i64 == self.off {
                    return None;
                }
                let (x, y) = ((a >> 1) as i128 - self.off as i128, (b >> 1) as i128 - self.off as i128);
                // (floor division and its remainder, as Python's // and %)
                self.iid(if op == Div { floor_div(x, y) } else { x - floor_div(x, y) * y })
            }
            Quot => {
                let (x, y) = (self.num(a)?.f(), self.num(b)?.f());
                if y == 0.0 { None } else { fid(x / y) }
            }
            Bit | Range | Or | And | Andn | Card | Smin | Smax => {
                if (a | b) & 1 != 0 {
                    return None;
                }
                let (x, y) = (self.set_val(a)?, self.set_val(b)?);
                match op {
                    Bit => if x <= SET_MAX { self.senc(1 << x) } else { None },
                    Range => {
                        if x > y { self.senc(0) } else if y > SET_MAX { None } else {
                            self.senc((((1i64 << (y + 1)) - 1)) & !((1i64 << x) - 1))
                        }
                    }
                    Or => self.senc(x | y),
                    And => self.senc(x & y),
                    Andn => self.senc(x & !y),
                    Card => self.senc(x.count_ones() as i64),
                    Smin => if x != 0 { self.senc(x.trailing_zeros() as i64) } else { None },
                    _ => if x != 0 { self.senc(63 - x.leading_zeros() as i64) } else { None },
                }
            }
            _ => self.math(op, self.num(a)?, if op.unary() { Num::I(0) } else { self.num(b)? }),
        }
    }

    fn int_or_none(&self, r: i128) -> Option<Id> {
        self.iid(r)
    }

    fn math(&self, op: Op, a: Num, b: Num) -> Option<Id> {
        use Op::*;
        let ints = matches!(a, Num::I(_)) && (op.unary() || matches!(b, Num::I(_)));
        match op {
            Sqrt | Sin | Cos | Tan | Atan | Exp | Log => {
                let x = a.f();
                fid(match op {
                    Sqrt => x.sqrt(), Sin => x.sin(), Cos => x.cos(), Tan => x.tan(),
                    Atan => x.atan(), Exp => x.exp(), _ => x.ln(),
                })
            }
            Floor | Ceiling | Round | Truncate | Integer => match a {
                Num::I(i) => self.int_or_none(i as i128),
                Num::F(f) => {
                    let x = f as f64;
                    if !x.is_finite() { return None; }
                    let r = match op {
                        Floor => x.floor(), Ceiling => x.ceil(), Truncate => x.trunc(), _ => round_half_away(x),
                    };
                    if r.abs() >= 1e30 { return None; }
                    self.int_or_none(r as i128)
                }
            },
            Abs => match a { Num::I(i) => self.int_or_none((i as i128).abs()), Num::F(f) => fid(f.abs()) },
            Sign => match a {
                Num::I(i) => self.int_or_none(i.signum() as i128),
                Num::F(f) => fid(if f != 0.0 { 1f32.copysign(f) } else { 0.0 }),
            },
            Neg => match a { Num::I(i) => self.int_or_none(-(i as i128)), Num::F(f) => fid(-f) },
            Float => fid(a.f()),
            Msb => match a { Num::I(i) if i > 0 => self.int_or_none(63 - i.leading_zeros() as i128), _ => None },
            Pow => fid(a.f().powf(b.f())),
            Caret => {
                if let (Num::I(x), Num::I(y)) = (a, b) {
                    if y < 0 || (x.abs() > 1 && (y as f64) * (x.abs() as f64).log2() >= 62.0) {
                        return None;
                    }
                    let mut r: i128 = 1;
                    for _ in 0..y { r = r.checked_mul(x as i128)?; if r.abs() > (1i128 << 100) { return None; } }
                    self.int_or_none(r)
                } else {
                    fid(a.f().powf(b.f()))
                }
            }
            Atan2 => fid((a.f() as f64).atan2(b.f() as f64) as f32),
            _ => {
                if !ints { return None; }
                let (x, y) = match (a, b) { (Num::I(x), Num::I(y)) => (x as i128, y as i128), _ => return None };
                match op {
                    Gcd => { let (mut p, mut q) = (x.abs(), y.abs()); while q != 0 { let t = p % q; p = q; q = t; } self.int_or_none(p) }
                    Shl => if y < 0 { None } else if y < 64 { self.int_or_none(x << y) } else if x == 0 { self.int_or_none(0) } else { None },
                    Shr => if y < 0 { None } else if y < 64 { self.int_or_none(x >> y) } else { self.int_or_none(if x >= 0 { 0 } else { -1 }) },
                    Xor => self.int_or_none(x ^ y),
                    IntDiv => if y == 0 { None } else { self.int_or_none(x / y) },
                    Rem => if y == 0 { None } else { self.int_or_none(x % y) },
                    _ => None,
                }
            }
        }
    }

    /// A comparison of ids: within a type as ids; an integer and a float numerically; an atom
    /// is not ordered (< etc. fail).
    #[inline]
    pub fn cmp(&self, op: Cmp, a: Id, b: Id) -> bool {
        match op {
            Cmp::Eq => return a == b,
            Cmp::Ne => return a != b,
            _ => {}
        }
        if (a & 1 == 1 && a & 3 != 3) || (b & 1 == 1 && b & 3 != 3) {
            return false;
        }
        let o = if (a & 1) != (b & 1) {
            match (self.num(a), self.num(b)) {
                (Some(x), Some(y)) => match x.f64().partial_cmp(&y.f64()) { Some(o) => o, None => return false },
                _ => return false,
            }
        } else {
            a.cmp(&b)
        };
        match op {
            Cmp::Lt => o.is_lt(), Cmp::Le => o.is_le(), Cmp::Gt => o.is_gt(), _ => o.is_ge(),
        }
    }
}

#[inline]
fn floor_div(x: i128, y: i128) -> i128 {
    let q = x / y;
    if (x % y != 0) && ((x < 0) != (y < 0)) { q - 1 } else { q }
}
