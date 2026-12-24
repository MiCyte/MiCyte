//! `micyte_native`: the MSS core, bound for Python.
//!
//! Each function takes and returns what the reference function of the same name in
//! `micyte.core.mss` does, in plain Python values. When the core returns no result, a
//! refusal or an input it does not represent, it raises [`Declined`] and the package asks the
//! reference, so the reference decides every case the core does not answer: its own error
//! for a refusal, its own result otherwise. `MICYTE_MSS_NATIVE=0` skips the core entirely.

use pyo3::create_exception;
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use pyo3::types::{PyBool, PyBytes, PyDict, PyFloat, PyInt, PyList, PyString, PyTuple};

use mss::json::{MAX_DEPTH, Value};
use mss::natural::{Integer, Natural};
use mss::{container, hash, v3, v4};

create_exception!(
    micyte_native,
    Declined,
    PyValueError,
    "The core returned no result: the input is refused, or beyond what the core represents. \
     The package then asks the reference, which decides."
);

fn declined(error: &mss::Error) -> PyErr {
    let kind = if error.is_refused() {
        "refused"
    } else {
        "unsupported"
    };
    Declined::new_err(format!("{kind}: {error}"))
}

fn unsupported(what: &str) -> PyErr {
    Declined::new_err(format!("unsupported: {what}"))
}

/// A Python int as a natural, refusing a negative one.
fn natural_of(value: &Bound<'_, PyAny>) -> PyResult<Natural> {
    let integer = integer_of(value)?;
    if integer.is_negative() {
        return Err(unsupported("a negative magnitude"));
    }
    Ok(integer.magnitude().clone())
}

/// A Python int of any size (a bool counts as one, as in Python).
fn integer_of(value: &Bound<'_, PyAny>) -> PyResult<Integer> {
    if let Ok(small) = value.extract::<i64>() {
        return Ok(Integer::from(small));
    }
    let int = value
        .cast::<PyInt>()
        .map_err(|_| unsupported("a value that is not an int"))?;
    let negative = int.lt(0)?;
    let magnitude = if negative {
        int.neg()?
    } else {
        int.clone().into_any()
    };
    let bits: u64 = magnitude.call_method0("bit_length")?.extract()?;
    let bytes = magnitude.call_method1("to_bytes", (bits.div_ceil(8), "big"))?;
    let bytes = bytes
        .cast::<PyBytes>()
        .map_err(|_| unsupported("int.to_bytes"))?;
    Ok(Integer::new(
        negative,
        Natural::from_be_bytes(bytes.as_bytes()),
    ))
}

fn py_natural<'py>(py: Python<'py>, value: &Natural) -> PyResult<Bound<'py, PyAny>> {
    if let Some(small) = value.to_u64() {
        return Ok(small.into_pyobject(py)?.into_any());
    }
    let int = py.get_type::<PyInt>();
    int.call_method1("from_bytes", (PyBytes::new(py, value.to_be_bytes()), "big"))
}

fn py_integer<'py>(py: Python<'py>, value: &Integer) -> PyResult<Bound<'py, PyAny>> {
    let magnitude = py_natural(py, value.magnitude())?;
    if value.is_negative() {
        magnitude.neg()
    } else {
        Ok(magnitude)
    }
}

/// A Python value as the core's value, reading the types in the order the reference does:
/// bool before int, list apart from tuple, and anything else declined.
fn value_of(value: &Bound<'_, PyAny>, depth: usize) -> PyResult<Value> {
    if depth > MAX_DEPTH {
        return Err(unsupported(
            "nesting deeper than the core reads (or a cycle)",
        ));
    }
    if value.is_none() {
        return Ok(Value::Null);
    }
    if let Ok(b) = value.cast::<PyBool>() {
        return Ok(Value::Bool(b.is_true()));
    }
    if value.is_instance_of::<PyInt>() {
        return integer_of(value).map(Value::Int);
    }
    if let Ok(s) = value.cast::<PyString>() {
        let text = s
            .to_str()
            .map_err(|_| unsupported("a string that is not valid UTF-8"))?;
        return Ok(Value::Str(text.to_owned()));
    }
    if value.is_instance_of::<PyFloat>() {
        return Ok(Value::Float(value.extract::<f64>()?));
    }
    if let Ok(list) = value.cast::<PyList>() {
        return list
            .iter()
            .map(|item| value_of(&item, depth + 1))
            .collect::<PyResult<_>>()
            .map(Value::List);
    }
    if let Ok(tuple) = value.cast::<PyTuple>() {
        return tuple
            .iter()
            .map(|item| value_of(&item, depth + 1))
            .collect::<PyResult<_>>()
            .map(Value::Tuple);
    }
    if let Ok(dict) = value.cast::<PyDict>() {
        let mut pairs = Vec::with_capacity(dict.len());
        for (key, item) in dict.iter() {
            let key = key
                .cast::<PyString>()
                .map_err(|_| unsupported("an object key that is not a string"))?;
            let key = key
                .to_str()
                .map_err(|_| unsupported("a key that is not valid UTF-8"))?;
            pairs.push((key.to_owned(), value_of(&item, depth + 1)?));
        }
        return Ok(Value::Object(pairs));
    }
    Err(unsupported(
        "a value of a type canonical JSON does not write",
    ))
}

