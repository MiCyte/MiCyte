//! Bitstreams, held packed, and the two integer codes of v3 §2.
//!
//! The format's identity is text: the hash is taken over a bitstream written as the
//! characters `0` and `1` (v3 §6), and the Python reference hands one back as a `str`. Held
//! that way a stream costs a byte a bit, and every bit is written and copied one character at
//! a time. Here a stream is [`Bits`]: packed eight to a byte, most significant first, and
//! spelled as text only where a caller asks for text ([`Bits::to_text`]) or the hash needs it
//! ([`crate::hash::of_bits`], which spells it a chunk at a time and never whole).

use crate::error::{Error, Result};
use crate::natural::Natural;

/// Bits needed to hold the values `0 ..= max` (1 when `max` is 0).
#[must_use]
pub fn bits_required(max: u64) -> u32 {
    if max == 0 {
        1
    } else {
        64 - max.leading_zeros()
    }
}

/// The width of a reference into `count` candidates: 0 when there is at most one.
#[must_use]
pub fn ref_width(count: usize) -> u32 {
    if count > 1 {
        bits_required(count as u64 - 1)
    } else {
        0
    }
}

/// The low `width` bits of `value` (`width <= 64`).
fn low(value: u64, width: u32) -> u64 {
    if width >= 64 {
        value
    } else {
        value & ((1u64 << width) - 1)
    }
}

/// Each byte spelled as eight characters.
const SPELLED: [[u8; 8]; 256] = {
    let mut table = [[b'0'; 8]; 256];
    let mut byte = 0;
    while byte < 256 {
        let mut i = 0;
        while i < 8 {
            if (byte >> (7 - i)) & 1 == 1 {
                table[byte][i] = b'1';
            }
            i += 1;
        }
        byte += 1;
    }
    table
};

/// A bitstream, packed eight bits to a byte, most significant first; the last byte is
/// padded with zeros.
#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct Bits {
    bytes: Vec<u8>,
    len: usize,
}

impl Bits {
    /// The bits `text` spells.
    ///
    /// # Errors
    ///
    /// Declines (as unsupported) a character other than `0` or `1`.
    pub fn from_text(text: &str) -> Result<Self> {
        let chars = text.as_bytes();
        let mut bytes = Vec::with_capacity(chars.len().div_ceil(8));
        let (eights, rest) = chars.as_chunks::<8>();
        let whole = chars.len() - rest.len();
        for eight in eights {
            let word = u64::from_be_bytes(*eight);
            // Every byte 0x30 or 0x31; anything else is found by the careful loop below.
            if word & 0xFEFE_FEFE_FEFE_FEFE != 0x3030_3030_3030_3030 {
                bytes.clear();
                return Self::from_text_slowly(chars);
            }
            // The low bit of each byte, gathered into one byte, the first character highest.
            let low = word & 0x0101_0101_0101_0101;
            bytes.push(u8::try_from(low.wrapping_mul(0x0102_0408_1020_4080) >> 56).unwrap_or(0));
        }
        let mut tail = Self::from_text_slowly(&chars[whole..])?;
        bytes.append(&mut tail.bytes);
        Ok(Self {
            bytes,
            len: chars.len(),
        })
    }

    fn from_text_slowly(chars: &[u8]) -> Result<Self> {
        let mut bytes = Vec::with_capacity(chars.len().div_ceil(8));
        for (n, chunk) in chars.chunks(8).enumerate() {
            let mut byte = 0u8;
            for (i, &c) in chunk.iter().enumerate() {
                match c {
                    b'0' => {}
                    b'1' => byte |= 0x80 >> i,
                    _ => {
                        return Err(Error::unsupported(format!(
                            "the bitstream holds a character other than 0 or 1 at {}",
                            n * 8 + i
                        )));
                    }
                }
            }
            bytes.push(byte);
        }
        Ok(Self {
            bytes,
            len: chars.len(),
        })
    }

    /// The first `len` bits of `bytes` (bits past `len` are cleared).
    #[must_use]
    pub fn from_bytes(mut bytes: Vec<u8>, len: usize) -> Self {
        bytes.resize(len.div_ceil(8), 0);
        if !len.is_multiple_of(8) {
            let last = bytes.len() - 1;
            bytes[last] &= 0xFFu8 << (8 - len % 8);
        }
        Self { bytes, len }
    }

