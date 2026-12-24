//! The v4 document transport, `mos.mss_binary_v4` (`docs/standards/mss/v4-transport.md`):
//! a document's rows as one bitstream that decodes back to the rows exactly.

use std::collections::{BTreeMap, BTreeSet, HashMap, HashSet};

use crate::bits::{BitReader, BitWriter, Bits, ref_width};
use crate::error::{Error, Result};
use crate::json::{self, Value};
use crate::natural::Integer;
use crate::v3::{Coordinates, read_active_sets, read_objects, write_stops_and_values};

/// The policy string the hash is taken under.
pub const POLICY: &str = "mos.mss_binary_v4";

const TOKEN_LOCAL: u64 = 0;
const TOKEN_LOCAL_RF: u64 = 1;
const TOKEN_TEXT: u64 = 2;
const TOKEN_INT: u64 = 3;
const TOKEN_BOOL: u64 = 4;
const TOKEN_NULL: u64 = 5;
const TOKEN_JSON: u64 = 6;

const SHAPE_HEAD: u64 = 0;
const SHAPE_HEADLESS: u64 = 1;
const SHAPE_OPAQUE: u64 = 2;

const TITLE_ABSENT: u64 = 0;
const TITLE_EMPTY: u64 = 1;
const TITLE_LISTED: u64 = 2;
const TITLE_BARE: u64 = 3;
const TITLE_JSON: u64 = 4;

const ENTRY_BYTES: u64 = 0;
const ENTRY_BITS: u64 = 1;

const RF: &str = "rf.";

/// A row: its address and the raw value it holds.
pub type Row = (String, Value);

/// Whitespace as Python's `str.strip()` removes it (Rust's set plus U+001C..U+001F).
fn is_python_space(c: char) -> bool {
    c.is_whitespace() || ('\u{1c}'..='\u{1f}').contains(&c)
}

/// `(layer, group, iteration)` of an address written `L-G-K` (surrounding whitespace allowed,
/// as the reference strips it). `Ok(None)` when it is not an address.
fn parse_address(address: &str) -> Result<Option<Coordinates>> {
    let text = address.trim_matches(is_python_space);
    let parts: Vec<&str> = text.split('-').collect();
    if parts.len() != 3
        || parts
            .iter()
            .any(|p| p.is_empty() || !p.bytes().all(|b| b.is_ascii_digit()))
    {
        return Ok(None);
    }
    let mut out = [0u64; 3];
    for (slot, part) in out.iter_mut().zip(&parts) {
        *slot = part.parse::<u64>().map_err(|_| {
            Error::unsupported(format!("address segment past 2^64 - 1 in {address:?}"))
        })?;
    }
    Ok(Some((out[0], out[1], out[2])))
}

/// One token-table entry (§3): binary text at one bit a character, anything else as UTF-8.
#[must_use]
pub fn encode_entry(text: &str) -> String {
    let mut w = BitWriter::new();
    write_entry(&mut w, text);
    w.finish().to_text()
}

fn write_entry(w: &mut BitWriter, text: &str) {
    if !text.is_empty() && text.bytes().all(|b| b == b'0' || b == b'1') {
        w.gamma(ENTRY_BITS);
        w.gamma(text.len() as u64);
        w.bit_text(text);
    } else {
        w.gamma(ENTRY_BYTES);
        w.gamma(text.len() as u64);
        w.bytes(text.as_bytes());
    }
}

/// Reads one token-table entry.
///
/// # Errors
///
/// Refuses an unknown form, a cut entry and bytes that are not UTF-8.
pub fn decode_entry(r: &mut BitReader<'_>) -> Result<String> {
    let form = r.gamma_natural()?;
    let length = r.gamma_natural()?;
    let length = length.to_u64().and_then(|n| usize::try_from(n).ok());
    match form.to_u64() {
        Some(ENTRY_BITS) => {
            let n = length.ok_or_else(|| Error::refused("truncated binary-text table entry"))?;
            Ok(r.take(n, "binary-text table entry")?.rest_text())
        }
        Some(ENTRY_BYTES) => {
            let n = length.ok_or_else(|| Error::refused("truncated text table entry"))?;
            let bytes = r.bytes(n, "text table entry")?;
            String::from_utf8(bytes)
                .map_err(|e| Error::refused(format!("token-table entry is not utf-8: {e}")))
        }
        _ => Err(Error::refused(format!(
            "unknown token-table entry form {form}"
        ))),
    }
}

