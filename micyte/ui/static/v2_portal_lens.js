/* The lens runner: every lens the shell runs, as the same declarations Python runs.
 *
 * `micyte/state_machine/lens/lenses.json` declares each lens as steps from a closed set;
 * `micyte/core/datum_ops/lens_transforms.py` is that set in Python and this file is the same
 * set in the browser, held to the same answers over the same vectors by
 * `fnd_app/tests/e2e/test_the_script_runs_the_same_lenses.py`. The declarations below are
 * generated from the JSON file (`python -m micyte.ui.lenses --write`) and the public suite
 * fails when they differ from it. A lens is never written here.
 *
 *   MyCiteLens.decode(id, stored)  -> shown
 *   MyCiteLens.encode(id, typed)   -> stored
 *   MyCiteLens.validate(id, typed) -> [] or [issue code]
 *   MyCiteLens.readsAs(id, shown)  -> "number" or "nominal"
 *   MyCiteLens.html(id, stored)    -> the display as escaped HTML; a number in .mc-number
 *
 * `text` reads strings and integers, as Python's `str()` writes them; it strips the
 * characters Python's `str.strip()` strips, which are not quite `String.prototype.trim`'s.
 */
(function () {
  "use strict";

  // BEGIN DECLARATIONS
  // Generated from micyte/state_machine/lens/lenses.json by `python -m micyte.ui.lenses --write`. Do not edit.
  var DECLARATIONS = {"schema": "micyte.lens.declarations.v1", "lenses": [
    {"lens_id": "identity", "label": "Identity", "description": "Shows the stored value unchanged.", "presents": "as_read", "always_on": true, "fallback": true, "decode": [], "encode": [], "validate": {"steps": [], "checks": []}, "bindings": {"families": [], "overlays": [], "value_kinds": ["tuple", "unknown"]}},
    {"lens_id": "trimmed_string", "label": "Trimmed text", "description": "Strips surrounding whitespace on display.", "presents": "nominal", "decode": ["text"], "encode": ["text"], "validate": {"steps": [], "checks": []}, "bindings": {"families": [], "overlays": [], "value_kinds": ["literal_text"]}},
    {"lens_id": "numeric_hyphen", "label": "Numeric hyphen", "description": "Checks a SAMRAS/HOPS node address is digit groups joined by hyphens: <a>-<b>-<c>.", "presents": "number", "decode": ["text"], "encode": ["text"], "validate": {"steps": ["text"], "checks": [{"check": "required", "issue": "numeric_hyphen_required"}, {"check": "digit_groups", "issue": "numeric_hyphen_invalid"}]}, "bindings": {"families": ["samras", "samras_babelette", "hops", "hops_babelette"], "overlays": [], "value_kinds": ["numeric_hyphen"]}},
    {"lens_id": "binary_text", "label": "Binary → ASCII", "description": "Decodes a binary title blob to nominal ASCII text.", "presents": "nominal", "decode": ["text", "bits_to_ascii"], "encode": ["text"], "validate": {"steps": ["text"], "checks": [{"check": "required", "issue": "binary_text_required"}, {"check": "bits", "issue": "binary_text_invalid"}]}, "bindings": {"families": ["nominal_babelette", "network_babelette", "title_babelette"], "overlays": ["title_babelette", "binary_overlay"], "value_kinds": ["binary_string"]}},
    {"lens_id": "samras_title", "label": "SAMRAS title", "description": "Collapses spaces and upper-cases a title on save; a title must be ASCII.", "presents": "nominal", "decode": ["text"], "encode": ["text", "collapse_spaces", "upper"], "validate": {"steps": ["text", "collapse_spaces", "upper"], "checks": [{"check": "required", "issue": "title_required"}, {"check": "ascii", "issue": "title_must_be_ascii"}]}, "bindings": {"families": [], "overlays": [], "value_kinds": []}},
    {"lens_id": "email_address", "label": "Email address", "description": "Lowercases / normalizes an email address.", "presents": "nominal", "decode": ["text"], "encode": ["text", "lower"], "validate": {"steps": ["text", "lower"], "checks": [{"check": "required", "issue": "email_required"}, {"check": "email_shape", "issue": "email_invalid"}]}, "bindings": {"families": [], "overlays": [], "value_kinds": []}},
    {"lens_id": "secret_reference", "label": "Secret reference", "description": "Renders a vault secret reference, never the value.", "presents": "nominal", "decode": ["text", ["default", "not_configured"]], "encode": ["text"], "validate": {"steps": ["text"], "checks": [{"check": "required", "issue": "secret_reference_required"}, {"check": "excludes", "value": "password", "issue": "secret_reference_must_not_contain_secret_value"}]}, "bindings": {"families": [], "overlays": [], "value_kinds": []}},
    {"lens_id": "fiat_cents", "label": "Price (cents)", "description": "Renders a fiat magnitude as currency: 450 shows as $4.50.", "presents": "number", "decode": ["text", "cents_to_currency"], "encode": ["text", "currency_to_cents"], "validate": {"steps": ["text"], "checks": [{"check": "required", "issue": "price_required"}, {"check": "currency", "issue": "price_invalid"}]}, "bindings": {"families": ["fiat_babelette"], "overlays": ["fiat_babelette"], "value_kinds": ["fiat_cents"]}},
    {"lens_id": "color_hex", "label": "Colour", "description": "Shows a colour (three base-256 digits, 24 bits) as #rrggbb, and stores #rrggbb as its 24 bits.", "presents": "nominal", "decode": ["text", "bits_to_hex_color"], "encode": ["text", "hex_color_to_bits"], "validate": {"steps": ["text"], "checks": [{"check": "required", "issue": "color_required"}, {"check": "hex_color", "issue": "color_invalid"}]}, "bindings": {"families": ["color_babelette"], "overlays": ["color_babelette"], "value_kinds": []}},
    {"lens_id": "monogram_text", "label": "Monogram", "description": "Shows a monogram (three characters of base 256, 24 bits) as its one to three characters, and stores what is typed as its 24 bits.", "presents": "nominal", "decode": ["text", "bits_to_monogram"], "encode": ["text", "monogram_to_bits"], "validate": {"steps": ["text"], "checks": [{"check": "required", "issue": "monogram_required"}, {"check": "monogram", "issue": "monogram_invalid"}]}, "bindings": {"families": ["monogram_babelette"], "overlays": ["monogram_babelette"], "value_kinds": []}},
    {"lens_id": "label", "label": "Label words", "description": "Shows a snake_case label as words: lawn_care reads Lawn Care, HVAC stays HVAC.", "presents": "as_read", "always_on": true, "decode": ["text", "words"], "encode": [], "validate": {"steps": [], "checks": []}, "bindings": {"families": [], "overlays": [], "value_kinds": []}}
  ]};
  // END DECLARATIONS

  // Python's str.isspace() set, so `text` and `collapse_spaces` strip and split exactly
  // where Python's str.strip() and str.split() do (JS's \s adds U+FEFF and lacks U+001C-1F
  // and U+0085).
  var SPACE = "\\t\\n\\u000b\\f\\r\\u001c-\\u001f \\u0085\\u00a0\\u1680\\u2000-\\u200a" +
              "\\u2028\\u2029\\u202f\\u205f\\u3000";
  var EDGES = new RegExp("^[" + SPACE + "]+|[" + SPACE + "]+$", "g");
  var RUNS = new RegExp("[" + SPACE + "]+");
  var DIGITS = /^[0-9]+$/;
  var BITS = /^[01]+$/;
  // A colour as a person types one (`micyte/core/datum_ops/color_field.py`): #rrggbb, rrggbb or #rgb.
  var HEX_COLOR = /^#?([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$/;
  // A monogram as a person types one (`micyte/core/datum_ops/monogram_field.py`): one to
  // three printable ASCII characters, no space.
  var MONOGRAM = /^[\x21-\x7e]{1,3}$/;
  var CENTS = /^-?(0|[1-9][0-9]*)$/;
  var ASCII = /^[\x00-\x7f]*$/;
  var NUMBER = /^(-?[0-9]+(\.[0-9]+)?|[0-9]+(-[0-9]+)+)$/;
  var PRESENTS = { number: true, nominal: true, as_read: true };

  // The write path's parse_cents (micyte/core/datum_ops/fiat_datum.py): whole cents as a
  // BigInt, or null for anything that is not a price.
  function parseCents(value) {
    var token = value.replace(/,/g, "").replace(/\$/g, "").replace(/ /g, "");
    if (!token) return null;
    var negative = token.charAt(0) === "-";
    if (negative) token = token.slice(1);
    if (!token) return null;
    var dot = token.indexOf(".");
    var whole = dot < 0 ? token : token.slice(0, dot);
    var frac = "00";
    if (dot >= 0) {
      frac = token.slice(dot + 1);
      if (!DIGITS.test(frac) || frac.length > 2) return null;
      frac = (frac + "00").slice(0, 2);
    }
    if (whole && !DIGITS.test(whole)) return null;
    var cents = BigInt(whole || "0") * 100n + BigInt(frac);
    return negative ? -cents : cents;
  }

  var TRANSFORMS = {
    text: function (v) { return v == null ? "" : String(v).replace(EDGES, ""); },
    collapse_spaces: function (v) { return v.split(RUNS).filter(Boolean).join(" "); },
    upper: function (v) { return v.toUpperCase(); },
    lower: function (v) { return v.toLowerCase(); },
    "default": function (v, shown) { return v ? v : shown; },
    cents_to_currency: function (v) {
      if (!v) return "";
      if (!CENTS.test(v)) return v;
      var n = BigInt(v);
      var sign = n < 0n ? "-" : "";
      if (n < 0n) n = -n;
      var cents = n % 100n;
      return sign + "$" + (n / 100n) + "." + (cents < 10n ? "0" : "") + cents;
    },
    currency_to_cents: function (v) {
      if (!v) return "";
      if (!ASCII.test(v)) return v;
      var cents = parseCents(v);
      return cents === null ? v : String(cents);
    },
    bits_to_ascii: function (v) {
      if (!v) return "";
      if (!BITS.test(v)) return v;
      var chars = "";
      for (var i = 0; i + 8 <= v.length; i += 8) {
        var code = parseInt(v.slice(i, i + 8), 2);
        if (code === 0) break;
        chars += code >= 32 && code <= 126 ? String.fromCharCode(code) : "·";
      }
      return chars.replace(EDGES, "") || v.length + " bits";
    },
    bits_to_hex_color: function (v) {
      if (v.length !== 24 || !BITS.test(v)) return v;
      return "#" + parseInt(v, 2).toString(16).padStart(6, "0");
    },
    hex_color_to_bits: function (v) {
      var m = HEX_COLOR.exec(v);
      if (!m) return v;
      var digits = m[1].length === 3 ? m[1].replace(/./g, "$&$&") : m[1];
      return parseInt(digits, 16).toString(2).padStart(24, "0");
    },
    bits_to_monogram: function (v) {
      if (v.length !== 24 || !BITS.test(v)) return v;
      var chars = "";
      for (var i = 0; i < 24; i += 8) {
        var code = parseInt(v.slice(i, i + 8), 2);
        if (code === 0) break;
        if (code < 33 || code > 126) return v;
        chars += String.fromCharCode(code);
      }
      return chars || v;
    },
    monogram_to_bits: function (v) {
      if (!MONOGRAM.test(v)) return v;
      var out = "";
      for (var i = 0; i < v.length; i += 1) out += v.charCodeAt(i).toString(2).padStart(8, "0");
      return out.padEnd(24, "0");
    },
    words: function (v) {
      return v.split("_").filter(Boolean).map(function (word) {
        var first = String.fromCodePoint(word.codePointAt(0));
        return first.toUpperCase() + word.slice(first.length);
      }).join(" ");
    },
  };
  var TAKES_PARAMETER = { "default": true };

  var CHECKS = {
    required: function (v) { return v !== ""; },
    ascii: function (v) { return ASCII.test(v); },
    email_shape: function (v) {
      return v.indexOf("@") >= 0 && v.charAt(0) !== "@" && v.charAt(v.length - 1) !== "@";
    },
    excludes: function (v, word) { return v.toLowerCase().indexOf(word) < 0; },
    digit_groups: function (v) {
      return v.split("-").every(function (part) { return DIGITS.test(part); });
    },
    currency: function (v) { return ASCII.test(v) && parseCents(v) !== null; },
    bits: function (v) { return BITS.test(v); },
    hex_color: function (v) { return HEX_COLOR.test(v); },
    monogram: function (v) { return MONOGRAM.test(v); },
  };

  function refuse(lensId, what) {
    throw new Error("lens " + JSON.stringify(lensId) + ": " + what);
  }

  function steps(lensId, list) {
    (list || []).forEach(function (step) {
      var name = Array.isArray(step) ? step[0] : step;
      if (!TRANSFORMS.hasOwnProperty(name) || Array.isArray(step) !== !!TAKES_PARAMETER[name]) {
        refuse(lensId, "names " + JSON.stringify(step) + ", which is not a step of the closed set");
      }
    });
    return list || [];
  }

  var LENSES = {};
  DECLARATIONS.lenses.forEach(function (d) {
    var validate = d.validate || {};
    (validate.checks || []).forEach(function (check) {
      if (!CHECKS.hasOwnProperty(check.check)) refuse(d.lens_id, "names the check " + check.check);
    });
    var presents = d.presents || "as_read";
    if (!PRESENTS.hasOwnProperty(presents)) refuse(d.lens_id, "presents " + presents);
    LENSES[d.lens_id] = {
      presents: presents,
      decode: steps(d.lens_id, d.decode),
      encode: steps(d.lens_id, d.encode),
      validateSteps: steps(d.lens_id, validate.steps),
      checks: validate.checks || [],
    };
  });

  function run(list, value) {
    for (var i = 0; i < list.length; i += 1) {
      var step = list[i];
      value = Array.isArray(step) ? TRANSFORMS[step[0]](value, step[1]) : TRANSFORMS[step](value);
    }
    return value;
  }

  function lens(lensId) {
    if (!LENSES.hasOwnProperty(lensId)) refuse(lensId, "is not declared");
    return LENSES[lensId];
  }

  // lens_transforms.reads_as: a number is a value, nominal a name; as_read asks the value.
  function readsAs(lensId, shown) {
    var presents = lens(lensId).presents;
    if (presents !== "as_read") return presents;
    return NUMBER.test(TRANSFORMS.text(shown)) ? "number" : "nominal";
  }

  function escapeText(value) {
    return String(value).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  window.MyCiteLens = {
    decode: function (lensId, value) { return run(lens(lensId).decode, value); },
    encode: function (lensId, value) { return run(lens(lensId).encode, value); },
    validate: function (lensId, value) {
      var l = lens(lensId);
      if (!l.checks.length) return [];
      var prepared = run(l.validateSteps, value);
      for (var i = 0; i < l.checks.length; i += 1) {
        var check = l.checks[i];
        var passed = "value" in check ? CHECKS[check.check](prepared, check.value)
                                      : CHECKS[check.check](prepared);
        if (!passed) return [check.issue];
      }
      return [];
    },
    readsAs: readsAs,
    html: function (lensId, value) {
      var shown = run(lens(lensId).decode, value);
      var text = escapeText(shown == null ? "" : shown);
      return readsAs(lensId, shown) === "number" ? '<span class="mc-number">' + text + "</span>" : text;
    },
    ids: function () { return Object.keys(LENSES); },
  };

  if (typeof window.__MYCITE_V2_REGISTER_SHELL_MODULE === "function") {
    window.__MYCITE_V2_REGISTER_SHELL_MODULE("lens");
  }
})();