    /// The bits as `0`/`1` text.
    #[must_use]
    pub fn to_text(&self) -> String {
        let mut out = Vec::with_capacity(self.bytes.len() * 8);
        for &byte in &self.bytes {
            out.extend_from_slice(&SPELLED[byte as usize]);
        }
        out.truncate(self.len);
        String::from_utf8(out).unwrap_or_default()
    }

    /// Spells the bits as text a chunk of `chunk` bits at a time, handing each to `sink`.
    pub fn spell_chunks(&self, chunk: usize, mut sink: impl FnMut(&[u8])) {
        let per = chunk.max(8) / 8;
        let mut buffer = Vec::with_capacity(per * 8);
        let mut left = self.len;
        for bytes in self.bytes.chunks(per) {
            buffer.clear();
            for &byte in bytes {
                buffer.extend_from_slice(&SPELLED[byte as usize]);
            }
            buffer.truncate(left.min(buffer.len()));
            left -= buffer.len();
            sink(&buffer);
        }
    }

    /// How many bits.
    #[must_use]
    pub fn len(&self) -> usize {
        self.len
    }

    /// Whether there are none.
    #[must_use]
    pub fn is_empty(&self) -> bool {
        self.len == 0
    }

    /// The packed bytes, the last padded with zeros.
    #[must_use]
    pub fn as_bytes(&self) -> &[u8] {
        &self.bytes
    }

    /// A reader from the first bit.
    #[must_use]
    pub fn reader(&self) -> BitReader<'_> {
        BitReader {
            data: &self.bytes,
            pos: 0,
            end: self.len,
        }
    }
}

/// Builds a bitstream.
#[derive(Default, Debug, Clone)]
pub struct BitWriter {
    bytes: Vec<u8>,
    /// Bits not yet a whole word, in the low `held` bits.
    acc: u64,
    held: u32,
}

impl BitWriter {
    /// An empty stream.
    #[must_use]
    pub fn new() -> Self {
        Self::default()
    }

    /// The bits written so far.
    #[must_use]
    pub fn len(&self) -> usize {
        self.bytes.len() * 8 + self.held as usize
    }

    /// Whether nothing has been written.
    #[must_use]
    pub fn is_empty(&self) -> bool {
        self.len() == 0
    }

    /// The low `width` bits of `value`, most significant first (`width <= 64`).
    pub fn push(&mut self, value: u64, width: u32) {
        if width == 0 {
            return;
        }
        let value = low(value, width);
        let free = 64 - self.held;
        if width < free {
            self.acc = (self.acc << width) | value;
            self.held += width;
            return;
        }
        let rest = width - free;
        let high = if rest == 0 { value } else { value >> rest };
        let word = if free == 64 {
            high
        } else {
            (self.acc << free) | high
        };
        self.bytes.extend_from_slice(&word.to_be_bytes());
        self.acc = low(value, rest);
        self.held = rest;
    }

    /// `count` zero bits.
    fn zeros(&mut self, mut count: u64) {
        while count >= 64 {
            self.push(0, 64);
            count -= 64;
        }
        self.push(0, u32::try_from(count).unwrap_or(0));
    }

    /// The bits of a natural, most significant first, in exactly `width` bits (`width` at
    /// least its bit length).
    fn natural_bits(&mut self, value: &Natural, width: u64) {
        self.zeros(width - value.bit_length());
        let bytes = value.to_be_bytes();
        if let Some((&first, rest)) = bytes.split_first() {
            self.push(u64::from(first), 8 - first.leading_zeros());
            for chunk in rest.chunks(8) {
                let word = chunk.iter().fold(0u64, |acc, &b| (acc << 8) | u64::from(b));
                self.push(word, 8 * u32::try_from(chunk.len()).unwrap_or(8));
            }
        }
    }

    /// One bit.
    pub fn bit(&mut self, one: bool) {
        self.push(u64::from(one), 1);
    }

    /// Bytes, eight bits each.
    pub fn bytes(&mut self, bytes: &[u8]) {
        for chunk in bytes.chunks(8) {
            let word = chunk.iter().fold(0u64, |acc, &b| (acc << 8) | u64::from(b));
            self.push(word, 8 * u32::try_from(chunk.len()).unwrap_or(8));
        }
    }