enum Token<'a> {
    Local(&'a str, bool),
    Text(&'a str),
    Int(&'a Integer),
    Bool(bool),
    Null,
    Json(String),
}

enum Title<'a> {
    Absent,
    Empty,
    Listed(&'a str),
    Bare(&'a str),
    Json(String),
}

enum Shape<'a> {
    Head(Vec<Token<'a>>, Title<'a>, bool),
    Opaque(String),
}

fn split_row<'a>(
    address: &str,
    raw: &'a Value,
    layer: u64,
    layer_of: &HashMap<&str, u64>,
) -> Result<Shape<'a>> {
    let Value::List(items) = raw else {
        return Ok(Shape::Opaque(json::canonical(raw)?));
    };
    let (1 | 2) = items.len() else {
        return Ok(Shape::Opaque(json::canonical(raw)?));
    };
    let Value::List(head) = &items[0] else {
        return Ok(Shape::Opaque(json::canonical(raw)?));
    };
    let addressed = matches!(head.first(), Some(Value::Str(s)) if s == address);
    let tokens = if addressed { &head[1..] } else { &head[..] };
    let mut out = Vec::with_capacity(tokens.len());
    for token in tokens {
        out.push(match token {
            Value::Bool(b) => Token::Bool(*b),
            Value::Int(i) => Token::Int(i),
            Value::Null => Token::Null,
            Value::Str(s) => {
                let (target, marked) = match s.strip_prefix(RF) {
                    Some(rest) => (rest, true),
                    None => (s.as_str(), false),
                };
                match layer_of.get(target) {
                    Some(&target_layer) if target_layer < layer => Token::Local(target, marked),
                    _ => Token::Text(s),
                }
            }
            other => Token::Json(json::canonical(other)?),
        });
    }
    let title = match items.get(1) {
        None => Title::Absent,
        Some(Value::List(slot)) if slot.is_empty() => Title::Empty,
        Some(Value::List(slot)) if slot.len() == 1 && matches!(slot[0], Value::Str(_)) => {
            let Value::Str(s) = &slot[0] else {
                unreachable!()
            };
            Title::Listed(s)
        }
        Some(Value::Str(s)) => Title::Bare(s),
        Some(other) => Title::Json(json::canonical(other)?),
    };
    Ok(Shape::Head(out, title, addressed))
}

/// The bitstream of one document's rows (§3).
///
/// # Errors
///
/// Refuses an address that is not `L-G-K` and two rows at one address. Declines (as
/// unsupported) an address segment past 2^64 - 1 and a value [`json::canonical`] declines.
pub fn encode_rows(rows: &[Row]) -> Result<String> {
    encode_rows_bits(rows).map(|bits| bits.to_text())
}

/// [`encode_rows`], the stream packed.
///
/// # Errors
///
/// What [`encode_rows`] refuses.
pub fn encode_rows_bits(rows: &[Row]) -> Result<Bits> {
    let coords = coordinates(rows)?;
    let mut ordered: Vec<&Row> = rows.iter().collect();
    ordered.sort_by_key(|(a, _)| coords[a.as_str()]);
    let analysis = analyse(&ordered, &coords)?;
    let table_index: HashMap<&str, u64> = analysis
        .table
        .iter()
        .enumerate()
        .map(|(i, s)| (s.as_str(), i as u64))
        .collect();
    let table_width = ref_width(analysis.table.len());

    let mut out = BitWriter::new();
    let layers = write_structure(&mut out, &ordered, &coords);
    let active = write_cobms(&mut out, &layers, &analysis);
    out.gamma(analysis.table.len() as u64);
    for text in &analysis.table {
        write_entry(&mut out, text);
    }
    let mut objects = Vec::with_capacity(analysis.rows.len());
    for (_, layer, shape) in &analysis.rows {
        let index = &active[layer];
        let tables = Tables {
            index: &table_index,
            width: table_width,
        };
        objects.push(write_object(shape, index, &tables)?);
    }
    write_stops_and_values(&mut out, &objects)?;
    Ok(out.finish())
}

/// Each row's `(layer, group, iteration)`, refusing a malformed or repeated address.
fn coordinates(rows: &[Row]) -> Result<HashMap<&str, Coordinates>> {
    let mut coords = HashMap::with_capacity(rows.len());
    let mut taken = HashSet::with_capacity(rows.len());
    for (address, _) in rows {
        let Some(c) = parse_address(address)? else {
            return Err(Error::refused(format!(
                "row address {address:?} is not <layer>-<value_group>-<iteration>"
            )));
        };
        // Two spellings of one address ("1-0-1", "01-0-1") are one address.
        if coords.insert(address.as_str(), c).is_some() || !taken.insert(c) {
            return Err(Error::refused(format!("duplicate datum address {address}")));
        }
    }
    Ok(coords)
}

