//! No input makes a decoder panic: it returns rows or refuses. Every vector's stream is cut
//! at every length, has every bit flipped, and gains bits; seeded random streams follow.
//! (This is the stable-toolchain stand-in for a coverage-guided fuzzer; see README.md.)

mod support;

use std::panic::catch_unwind;
use std::path::PathBuf;

use mss::{container, json, v3, v4};
use support::Rng;

fn vector_streams(name: &str) -> Vec<String> {
    let path = PathBuf::from(env!("CARGO_MANIFEST_DIR"))
        .join("../../docs/standards/mss/vectors")
        .join(name);
    let data: serde_json::Value =
        serde_json::from_str(&std::fs::read_to_string(path).unwrap()).unwrap();
    data["vectors"]
        .as_array()
        .unwrap()
        .iter()
        .map(|v| v["bitstream"].as_str().unwrap().to_owned())
        .collect()
}

fn mutations(bits: &str) -> Vec<String> {
    let mut out = Vec::new();
    for cut in 0..bits.len() {
        out.push(bits[..cut].to_owned());
    }
    for i in 0..bits.len().min(400) {
        let mut b = bits.as_bytes().to_vec();
        b[i] = if b[i] == b'0' { b'1' } else { b'0' };
        out.push(String::from_utf8(b).unwrap());
    }
    for tail in [
        "0",
        "1",
        "00000000",
        "11111111",
        "0000000000000000000000000000000001",
    ] {
        out.push(format!("{bits}{tail}"));
    }
    out
}

fn survives(what: &str, bits: &str) {
    let owned = bits.to_owned();
    let v3 = catch_unwind(|| v3::decode_document(&owned).map(|_| ()));
    assert!(v3.is_ok(), "v3 panicked on {what}: {bits}");
    let owned = bits.to_owned();
    let v4 = catch_unwind(|| v4::decode_rows(&owned).map(|_| ()));
    assert!(v4.is_ok(), "v4 panicked on {what}: {bits}");
}

#[test]
fn every_mutation_of_every_vector_is_read_or_refused() {
    for name in ["v3-document.json", "v4-transport.json"] {
        for stream in vector_streams(name) {
            for (i, m) in mutations(&stream).iter().enumerate() {
                survives(&format!("{name} mutation {i}"), m);
            }
        }
    }
}

#[test]
fn seeded_random_streams_are_read_or_refused() {
    let mut rng = Rng::new(0x5EED_F022);
    for case in 0..20_000 {
        let len = rng.below(300);
        let bits: String = (0..len)
            .map(|_| if rng.chance(3) { '1' } else { '0' })
            .collect();
        survives(&format!("random case {case}"), &bits);
    }
}

#[test]
fn the_byte_and_text_readers_never_panic() {
    let mut rng = Rng::new(0x5EED_B17E);
    for _ in 0..20_000 {
        let bytes: Vec<u8> = (0..rng.below(24))
            .map(|_| u8::try_from(rng.below(256)).unwrap())
            .collect();
        let _ = container::unpack_bits(&bytes);
        let _ = container::read_container(&bytes);
        let text: String = String::from_utf8_lossy(&bytes).into_owned();
        let _ = json::parse(&text);
        let mut myc = b"MYC1".to_vec();
        myc.extend_from_slice(&bytes);
        let _ = container::read_container(&myc);
    }
    // Nesting past the core's depth is declined, never a stack overflow.
    let deep = "[".repeat(100_000);
    assert!(!json::parse(&deep).unwrap_err().is_refused());
}
