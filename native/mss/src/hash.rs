//! The identity of a bitstream: `sha256:` and the hex SHA-256 of the policy, a colon and the
//! bitstream's characters (v3 §6, v4 §7).

use sha2::{Digest, Sha256};
use std::fmt::Write as _;

use crate::bits::Bits;

/// The hash of `bits` under `policy` (`mos.mss_binary_v3` or `mos.mss_binary_v4`).
#[must_use]
pub fn of(policy: &str, bits: &str) -> String {
    let mut digest = Sha256::new();
    digest.update(policy.as_bytes());
    digest.update(b":");
    digest.update(bits.as_bytes());
    hex(&digest.finalize())
}

/// The hash of a packed stream: its text is spelled a chunk at a time, never whole.
#[must_use]
pub fn of_bits(policy: &str, bits: &Bits) -> String {
    let mut digest = Sha256::new();
    digest.update(policy.as_bytes());
    digest.update(b":");
    bits.spell_chunks(1 << 16, |chunk| digest.update(chunk));
    hex(&digest.finalize())
}

fn hex(digest: &[u8]) -> String {
    let mut out = String::with_capacity(71);
    out.push_str("sha256:");
    for byte in digest {
        let _ = write!(out, "{byte:02x}");
    }
    out
}

#[cfg(test)]
mod tests {
    use super::{of, of_bits};
    use crate::bits::Bits;

    /// A stored document reaches 52.7 million bits, so the hash crosses many 65,536-bit
    /// chunks; a stream whose length is not a multiple of 8 ends inside a byte.
    #[test]
    fn the_packed_hash_is_the_text_hash_across_chunks() {
        let mut state: u64 = 0x2545_F491_4F6C_DD1D;
        for len in [0usize, 1, 7, 65_535, 65_536, 65_537, 3 * 65_536 + 5] {
            let text: String = (0..len)
                .map(|_| {
                    state ^= state << 13;
                    state ^= state >> 7;
                    state ^= state << 17;
                    if state & 1 == 1 { '1' } else { '0' }
                })
                .collect();
            let bits = Bits::from_text(&text).unwrap();
            for policy in ["mos.mss_binary_v4", "mos.mss_binary_v3"] {
                assert_eq!(
                    of_bits(policy, &bits),
                    of(policy, &text),
                    "{policy}, {len} bits"
                );
            }
        }
    }
}