/// What pass 1 learns: each row's shape, what each layer references locally, the table.
struct Analysis<'a> {
    rows: Vec<(&'a str, u64, Shape<'a>)>,
    referenced: HashMap<u64, HashSet<&'a str>>,
    table: Vec<String>,
}

fn analyse<'a>(
    ordered: &[&'a Row],
    coords: &HashMap<&'a str, Coordinates>,
) -> Result<Analysis<'a>> {
    let layer_of: HashMap<&str, u64> = coords.iter().map(|(a, c)| (*a, c.0)).collect();
    let mut strings: BTreeSet<String> = BTreeSet::new();
    let mut referenced: HashMap<u64, HashSet<&str>> = HashMap::new();
    let mut rows = Vec::with_capacity(ordered.len());
    for (address, raw) in ordered {
        let layer = coords[address.as_str()].0;
        let shape = split_row(address, raw, layer, &layer_of)?;
        let used = referenced.entry(layer).or_default();
        match &shape {
            Shape::Opaque(text) => {
                strings.insert(text.clone());
            }
            Shape::Head(tokens, title, _) => {
                for token in tokens {
                    match token {
                        Token::Local(target, _) => {
                            used.insert(target);
                        }
                        Token::Text(text) => {
                            strings.insert((*text).to_owned());
                        }
                        Token::Json(text) => {
                            strings.insert(text.clone());
                        }
                        Token::Int(_) | Token::Bool(_) | Token::Null => {}
                    }
                }
                match title {
                    Title::Listed(text) | Title::Bare(text) => {
                        strings.insert((*text).to_owned());
                    }
                    Title::Json(text) => {
                        strings.insert(text.clone());
                    }
                    Title::Absent | Title::Empty => {}
                }
            }
        }
        rows.push((address.as_str(), layer, shape));
    }
    // A BTreeSet of Strings iterates in byte order, which for UTF-8 is code-point order.
    Ok(Analysis {
        rows,
        referenced,
        table: strings.into_iter().collect(),
    })
}

/// The structure, original numbers delta coded; returns the layers in order.
fn write_structure(
    out: &mut BitWriter,
    ordered: &[&Row],
    coords: &HashMap<&str, Coordinates>,
) -> Vec<u64> {
    let mut structure: BTreeMap<u64, BTreeMap<u64, Vec<u64>>> = BTreeMap::new();
    for (address, _) in ordered {
        let (l, g, k) = coords[address.as_str()];
        structure
            .entry(l)
            .or_default()
            .entry(g)
            .or_default()
            .push(k);
    }
    let delta = |value: u64, previous: Option<u64>| previous.map_or(value, |p| value - p - 1);
    out.gamma(structure.len() as u64);
    let mut previous_layer = None;
    for (&layer, groups) in &structure {
        out.gamma(delta(layer, previous_layer));
        previous_layer = Some(layer);
        out.gamma(groups.len() as u64);
        let mut previous_group = None;
        for (&group, iterations) in groups {
            out.gamma(delta(group, previous_group));
            previous_group = Some(group);
            out.gamma(iterations.len() as u64);
            let mut previous_iteration = None;
            for &it in iterations {
                out.gamma(delta(it, previous_iteration));
                previous_iteration = Some(it);
            }
        }
    }
    structure.into_keys().collect()
}

/// A COBM for each layer after the first, over every row of the earlier layers; returns each
/// layer's active set as address -> index.
fn write_cobms<'a>(
    out: &mut BitWriter,
    layers: &[u64],
    analysis: &Analysis<'a>,
) -> HashMap<u64, HashMap<&'a str, u64>> {
    let mut prior: Vec<&str> = Vec::new();
    let mut active = HashMap::new();
    let mut cursor = 0usize;
    for (position, &layer) in layers.iter().enumerate() {
        let mut index = HashMap::new();
        if position > 0 {
            let used = &analysis.referenced[&layer];
            for address in &prior {
                let hit = used.contains(address);
                out.bit(hit);
                if hit {
                    index.insert(*address, index.len() as u64);
                }
            }
        }
        active.insert(layer, index);
        while cursor < analysis.rows.len() && analysis.rows[cursor].1 == layer {
            prior.push(analysis.rows[cursor].0);
            cursor += 1;
        }
    }
    active
}

/// The string table as an object's payloads index it.
struct Tables<'t> {
    index: &'t HashMap<&'t str, u64>,
    width: u32,
}

