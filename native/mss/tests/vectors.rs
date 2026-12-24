//! The shared vectors, read from `docs/standards/mss/vectors/`: the same files the Python
//! reference generates and passes. Nothing is copied here; a stale vector fails both.

use std::path::PathBuf;

use mss::bits::{BitWriter, Bits};
use mss::container::{container, pack_bits, packed, read_container, unpack_bits, unpacked};
use mss::json::{self, Value};
use mss::magnitude::{Token, decode_magnitude, decode_text, encode_magnitude, encode_text};
use mss::natural::{Integer, Natural};
use mss::{hash, v3, v4};
use serde_json::Value as J;

fn load(name: &str) -> J {
    let path = PathBuf::from(env!("CARGO_MANIFEST_DIR"))
        .join("../../docs/standards/mss/vectors")
        .join(name);
    let text = std::fs::read_to_string(&path).unwrap_or_else(|e| panic!("{}: {e}", path.display()));
    serde_json::from_str(&text).unwrap()
}

fn s(v: &J) -> &str {
    v.as_str().unwrap_or_else(|| panic!("not a string: {v}"))
}

fn nat(v: &J) -> Natural {
    match v {
        J::String(text) => Natural::from_decimal(text).unwrap(),
        J::Number(n) => Natural::from_decimal(&n.to_string()).unwrap(),
        _ => panic!("not a natural: {v}"),
    }
}

fn arr(v: &J) -> &Vec<J> {
    v.as_array().unwrap_or_else(|| panic!("not an array: {v}"))
}

/// A vector's JSON value as the core's value (through its own reader, which the
/// `canonical_json` vectors hold to Python's).
fn value(v: &J) -> Value {
    json::parse(&serde_json::to_string(v).unwrap()).unwrap()
}

fn refused<T: std::fmt::Debug>(result: mss::Result<T>, what: &str) {
    match result {
        Err(e) => assert!(
            e.is_refused(),
            "{what}: declined as unsupported ({e}), not refused"
        ),
        Ok(v) => panic!("{what}: ACCEPTED {v:?}"),
    }
}

#[test]
fn gamma_codes_round_trip_and_cut_codes_are_refused() {
    let p = load("primitives.json");
    for case in arr(&p["gamma"]) {
        let mut w = BitWriter::new();
        w.gamma_natural(&nat(&case["value"]));
        assert_eq!(w.finish().to_text(), s(&case["bits"]), "{case}");
        let bits = Bits::from_text(s(&case["bits"])).unwrap();
        let mut r = bits.reader();
        assert_eq!(r.gamma_natural().unwrap(), nat(&case["value"]));
        assert_eq!(r.remaining(), 0);
    }
    for case in arr(&p["gamma_refused"]) {
        refused(
            Bits::from_text(s(&case["bits"]))
                .unwrap()
                .reader()
                .gamma_natural(),
            s(&case["name"]),
        );
    }
}

#[test]
fn fixed_fields_round_trip_and_overflow_is_refused() {
    let p = load("primitives.json");
    for case in arr(&p["fixed"]) {
        let width = case["width"].as_u64().unwrap();
        let mut w = BitWriter::new();
        w.fixed_natural(&nat(&case["value"]), width).unwrap();
        assert_eq!(w.finish().to_text(), s(&case["bits"]), "{case}");
        let bits = Bits::from_text(s(&case["bits"])).unwrap();
        assert_eq!(
            bits.reader().fixed_natural(width).unwrap(),
            nat(&case["value"])
        );
    }
    for case in arr(&p["fixed_refused"]) {
        let width = case["width"].as_u64().unwrap();
        // A negative value is not a natural: the type refuses it before any width does.
        if let Some(value) = Natural::from_decimal(s(&case["value"])) {
            refused(
                BitWriter::new().fixed_natural(&value, width),
                s(&case["name"]),
            );
        } else {
            assert!(s(&case["value"]).starts_with('-'));
        }
    }
}

fn token(typed: &J) -> Token {
    let (kind, v) = typed.as_object().unwrap().iter().next().unwrap();
    match kind.as_str() {
        "int" => Token::Int(Integer::from_decimal(s(v)).unwrap()),
        "text" => Token::Text(s(v).to_owned()),
        "bool" => Token::Bool(v.as_bool().unwrap()),
        _ => panic!("unknown token kind {kind}"),
    }
}

