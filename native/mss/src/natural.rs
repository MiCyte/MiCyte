//! Non-negative integers of any size, and signed ones built on them.
//!
//! A magnitude has no upper bound: a text token's magnitude is the integer of its bytes, and
//! a gamma code may carry a value far past 2^64. A [`Natural`] holds the big-endian bytes of
//! the value with no leading zero byte, so zero is the empty vector and equality is equality
//! of values.

use std::fmt;

/// A non-negative integer of any size.
#[derive(Clone, PartialEq, Eq, Hash, Default)]
pub struct Natural {
    /// Big-endian bytes, no leading zero byte; empty for zero.
    bytes: Vec<u8>,
}

impl Natural {
    /// Zero.
    #[must_use]
    pub fn zero() -> Self {
        Self { bytes: Vec::new() }
    }

    /// The natural with these big-endian bytes (leading zero bytes are dropped).
    #[must_use]
    pub fn from_be_bytes(bytes: &[u8]) -> Self {
        let start = bytes.iter().position(|&b| b != 0).unwrap_or(bytes.len());
        Self {
            bytes: bytes[start..].to_vec(),
        }
    }

    /// The value's big-endian bytes; empty for zero.
    #[must_use]
    pub fn to_be_bytes(&self) -> &[u8] {
        &self.bytes
    }

    /// Whether the value is zero.
    #[must_use]
    pub fn is_zero(&self) -> bool {
        self.bytes.is_empty()
    }

    /// The number of bits needed to write the value (0 for zero).
    #[must_use]
    pub fn bit_length(&self) -> u64 {
        match self.bytes.first() {
            None => 0,
            Some(&top) => (self.bytes.len() as u64 - 1) * 8 + u64::from(8 - top.leading_zeros()),
        }
    }

    /// Bit `i` of the value, counting from the least significant (bit 0).
    #[must_use]
    pub fn bit(&self, i: u64) -> bool {
        let byte = i / 8;
        let len = self.bytes.len() as u64;
        if byte >= len {
            return false;
        }
        let at = usize::try_from(len - 1 - byte).unwrap_or(usize::MAX);
        (self.bytes[at] >> (i % 8)) & 1 == 1
    }

    /// The value plus one.
    #[must_use]
    pub fn plus_one(&self) -> Self {
        let mut bytes = self.bytes.clone();
        for b in bytes.iter_mut().rev() {
            if *b == 0xFF {
                *b = 0;
            } else {
                *b += 1;
                return Self { bytes };
            }
        }
        bytes.insert(0, 1);
        Self { bytes }
    }

    /// The value minus one, or `None` for zero.
    #[must_use]
    pub fn minus_one(&self) -> Option<Self> {
        if self.is_zero() {
            return None;
        }
        let mut bytes = self.bytes.clone();
        for b in bytes.iter_mut().rev() {
            if *b == 0 {
                *b = 0xFF;
            } else {
                *b -= 1;
                break;
            }
        }
        Some(Self::from_be_bytes(&bytes))
    }

    /// Twice the value.
    #[must_use]
    pub fn doubled(&self) -> Self {
        let mut bytes = vec![0u8; self.bytes.len() + 1];
        let mut carry = 0u8;
        for (i, &b) in self.bytes.iter().enumerate().rev() {
            bytes[i + 1] = (b << 1) | carry;
            carry = b >> 7;
        }
        bytes[0] = carry;
        Self::from_be_bytes(&bytes)
    }

    /// Half the value, rounded down, and whether it was odd.
    #[must_use]
    pub fn halved(&self) -> (Self, bool) {
        let mut bytes = self.bytes.clone();
        let mut carry = 0u8;
        for b in &mut bytes {
            let next = *b & 1;
            *b = (*b >> 1) | (carry << 7);
            carry = next;
        }
        (Self::from_be_bytes(&bytes), carry == 1)
    }

    /// The value as a `u64`, or `None` when it does not fit.
    #[must_use]
    pub fn to_u64(&self) -> Option<u64> {
        if self.bytes.len() > 8 {
            return None;
        }
        Some(
            self.bytes
                .iter()
                .fold(0u64, |acc, &b| (acc << 8) | u64::from(b)),
        )
    }

    /// The value as a `u64`, or `u64::MAX` when it does not fit.
    #[must_use]
    pub fn to_u64_saturating(&self) -> u64 {
        self.to_u64().unwrap_or(u64::MAX)
    }

    /// The value written in decimal.
    #[must_use]
    pub fn to_decimal(&self) -> String {
        if self.is_zero() {
            return "0".to_owned();
        }
        let mut digits = Vec::new();
        let mut rest = self.bytes.clone();
        while rest.iter().any(|&b| b != 0) {
            let mut remainder = 0u32;
            for b in &mut rest {
                let current = (remainder << 8) | u32::from(*b);
                *b = u8::try_from(current / 10).unwrap_or(0);
                remainder = current % 10;
            }
            digits.push(char::from(b'0' + u8::try_from(remainder).unwrap_or(0)));
        }
        digits.iter().rev().collect()
    }

