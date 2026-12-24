//! Encode then decode is the identity, over seeded cases the vectors do not spell out.

mod support;

use mss::json::Value;
use mss::{json, v3, v4};
use support::{Rng, datum_set, rows};

const CASES: u64 = 2000;

#[test]
fn a_canonical_datum_set_survives_v3() {
    let mut rng = Rng::new(0x5EED_0003);
    for case in 0..CASES {
        let mut set = datum_set(&mut rng);
        let bits = v3::encode_document(&set).unwrap_or_else(|e| panic!("case {case}: {e}"));
        set.sort_by_key(|d| (d.layer, d.value_group, d.iteration));
        assert_eq!(v3::decode_document(&bits).unwrap(), set, "case {case}");
        // A canonical set is its own reindexing, so its hash is its bitstream's.
        assert_eq!(
            v3::document_hash(&set).unwrap(),
            mss::hash::of(v3::POLICY, &bits),
            "case {case}"
        );
    }
}

#[test]
fn a_renumbered_set_hashes_as_its_canonical_form() {
    let mut rng = Rng::new(0x5EED_0103);
    for case in 0..CASES / 4 {
        let set = datum_set(&mut rng);
        let canonical_hash = v3::document_hash(&set).unwrap();
        // Spread layers and iterations apart; reindexing brings them back.
        let spread = |a: &str| {
            let p: Vec<u64> = a.split('-').map(|x| x.parse().unwrap()).collect();
            format!("{}-{}-{}", p[0] * 3 + 2, p[1], p[2] * 5)
        };
        let moved: Vec<v3::Datum> = set
            .iter()
            .map(|d| v3::Datum {
                layer: d.layer * 3 + 2,
                iteration: d.iteration * 5,
                refs: d.refs.iter().map(|r| spread(r)).collect(),
                tuples: d
                    .tuples
                    .iter()
                    .map(|t| v3::Tuple {
                        reference: spread(&t.reference),
                        ..t.clone()
                    })
                    .collect(),
                ..d.clone()
            })
            .collect();
        assert_eq!(
            v3::document_hash(&moved).unwrap(),
            canonical_hash,
            "case {case}"
        );
    }
}

#[test]
fn any_rows_survive_v4_exactly() {
    let mut rng = Rng::new(0x5EED_0004);
    let canon = |rows: &[v4::Row]| -> Vec<(String, String)> {
        rows.iter()
            .map(|(a, v)| (a.clone(), json::canonical(v).unwrap()))
            .collect()
    };
    for case in 0..CASES {
        let mut rows = rows(&mut rng);
        let bits = v4::encode_rows(&rows).unwrap_or_else(|e| panic!("case {case}: {e}"));
        let back = v4::decode_rows(&bits).unwrap_or_else(|e| panic!("case {case}: {e}"));
        let key = |a: &str| -> Vec<u64> { a.split('-').map(|x| x.parse().unwrap()).collect() };
        rows.sort_by_key(|(a, _)| key(a));
        assert_eq!(canon(&back), canon(&rows), "case {case}");
        // A tuple is opaque going in and a list coming out, as in the reference, so only rows
        // without one re-encode to the same stream.
        if !rows.iter().any(|(_, raw)| holds_a_tuple(raw)) {
            assert_eq!(
                v4::encode_rows(&back).unwrap(),
                bits,
                "case {case}: re-encode"
            );
        }
    }
}

fn holds_a_tuple(value: &Value) -> bool {
    match value {
        Value::Tuple(_) => true,
        Value::List(items) => items.iter().any(holds_a_tuple),
        Value::Object(pairs) => pairs.iter().any(|(_, v)| holds_a_tuple(v)),
        _ => false,
    }
}
