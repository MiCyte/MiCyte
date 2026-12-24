//! The values a v4 row holds, and their canonical JSON (v4 §1).
//!
//! Canonical JSON is the spelling Python's `json.dumps(value, sort_keys=True,
//! separators=(",", ":"), ensure_ascii=False)` writes, byte for byte, because a v4 string
//! table holds that text and the hash is taken over it. Two details carry most of the
//! weight: a float is written as Python's `repr` writes it (`1e+16`, `1e-05`, `0.1`, `1.0`),
//! and object keys sort by code point. The reader is `json.loads`: the same grammar,
//! including `NaN` and `Infinity`.

use std::collections::HashMap;
use std::fmt::Write as _;

use crate::error::{Error, Result};
use crate::natural::Integer;

/// Nesting deeper than this is beyond the core (Python's own limit is its recursion depth).
pub const MAX_DEPTH: usize = 512;

/// The most decimal digits Python converts between an integer and its text by default
/// (`sys.get_int_max_str_digits()`); a longer integer is beyond the core.
pub const MAX_INT_DIGITS: usize = 4300;

/// A value a row holds.
#[derive(Clone, Debug, PartialEq)]
pub enum Value {
    /// `null`.
    Null,
    /// `true` or `false`.
    Bool(bool),
    /// An integer of any size.
    Int(Integer),
    /// A double.
    Float(f64),
    /// Text.
    Str(String),
    /// A list.
    List(Vec<Value>),
    /// A sequence that is not a list (Python's tuple). It is written as a JSON array, but a
    /// row's shape never reads it as a head or a title list, exactly as the reference
    /// tests `isinstance(raw, list)`.
    Tuple(Vec<Value>),
    /// An object, its keys in the order they were given and never repeated (a dict's);
    /// canonical JSON sorts them.
    Object(Vec<(String, Value)>),
}

/// The canonical JSON of a value.
///
/// # Errors
///
/// Declines (as unsupported) an integer past [`MAX_INT_DIGITS`] digits, nesting past
/// [`MAX_DEPTH`], and an object with a repeated key.
pub fn canonical(value: &Value) -> Result<String> {
    let mut out = String::new();
    write_value(value, &mut out, 0)?;
    Ok(out)
}

fn write_value(value: &Value, out: &mut String, depth: usize) -> Result<()> {
    if depth > MAX_DEPTH {
        return Err(Error::unsupported("nesting deeper than the core writes"));
    }
    match value {
        Value::Null => out.push_str("null"),
        Value::Bool(true) => out.push_str("true"),
        Value::Bool(false) => out.push_str("false"),
        Value::Int(i) => {
            let text = i.to_decimal();
            if text.trim_start_matches('-').len() > MAX_INT_DIGITS {
                return Err(Error::unsupported("an integer longer than Python writes"));
            }
            out.push_str(&text);
        }
        Value::Float(f) => write_float(*f, out),
        Value::Str(s) => write_string(s, out),
        Value::List(items) | Value::Tuple(items) => {
            out.push('[');
            for (i, item) in items.iter().enumerate() {
                if i > 0 {
                    out.push(',');
                }
                write_value(item, out, depth + 1)?;
            }
            out.push(']');
        }
        Value::Object(pairs) => {
            let mut sorted: Vec<&(String, Value)> = pairs.iter().collect();
            sorted.sort_by(|a, b| a.0.cmp(&b.0));
            if sorted.windows(2).any(|w| w[0].0 == w[1].0) {
                // A dict cannot hold one; the text would read back as a different value.
                return Err(Error::unsupported("an object with a repeated key"));
            }
            out.push('{');
            for (i, (key, item)) in sorted.into_iter().enumerate() {
                if i > 0 {
                    out.push(',');
                }
                write_string(key, out);
                out.push(':');
                write_value(item, out, depth + 1)?;
            }
            out.push('}');
        }
    }
    Ok(())
}

/// A string as `json.dumps(..., ensure_ascii=False)` writes it: `"`, `\` and the control
/// characters escaped, everything else as itself.
fn write_string(s: &str, out: &mut String) {
    out.push('"');
    for c in s.chars() {
        match c {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            '\u{08}' => out.push_str("\\b"),
            '\u{0c}' => out.push_str("\\f"),
            c if (c as u32) < 0x20 => {
                let _ = write!(out, "\\u{:04x}", c as u32);
            }
            c => out.push(c),
        }
    }
    out.push('"');
}