    /// Text that is already `0`/`1` characters (a binary table entry), a bit each.
    pub fn bit_text(&mut self, text: &str) {
        for chunk in text.as_bytes().chunks(64) {
            let word = chunk
                .iter()
                .fold(0u64, |acc, &c| (acc << 1) | u64::from(c == b'1'));
            self.push(word, u32::try_from(chunk.len()).unwrap_or(64));
        }
    }

    /// Every bit of `other`.
    pub fn append(&mut self, other: &Bits) {
        let full = other.len / 8;
        if self.held.is_multiple_of(8) {
            // Byte-aligned: move the held bytes out and copy the rest whole.
            let held_bytes = self.held / 8;
            for i in (0..held_bytes).rev() {
                self.bytes
                    .push(u8::try_from((self.acc >> (8 * i)) & 0xFF).unwrap_or(0));
            }
            self.acc = 0;
            self.held = 0;
            self.bytes.extend_from_slice(&other.bytes[..full]);
        } else {
            self.bytes(&other.bytes[..full]);
        }
        let tail = u32::try_from(other.len % 8).unwrap_or(0);
        if tail > 0 {
            self.push(u64::from(other.bytes[full] >> (8 - tail)), tail);
        }
    }

    /// `width` bits of `value`, big-endian.
    ///
    /// # Errors
    ///
    /// Refuses a value that does not fit in `width` bits.
    pub fn fixed(&mut self, value: u64, width: u32) -> Result<()> {
        if width == 0 {
            if value != 0 {
                return Err(Error::refused("non-zero value in a zero-width field"));
            }
            return Ok(());
        }
        if width < 64 && value >> width != 0 {
            return Err(Error::refused(format!(
                "value {value} does not fit in {width} bits"
            )));
        }
        if width > 64 {
            self.zeros(u64::from(width - 64));
            self.push(value, 64);
        } else {
            self.push(value, width);
        }
        Ok(())
    }

    /// `width` bits of a natural of any size, big-endian.
    ///
    /// # Errors
    ///
    /// Refuses a value that does not fit in `width` bits.
    pub fn fixed_natural(&mut self, value: &Natural, width: u64) -> Result<()> {
        if width == 0 {
            if !value.is_zero() {
                return Err(Error::refused("non-zero value in a zero-width field"));
            }
            return Ok(());
        }
        if value.bit_length() > width {
            return Err(Error::refused(format!(
                "value {value} does not fit in {width} bits"
            )));
        }
        self.natural_bits(value, width);
        Ok(())
    }

    /// `g(value)`: Elias-gamma over `value + 1`.
    pub fn gamma(&mut self, value: u64) {
        match value.checked_add(1) {
            Some(v) => {
                let k = 64 - v.leading_zeros();
                if k <= 32 {
                    // `k - 1` zeros and the `k` bits of v are the low `2k - 1` bits of v.
                    self.push(v, 2 * k - 1);
                } else {
                    self.push(0, k - 1);
                    self.push(v, k);
                }
            }
            None => self.gamma_natural(&Natural::from(value)),
        }
    }

    /// `g(value)` for a natural of any size.
    pub fn gamma_natural(&mut self, value: &Natural) {
        if let Some(small) = value.to_u64().filter(|v| *v < u64::MAX) {
            self.gamma(small);
            return;
        }
        let v = value.plus_one();
        let k = v.bit_length();
        self.zeros(k - 1);
        self.natural_bits(&v, k);
    }

    /// The stream.
    #[must_use]
    pub fn finish(mut self) -> Bits {
        let len = self.len();
        let held = self.held;
        if held > 0 {
            let word = self.acc << (64 - held);
            let bytes = word.to_be_bytes();
            self.bytes
                .extend_from_slice(&bytes[..held.div_ceil(8) as usize]);
        }
        Bits {
            bytes: self.bytes,
            len,
        }
    }
}

/// Reads a bitstream, or a range of one, from a position.
#[derive(Debug, Clone, Copy)]
pub struct BitReader<'a> {
    data: &'a [u8],
    pos: usize,
    end: usize,
}

impl<'a> BitReader<'a> {
    /// The position of the next bit.
    #[must_use]
    pub fn position(&self) -> usize {
        self.pos
    }

    /// The bits not yet read.
    #[must_use]
    pub fn remaining(&self) -> usize {
        self.end - self.pos
    }

