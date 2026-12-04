//! PDL's core in Rust: the tuple-at-a-time path (pdl/small.py's), for strata of small
//! relations - a game's step - where a tensor iteration's fixed cost is everything.
//! The Python engine stays the reference: same plans (pdl/core_ir.py), same ids, same model.

pub mod eval;
pub mod rel;
pub mod value;

#[cfg(feature = "python")]
mod py;
