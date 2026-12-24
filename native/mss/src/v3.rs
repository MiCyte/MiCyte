//! The v3 document wire, `mos.mss_binary_v3` (`docs/standards/mss/v3-document-wire.md`).

use std::collections::{BTreeMap, HashMap, HashSet};

use crate::bits::{BitReader, BitWriter, Bits, bits_required, ref_width};
use crate::error::{Error, Result};
use crate::hash;
use crate::magnitude::{decode_text, encode_text};
use crate::natural::Natural;

/// The policy string the hash is taken under.
pub const POLICY: &str = "mos.mss_binary_v3";

/// Refs-only objects whose references cost no bits (one candidate) may declare any count;
/// past this many the core declines rather than allocate on a stream's word.
pub const MAX_FREE_ITEMS: u64 = 1 << 20;

/// `(layer, value group, iteration)` of a datum.
pub(crate) type Coordinates = (u64, u64, u64);

/// One `(reference, kind, magnitude)` of a tuple-bearing datum.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Tuple {
    /// The address it references.
    pub reference: String,
    /// The magnitude's kind ([`crate::magnitude`]); not checked here, as in the reference.
    pub kind: Natural,
    /// The magnitude.
    pub magnitude: Natural,
}

/// A datum of a set (§1).
#[derive(Clone, Debug, PartialEq, Eq, Default)]
pub struct Datum {
    /// The layer.
    pub layer: u64,
    /// The value group, written explicitly.
    pub value_group: u64,
    /// The iteration.
    pub iteration: u64,
    /// References, for a refs-only datum.
    pub refs: Vec<String>,
    /// Tuples, for a tuple-bearing datum.
    pub tuples: Vec<Tuple>,
    /// The title; `None` when the row had none.
    pub title: Option<String>,
}

impl Datum {
    /// `L-G-K`.
    #[must_use]
    pub fn address(&self) -> String {
        format!("{}-{}-{}", self.layer, self.value_group, self.iteration)
    }

    fn key(&self) -> Coordinates {
        (self.layer, self.value_group, self.iteration)
    }

    fn dependencies(&self) -> Vec<&str> {
        if self.tuples.is_empty() {
            self.refs.iter().map(String::as_str).collect()
        } else {
            self.tuples.iter().map(|t| t.reference.as_str()).collect()
        }
    }
}

/// The wire invariants I1-I5 over a set about to be encoded, every refusal at once.
fn check(datums: &[Datum]) -> Result<()> {
    let mut refusals: Vec<String> = Vec::new();
    let mut seen = HashSet::new();
    let mut by_address: HashMap<String, &Datum> = HashMap::new();
    for d in datums {
        let address = d.address();
        if !seen.insert(address.clone()) {
            refusals.push(format!("duplicate datum address {address}"));
        }
        by_address.insert(address, d);
    }
    let layers: Vec<u64> = datums
        .iter()
        .map(|d| d.layer)
        .collect::<std::collections::BTreeSet<_>>()
        .into_iter()
        .collect();
    if !layers.is_empty() && layers.iter().enumerate().any(|(i, &l)| l != i as u64) {
        refusals.push("layers must be contiguous from 0 (reindex first)".to_owned());
    }
    for d in datums {
        let address = d.address();
        if !d.refs.is_empty() && !d.tuples.is_empty() {
            refusals.push(format!(
                "datum {address} cannot be both refs-only and tuple-bearing"
            ));
        }
        for r in d.dependencies() {
            match by_address.get(r) {
                None => refusals.push(format!("datum {address} references missing {r}")),
                Some(target) if target.layer >= d.layer => refusals.push(format!(
                    "datum {address} references {r} which is not in a lower layer (refs must point downward)"
                )),
                Some(_) => {}
            }
        }
    }
    if refusals.is_empty() {
        Ok(())
    } else {
        Err(Error::refused(refusals.join("; ")))
    }
}

/// The bitstream of a canonical set (§3).
///
/// # Errors
///
/// Refuses a set that is not canonical (I1-I5: a repeated address, layers that are not
/// `0 .. N-1`, a datum both refs-only and tuple-bearing, a reference to a missing datum or
/// to one not in a lower layer), every refusal in one message.
pub fn encode_document(datums: &[Datum]) -> Result<String> {
    encode_document_bits(datums).map(|bits| bits.to_text())
}