    /// The 64 bits from byte `at / 8`, zero past the data.
    fn window(&self, at: usize) -> u64 {
        let start = at / 8;
        if let Some(eight) = self.data.get(start..start + 8) {
            u64::from_be_bytes(eight.try_into().unwrap_or([0; 8]))
        } else {
            let mut eight = [0u8; 8];
            let tail = &self.data[start.min(self.data.len())..];
            eight[..tail.len()].copy_from_slice(tail);
            u64::from_be_bytes(eight)
        }
    }

    /// The `width` bits at `at` (`width <= 64`, all within the data).
    fn bits_at(&self, at: usize, width: u32) -> u64 {
        if width == 0 {
            return 0;
        }
        if width > 56 {
            let high = self.bits_at(at, width - 32);
            return (high << 32) | self.bits_at(at + (width - 32) as usize, 32);
        }
        let offset = u32::try_from(at % 8).unwrap_or(0);
        (self.window(at) << offset) >> (64 - width)
    }

    /// A reader over the next `count` bits, which this one then skips.
    ///
    /// # Errors
    ///
    /// Refuses a stream with fewer than `count` bits left (`what` names the field).
    pub fn take(&mut self, count: usize, what: &str) -> Result<BitReader<'a>> {
        if count > self.remaining() {
            return Err(Error::refused(format!("truncated {what}")));
        }
        let out = BitReader {
            data: self.data,
            pos: self.pos,
            end: self.pos + count,
        };
        self.pos += count;
        Ok(out)
    }

    /// A reader over the bits from `start` to `end` of this one's stream (clamped to it).
    #[must_use]
    pub fn range(&self, start: usize, end: usize) -> BitReader<'a> {
        let start = start.min(self.end);
        BitReader {
            data: self.data,
            pos: start,
            end: end.clamp(start, self.end),
        }
    }

    /// The bits left, as a reader, and moves to the end.
    #[must_use]
    pub fn rest(&mut self) -> BitReader<'a> {
        let out = *self;
        self.pos = self.end;
        out
    }

    /// The positions, relative to here, of the `1` bits among the next `count`.
    ///
    /// # Errors
    ///
    /// Refuses a stream with fewer than `count` bits left (`what` names the field).
    pub fn ones(&mut self, count: usize, what: &str) -> Result<Vec<usize>> {
        let span = self.take(count, what)?;
        let mut out = Vec::new();
        let mut i = 0;
        while i < count {
            let width = u32::try_from((count - i).min(64)).unwrap_or(64);
            let mut word = span.bits_at(span.pos + i, width);
            while word != 0 {
                let top = word.ilog2();
                out.push(i + (width - 1 - top) as usize);
                word &= !(1u64 << top);
            }
            i += width as usize;
        }
        Ok(out)
    }

    /// The bits from here to the end, copied into a stream of their own.
    #[must_use]
    pub fn to_bits(&self) -> Bits {
        if self.pos.is_multiple_of(8) {
            return Bits::from_bytes(
                self.data[self.pos / 8..self.end.div_ceil(8)].to_vec(),
                self.remaining(),
            );
        }
        let mut w = BitWriter::new();
        let mut at = self.pos;
        while at < self.end {
            let width = u32::try_from((self.end - at).min(64)).unwrap_or(64);
            w.push(self.bits_at(at, width), width);
            at += width as usize;
        }
        w.finish()
    }

    /// The bits left as `0`/`1` text, and moves to the end.
    #[must_use]
    pub fn rest_text(&mut self) -> String {
        let text = self.to_bits().to_text();
        self.pos = self.end;
        text
    }

    /// The next `count` bytes, eight bits each.
    ///
    /// # Errors
    ///
    /// Refuses a stream with fewer than `8 * count` bits left (`what` names the field).
    pub fn bytes(&mut self, count: usize, what: &str) -> Result<Vec<u8>> {
        let bits = count
            .checked_mul(8)
            .ok_or_else(|| Error::refused(format!("truncated {what}")))?;
        let span = self.take(bits, what)?;
        if span.pos % 8 == 0 {
            return Ok(self.data[span.pos / 8..span.pos / 8 + count].to_vec());
        }
        Ok((0..count)
            .map(|i| u8::try_from(span.bits_at(span.pos + 8 * i, 8)).unwrap_or(0))
            .collect())
    }

    /// One bit.
    ///
    /// # Errors
    ///
    /// Refuses the end of the stream.
    pub fn bit(&mut self, what: &str) -> Result<bool> {
        if self.pos >= self.end {
            return Err(Error::refused(format!("truncated {what}")));
        }
        let one = self.bits_at(self.pos, 1) == 1;
        self.pos += 1;
        Ok(one)
    }

    /// Where a gamma code's payload starts and how wide it is, refusing a cut code.
    fn gamma_span(&self) -> Result<(usize, usize)> {
        let mut at = self.pos;
        loop {
            if at >= self.end {
                return Err(Error::refused("truncated gamma integer"));
            }
            let width = u32::try_from((self.end - at).min(64)).unwrap_or(64);
            let word = self.bits_at(at, width);
            if word == 0 {
                at += width as usize;
                continue;
            }
            let first_one = at + (width - 1 - word.ilog2()) as usize;
            let zeros = first_one - self.pos;
            if zeros + zeros + 1 > self.remaining() {
                return Err(Error::refused("truncated gamma integer"));
            }
            return Ok((first_one, zeros + 1));
        }
    }

    /// `g(v)` as a natural of any size.
    ///
    /// # Errors
    ///
    /// Refuses a code cut off by the end of the stream.
    pub fn gamma_natural(&mut self) -> Result<Natural> {
        let (start, width) = self.gamma_span()?;
        self.pos = start + width;
        if width <= 64 {
            return Ok(Natural::from(
                self.bits_at(start, u32::try_from(width).unwrap_or(64)) - 1,
            ));
        }
        Ok(self
            .natural_at(start, width)
            .minus_one()
            .unwrap_or_default())
    }

    /// `g(v)` that must fit a `u64`.
    ///
    /// # Errors
    ///
    /// Refuses a cut code; declines (as unsupported) a value past 2^64 - 1.
    pub fn gamma(&mut self) -> Result<u64> {
        let (start, width) = self.gamma_span()?;
        self.pos = start + width;
        if width <= 64 {
            return Ok(self.bits_at(start, u32::try_from(width).unwrap_or(64)) - 1);
        }
        self.natural_at(start, width)
            .minus_one()
            .and_then(|v| v.to_u64())
            .ok_or_else(|| Error::unsupported("a gamma integer past 2^64 - 1"))
    }

    /// The natural whose binary digits are the `width` bits at `start`.
    fn natural_at(&self, start: usize, width: usize) -> Natural {
        let mut bytes = Vec::with_capacity(width.div_ceil(8));
        let head = width % 8;
        let mut at = start;
        if head > 0 {
            bytes.push(
                u8::try_from(self.bits_at(at, u32::try_from(head).unwrap_or(0))).unwrap_or(0),
            );
            at += head;
        }
        while at < start + width {
            bytes.push(u8::try_from(self.bits_at(at, 8)).unwrap_or(0));
            at += 8;
        }
        Natural::from_be_bytes(&bytes)
    }

    /// A fixed field of `width` bits that must fit a `u64`; the value saturates past it,
    /// which is what an index or an offset needs (anything that large is out of range).
    ///
    /// # Errors
    ///
    /// Refuses a field cut off by the end of the stream.
    pub fn fixed(&mut self, width: u64) -> Result<u64> {
        if width == 0 {
            return Ok(0);
        }
        let width =
            usize::try_from(width).map_err(|_| Error::refused("truncated fixed-width field"))?;
        let span = self.take(width, "fixed-width field")?;
        if width <= 64 {
            return Ok(span.bits_at(span.pos, u32::try_from(width).unwrap_or(64)));
        }
        let value = span.natural_at(span.pos, width);
        Ok(value.to_u64_saturating())
    }

    /// A fixed field of `width` bits as a natural of any size.
    ///
    /// # Errors
    ///
    /// Refuses a field cut off by the end of the stream.
    pub fn fixed_natural(&mut self, width: u64) -> Result<Natural> {
        if width == 0 {
            return Ok(Natural::zero());
        }
        let width =
            usize::try_from(width).map_err(|_| Error::refused("truncated fixed-width field"))?;
        let span = self.take(width, "fixed-width field")?;
        Ok(span.natural_at(span.pos, width))
    }
}