#[test]
fn every_magnitude_is_its_token_and_corrupt_ones_are_refused() {
    let p = load("primitives.json");
    assert_eq!(p["magnitude_kinds"]["int"], mss::magnitude::MAG_INT);
    assert_eq!(p["magnitude_kinds"]["text"], mss::magnitude::MAG_TEXT);
    assert_eq!(p["magnitude_kinds"]["bool"], mss::magnitude::MAG_BOOL);
    for case in arr(&p["magnitude"]) {
        let t = token(&case["token"]);
        let (kind, magnitude) = encode_magnitude(&t);
        assert_eq!(
            (kind, magnitude.clone()),
            (case["kind"].as_u64().unwrap(), nat(&case["magnitude"])),
            "{case}"
        );
        assert_eq!(
            decode_magnitude(&Natural::from(kind), &magnitude).unwrap(),
            t
        );
    }
    for case in arr(&p["magnitude_refused"]) {
        let kind = Natural::from(case["kind"].as_u64().unwrap());
        if let Some(magnitude) = Natural::from_decimal(s(&case["magnitude"])) {
            refused(decode_magnitude(&kind, &magnitude), s(&case["name"]));
        }
    }
    for case in arr(&p["text_code"]) {
        assert_eq!(encode_text(s(&case["text"])), nat(&case["code"]));
        assert_eq!(decode_text(&nat(&case["code"])).unwrap(), s(&case["text"]));
    }
}

#[test]
fn table_entries_round_trip_and_broken_ones_are_refused() {
    let p = load("primitives.json");
    for case in arr(&p["entry"]) {
        assert_eq!(v4::encode_entry(s(&case["text"])), s(&case["bits"]));
        let bits = Bits::from_text(s(&case["bits"])).unwrap();
        let mut r = bits.reader();
        assert_eq!(v4::decode_entry(&mut r).unwrap(), s(&case["text"]));
        assert_eq!(r.remaining(), 0);
    }
    for case in arr(&p["entry_refused"]) {
        refused(
            v4::decode_entry(&mut Bits::from_text(s(&case["bits"])).unwrap().reader()),
            s(&case["name"]),
        );
    }
}

fn unhex(text: &str) -> Vec<u8> {
    (0..text.len())
        .step_by(2)
        .map(|i| u8::from_str_radix(&text[i..i + 2], 16).unwrap())
        .collect()
}

fn hex(bytes: &[u8]) -> String {
    use std::fmt::Write as _;
    bytes.iter().fold(String::new(), |mut out, b| {
        let _ = write!(out, "{b:02x}");
        out
    })
}

#[test]
fn the_packed_form_keeps_the_bit_count_and_needs_its_sentinel() {
    let p = load("primitives.json");
    for case in arr(&p["packed"]) {
        assert_eq!(
            hex(&pack_bits(s(&case["bits"])).unwrap()),
            s(&case["packed_hex"])
        );
        assert_eq!(
            unpack_bits(&unhex(s(&case["packed_hex"]))).unwrap(),
            s(&case["bits"])
        );
    }
    for case in arr(&p["packed_refused"]) {
        refused(
            unpack_bits(&unhex(s(&case["packed_hex"]))),
            s(&case["name"]),
        );
    }
}

#[test]
fn the_hash_is_sha256_of_the_policy_a_colon_and_the_bitstream() {
    let p = load("primitives.json");
    for case in arr(&p["hash"]) {
        assert_eq!(
            hash::of(s(&case["policy"]), s(&case["bitstream"])),
            s(&case["hash"])
        );
    }
}

#[test]
fn canonical_json_is_python_s_spelling_and_malformed_json_is_refused() {
    let p = load("primitives.json");
    for case in arr(&p["canonical_json"]) {
        let text = s(&case["text"]);
        assert_eq!(json::canonical(&json::parse(text).unwrap()).unwrap(), text);
    }
    for text in arr(&p["json_refused"]) {
        refused(json::parse(s(text)), s(text));
    }
}