/// [`encode_document`], the stream packed.
///
/// # Errors
///
/// What [`encode_document`] refuses.
pub fn encode_document_bits(datums: &[Datum]) -> Result<Bits> {
    check(datums)?;
    let mut ordered: Vec<&Datum> = datums.iter().collect();
    ordered.sort_by_key(|d| d.key());

    // Layers, the groups in each, the datums in each group.
    let mut layers: BTreeMap<u64, BTreeMap<u64, Vec<&Datum>>> = BTreeMap::new();
    for d in &ordered {
        layers
            .entry(d.layer)
            .or_default()
            .entry(d.value_group)
            .or_default()
            .push(d);
    }
    let mut out = BitWriter::new();
    out.gamma(layers.len() as u64);
    for groups in layers.values() {
        out.gamma(groups.len() as u64);
    }
    for groups in layers.values() {
        for &group in groups.keys() {
            out.gamma(group);
        }
    }
    for groups in layers.values() {
        for members in groups.values() {
            out.gamma(members.len() as u64);
        }
    }

    // COBMs and each layer's active set.
    let mut prior: Vec<String> = Vec::new();
    let mut index_of: Vec<HashMap<String, usize>> = Vec::new();
    for (position, groups) in layers.values().enumerate() {
        let rows: Vec<&Datum> = groups.values().flatten().copied().collect();
        if position > 0 {
            let referenced: HashSet<&str> = rows.iter().flat_map(|d| d.dependencies()).collect();
            let mut active = HashMap::new();
            for address in &prior {
                let hit = referenced.contains(address.as_str());
                out.bit(hit);
                if hit {
                    active.insert(address.clone(), active.len());
                }
            }
            index_of.push(active);
        } else {
            index_of.push(HashMap::new());
        }
        prior.extend(rows.iter().map(|d| d.address()));
    }

    // Objects, then the stop table and the value stream.
    let mut objects: Vec<Bits> = Vec::with_capacity(ordered.len());
    for (position, groups) in layers.values().enumerate() {
        let active = &index_of[position];
        let width = ref_width(active.len());
        for d in groups.values().flatten() {
            let mut blob = BitWriter::new();
            if d.tuples.is_empty() {
                blob.bit(true);
                blob.gamma(d.refs.len() as u64);
                for r in &d.refs {
                    blob.fixed(active[r.as_str()] as u64, width)?;
                }
            } else {
                blob.bit(false);
                blob.gamma(d.tuples.len() as u64);
                for t in &d.tuples {
                    blob.fixed(active[t.reference.as_str()] as u64, width)?;
                    blob.gamma_natural(&t.kind);
                    blob.gamma_natural(&t.magnitude);
                }
            }
            match &d.title {
                None => blob.gamma(0),
                Some(title) => blob.gamma_natural(&encode_text(title)),
            }
            objects.push(blob.finish());
        }
    }
    write_stops_and_values(&mut out, &objects)?;
    Ok(out.finish())
}

/// The stop table (`g(w)`, `g(c)`, `c` fixed fields) and the value stream, as v3 and v4 share.
pub(crate) fn write_stops_and_values(out: &mut BitWriter, objects: &[Bits]) -> Result<()> {
    let mut stops = Vec::with_capacity(objects.len().saturating_sub(1));
    let mut total: u64 = 0;
    for blob in objects.iter().take(objects.len().saturating_sub(1)) {
        total += blob.len() as u64;
        stops.push(total);
    }
    let width = bits_required(stops.last().copied().unwrap_or(0));
    out.gamma(u64::from(width));
    out.gamma(stops.len() as u64);
    for stop in stops {
        out.fixed(stop, width)?;
    }
    for blob in objects {
        out.append(blob);
    }
    Ok(())
}

/// Reads the stop table and slices the value stream into `count` objects, refusing what
/// the reference refuses. Empty when `count` is zero and the stream is valid.
pub(crate) fn read_objects<'a>(r: &mut BitReader<'a>, count: usize) -> Result<Vec<BitReader<'a>>> {
    let width = r.gamma()?;
    let stop_count = r.gamma()?;
    if count == 0 {
        // The stops are read and their values unused: an empty set's only rule is an empty
        // value stream.
        let bits = stop_count
            .checked_mul(width)
            .and_then(|b| usize::try_from(b).ok())
            .ok_or_else(|| Error::refused("truncated fixed-width field"))?;
        r.take(bits, "fixed-width field")?;
        if r.remaining() != 0 {
            return Err(Error::refused(
                "an empty document carries a non-empty value stream",
            ));
        }
        return Ok(Vec::new());
    }
    if stop_count != count as u64 - 1 {
        return Err(Error::refused(format!(
            "stop table yields {} objects but metadata expects {count}",
            stop_count.saturating_add(1)
        )));
    }
    let mut stops = Vec::with_capacity(count - 1);
    for _ in 1..count {
        stops.push(r.fixed(width)?);
    }
    let values = r.rest();
    let base = values.position();
    // A slice past the end or backwards is empty, as Python's is.
    let clamp = |v: u64| {
        usize::try_from(v)
            .unwrap_or(usize::MAX)
            .min(values.remaining())
    };
    let mut blobs = Vec::with_capacity(count);
    let mut start = 0usize;
    for stop in stops {
        let end = clamp(stop);
        blobs.push(values.range(base + start, base + end.max(start)));
        start = end;
    }
    blobs.push(values.range(base + start, usize::MAX));
    Ok(blobs)
}