#[cfg(test)]
mod tests {
    use super::{BitWriter, Bits, bits_required, ref_width};
    use crate::natural::Natural;
    use std::fmt::Write as _;

    fn read(text: &str) -> Bits {
        Bits::from_text(text).unwrap()
    }

    #[test]
    fn gamma_spells_the_specification_examples() {
        for (value, text) in [(0, "1"), (1, "010"), (2, "011"), (3, "00100")] {
            let mut w = BitWriter::new();
            w.gamma(value);
            assert_eq!(w.finish().to_text(), text);
            assert_eq!(read(text).reader().gamma().unwrap(), value);
        }
    }

    #[test]
    fn gamma_at_u64_max_takes_the_natural_path_and_reads_back() {
        let mut w = BitWriter::new();
        w.gamma(u64::MAX);
        let bits = w.finish();
        assert_eq!(bits.len(), 129);
        assert_eq!(bits.reader().gamma().unwrap(), u64::MAX);
        let mut past = BitWriter::new();
        past.gamma_natural(&Natural::from(u64::MAX).plus_one());
        assert!(!past.finish().reader().gamma().unwrap_err().is_refused());
    }

    #[test]
    fn a_word_boundary_is_crossed_without_a_seam() {
        // Pushes of every width, interleaved, read back exactly.
        let mut w = BitWriter::new();
        let mut expected = String::new();
        for width in 1..=64u32 {
            let value = 0xA5A5_5A5A_F00F_0FF0u64.rotate_left(width);
            w.push(value, width);
            let low = if width == 64 {
                value
            } else {
                value & ((1 << width) - 1)
            };
            let _ = write!(expected, "{low:0w$b}", w = width as usize);
        }
        let bits = w.finish();
        assert_eq!(bits.to_text(), expected);
        let mut appended = BitWriter::new();
        appended.bit(true);
        appended.append(&bits);
        assert_eq!(appended.finish().to_text(), format!("1{expected}"));
    }