fn datum_json(d: &v3::Datum) -> J {
    let mut out = serde_json::Map::new();
    out.insert("address".into(), J::String(d.address()));
    if d.tuples.is_empty() {
        out.insert(
            "refs".into(),
            J::Array(d.refs.iter().cloned().map(J::String).collect()),
        );
    } else {
        let tuples = d.tuples.iter().map(|t| {
            J::Array(vec![
                J::String(t.reference.clone()),
                serde_json::from_str(&t.kind.to_decimal()).unwrap(),
                J::String(t.magnitude.to_decimal()),
            ])
        });
        out.insert("tuples".into(), J::Array(tuples.collect()));
    }
    out.insert("title".into(), d.title.clone().map_or(J::Null, J::String));
    J::Object(out)
}

fn datum_of(v: &J) -> v3::Datum {
    let address: Vec<u64> = s(&v["address"])
        .split('-')
        .map(|p| p.parse().unwrap())
        .collect();
    let mut d = v3::Datum {
        layer: address[0],
        value_group: address[1],
        iteration: address[2],
        ..v3::Datum::default()
    };
    for t in v.get("tuples").map(arr).into_iter().flatten() {
        let t = arr(t);
        d.tuples.push(v3::Tuple {
            reference: s(&t[0]).to_owned(),
            kind: nat(&t[1]),
            magnitude: nat(&t[2]),
        });
    }
    d.refs = v
        .get("refs")
        .map(arr)
        .into_iter()
        .flatten()
        .map(|r| s(r).to_owned())
        .collect();
    d.title = v["title"].as_str().map(str::to_owned);
    d
}

#[test]
fn every_v3_vector_decodes_encodes_and_hashes() {
    let data = load("v3-document.json");
    assert_eq!(s(&data["policy"]), v3::POLICY);
    for vector in arr(&data["vectors"]) {
        let name = s(&vector["name"]);
        let bits = s(&vector["bitstream"]);
        let decoded = v3::decode_document(bits).unwrap_or_else(|e| panic!("{name}: {e}"));
        let got: Vec<J> = decoded.iter().map(datum_json).collect();
        let want: Vec<J> = arr(&vector["datums"])
            .iter()
            .map(|d| {
                let mut d = d.clone();
                d.as_object_mut().unwrap().remove("tokens");
                d
            })
            .collect();
        assert_eq!(got, want, "{name}");
        let datums: Vec<v3::Datum> = arr(&vector["datums"]).iter().map(datum_of).collect();
        assert_eq!(
            v3::encode_document(&datums).unwrap(),
            bits,
            "{name}: encode"
        );
        assert_eq!(
            hash::of(v3::POLICY, bits),
            s(&vector["hash"]),
            "{name}: hash"
        );
        assert_eq!(
            v3::document_hash(&datums).unwrap(),
            s(&vector["hash"]),
            "{name}: document hash"
        );
        assert_eq!(
            hex(&container(bits).unwrap()),
            s(&vector["container_hex"]),
            "{name}: container"
        );
        assert_eq!(read_container(&container(bits).unwrap()).unwrap(), bits);
        for (d, want) in decoded.iter().zip(arr(&vector["datums"])) {
            for (t, typed) in d
                .tuples
                .iter()
                .zip(want.get("tokens").map(arr).into_iter().flatten())
            {
                assert_eq!(
                    decode_magnitude(&t.kind, &t.magnitude).unwrap(),
                    token(&typed[1]),
                    "{name}"
                );
            }
        }
    }
    for case in arr(&data["refused"]) {
        refused(v3::decode_document(s(&case["bitstream"])), s(&case["name"]));
    }
    for case in arr(&data["unencodable"]) {
        let datums: Vec<v3::Datum> = arr(&case["datums"]).iter().map(datum_of).collect();
        refused(v3::encode_document(&datums), s(&case["name"]));
    }
}

