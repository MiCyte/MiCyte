//! The two byte forms of a bitstream: the packed form a store keeps (v4 §6) and the MYC1
//! container (v3 §7).

use crate::bits::{BitWriter, Bits};
use crate::error::{Error, Result};

/// The bitstream with a `1` put in front, read as a big-endian integer, in `ceil((N + 1) / 8)`
/// bytes. The leading `1` keeps the bit count exact.
///
/// # Errors
///
/// Declines (as unsupported) a character other than `0` or `1`.
pub fn pack_bits(bits: &str) -> Result<Vec<u8>> {
    Ok(packed(&Bits::from_text(bits)?))
}

/// [`pack_bits`] of a packed stream.
#[must_use]
pub fn packed(bits: &Bits) -> Vec<u8> {
    let mut w = BitWriter::new();
    // Enough leading zeros that the sentinel and the bits end on a byte boundary.
    let total = bits.len() + 1;
    for _ in 0..(total.div_ceil(8) * 8 - total) {
        w.bit(false);
    }
    w.bit(true);
    w.append(bits);
    w.finish().as_bytes().to_vec()
}

/// The bitstream packed bytes hold. Leading zero bytes are ignored, as an integer's are;
/// bytes whose value is 0 have no sentinel.
///
/// # Errors
///
/// Refuses bytes whose value is 0.
pub fn unpack_bits(packed: &[u8]) -> Result<String> {
    unpacked(packed).map(|bits| bits.to_text())
}

/// [`unpack_bits`], the stream kept packed.
///
/// # Errors
///
/// Refuses bytes whose value is 0.
pub fn unpacked(packed: &[u8]) -> Result<Bits> {
    let Some(first) = packed.iter().position(|&b| b != 0) else {
        return Err(Error::refused("packed bitstream is missing its sentinel"));
    };
    let body = Bits::from_bytes(packed[first..].to_vec(), (packed.len() - first) * 8);
    let mut reader = body.reader();
    // The sentinel is the first 1; everything after it is the stream.
    let skip = packed[first].leading_zeros() as usize + 1;
    reader.take(skip, "sentinel")?;
    Ok(reader.rest().to_bits())
}

const MAGIC: &[u8; 4] = b"MYC1";

/// `MYC1`, the bit length as an unsigned 32-bit big-endian integer, and the bits packed most
/// significant first, the last byte padded with zeros.
///
/// # Errors
///
/// Declines (as unsupported) a character other than `0` or `1`, and more than 2^32 - 1 bits.
pub fn container(bits: &str) -> Result<Vec<u8>> {
    let bits = Bits::from_text(bits)?;
    let n = u32::try_from(bits.len())
        .map_err(|_| Error::unsupported("a bitstream longer than MYC1 holds"))?;
    let mut out = Vec::with_capacity(8 + bits.as_bytes().len());
    out.extend_from_slice(MAGIC);
    out.extend_from_slice(&n.to_be_bytes());
    out.extend_from_slice(bits.as_bytes());
    Ok(out)
}

/// The bitstream a MYC1 container holds. Refuses a wrong magic and a body shorter than its
/// declared bit length; ignores the padding bits.
///
/// # Errors
///
/// Refuses a wrong magic and a short body.
pub fn read_container(bytes: &[u8]) -> Result<String> {
    if bytes.len() < 8 || &bytes[..4] != MAGIC {
        return Err(Error::refused("not a MYC1 container"));
    }
    let n = u32::from_be_bytes([bytes[4], bytes[5], bytes[6], bytes[7]]) as usize;
    let body = &bytes[8..];
    if body.len() * 8 < n {
        return Err(Error::refused(
            "the container is shorter than its declared bit length",
        ));
    }
    Ok(Bits::from_bytes(body.to_vec(), n).to_text())
}
