/* mss.js — the JavaScript reference decoder for MSS (Mycelium Schema Standardisation).
 *
 * The second implementation of the MSS v3 document wire ("mos.mss_binary_v3"), beside the
 * Python reference `micyte.core.mss.document_codec.decode_document`. The format is written
 * down in docs/standards/mss/v3-document-wire.md, and THIS FILE IS HELD TO
 * docs/standards/mss/vectors/v3-document.json: a test runs it under node over every vector
 * and every refusal there, so the two implementations cannot drift apart unnoticed.
 *
 * What it decodes: the raw datum graph — addresses (DERIVED from the per-layer,
 * per-value-group and per-iteration counts, never stored), downward references, the
 * (reference, kind, magnitude) tuples, and the title slot. Every magnitude is paired with a
 * KIND discriminator (int, text, bool), so the original token is recovered exactly.
 *
 * Container framing ("MYC1"):
 *   bytes[0:4]  = "MYC1"
 *   bytes[4:8]  = uint32 big-endian bit-length N
 *   bytes[8:]   = the bitstream packed MSB-first, the final byte right-zero-padded
 *
 * It also reads the `.mss` envelope ("MSSF"; micyte.core.mss.envelope).
 *
 * Magnitudes may exceed 2^53 (text is carried as a big-endian byte integer), so tuple
 * magnitudes and titles are BigInt; structural integers are Numbers.
 *
 * No dependencies. Attaches globalThis.MSS (and module.exports under CommonJS).
 * micyte.com serves a copy of this file as js/mss.js, with one header line naming it.
 */