#[test]
fn every_v4_vector_decodes_and_encodes_from_both_forms() {
    let data = load("v4-transport.json");
    assert_eq!(s(&data["policy"]), v4::POLICY);
    for vector in arr(&data["vectors"]) {
        let name = s(&vector["name"]);
        let bits = s(&vector["bitstream"]);
        let rows: Vec<v4::Row> = arr(&vector["rows"])
            .iter()
            .map(|r| (s(&arr(r)[0]).to_owned(), value(&arr(r)[1])))
            .collect();
        let decoded = v4::decode_rows(bits).unwrap_or_else(|e| panic!("{name}: {e}"));
        let canon = |rows: &[v4::Row]| -> Vec<(String, String)> {
            rows.iter()
                .map(|(a, v)| (a.clone(), json::canonical(v).unwrap()))
                .collect()
        };
        assert_eq!(canon(&decoded), canon(&rows), "{name}: decode");
        assert_eq!(v4::encode_rows(&rows).unwrap(), bits, "{name}: encode");
        assert_eq!(
            unpack_bits(&unhex(s(&vector["packed_hex"]))).unwrap(),
            bits,
            "{name}: unpack"
        );
        assert_eq!(
            hex(&pack_bits(bits).unwrap()),
            s(&vector["packed_hex"]),
            "{name}: pack"
        );
        assert_eq!(
            hash::of(v4::POLICY, bits),
            s(&vector["hash"]),
            "{name}: hash"
        );
    }
    for case in arr(&data["refused"]) {
        refused(v4::decode_rows(s(&case["bitstream"])), s(&case["name"]));
    }
    for case in arr(&data["unencodable"]) {
        let rows: Vec<v4::Row> = arr(&case["rows"])
            .iter()
            .map(|r| (s(&arr(r)[0]).to_owned(), value(&arr(r)[1])))
            .collect();
        refused(v4::encode_rows(&rows), s(&case["name"]));
    }
    for case in arr(&data["tolerated"]) {
        let rows = v4::decode_rows(s(&case["bitstream"])).unwrap();
        let want: Vec<(String, String)> = arr(&case["rows"])
            .iter()
            .map(|r| {
                (
                    s(&arr(r)[0]).to_owned(),
                    json::canonical(&value(&arr(r)[1])).unwrap(),
                )
            })
            .collect();
        let got: Vec<(String, String)> = rows
            .iter()
            .map(|(a, v)| (a.clone(), json::canonical(v).unwrap()))
            .collect();
        assert_eq!(got, want, "{}", s(&case["name"]));
    }
}

/// The path a store takes: rows to packed bytes and back, the stream never spelled as text.
/// It must agree with the text path on every vector, byte for byte and hash for hash.
#[test]
fn every_v4_vector_travels_packed_as_it_does_as_text() {
    let data = load("v4-transport.json");
    let canon = |rows: &[v4::Row]| -> Vec<(String, String)> {
        rows.iter()
            .map(|(a, v)| (a.clone(), json::canonical(v).unwrap()))
            .collect()
    };
    let rows_of = |v: &J| -> Vec<v4::Row> {
        arr(v)
            .iter()
            .map(|r| (s(&arr(r)[0]).to_owned(), value(&arr(r)[1])))
            .collect()
    };
    for vector in arr(&data["vectors"]) {
        let name = s(&vector["name"]);
        let rows = rows_of(&vector["rows"]);
        let stored = unhex(s(&vector["packed_hex"]));
        let bits = v4::encode_rows_bits(&rows).unwrap_or_else(|e| panic!("{name}: {e}"));
        assert_eq!(bits.len(), s(&vector["bitstream"]).len(), "{name}: length");
        assert_eq!(packed(&bits), stored, "{name}: packed");
        assert_eq!(
            hash::of_bits(v4::POLICY, &bits),
            s(&vector["hash"]),
            "{name}: hash"
        );
        let back = v4::decode_rows_bits(&unpacked(&stored).unwrap()).unwrap();
        assert_eq!(canon(&back), canon(&rows), "{name}: decode");
        // A leading zero byte is read as an integer's would be: the same stream.
        let mut padded = vec![0u8];
        padded.extend_from_slice(&stored);
        assert_eq!(
            unpacked(&padded).unwrap().to_text(),
            s(&vector["bitstream"]),
            "{name}: zero byte"
        );
    }
    for case in arr(&data["refused"]) {
        let stored = pack_bits(s(&case["bitstream"])).unwrap();
        refused(
            v4::decode_rows_bits(&unpacked(&stored).unwrap()),
            s(&case["name"]),
        );
    }
    for case in arr(&data["tolerated"]) {
        let stored = pack_bits(s(&case["bitstream"])).unwrap();
        let got = v4::decode_rows_bits(&unpacked(&stored).unwrap()).unwrap();
        assert_eq!(
            canon(&got),
            canon(&rows_of(&case["rows"])),
            "{}",
            s(&case["name"])
        );
    }
    let p = load("primitives.json");
    for case in arr(&p["packed_refused"]) {
        refused(unpacked(&unhex(s(&case["packed_hex"]))), s(&case["name"]));
    }
}
