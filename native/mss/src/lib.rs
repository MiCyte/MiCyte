//! The MSS datum format, written once.
//!
//! The format is specified in `docs/standards/mss/`; the Python implementation in
//! `micyte/core/mss/` is the reference the vectors are generated from, and every function
//! here passes the same vectors (`tests/vectors.rs`). Pure functions, bytes and text in and
//! out: no I/O, no store, no network.
//!
//! | Module | What it owns |
//! |---|---|
//! | [`natural`] | non-negative integers of any size, and signed ones |
//! | [`bits`] | bitstreams, Elias-gamma, fixed-width fields, reference widths |
//! | [`magnitude`] | a token as a kind and a magnitude; a title as one integer |
//! | [`json`] | the values a v4 row holds, and their canonical JSON |
//! | [`v3`] | the v3 document wire: the identity of a datum set |
//! | [`v4`] | the v4 transport: a document's rows, exactly |
//! | [`container`] | the packed bytes a store keeps, and the MYC1 container |
//! | [`hash`] | the identity hash of a bitstream |
//!
//! An [`Error`] is either a refusal the reference also makes, or an input beyond what this
//! core represents ([`ErrorKind::Unsupported`]), which a binding hands to the reference.

pub mod bits;
pub mod container;
mod error;
pub mod hash;
pub mod json;
pub mod magnitude;
pub mod natural;
pub mod v3;
pub mod v4;

pub use error::{Error, ErrorKind, Result};

/// The MSS format line this crate implements. The crate's major version is this number.
pub const FORMAT_VERSION: u32 = 4;

#[cfg(test)]
mod tests {
    #[test]
    fn the_crate_major_is_the_format_line() {
        assert_eq!(
            env!("CARGO_PKG_VERSION_MAJOR"),
            super::FORMAT_VERSION.to_string()
        );
    }
}