/// The active set of each layer: the indices, into every datum of the earlier layers, its
/// COBM marks. `starts[i]` is how many datums precede layer `i`; layer 0 has no COBM.
pub(crate) fn read_active_sets(r: &mut BitReader<'_>, starts: &[usize]) -> Result<Vec<Vec<usize>>> {
    let mut sets = Vec::with_capacity(starts.len());
    for (position, &before) in starts.iter().enumerate() {
        if position == 0 {
            sets.push(Vec::new());
            continue;
        }
        sets.push(r.ones(before, "COBM")?);
    }
    Ok(sets)
}

/// Every datum's `(layer, value group, iteration)` from the metadata (§3), and how many
/// datums precede each layer.
fn read_specs(r: &mut BitReader<'_>) -> Result<(Vec<Coordinates>, Vec<usize>)> {
    let layer_count = r.gamma()?;
    if layer_count > r.remaining() as u64 {
        return Err(Error::refused("truncated gamma integer"));
    }
    let mut groups_per_layer = Vec::new();
    for _ in 0..layer_count {
        groups_per_layer.push(r.gamma()?);
    }
    let total_groups = match groups_per_layer
        .iter()
        .try_fold(0u64, |a, &g| a.checked_add(g))
    {
        Some(t) if t <= r.remaining() as u64 => t,
        _ => return Err(Error::refused("truncated gamma integer")),
    };
    let mut group_numbers = Vec::new();
    for _ in 0..total_groups {
        group_numbers.push(r.gamma()?);
    }
    let mut counts = Vec::new();
    for _ in 0..total_groups {
        counts.push(r.gamma()?);
    }
    // Every datum needs a non-empty object, so a set larger than the stream left is refused
    // before it is allocated (the reference reaches the same refusal by walking it).
    let total = match counts.iter().try_fold(0u64, |a, &c| a.checked_add(c)) {
        Some(t) if t <= r.remaining() as u64 => usize::try_from(t).unwrap_or(usize::MAX),
        _ => {
            return Err(Error::refused(
                "the counts declare more datums than the stream holds",
            ));
        }
    };
    let mut specs = Vec::with_capacity(total);
    let mut starts = Vec::with_capacity(groups_per_layer.len());
    let mut group = 0usize;
    for (layer, &groups) in (0u64..).zip(&groups_per_layer) {
        starts.push(specs.len());
        for _ in 0..groups {
            for it in 1..=counts[group] {
                specs.push((layer, group_numbers[group], it));
            }
            group += 1;
        }
    }
    Ok((specs, starts))
}

/// The datums a bitstream holds (§5).
///
/// # Errors
///
/// Refuses what §5 refuses: a gamma code or fixed field cut off, a short COBM, a stop table
/// that disagrees with the datum count, an empty object, a non-empty value stream after zero
/// datums, a reference outside its layer's active set, and a title that is not text.
/// Declines (as unsupported) a character other than `0`/`1` and a number past 2^64 - 1
/// where the core needs a count or an address.
pub fn decode_document(bits: &str) -> Result<Vec<Datum>> {
    decode_document_bits(&Bits::from_text(bits)?)
}

/// [`decode_document`] from a packed stream.
///
/// # Errors
///
/// What [`decode_document`] refuses.
pub fn decode_document_bits(bits: &Bits) -> Result<Vec<Datum>> {
    let mut r = bits.reader();
    let (specs, starts) = read_specs(&mut r)?;
    let active = read_active_sets(&mut r, &starts)?;
    let blobs = read_objects(&mut r, specs.len())?;
    let addresses: Vec<String> = specs
        .iter()
        .map(|(l, g, k)| format!("{l}-{g}-{k}"))
        .collect();
    let mut datums = Vec::with_capacity(specs.len());
    for (i, blob) in blobs.into_iter().enumerate() {
        let (layer, value_group, iteration) = specs[i];
        if blob.remaining() == 0 {
            return Err(Error::refused(format!(
                "empty object blob for {}",
                addresses[i]
            )));
        }
        let candidates = usize::try_from(layer)
            .ok()
            .and_then(|l| active.get(l))
            .map_or(&[][..], Vec::as_slice);
        let mut datum = Datum {
            layer,
            value_group,
            iteration,
            ..Datum::default()
        };
        read_object(blob, candidates, &addresses, &mut datum)?;
        datums.push(datum);
    }
    Ok(datums)
}