/// A float as Python's `float.__repr__` writes it, and `NaN`/`Infinity` as `json.dumps` does.
///
/// Both languages print the shortest digits that read back as the same double; they differ
/// only in layout. Python writes positional notation when the decimal point falls between
/// 4 places left of the first digit and 16 places right of it, and scientific otherwise,
/// with a signed exponent of at least two digits.
fn write_float(f: f64, out: &mut String) {
    if f.is_nan() {
        out.push_str("NaN");
        return;
    }
    if f.is_infinite() {
        out.push_str(if f > 0.0 { "Infinity" } else { "-Infinity" });
        return;
    }
    let sci = format!("{f:e}");
    let (sign, body) = match sci.strip_prefix('-') {
        Some(rest) => ("-", rest),
        None => ("", sci.as_str()),
    };
    let (mantissa, exponent) = body.split_once('e').unwrap_or((body, "0"));
    let exponent: i64 = exponent.parse().unwrap_or(0);
    let digits: String = mantissa.chars().filter(char::is_ascii_digit).collect();
    let n = i64::try_from(digits.len()).unwrap_or(i64::MAX);
    let point = exponent + 1;
    out.push_str(sign);
    if -4 < point && point <= 16 {
        if point <= 0 {
            out.push_str("0.");
            for _ in 0..-point {
                out.push('0');
            }
            out.push_str(&digits);
        } else if point >= n {
            out.push_str(&digits);
            for _ in 0..point - n {
                out.push('0');
            }
            out.push_str(".0");
        } else {
            let split = usize::try_from(point).unwrap_or(0);
            out.push_str(&digits[..split]);
            out.push('.');
            out.push_str(&digits[split..]);
        }
    } else {
        out.push_str(&digits[..1]);
        if digits.len() > 1 {
            out.push('.');
            out.push_str(&digits[1..]);
        }
        let _ = write!(
            out,
            "e{}{:02}",
            if exponent < 0 { '-' } else { '+' },
            exponent.unsigned_abs()
        );
    }
}

/// The value `text` holds, as `json.loads` reads it.
///
/// # Errors
///
/// Refuses text `json.loads` refuses. Declines (as unsupported) a lone surrogate escape, an
/// integer past [`MAX_INT_DIGITS`] digits and nesting past [`MAX_DEPTH`].
pub fn parse(text: &str) -> Result<Value> {
    let mut p = Parser {
        s: text.as_bytes(),
        text,
        at: 0,
    };
    p.space();
    let value = p.value(0)?;
    p.space();
    if p.at != p.s.len() {
        return Err(Error::refused("canonical JSON has extra data"));
    }
    Ok(value)
}

struct Parser<'a> {
    s: &'a [u8],
    text: &'a str,
    at: usize,
}