    /// The natural written in decimal as `text`, or `None` when it is not decimal digits.
    #[must_use]
    pub fn from_decimal(text: &str) -> Option<Self> {
        if text.is_empty() || !text.bytes().all(|c| c.is_ascii_digit()) {
            return None;
        }
        let mut bytes: Vec<u8> = Vec::new();
        for c in text.bytes() {
            let mut carry = u32::from(c - b'0');
            for b in bytes.iter_mut().rev() {
                let current = u32::from(*b) * 10 + carry;
                *b = (current & 0xFF) as u8;
                carry = current >> 8;
            }
            while carry > 0 {
                bytes.insert(0, (carry & 0xFF) as u8);
                carry >>= 8;
            }
        }
        Some(Self::from_be_bytes(&bytes))
    }
}

impl From<u64> for Natural {
    fn from(value: u64) -> Self {
        Self::from_be_bytes(&value.to_be_bytes())
    }
}

impl fmt::Debug for Natural {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{}", self.to_decimal())
    }
}

impl fmt::Display for Natural {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{}", self.to_decimal())
    }
}

/// A signed integer of any size: a sign and a [`Natural`] magnitude. Zero is never negative.
#[derive(Clone, PartialEq, Eq, Hash, Default, Debug)]
pub struct Integer {
    negative: bool,
    magnitude: Natural,
}

impl Integer {
    /// The integer with this sign and magnitude (a negative zero is zero).
    #[must_use]
    pub fn new(negative: bool, magnitude: Natural) -> Self {
        let negative = negative && !magnitude.is_zero();
        Self {
            negative,
            magnitude,
        }
    }

    /// Whether the integer is below zero.
    #[must_use]
    pub fn is_negative(&self) -> bool {
        self.negative
    }

    /// The absolute value.
    #[must_use]
    pub fn magnitude(&self) -> &Natural {
        &self.magnitude
    }

    /// Zigzag: `2i` when `i >= 0`, else `-2i - 1`, so every integer has a natural.
    #[must_use]
    pub fn zigzag(&self) -> Natural {
        let doubled = self.magnitude.doubled();
        if self.negative {
            doubled.minus_one().unwrap_or_default()
        } else {
            doubled
        }
    }

    /// The integer whose zigzag is `value`.
    #[must_use]
    pub fn from_zigzag(value: &Natural) -> Self {
        let (half, odd) = value.halved();
        if odd {
            Self::new(true, half.plus_one())
        } else {
            Self::new(false, half)
        }
    }

    /// The integer written in decimal, a leading `-` when negative.
    #[must_use]
    pub fn to_decimal(&self) -> String {
        if self.negative {
            format!("-{}", self.magnitude.to_decimal())
        } else {
            self.magnitude.to_decimal()
        }
    }

    /// The integer written in decimal as `text` (an optional leading `-`).
    #[must_use]
    pub fn from_decimal(text: &str) -> Option<Self> {
        match text.strip_prefix('-') {
            Some(rest) => Natural::from_decimal(rest).map(|m| Self::new(true, m)),
            None => Natural::from_decimal(text).map(|m| Self::new(false, m)),
        }
    }
}

impl From<i64> for Integer {
    fn from(value: i64) -> Self {
        Self::new(value < 0, Natural::from(value.unsigned_abs()))
    }
}

#[cfg(test)]
mod tests {
    use super::{Integer, Natural};

    #[test]
    fn decimal_round_trips_far_past_u64() {
        for text in [
            "0",
            "1",
            "255",
            "256",
            "18446744073709551616",
            "1267650600228229401496703205383",
        ] {
            assert_eq!(Natural::from_decimal(text).unwrap().to_decimal(), text);
        }
    }

    #[test]
    fn arithmetic_crosses_byte_boundaries() {
        let n = Natural::from(255);
        assert_eq!(n.plus_one(), Natural::from(256));
        assert_eq!(Natural::from(256).minus_one().unwrap(), n);
        assert_eq!(Natural::from(128).doubled(), Natural::from(256));
        assert_eq!(Natural::from(257).halved(), (Natural::from(128), true));
        assert_eq!(Natural::from(256).bit_length(), 9);
        assert!(Natural::zero().minus_one().is_none());
    }

    #[test]
    fn zigzag_is_its_own_inverse() {
        for v in [0i64, 1, -1, 2, -2, 63, -64, i64::MAX, i64::MIN] {
            let i = Integer::from(v);
            assert_eq!(Integer::from_zigzag(&i.zigzag()), i);
        }
        assert_eq!(Integer::from(-1).zigzag(), Natural::from(1));
        assert_eq!(Integer::from(1).zigzag(), Natural::from(2));
    }
}