fn py_value<'py>(py: Python<'py>, value: &Value) -> PyResult<Bound<'py, PyAny>> {
    Ok(match value {
        Value::Null => py.None().into_bound(py),
        Value::Bool(b) => PyBool::new(py, *b).to_owned().into_any(),
        Value::Int(i) => py_integer(py, i)?,
        Value::Float(f) => PyFloat::new(py, *f).into_any(),
        Value::Str(s) => PyString::new(py, s).into_any(),
        Value::List(items) | Value::Tuple(items) => {
            let out = PyList::empty(py);
            for item in items {
                out.append(py_value(py, item)?)?;
            }
            out.into_any()
        }
        Value::Object(pairs) => {
            let out = PyDict::new(py);
            for (key, item) in pairs {
                out.set_item(key, py_value(py, item)?)?;
            }
            out.into_any()
        }
    })
}

/// The `(datum_address, raw)` pairs a caller hands in, as the core's rows.
fn rows_of(rows: &Bound<'_, PyAny>) -> PyResult<Vec<v4::Row>> {
    let mut pairs = Vec::new();
    for pair in rows.try_iter()? {
        let pair = pair?;
        let (address, raw): (Bound<'_, PyAny>, Bound<'_, PyAny>) = pair
            .extract()
            .map_err(|_| unsupported("a row that is not an (address, raw) pair"))?;
        let address = address
            .cast::<PyString>()
            .map_err(|_| unsupported("an address that is not a string"))?;
        let address = address
            .to_str()
            .map_err(|_| unsupported("an address that is not valid UTF-8"))?;
        pairs.push((address.to_owned(), value_of(&raw, 0)?));
    }
    Ok(pairs)
}

/// The core's rows as the list of `(datum_address, raw)` tuples the reference returns.
fn py_rows<'py>(py: Python<'py>, rows: &[v4::Row]) -> PyResult<Bound<'py, PyList>> {
    let out = PyList::empty(py);
    for (address, raw) in rows {
        out.append(PyTuple::new(
            py,
            [PyString::new(py, address).into_any(), py_value(py, raw)?],
        )?)?;
    }
    Ok(out)
}

/// `encode_rows(rows) -> str`: the v4 bitstream of `(datum_address, raw)` pairs.
#[pyfunction]
fn encode_rows(rows: &Bound<'_, PyAny>) -> PyResult<String> {
    v4::encode_rows(&rows_of(rows)?).map_err(|e| declined(&e))
}

/// `decode_rows(bitstream) -> list[tuple[str, Any]]`.
#[pyfunction]
fn decode_rows<'py>(py: Python<'py>, bitstream: &str) -> PyResult<Bound<'py, PyList>> {
    py_rows(py, &v4::decode_rows(bitstream).map_err(|e| declined(&e))?)
}

/// `encode_rows_packed(rows) -> (bytes, bit_count, hash)`: what a store keeps of the rows —
/// the packed bytes behind their sentinel, the stream's length in bits, and its hash. The
/// stream is never spelled whole as text; the hash spells it a chunk at a time, because the
/// format defines the hash over the characters.
#[pyfunction]
fn encode_rows_packed<'py>(
    py: Python<'py>,
    rows: &Bound<'py, PyAny>,
) -> PyResult<(Bound<'py, PyBytes>, usize, String)> {
    let bits = v4::encode_rows_bits(&rows_of(rows)?).map_err(|e| declined(&e))?;
    Ok((
        PyBytes::new(py, &container::packed(&bits)),
        bits.len(),
        hash::of_bits(v4::POLICY, &bits),
    ))
}

/// `decode_rows_packed(packed) -> list[tuple[str, Any]]`: the rows of packed bytes.
#[pyfunction]
fn decode_rows_packed<'py>(py: Python<'py>, packed: &[u8]) -> PyResult<Bound<'py, PyList>> {
    let bits = container::unpacked(packed).map_err(|e| declined(&e))?;
    py_rows(py, &v4::decode_rows_bits(&bits).map_err(|e| declined(&e))?)
}

/// `packed_hash(packed) -> str`: the v4 hash of the stream packed bytes hold.
#[pyfunction]
fn packed_hash(packed: &[u8]) -> PyResult<String> {
    let bits = container::unpacked(packed).map_err(|e| declined(&e))?;
    Ok(hash::of_bits(v4::POLICY, &bits))
}

