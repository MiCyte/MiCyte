/* MiCyte — the public address rule, in a browser.
 *
 * `micyte.domains.registry.public_address`, the same rule: an instance's address is
 * `<slug of its title>-<msn>`, an open channel's `<that>/open-<slug of the channel's label>`.
 * MINTED here, never parsed: a title may end in digits, so nothing reads an address back
 * into its parts. `test_the_address_rule_is_one_rule.py` runs this file under node against
 * vectors the Python rule computes. Vendored to micyte.com as `js/public-address.js` by
 * `export_tool_demos.py`, whose `--check` refuses a stale copy.
 */
(function (root) {
  "use strict";

  var SLUG_MOST = 48;
  var EMPTY_SLUG = "instance";
  var CHANNEL_PREFIX = "open-";

  function trimDashes(text) {
    return text.replace(/^-+|-+$/g, "");
  }

  function slug(text) {
    var folded = String(text == null ? "" : text).normalize("NFKD")
      .replace(/[^\x00-\x7f]/g, "").toLowerCase();
    var out = trimDashes(folded.replace(/[^a-z0-9]+/g, "-"));
    if (out.length > SLUG_MOST) {
      var cut = out.slice(0, SLUG_MOST + 1);
      out = cut.indexOf("-") >= 0 ? cut.slice(0, cut.lastIndexOf("-")) : out.slice(0, SLUG_MOST);
      out = trimDashes(out);
    }
    return out || EMPTY_SLUG;
  }

  function addressFor(title, msn) {
    return slug(title) + "-" + String(msn || "");
  }

  function channelAddressFor(title, msn, channelLabel) {
    return addressFor(title, msn) + "/" + CHANNEL_PREFIX + slug(channelLabel);
  }

  root.MicytePublicAddress = {
    slug: slug,
    addressFor: addressFor,
    channelAddressFor: channelAddressFor,
  };
})(typeof window !== "undefined" ? window : globalThis);