(function (root) {
  "use strict";

  function MssError(message) {
    var e = new Error(message);
    e.name = "MssError";
    return e;
  }

  /* ---- bit primitives (mirror document_codec) ---- */

  // Bits needed to hold values 0..maxValue (>=1; 0 needs 1 bit).
  function bitsRequired(maxValue) {
    if (maxValue <= 0) return 1;
    return maxValue.toString(2).length;
  }

  // Bits to index into a layer's active set (0 when <=1 candidate).
  function refWidth(activeCount) {
    return activeCount > 1 ? bitsRequired(activeCount - 1) : 0;
  }

  // Elias-gamma decode -> [Number, nextCursor]. Reads (k-1) leading zeros then k bits.
  function gDecode(bits, cursor) {
    var zeros = 0;
    var i = cursor;
    var n = bits.length;
    while (i < n && bits.charCodeAt(i) === 48 /* "0" */) {
      zeros += 1;
      i += 1;
    }
    var width = zeros + 1;
    if (i + width > n) throw MssError("truncated gamma integer");
    var value = parseInt(bits.substr(i, width), 2) - 1;
    return [value, i + width];
  }

  // Same, but the payload is returned as BigInt (for arbitrarily large magnitudes).
  function gDecodeBig(bits, cursor) {
    var zeros = 0;
    var i = cursor;
    var n = bits.length;
    while (i < n && bits.charCodeAt(i) === 48) {
      zeros += 1;
      i += 1;
    }
    var width = zeros + 1;
    if (i + width > n) throw MssError("truncated gamma integer");
    var value = BigInt("0b" + bits.substr(i, width)) - 1n;
    return [value, i + width];
  }

  function fixedDecode(bits, cursor, width) {
    if (width === 0) return [0, cursor];
    if (cursor + width > bits.length) throw MssError("truncated fixed-width field");
    return [parseInt(bits.substr(cursor, width), 2), cursor + width];
  }

  function gDecodeList(bits, cursor, count) {
    var out = [];
    var v;
    for (var k = 0; k < count; k += 1) {
      v = gDecode(bits, cursor);
      out.push(v[0]);
      cursor = v[1];
    }
    return [out, cursor];
  }

  /* ---- magnitudes (mirror micyte.core.mss.magnitude) ---- */

  // Wire constants. Appending is safe; renumbering is a format break.
  var MAG_INT = 0;
  var MAG_TEXT = 1;
  var MAG_BOOL = 2;

  // A text magnitude is int.from_bytes(b"\x01" + utf8, "big"). The 0x01 sentinel
  // is load-bearing: without it a leading zero byte would be lost to big-endian
  // normalization and "" would be indistinguishable from absent.
  function textFromMagnitude(big) {
    if (typeof big !== "bigint") big = BigInt(big);
    if (big <= 0n) throw MssError("text magnitude is missing its sentinel byte");
    var hex = big.toString(16);
    if (hex.length % 2) hex = "0" + hex;
    var bytes = new Uint8Array(hex.length / 2);
    for (var i = 0; i < bytes.length; i += 1) bytes[i] = parseInt(hex.substr(i * 2, 2), 16);
    if (bytes[0] !== 1) throw MssError("text magnitude has a corrupt sentinel byte");
    return new TextDecoder("utf-8", { fatal: true }).decode(bytes.subarray(1));
  }

  // Zigzag, so negative integers survive a gamma code (which needs value >= 0).
  function zigzagDecode(big) {
    if (typeof big !== "bigint") big = BigInt(big);
    if (big < 0n) throw MssError("zigzag magnitude cannot be negative");
    return big % 2n === 0n ? big / 2n : -((big + 1n) / 2n);
  }

  // (kind, magnitude) -> the original raw-row token. Inverse of
  // micyte.core.mss.magnitude.encode_magnitude.
  function decodeMagnitude(kind, magnitude) {
    if (kind === MAG_BOOL) {
      if (magnitude !== 0n && magnitude !== 1n) throw MssError("bool magnitude must be 0 or 1");
      return magnitude === 1n;
    }
    if (kind === MAG_INT) return zigzagDecode(magnitude);
    if (kind === MAG_TEXT) return textFromMagnitude(magnitude);
    throw MssError("unknown magnitude kind: " + kind);
  }

  // A decoded datum's tuples as [ref, token] pairs — the "usable form" step a
  // consumer runs after decoding, so it never has to guess what a magnitude meant.
  // Accepts both tuple sources: a BITSTREAM record (magnitude already a BigInt)
  // and a .mss JSON payload (magnitude a hex STRING, because a JSON number would
  // silently round any text magnitude past 2^53 into a lossy float).
  function toMagnitude(value) {
    if (typeof value === "bigint") return value;
    if (typeof value === "string") return BigInt("0x" + value);
    throw MssError("magnitude must be a BigInt or a hex string, got " + typeof value);
  }

  function datumTokens(record) {
    return record.tuples.map(function (t) { return [t[0], decodeMagnitude(t[1], toMagnitude(t[2]))]; });
  }

  /* ---- container ---- */

  function toU8(buf) {
    // ArrayBuffer.isView + the TypedArray constructor's internal-slot checks are
    // cross-realm safe, unlike `instanceof` (which fails on a buffer from another realm).
    if (ArrayBuffer.isView(buf)) return new Uint8Array(buf.buffer, buf.byteOffset, buf.byteLength);
    try { return new Uint8Array(buf); } catch (e) { throw MssError("expected ArrayBuffer or Uint8Array"); }
  }

  // Unpack a "MYC1" container -> the exact N-bit bitstream string.
  function unpackContainer(buf) {
    var u8 = toU8(buf);
    if (u8.length < 8 || u8[0] !== 77 || u8[1] !== 89 || u8[2] !== 67 || u8[3] !== 49) {
      throw MssError("not an MYC1 MSS container");
    }
    var n = ((u8[4] << 24) | (u8[5] << 16) | (u8[6] << 8) | u8[7]) >>> 0;
    var parts = [];
    for (var i = 8; i < u8.length; i += 1) {
      parts.push(("0000000" + u8[i].toString(2)).slice(-8));
    }
    var bits = parts.join("");
    if (bits.length < n) throw MssError("container shorter than its declared bit length");
    return bits.slice(0, n);
  }

  /* ---- document decode (mirror decode_document) ---- */

  function decodeBitstream(bitstream) {
    var cursor = 0;
    var r = gDecode(bitstream, cursor);
    var layerCount = r[0];
    cursor = r[1];

    r = gDecodeList(bitstream, cursor, layerCount);
    var vgCountPerLayer = r[0];
    cursor = r[1];

    var totalGroups = 0;
    for (var l = 0; l < vgCountPerLayer.length; l += 1) totalGroups += vgCountPerLayer[l];

    r = gDecodeList(bitstream, cursor, totalGroups);
    var vgValue = r[0];
    cursor = r[1];
    r = gDecodeList(bitstream, cursor, totalGroups);
    var iterCount = r[0];
    cursor = r[1];

    // Reconstruct canonical addresses (layer-major) + datums-per-layer.
    var specs = []; // [layer, groupNumber, iteration]
    var datumsPerLayer = [];
    for (var q = 0; q < layerCount; q += 1) datumsPerLayer.push(0);
    var gi = 0;
    for (var layer = 0; layer < layerCount; layer += 1) {
      for (var g = 0; g < vgCountPerLayer[layer]; g += 1) {
        var groupNumber = vgValue[gi];
        var count = iterCount[gi];
        gi += 1;
        for (var it = 1; it <= count; it += 1) {
          specs.push([layer, groupNumber, it]);
          datumsPerLayer[layer] += 1;
        }
      }
    }

    var layerStartIndex = [];
    var idx = 0;
    for (var ly = 0; ly < layerCount; ly += 1) {
      layerStartIndex.push(idx);
      idx += datumsPerLayer[ly];
    }
    var specAddress = [];
    for (var s = 0; s < specs.length; s += 1) {
      specAddress.push(specs[s][0] + "-" + specs[s][1] + "-" + specs[s][2]);
    }

    // COBM per layer (layer 0 has none) -> active-set membership over prior datums.
    var activeSetPerLayer = { 0: [] };
    for (var lc = 1; lc < layerCount; lc += 1) {
      var width = layerStartIndex[lc];
      var cobm = bitstream.substr(cursor, width);
      if (cobm.length !== width) throw MssError("truncated COBM");
      cursor += width;
      var active = [];
      for (var a = 0; a < width; a += 1) {
        if (cobm.charCodeAt(a) === 49 /* "1" */) active.push(specAddress[a]);
      }
      activeSetPerLayer[lc] = active;
    }

    // Stop-index table.
    r = gDecode(bitstream, cursor);
    var stopWidth = r[0];
    cursor = r[1];
    r = gDecode(bitstream, cursor);
    var stopCount = r[0];
    cursor = r[1];
    var stops = [];
    for (var sc = 0; sc < stopCount; sc += 1) {
      r = fixedDecode(bitstream, cursor, stopWidth);
      stops.push(r[0]);
      cursor = r[1];
    }
    var valueStream = bitstream.slice(cursor);

    // An EMPTY document has no objects and no stops; slicing "" would give one empty blob
    // against zero datums. (The Python reference refused its own empty output the same way
    // until 2026-09-23; the vector "empty" holds the two to the same answer.)
    if (specs.length === 0) {
      if (valueStream.length) throw MssError("an empty document carries a non-empty value stream");
      return [];
    }

    // Slice into per-datum blobs.
    var blobs = [];
    var start = 0;
    for (var st = 0; st < stops.length; st += 1) {
      blobs.push(valueStream.slice(start, stops[st]));
      start = stops[st];
    }
    blobs.push(valueStream.slice(start));
    if (blobs.length !== specs.length) {
      throw MssError("stop table yields " + blobs.length + " objects but metadata expects " + specs.length);
    }

    // Parse each blob: [is_refs_only:1][arity:g][body].
    var datums = [];
    for (var d = 0; d < specs.length; d += 1) {
      var sp = specs[d];
      var blob = blobs[d];
      var act = activeSetPerLayer[sp[0]] || [];
      var rw = refWidth(act.length);
      if (!blob.length) throw MssError("empty object blob for " + specAddress[d]);
      var isRefsOnly = blob.charCodeAt(0) === 49;
      var bc = 1;
      var ar = gDecode(blob, bc);
      var arity = ar[0];
      bc = ar[1];
      var record = { address: specAddress[d], layer: sp[0], refs: [], tuples: [] };
      var ridx;
      var fx;
      if (isRefsOnly) {
        for (var ri = 0; ri < arity; ri += 1) {
          fx = fixedDecode(blob, bc, rw);
          ridx = fx[0];
          bc = fx[1];
          record.refs.push(act[ridx]);
        }
      } else {
        for (var ti = 0; ti < arity; ti += 1) {
          fx = fixedDecode(blob, bc, rw);
          ridx = fx[0];
          bc = fx[1];
          // v3: every magnitude is preceded by a KIND discriminator, so the
          // original token is recoverable rather than merely comparable.
          var kd = gDecode(blob, bc);
          bc = kd[1];
          var mg = gDecodeBig(blob, bc);
          bc = mg[1];
          // [ref, kind, magnitude] — the same field order as the Python
          // MssTuple, so the bitstream record and the .mss JSON payload never
          // disagree about which slot is which.
          record.tuples.push([act[ridx], kd[0], mg[0]]);
        }
      }
      // v3: the title slot (raw[1]). 0 means the row had none; v2 never
      // encoded it at all.
      var tt = gDecodeBig(blob, bc);
      bc = tt[1];
      record.title = tt[0] === 0n ? null : textFromMagnitude(tt[0]);
      datums.push(record);
    }
    return datums;
  }

  /* ---- the .mss envelope (mirror micyte.core.mss.envelope) ---- */

  // One container for every datum artifact that leaves an instance. The kind
  // and format version live in the HEADER, so a decoder never has to guess what
  // it is holding — which is why this magic is not "MYC1": a framed artifact and
  // a bare MSS bitstream must not be confusable.
  //
  //   bytes[0:4]   = "MSSF"
  //   bytes[4:8]   = uint32 BE format version
  //   bytes[8:12]  = uint32 BE payload kind
  //   bytes[12:16] = uint32 BE compressed body length
  //   bytes[16:]   = gzip(canonical JSON)
  var MSS_FORMAT_VERSION = 1;
  var KIND_DOCUMENT_SET = 1;
  var KIND_HYPHAE = 2;
  var KIND_NAMES = { 1: "document_set", 2: "hyphae" };
  var ENVELOPE_HEADER_SIZE = 16;

  // A .mss is fetched from another party, so a small blob must not be allowed to
  // expand without bound. The ratio is only observable WHILE decompressing.
  var MAX_DECOMPRESSED_BYTES = 64 * 1024 * 1024;

  function u32(u8, at) {
    return ((u8[at] << 24) | (u8[at + 1] << 16) | (u8[at + 2] << 8) | u8[at + 3]) >>> 0;
  }

  // The declared payload kind, without inflating anything — lets a caller
  // dispatch before committing to the cost of decoding.
  function peekKind(buf) {
    var u8 = toU8(buf);
    if (u8.length < ENVELOPE_HEADER_SIZE ||
        u8[0] !== 77 || u8[1] !== 83 || u8[2] !== 83 || u8[3] !== 70) {
      throw MssError("not a .mss container (bad magic)");
    }
    return u32(u8, 8);
  }

  // Decode a .mss -> Promise<{ kind, kindName, payload }>. Async because gunzip
  // is streaming; that is also what makes the size ceiling enforceable.
  function decodeEnvelope(buf, options) {
    var opts = options || {};
    var limit = opts.maxDecompressedBytes || MAX_DECOMPRESSED_BYTES;
    var u8;
    var kind;
    try {
      u8 = toU8(buf);
      kind = peekKind(u8);
      var version = u32(u8, 4);
      var length = u32(u8, 12);
      if (version !== MSS_FORMAT_VERSION) {
        throw MssError("unsupported .mss format version: " + version);
      }
      if (!KIND_NAMES[kind]) throw MssError("unknown .mss payload kind: " + kind);
      if (opts.expectKind !== undefined && opts.expectKind !== null && kind !== opts.expectKind) {
        throw MssError("expected a " + KIND_NAMES[opts.expectKind] + " .mss but this is " + KIND_NAMES[kind]);
      }
      if (u8.length - ENVELOPE_HEADER_SIZE !== length) {
        throw MssError(".mss payload length mismatch: header=" + length +
                       " actual=" + (u8.length - ENVELOPE_HEADER_SIZE));
      }
    } catch (e) {
      return Promise.reject(e);
    }

    if (typeof DecompressionStream === "undefined") {
      return Promise.reject(MssError("gzip decompression unavailable in this runtime"));
    }
    var body = u8.subarray(ENVELOPE_HEADER_SIZE);
    var stream = new Blob([body]).stream().pipeThrough(new DecompressionStream("gzip"));
    var reader = stream.getReader();
    var chunks = [];
    var total = 0;

    function pump() {
      return reader.read().then(function (step) {
        if (step.done) return chunks;
        total += step.value.length;
        if (total > limit) {
          reader.cancel();
          throw MssError(".mss payload expands past the " + limit +
                         "-byte ceiling (refusing to decompress further)");
        }
        chunks.push(step.value);
        return pump();
      });
    }

    return pump().then(function (parts) {
      var joined = new Uint8Array(total);
      var at = 0;
      for (var i = 0; i < parts.length; i += 1) { joined.set(parts[i], at); at += parts[i].length; }
      var text = new TextDecoder("utf-8", { fatal: true }).decode(joined);
      var payload;
      try {
        payload = JSON.parse(text);
      } catch (e) {
        throw MssError(".mss payload is not JSON: " + e.message);
      }
      if (!payload || typeof payload !== "object" || Array.isArray(payload)) {
        throw MssError(".mss payload is not an object");
      }
      return { kind: kind, kindName: KIND_NAMES[kind], payload: payload };
    });
  }

  // Decode a container (ArrayBuffer/Uint8Array) straight to the datum graph.
  function decode(buf) {
    return decodeBitstream(unpackContainer(buf));
  }

  // SHA-256 hex of the raw container bytes (integrity), via WebCrypto. Async.
  function sha256Hex(buf) {
    var u8 = toU8(buf);
    var subtle = root.crypto && root.crypto.subtle;
    if (!subtle) return Promise.reject(MssError("WebCrypto unavailable"));
    return subtle.digest("SHA-256", u8).then(function (digest) {
      var bytes = new Uint8Array(digest);
      var hex = "";
      for (var i = 0; i < bytes.length; i += 1) hex += ("0" + bytes[i].toString(16)).slice(-2);
      return hex;
    });
  }

  var MSS = {
    decode: decode,
    decodeBitstream: decodeBitstream,
    unpackContainer: unpackContainer,
    sha256Hex: sha256Hex,
    bitsRequired: bitsRequired,
    refWidth: refWidth,
    // magnitudes (v3)
    MAG_INT: MAG_INT,
    MAG_TEXT: MAG_TEXT,
    MAG_BOOL: MAG_BOOL,
    decodeMagnitude: decodeMagnitude,
    toMagnitude: toMagnitude,
    datumTokens: datumTokens,
    // the .mss envelope
    MSS_MAGIC: "MSSF",
    KIND_DOCUMENT_SET: KIND_DOCUMENT_SET,
    KIND_HYPHAE: KIND_HYPHAE,
    KIND_NAMES: KIND_NAMES,
    peekKind: peekKind,
    decodeEnvelope: decodeEnvelope,
  };

  root.MSS = MSS;
  if (typeof module !== "undefined" && module.exports) module.exports = MSS;
})(typeof globalThis !== "undefined" ? globalThis : this);