type DatumTuple<'py> = (
    u64,
    u64,
    u64,
    Vec<String>,
    Vec<(String, Bound<'py, PyAny>, Bound<'py, PyAny>)>,
    Option<String>,
);

/// `encode_document(datums) -> str`, each datum given as `(layer, value_group, iteration,
/// refs, tuples, title)` with `tuples` as `(ref, kind, magnitude)`.
#[pyfunction]
fn encode_document(datums: Vec<DatumTuple<'_>>) -> PyResult<String> {
    let mut set = Vec::with_capacity(datums.len());
    for (layer, value_group, iteration, refs, tuples, title) in datums {
        let tuples = tuples
            .into_iter()
            .map(|(reference, kind, magnitude)| {
                Ok(v3::Tuple {
                    reference,
                    kind: natural_of(&kind)?,
                    magnitude: natural_of(&magnitude)?,
                })
            })
            .collect::<PyResult<_>>()?;
        set.push(v3::Datum {
            layer,
            value_group,
            iteration,
            refs,
            tuples,
            title,
        });
    }
    v3::encode_document(&set).map_err(|e| declined(&e))
}

/// `decode_document(bitstream) -> list[tuple]`, each datum as `encode_document` takes it.
#[pyfunction]
fn decode_document<'py>(py: Python<'py>, bitstream: &str) -> PyResult<Bound<'py, PyList>> {
    let datums = v3::decode_document(bitstream).map_err(|e| declined(&e))?;
    let out = PyList::empty(py);
    for d in &datums {
        let tuples = PyList::empty(py);
        for t in &d.tuples {
            let triple = [
                PyString::new(py, &t.reference).into_any(),
                py_natural(py, &t.kind)?,
                py_natural(py, &t.magnitude)?,
            ];
            tuples.append(PyTuple::new(py, triple)?)?;
        }
        let title = match &d.title {
            Some(text) => PyString::new(py, text).into_any(),
            None => py.None().into_bound(py),
        };
        let row = [
            d.layer.into_pyobject(py)?.into_any(),
            d.value_group.into_pyobject(py)?.into_any(),
            d.iteration.into_pyobject(py)?.into_any(),
            PyList::new(py, &d.refs)?.into_any(),
            tuples.into_any(),
            title,
        ];
        out.append(PyTuple::new(py, row)?)?;
    }
    Ok(out)
}

/// `hash_of(policy, bitstream) -> str`: `sha256:` over the policy, a colon and the bits.
#[pyfunction]
fn hash_of(policy: &str, bitstream: &str) -> String {
    hash::of(policy, bitstream)
}

/// `pack_bits(bitstream) -> bytes`: the packed form a store keeps.
#[pyfunction]
fn pack_bits<'py>(py: Python<'py>, bitstream: &str) -> PyResult<Bound<'py, PyBytes>> {
    let packed = container::pack_bits(bitstream).map_err(|e| declined(&e))?;
    Ok(PyBytes::new(py, &packed))
}

/// `unpack_bits(packed) -> str`.
#[pyfunction]
fn unpack_bits(packed: &[u8]) -> PyResult<String> {
    container::unpack_bits(packed).map_err(|e| declined(&e))
}

/// The module: its version, the format line it implements, and the functions.
#[pymodule]
fn micyte_native(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add("__version__", env!("CARGO_PKG_VERSION"))?;
    // The git tree of `native/` this build was made from, given by whoever built it; empty
    // for a build that did not say. The version names a release and does not move with each
    // commit, so a host that installs builds beside a checkout compares this instead.
    m.add("SOURCE", option_env!("MICYTE_NATIVE_SOURCE").unwrap_or(""))?;
    m.add("FORMAT_VERSION", mss::FORMAT_VERSION)?;
    m.add("Declined", m.py().get_type::<Declined>())?;
    m.add_function(wrap_pyfunction!(encode_rows, m)?)?;
    m.add_function(wrap_pyfunction!(decode_rows, m)?)?;
    m.add_function(wrap_pyfunction!(encode_document, m)?)?;
    m.add_function(wrap_pyfunction!(decode_document, m)?)?;
    m.add_function(wrap_pyfunction!(hash_of, m)?)?;
    m.add_function(wrap_pyfunction!(pack_bits, m)?)?;
    m.add_function(wrap_pyfunction!(unpack_bits, m)?)?;
    m.add_function(wrap_pyfunction!(encode_rows_packed, m)?)?;
    m.add_function(wrap_pyfunction!(decode_rows_packed, m)?)?;
    m.add_function(wrap_pyfunction!(packed_hash, m)?)?;
    Ok(())
}