    #[test]
    fn widths_follow_the_specification() {
        assert_eq!(
            (bits_required(0), bits_required(1), bits_required(4)),
            (1, 1, 3)
        );
        assert_eq!(
            (ref_width(0), ref_width(1), ref_width(2), ref_width(5)),
            (0, 0, 1, 3)
        );
    }

    #[test]
    fn text_round_trips_and_a_character_other_than_a_bit_is_beyond_the_core() {
        for text in [
            "",
            "0",
            "1",
            "0000000",
            "00000000",
            "101010101",
            "1111111111111111",
        ] {
            assert_eq!(read(text).to_text(), text);
        }
        assert!(!Bits::from_text("0102").unwrap_err().is_refused());
    }

    #[test]
    fn eight_characters_at_once_agree_with_one_at_a_time() {
        for byte in 0..=255u8 {
            let text = format!("{byte:08b}{byte:08b}1");
            assert_eq!(
                Bits::from_text(&text).unwrap(),
                Bits::from_text_slowly(text.as_bytes()).unwrap()
            );
            assert_eq!(Bits::from_text(&text).unwrap().to_text(), text);
        }
        assert!(Bits::from_text("0101010X01").is_err());
        // '2' and '3' differ from '0' and '1' only in the bit above the one read: a whole
        // chunk of eight is where the fast path would let one through.
        for odd in ["01010102", "30101010", "0101010101010112"] {
            assert!(Bits::from_text(odd).is_err(), "{odd}");
        }
    }

    #[test]
    fn bits_past_the_length_are_cleared_so_equal_streams_are_equal() {
        let cut = Bits::from_bytes(vec![0xFF, 0xFF], 11);
        assert_eq!(cut.as_bytes(), [0xFF, 0xE0]);
        assert_eq!(cut, Bits::from_text("11111111111").unwrap());
        assert_eq!(Bits::from_bytes(vec![0xAB], 0), Bits::default());
    }

    #[test]
    fn ones_finds_every_set_bit_across_words() {
        let text: String = (0..200)
            .map(|i| if i % 7 == 0 || i == 199 { '1' } else { '0' })
            .collect();
        let bits = read(&format!("01{text}"));
        let mut r = bits.reader();
        r.take(2, "lead").unwrap();
        let want: Vec<usize> = (0..200).filter(|i| i % 7 == 0 || *i == 199).collect();
        assert_eq!(r.ones(200, "cobm").unwrap(), want);
    }
}