/// One object (§4) into `datum`: its shape, references or tuples, and title.
fn read_object(
    blob: BitReader<'_>,
    candidates: &[usize],
    addresses: &[String],
    datum: &mut Datum,
) -> Result<()> {
    let width = u64::from(ref_width(candidates.len()));
    let mut b = blob;
    let refs_only = b.bit("object")?;
    let arity = b.gamma()?;
    let pick = |index: u64| {
        usize::try_from(index)
            .ok()
            .and_then(|i| candidates.get(i))
            .map(|&at| addresses[at].clone())
            .ok_or_else(|| Error::refused(format!("reference {index} is outside the active set")))
    };
    if refs_only {
        if width == 0 && arity > MAX_FREE_ITEMS && !candidates.is_empty() {
            return Err(Error::unsupported(
                "an object declaring more references than the core reads",
            ));
        }
        for _ in 0..arity {
            datum.refs.push(pick(b.fixed(width)?)?);
        }
    } else {
        for _ in 0..arity {
            let reference = pick(b.fixed(width)?)?;
            let kind = b.gamma_natural()?;
            let magnitude = b.gamma_natural()?;
            datum.tuples.push(Tuple {
                reference,
                kind,
                magnitude,
            });
        }
    }
    let title = b.gamma_natural()?;
    datum.title = if title.is_zero() {
        None
    } else {
        Some(decode_text(&title)?)
    };
    Ok(())
}

/// Renumbers any set into a canonical one: layers `0 .. N-1`, iterations `1 .. K` within each
/// `(layer, value group)`, references rewritten through the same map (§1). Returns the set
/// and the old-to-new address map.
///
/// # Errors
///
/// Refuses a reference to a datum not in the set.
pub fn reindex(datums: &[Datum]) -> Result<(Vec<Datum>, HashMap<String, String>)> {
    let mut ordered: Vec<&Datum> = datums.iter().collect();
    ordered.sort_by_key(|d| d.key());
    let layers: Vec<u64> = ordered
        .iter()
        .map(|d| d.layer)
        .collect::<std::collections::BTreeSet<_>>()
        .into_iter()
        .collect();
    let layer_map: HashMap<u64, u64> = layers
        .iter()
        .enumerate()
        .map(|(i, &l)| (l, i as u64))
        .collect();
    let mut map: HashMap<String, String> = HashMap::new();
    let mut counter: HashMap<(u64, u64), u64> = HashMap::new();
    for d in &ordered {
        let layer = layer_map[&d.layer];
        let n = counter.entry((layer, d.value_group)).or_insert(0);
        *n += 1;
        map.insert(d.address(), format!("{layer}-{}-{n}", d.value_group));
    }
    let remap = |r: &str| {
        map.get(r)
            .cloned()
            .ok_or_else(|| Error::refused(format!("reference to a datum not in the set: {r:?}")))
    };
    let mut out = Vec::with_capacity(ordered.len());
    for d in &ordered {
        let new = &map[&d.address()];
        let mut parts = new.split('-').map(|p| p.parse::<u64>().unwrap_or(0));
        let (layer, value_group, iteration) = (
            parts.next().unwrap_or(0),
            parts.next().unwrap_or(0),
            parts.next().unwrap_or(0),
        );
        out.push(Datum {
            layer,
            value_group,
            iteration,
            refs: d.refs.iter().map(|r| remap(r)).collect::<Result<_>>()?,
            tuples: d
                .tuples
                .iter()
                .map(|t| {
                    Ok(Tuple {
                        reference: remap(&t.reference)?,
                        kind: t.kind.clone(),
                        magnitude: t.magnitude.clone(),
                    })
                })
                .collect::<Result<_>>()?,
            title: d.title.clone(),
        });
    }
    out.sort_by_key(Datum::key);
    Ok((out, map))
}

/// The hash of a datum set: its reindexed set's bitstream under [`POLICY`] (§6).
///
/// # Errors
///
/// What [`reindex`] and [`encode_document`] refuse.
pub fn document_hash(datums: &[Datum]) -> Result<String> {
    let (canonical, _) = reindex(datums)?;
    Ok(hash::of_bits(POLICY, &encode_document_bits(&canonical)?))
}
