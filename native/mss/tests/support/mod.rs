//! A seeded generator for the property and robustness tests: the same cases on every run
//! and every machine, with no dependency.

#![allow(dead_code)]

use mss::json::Value;
use mss::natural::{Integer, Natural};
use mss::v3;

/// xorshift64*: small, fast, deterministic.
pub struct Rng(u64);

impl Rng {
    pub fn new(seed: u64) -> Self {
        Self(seed | 1)
    }

    pub fn next(&mut self) -> u64 {
        self.0 ^= self.0 >> 12;
        self.0 ^= self.0 << 25;
        self.0 ^= self.0 >> 27;
        self.0.wrapping_mul(0x2545_F491_4F6C_DD1D)
    }

    /// A number in `0 .. n` (`n > 0`).
    pub fn below(&mut self, n: u64) -> u64 {
        self.next() % n
    }

    pub fn chance(&mut self, one_in: u64) -> bool {
        self.below(one_in) == 0
    }

    pub fn pick<'a, T>(&mut self, items: &'a [T]) -> &'a T {
        &items[usize::try_from(self.below(items.len() as u64)).unwrap()]
    }

    pub fn text(&mut self) -> String {
        const PIECES: &[&str] = &[
            "", "a", "gold", "0", "1", "0101", "Café", "日本", "🌱", "\"", "\\", "\n", "\u{1}",
            " ", "rf.", "1-1-1",
        ];
        (0..self.below(4)).map(|_| *self.pick(PIECES)).collect()
    }

    pub fn natural(&mut self) -> Natural {
        match self.below(4) {
            0 => Natural::from(self.below(8)),
            1 => Natural::from(self.next()),
            2 => Natural::from(self.next()).doubled().doubled().plus_one(),
            _ => Natural::from(self.below(5000)),
        }
    }

    pub fn integer(&mut self) -> Integer {
        Integer::new(self.chance(2), self.natural())
    }

    pub fn float(&mut self) -> f64 {
        loop {
            let f = f64::from_bits(self.next());
            if f.is_finite() {
                return f;
            }
        }
    }
}

/// A canonical v3 datum set: layers `0 .. N-1`, iterations `1 .. K`, references downward.
pub fn datum_set(rng: &mut Rng) -> Vec<v3::Datum> {
    let mut out: Vec<v3::Datum> = Vec::new();
    let layers = 1 + rng.below(4);
    for layer in 0..layers {
        let lower: Vec<String> = out.iter().map(v3::Datum::address).collect();
        let groups = 1 + rng.below(3);
        let mut group = rng.below(3);
        for _ in 0..groups {
            for iteration in 1..=1 + rng.below(4) {
                let mut d = v3::Datum {
                    layer,
                    value_group: group,
                    iteration,
                    ..v3::Datum::default()
                };
                if !lower.is_empty() && rng.chance(2) {
                    for _ in 0..=rng.below(3) {
                        let (kind, magnitude) = match rng.below(3) {
                            0 => (rng.below(3), rng.natural()),
                            1 => mss::magnitude::encode_magnitude(&mss::magnitude::Token::Text(
                                rng.text(),
                            )),
                            _ => mss::magnitude::encode_magnitude(&mss::magnitude::Token::Int(
                                rng.integer(),
                            )),
                        };
                        let kind = Natural::from(kind);
                        d.tuples.push(v3::Tuple {
                            reference: rng.pick(&lower).clone(),
                            kind,
                            magnitude,
                        });
                    }
                } else if !lower.is_empty() {
                    d.refs = (0..rng.below(4))
                        .map(|_| rng.pick(&lower).clone())
                        .collect();
                }
                d.title = match rng.below(3) {
                    0 => None,
                    _ => Some(rng.text()),
                };
                out.push(d);
            }
            group += 1 + rng.below(2);
        }
    }
    out
}

fn scalar(rng: &mut Rng) -> Value {
    match rng.below(6) {
        0 => Value::Null,
        1 => Value::Bool(rng.chance(2)),
        2 => Value::Int(rng.integer()),
        3 => Value::Float(rng.float()),
        _ => Value::Str(rng.text()),
    }
}

/// Any value, nested a little.
pub fn value(rng: &mut Rng, depth: u32) -> Value {
    if depth > 2 || rng.chance(2) {
        return scalar(rng);
    }
    let items = |rng: &mut Rng| (0..rng.below(4)).map(|_| value(rng, depth + 1)).collect();
    match rng.below(3) {
        0 => Value::List(items(rng)),
        1 => Value::Tuple(items(rng)),
        _ => {
            let mut pairs: Vec<(String, Value)> = Vec::new();
            for _ in 0..rng.below(4) {
                let key = rng.text();
                if !pairs.iter().any(|(k, _)| *k == key) {
                    pairs.push((key, value(rng, depth + 1)));
                }
            }
            Value::Object(pairs)
        }
    }
}

/// One document's rows: addresses with gaps, every row shape, every token tag and every
/// title slot, references local and foreign, marked and bare.
pub fn rows(rng: &mut Rng) -> Vec<(String, Value)> {
    let mut addresses: Vec<(u64, u64, u64)> = Vec::new();
    for _ in 0..rng.below(12) {
        let a = (rng.below(4), rng.below(4), 1 + rng.below(6));
        if !addresses.contains(&a) {
            addresses.push(a);
        }
    }
    let text: Vec<String> = addresses
        .iter()
        .map(|(l, g, k)| format!("{l}-{g}-{k}"))
        .collect();
    let mut out = Vec::new();
    for (i, address) in text.iter().enumerate() {
        let raw = if rng.below(8) == 0 {
            value(rng, 0)
        } else {
            let mut head = Vec::new();
            if rng.below(5) > 0 {
                head.push(Value::Str(address.clone()));
            }
            for _ in 0..rng.below(5) {
                head.push(match rng.below(4) {
                    0 => {
                        let target = rng.pick(&text).clone();
                        Value::Str(if rng.chance(2) {
                            format!("rf.{target}")
                        } else {
                            target
                        })
                    }
                    1 => Value::Str(format!("rf.{}-1-{}", 5 + rng.below(3), rng.below(9))),
                    _ => value(rng, 1),
                });
            }
            let head = Value::List(head);
            match rng.below(6) {
                0 => Value::List(vec![head]),
                1 => Value::List(vec![head, Value::List(Vec::new())]),
                2 => Value::List(vec![head, Value::List(vec![Value::Str(rng.text())])]),
                3 => Value::List(vec![head, Value::Str(rng.text())]),
                4 => Value::List(vec![head, value(rng, 1)]),
                _ => Value::Tuple(vec![head]),
            }
        };
        let _ = i;
        out.push((address.clone(), raw));
    }
    out
}