fn write_object(
    shape: &Shape<'_>,
    active: &HashMap<&str, u64>,
    table: &Tables<'_>,
) -> Result<Bits> {
    let width = ref_width(active.len());
    let mut blob = BitWriter::new();
    let entry = |blob: &mut BitWriter, text: &str| blob.fixed(table.index[text], table.width);
    match shape {
        Shape::Opaque(text) => {
            blob.gamma(SHAPE_OPAQUE);
            entry(&mut blob, text)?;
        }
        Shape::Head(tokens, title, addressed) => {
            blob.gamma(if *addressed {
                SHAPE_HEAD
            } else {
                SHAPE_HEADLESS
            });
            blob.gamma(tokens.len() as u64);
            for token in tokens {
                match token {
                    Token::Local(target, marked) => {
                        blob.gamma(if *marked { TOKEN_LOCAL_RF } else { TOKEN_LOCAL });
                        blob.fixed(active[target], width)?;
                    }
                    Token::Text(text) => {
                        blob.gamma(TOKEN_TEXT);
                        entry(&mut blob, text)?;
                    }
                    Token::Json(text) => {
                        blob.gamma(TOKEN_JSON);
                        entry(&mut blob, text)?;
                    }
                    Token::Int(i) => {
                        blob.gamma(TOKEN_INT);
                        blob.gamma_natural(&i.zigzag());
                    }
                    Token::Bool(b) => {
                        blob.gamma(TOKEN_BOOL);
                        blob.bit(*b);
                    }
                    Token::Null => blob.gamma(TOKEN_NULL),
                }
            }
            match title {
                Title::Absent => blob.gamma(TITLE_ABSENT),
                Title::Empty => blob.gamma(TITLE_EMPTY),
                Title::Listed(text) => {
                    blob.gamma(TITLE_LISTED);
                    entry(&mut blob, text)?;
                }
                Title::Bare(text) => {
                    blob.gamma(TITLE_BARE);
                    entry(&mut blob, text)?;
                }
                Title::Json(text) => {
                    blob.gamma(TITLE_JSON);
                    entry(&mut blob, text)?;
                }
            }
        }
    }
    Ok(blob.finish())
}

/// The rows a bitstream holds, in canonical order (§5).
///
/// # Errors
///
/// Refuses what §5 refuses: an unknown shape, tag, title code or table form, a truncated
/// field, a string entry that is not UTF-8, a stop table that disagrees with the row count,
/// an index outside its table or active set, and canonical JSON that does not parse.
/// Declines (as unsupported) a character other than `0`/`1` and a number past 2^64 - 1
/// where the core needs a count or an address.
pub fn decode_rows(bits: &str) -> Result<Vec<Row>> {
    decode_rows_bits(&Bits::from_text(bits)?)
}

/// [`decode_rows`] from a packed stream.
///
/// # Errors
///
/// What [`decode_rows`] refuses.
pub fn decode_rows_bits(bits: &Bits) -> Result<Vec<Row>> {
    let mut r = bits.reader();
    let (specs, layer_starts) = read_structure(&mut r)?;
    let active_sets = read_active_sets(&mut r, &layer_starts)?;
    let table_size = r.gamma()?;
    let mut table: Vec<String> = Vec::new();
    for _ in 0..table_size {
        table.push(decode_entry(&mut r)?);
    }
    let blobs = read_objects(&mut r, specs.len())?;
    let addresses: Vec<String> = specs
        .iter()
        .map(|(l, g, k)| format!("{l}-{g}-{k}"))
        .collect();
    // The reference finds a row's active set by the position of its layer among the layers
    // that HOLD rows, which is the layer's own position whenever no layer is empty (an
    // encoder never writes an empty one). Kept as written, so a hand-made stream with an
    // empty layer reads the same here.
    let held: Vec<u64> = specs
        .iter()
        .map(|s| s.0)
        .collect::<BTreeSet<_>>()
        .into_iter()
        .collect();
    let position_of: HashMap<u64, usize> = held.iter().enumerate().map(|(i, &l)| (l, i)).collect();
    let reading = Reading {
        table: &table,
        table_width: u64::from(ref_width(table.len())),
        addresses: &addresses,
    };
    let mut out = Vec::with_capacity(specs.len());
    for (i, blob) in blobs.into_iter().enumerate() {
        let candidates = &active_sets[position_of[&specs[i].0]];
        out.push((addresses[i].clone(), reading.object(blob, i, candidates)?));
    }
    Ok(out)
}