impl Parser<'_> {
    fn space(&mut self) {
        while self.at < self.s.len() && matches!(self.s[self.at], b' ' | b'\t' | b'\n' | b'\r') {
            self.at += 1;
        }
    }

    fn eat(&mut self, literal: &str) -> bool {
        if self.s[self.at..].starts_with(literal.as_bytes()) {
            self.at += literal.len();
            true
        } else {
            false
        }
    }

    fn bad(&self, what: &str) -> Error {
        Error::refused(format!(
            "canonical JSON is malformed at {}: {what}",
            self.at
        ))
    }

    fn value(&mut self, depth: usize) -> Result<Value> {
        if depth > MAX_DEPTH {
            return Err(Error::unsupported("nesting deeper than the core reads"));
        }
        match self.s.get(self.at) {
            None => Err(self.bad("expecting a value")),
            Some(b'"') => self.string().map(Value::Str),
            Some(b'[') => {
                self.at += 1;
                let mut items = Vec::new();
                self.space();
                if self.eat("]") {
                    return Ok(Value::List(items));
                }
                loop {
                    self.space();
                    items.push(self.value(depth + 1)?);
                    self.space();
                    if self.eat("]") {
                        return Ok(Value::List(items));
                    }
                    if !self.eat(",") {
                        return Err(self.bad("expecting ',' or ']'"));
                    }
                }
            }
            Some(b'{') => {
                self.at += 1;
                let mut pairs: Vec<(String, Value)> = Vec::new();
                let mut index: HashMap<String, usize> = HashMap::new();
                self.space();
                if self.eat("}") {
                    return Ok(Value::Object(pairs));
                }
                loop {
                    self.space();
                    if self.s.get(self.at) != Some(&b'"') {
                        return Err(self.bad("expecting a property name"));
                    }
                    let key = self.string()?;
                    self.space();
                    if !self.eat(":") {
                        return Err(self.bad("expecting ':'"));
                    }
                    self.space();
                    let item = self.value(depth + 1)?;
                    // A repeated key keeps its first place and its last value, as a dict does.
                    if let Some(&i) = index.get(&key) {
                        pairs[i].1 = item;
                    } else {
                        index.insert(key.clone(), pairs.len());
                        pairs.push((key, item));
                    }
                    self.space();
                    if self.eat("}") {
                        return Ok(Value::Object(pairs));
                    }
                    if !self.eat(",") {
                        return Err(self.bad("expecting ',' or '}'"));
                    }
                }
            }
            _ => {
                if self.eat("null") {
                    Ok(Value::Null)
                } else if self.eat("true") {
                    Ok(Value::Bool(true))
                } else if self.eat("false") {
                    Ok(Value::Bool(false))
                } else if self.eat("NaN") {
                    Ok(Value::Float(f64::NAN))
                } else if self.eat("Infinity") {
                    Ok(Value::Float(f64::INFINITY))
                } else if self.eat("-Infinity") {
                    Ok(Value::Float(f64::NEG_INFINITY))
                } else {
                    self.number()
                }
            }
        }
    }

    /// `-?(0|[1-9][0-9]*)(\.[0-9]+)?([eE][-+]?[0-9]+)?`, as the reference's scanner reads it:
    /// a fraction or exponent that is not complete is not part of the number.
    fn number(&mut self) -> Result<Value> {
        let start = self.at;
        let digits = |p: &Self, from: usize| {
            p.s[from..]
                .iter()
                .take_while(|b| b.is_ascii_digit())
                .count()
        };
        let mut i = start;
        if self.s.get(i) == Some(&b'-') {
            i += 1;
        }
        match self.s.get(i) {
            Some(b'0') => i += 1,
            Some(b'1'..=b'9') => i += digits(self, i),
            _ => return Err(self.bad("expecting a value")),
        }
        let mut is_float = false;
        if self.s.get(i) == Some(&b'.') && self.s.get(i + 1).is_some_and(u8::is_ascii_digit) {
            i += 1 + digits(self, i + 1);
            is_float = true;
        }
        if matches!(self.s.get(i), Some(b'e' | b'E')) {
            let mut j = i + 1;
            if matches!(self.s.get(j), Some(b'-' | b'+')) {
                j += 1;
            }
            let n = digits(self, j);
            if n > 0 {
                i = j + n;
                is_float = true;
            }
        }
        self.at = i;
        let text = &self.text[start..i];
        if is_float {
            return text
                .parse::<f64>()
                .map(Value::Float)
                .map_err(|_| self.bad("a number that does not read as a double"));
        }
        if text.trim_start_matches('-').len() > MAX_INT_DIGITS {
            return Err(Error::unsupported("an integer longer than Python reads"));
        }
        Integer::from_decimal(text)
            .map(Value::Int)
            .ok_or_else(|| self.bad("expecting a value"))
    }

    fn hex4(&mut self) -> Result<u32> {
        let quad = self
            .s
            .get(self.at..self.at + 4)
            .ok_or_else(|| self.bad("invalid \\uXXXX escape"))?;
        let text = std::str::from_utf8(quad).map_err(|_| self.bad("invalid \\uXXXX escape"))?;
        if !text.bytes().all(|b| b.is_ascii_hexdigit()) {
            return Err(self.bad("invalid \\uXXXX escape"));
        }
        self.at += 4;
        u32::from_str_radix(text, 16).map_err(|_| self.bad("invalid \\uXXXX escape"))
    }

    fn string(&mut self) -> Result<String> {
        self.at += 1; // the opening quote
        let mut out = String::new();
        loop {
            let run = self.s[self.at..]
                .iter()
                .position(|&b| b == b'"' || b == b'\\' || b < 0x20)
                .ok_or_else(|| self.bad("unterminated string"))?;
            out.push_str(&self.text[self.at..self.at + run]);
            self.at += run;
            match self.s[self.at] {
                b'"' => {
                    self.at += 1;
                    return Ok(out);
                }
                b'\\' => {
                    self.at += 1;
                    let escape = *self
                        .s
                        .get(self.at)
                        .ok_or_else(|| self.bad("unterminated string"))?;
                    self.at += 1;
                    match escape {
                        b'"' => out.push('"'),
                        b'\\' => out.push('\\'),
                        b'/' => out.push('/'),
                        b'b' => out.push('\u{08}'),
                        b'f' => out.push('\u{0c}'),
                        b'n' => out.push('\n'),
                        b'r' => out.push('\r'),
                        b't' => out.push('\t'),
                        b'u' => {
                            let first = self.hex4()?;
                            let code = if (0xD800..0xDC00).contains(&first)
                                && self.s[self.at..].starts_with(b"\\u")
                            {
                                let save = self.at;
                                self.at += 2;
                                let second = self.hex4()?;
                                if (0xDC00..0xE000).contains(&second) {
                                    0x10000 + ((first - 0xD800) << 10) + (second - 0xDC00)
                                } else {
                                    self.at = save;
                                    first
                                }
                            } else {
                                first
                            };
                            let c = char::from_u32(code).ok_or_else(|| {
                                Error::unsupported(
                                    "a lone surrogate, which a Rust string cannot hold",
                                )
                            })?;
                            out.push(c);
                        }
                        _ => return Err(self.bad("invalid escape")),
                    }
                }
                _ => return Err(self.bad("invalid control character")),
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::{Value, canonical, parse};
    use crate::natural::Integer;

    fn float(f: f64) -> String {
        canonical(&Value::Float(f)).unwrap()
    }

    #[test]
    fn floats_are_written_as_python_writes_them() {
        for (f, text) in [
            (1.0, "1.0"),
            (0.1, "0.1"),
            (-0.0, "-0.0"),
            (1e16, "1e+16"),
            (1e15, "1000000000000000.0"),
            (1e-4, "0.0001"),
            (1e-5, "1e-05"),
            (123.456, "123.456"),
            (5e-324, "5e-324"),
            (1.5e300, "1.5e+300"),
            (123_456_789_012_345_680.0, "1.2345678901234568e+17"),
            (f64::NAN, "NaN"),
            (f64::NEG_INFINITY, "-Infinity"),
        ] {
            assert_eq!(float(f), text);
        }
    }

    #[test]
    fn keys_sort_by_code_point_and_strings_escape_as_python_does() {
        let v = Value::Object(vec![
            ("z".into(), Value::Int(Integer::from(1))),
            ("é".into(), Value::Null),
            ("a".into(), Value::Str("\"\\\n\u{1}\u{7f}\u{2028}🌱".into())),
        ]);
        assert_eq!(
            canonical(&v).unwrap(),
            "{\"a\":\"\\\"\\\\\\n\\u0001\u{7f}\u{2028}🌱\",\"z\":1,\"é\":null}"
        );
    }

    #[test]
    fn the_reader_reads_what_the_writer_writes_and_refuses_the_rest() {
        let text = "{\"k\":[1,2,-3.5,true,null,\"x\"],\"n\":18446744073709551616}";
        assert_eq!(canonical(&parse(text).unwrap()).unwrap(), text);
        for bad in [
            "",
            "01",
            "1.",
            "[1,]",
            "{\"a\" 1}",
            "\"\u{1}\"",
            "\"\\x\"",
            "tru",
        ] {
            assert!(parse(bad).unwrap_err().is_refused(), "{bad}");
        }
        assert!(!parse("\"\\ud800\"").unwrap_err().is_refused());
        assert_eq!(
            parse("\"\\ud83c\\udf31\"").unwrap(),
            Value::Str("🌱".into())
        );
    }
}
