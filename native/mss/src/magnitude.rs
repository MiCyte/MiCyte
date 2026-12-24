//! A token as a kind and a non-negative magnitude (v3 §4), and a title as one integer.

use crate::error::{Error, Result};
use crate::natural::{Integer, Natural};

/// Kind 0: an integer, its magnitude the zigzag of the value.
pub const MAG_INT: u64 = 0;
/// Kind 1: text, its magnitude the integer of `0x01` followed by its UTF-8.
pub const MAG_TEXT: u64 = 1;
/// Kind 2: a boolean, 1 for true.
pub const MAG_BOOL: u64 = 2;

/// Put in front of a text's UTF-8 so leading zero bytes survive and `""` is not absent.
const TEXT_SENTINEL: u8 = 0x01;

/// A token a tuple carries.
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Token {
    /// An integer of any size.
    Int(Integer),
    /// Text.
    Text(String),
    /// A boolean.
    Bool(bool),
}

/// `(kind, magnitude)` of a token.
#[must_use]
pub fn encode_magnitude(token: &Token) -> (u64, Natural) {
    match token {
        Token::Bool(b) => (MAG_BOOL, Natural::from(u64::from(*b))),
        Token::Int(i) => (MAG_INT, i.zigzag()),
        Token::Text(s) => (MAG_TEXT, encode_text(s)),
    }
}

/// The token a `(kind, magnitude)` pair encodes.
///
/// # Errors
///
/// Refuses an unknown kind, a boolean other than 0 or 1, and text without its sentinel or
/// not UTF-8.
pub fn decode_magnitude(kind: &Natural, magnitude: &Natural) -> Result<Token> {
    match kind.to_u64() {
        Some(MAG_BOOL) => match magnitude.to_u64() {
            Some(0) => Ok(Token::Bool(false)),
            Some(1) => Ok(Token::Bool(true)),
            _ => Err(Error::refused(format!(
                "bool magnitude must be 0 or 1, got {magnitude}"
            ))),
        },
        Some(MAG_INT) => Ok(Token::Int(Integer::from_zigzag(magnitude))),
        Some(MAG_TEXT) => decode_text(magnitude).map(Token::Text),
        _ => Err(Error::refused(format!("unknown magnitude kind: {kind}"))),
    }
}

/// A text as one non-negative integer (never 0, which a title slot reads as absent).
#[must_use]
pub fn encode_text(text: &str) -> Natural {
    let mut bytes = Vec::with_capacity(text.len() + 1);
    bytes.push(TEXT_SENTINEL);
    bytes.extend_from_slice(text.as_bytes());
    Natural::from_be_bytes(&bytes)
}

/// The text a code encodes.
///
/// # Errors
///
/// Refuses 0, a missing sentinel and bytes that are not UTF-8.
pub fn decode_text(code: &Natural) -> Result<String> {
    let bytes = code.to_be_bytes();
    match bytes.first() {
        None => Err(Error::refused(
            "text magnitude is missing its sentinel byte",
        )),
        Some(&TEXT_SENTINEL) => String::from_utf8(bytes[1..].to_vec())
            .map_err(|e| Error::refused(format!("text magnitude is not utf-8: {e}"))),
        Some(_) => Err(Error::refused("text magnitude has a corrupt sentinel byte")),
    }
}

#[cfg(test)]
mod tests {
    use super::{Token, decode_magnitude, encode_magnitude, encode_text};
    use crate::natural::{Integer, Natural};

    #[test]
    fn the_empty_string_is_one_and_round_trips() {
        assert_eq!(encode_text(""), Natural::from(1));
        let (kind, mag) = encode_magnitude(&Token::Text(String::new()));
        assert_eq!(
            decode_magnitude(&Natural::from(kind), &mag).unwrap(),
            Token::Text(String::new())
        );
    }

    #[test]
    fn a_bool_and_an_int_of_the_same_magnitude_stay_apart() {
        let b = encode_magnitude(&Token::Bool(true));
        let i = encode_magnitude(&Token::Int(Integer::from(1)));
        assert_ne!(b, i);
    }
}