/// The structure (§3): every row's `(layer, group, iteration)`, and where each layer's rows
/// start.
fn read_structure(r: &mut BitReader<'_>) -> Result<(Vec<Coordinates>, Vec<usize>)> {
    let next = |value: u64, previous: Option<u64>| match previous {
        None => Ok(value),
        Some(p) => p
            .checked_add(value)
            .and_then(|v| v.checked_add(1))
            .ok_or_else(|| Error::unsupported("an address segment past 2^64 - 1")),
    };
    let layer_count = r.gamma()?;
    let mut specs = Vec::new();
    let mut starts = Vec::new();
    let mut previous_layer = None;
    for _ in 0..layer_count {
        let layer = next(r.gamma()?, previous_layer)?;
        previous_layer = Some(layer);
        starts.push(specs.len());
        let groups = r.gamma()?;
        let mut previous_group = None;
        for _ in 0..groups {
            let group = next(r.gamma()?, previous_group)?;
            previous_group = Some(group);
            let iterations = r.gamma()?;
            let mut previous_iteration = None;
            for _ in 0..iterations {
                let it = next(r.gamma()?, previous_iteration)?;
                previous_iteration = Some(it);
                specs.push((layer, group, it));
            }
        }
    }
    Ok((specs, starts))
}

/// What reading an object needs besides its bits.
struct Reading<'r> {
    table: &'r [String],
    table_width: u64,
    addresses: &'r [String],
}

impl Reading<'_> {
    fn lookup(&self, b: &mut BitReader<'_>, kind: &str) -> Result<&str> {
        let index = b.fixed(self.table_width)?;
        usize::try_from(index)
            .ok()
            .and_then(|i| self.table.get(i))
            .map(String::as_str)
            .ok_or_else(|| {
                Error::refused(format!(
                    "{kind} index {index} is outside the token table ({})",
                    self.table.len()
                ))
            })
    }

    /// Row `i`'s raw value from its object.
    fn object(&self, blob: BitReader<'_>, i: usize, candidates: &[usize]) -> Result<Value> {
        let row_address = &self.addresses[i];
        let width = u64::from(ref_width(candidates.len()));
        let mut b = blob;
        let shape = b.gamma_natural()?.to_u64().unwrap_or(u64::MAX);
        if shape == SHAPE_OPAQUE {
            return json::parse(self.lookup(&mut b, "opaque")?);
        }
        if shape != SHAPE_HEAD && shape != SHAPE_HEADLESS {
            return Err(Error::refused(format!(
                "unknown row shape {shape} at {row_address}"
            )));
        }
        let count = b.gamma()?;
        let mut tokens = if shape == SHAPE_HEAD {
            vec![Value::Str(row_address.clone())]
        } else {
            Vec::new()
        };
        for _ in 0..count {
            let tag = b.gamma_natural()?.to_u64().unwrap_or(u64::MAX);
            tokens.push(match tag {
                TOKEN_LOCAL | TOKEN_LOCAL_RF => {
                    let index = b.fixed(width)?;
                    let at = usize::try_from(index)
                        .ok()
                        .and_then(|x| candidates.get(x))
                        .ok_or_else(|| {
                            Error::refused(format!(
                                "local reference {index} is outside the active set at {row_address}"
                            ))
                        })?;
                    let target = &self.addresses[*at];
                    Value::Str(if tag == TOKEN_LOCAL_RF {
                        format!("{RF}{target}")
                    } else {
                        target.clone()
                    })
                }
                TOKEN_TEXT => Value::Str(self.lookup(&mut b, "string")?.to_owned()),
                TOKEN_JSON => json::parse(self.lookup(&mut b, "nested")?)?,
                TOKEN_INT => Value::Int(Integer::from_zigzag(&b.gamma_natural()?)),
                TOKEN_BOOL => Value::Bool(b.bit("boolean")?),
                TOKEN_NULL => Value::Null,
                _ => {
                    return Err(Error::refused(format!(
                        "unknown token tag {tag} at {row_address}"
                    )));
                }
            });
        }
        let title = b.gamma_natural()?.to_u64().unwrap_or(u64::MAX);
        let head = Value::List(tokens);
        let raw = match title {
            TITLE_ABSENT => vec![head],
            TITLE_EMPTY => vec![head, Value::List(Vec::new())],
            _ => {
                let text = self.lookup(&mut b, "title")?;
                match title {
                    TITLE_LISTED => vec![head, Value::List(vec![Value::Str(text.to_owned())])],
                    TITLE_BARE => vec![head, Value::Str(text.to_owned())],
                    TITLE_JSON => vec![head, json::parse(text)?],
                    _ => {
                        return Err(Error::refused(format!(
                            "unknown title shape {title} at {row_address}"
                        )));
                    }
                }
            }
        };
        Ok(Value::List(raw))
    }
}
