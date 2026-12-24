//! The one error type: a stream or a datum set the core will not return a result for.

use std::fmt;

/// Why the core returned no result.
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum ErrorKind {
    /// The input breaks the format: the Python reference refuses it too.
    Refused,
    /// The input is outside what this core represents (an address segment past 2^64, a
    /// bitstream holding a character other than `0`/`1`, a JSON integer longer than Python
    /// converts, nesting deeper than [`crate::json::MAX_DEPTH`]). The reference may still
    /// answer; a binding hands such an input to it.
    Unsupported,
}

/// A refusal, with the sentence a person reads.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Error {
    /// Which of the two.
    pub kind: ErrorKind,
    /// What was wrong.
    pub message: String,
}

impl Error {
    /// The format refuses this input.
    pub fn refused(message: impl Into<String>) -> Self {
        Self {
            kind: ErrorKind::Refused,
            message: message.into(),
        }
    }

    /// The input is beyond what this core represents.
    pub fn unsupported(message: impl Into<String>) -> Self {
        Self {
            kind: ErrorKind::Unsupported,
            message: message.into(),
        }
    }

    /// Whether the format refuses it (rather than this core not representing it).
    #[must_use]
    pub fn is_refused(&self) -> bool {
        self.kind == ErrorKind::Refused
    }
}

impl fmt::Display for Error {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(&self.message)
    }
}

impl std::error::Error for Error {}

/// A result of the core.
pub type Result<T> = std::result::Result<T, Error>;
