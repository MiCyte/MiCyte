//! `mss-wasm`: the MSS core, bound for JavaScript through WebAssembly.
//!
//! The browser shell, micyte.com and Mobile load the same module, so one decoder serves
//! every page that reads a datum.

use wasm_bindgen::prelude::*;

/// The MSS format line this module implements.
#[wasm_bindgen(js_name = formatVersion)]
#[must_use]
pub fn format_version() -> u32 {
    mss::FORMAT_VERSION
}
