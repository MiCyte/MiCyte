"""Where a row IS, derived from the one address it actually holds.

The operator, 2026-08-18: *"when viewing customer tables or job tables things like the
msn_id are the only true datum values held, but from that value a table can derive an
entry's displayed city or county; therefore filtering functions would merely operate on
msn_id's but visually it would use the titles given to these parent nodes."*

That is two rules and this module is both of them.

**The filter's value is the msn prefix.** `3-2-3-17-77-1-6` is Hudson whatever anybody
renames it to, and a facet keyed on the LABEL would silently stop matching the day a title
was corrected. It would also merge two towns that happen to share a name across counties —
`main_street` is ambiguous across two of them in this very corpus.

**What is drawn is the title the registrar holds**, made readable and nothing more.
`hudson_city` becomes *Hudson City*, not *Hudson*: the second is a nicer word and a
different claim, and a surface that quietly improves the corpus's own names is a surface
whose filters an operator cannot reconcile against the browser.

A row whose msn does not reach a level has no value at that level — "" — and
:func:`micyte.tools._record_view.narrow` never offers a blank as a facet option, so an
address with no city is left out of the city filter rather than gathered under an empty one.
"""

from __future__ import annotations

from typing import Any

from micyte.core.datum_ops.datum_resolve import as_text
from micyte.domains.registry import levels as lv

#: Words a title case would otherwise mangle. Bounded on purpose: this is a readability
#: pass over the registrar's own tokens, not a style guide for them.
_UPPER = {"llc", "inc", "ltd", "llp", "pc", "co", "us", "usa", "ne", "nw", "se", "sw"}


def humanise(token: str) -> str:
    """A registrar token as the words it is made of. ``<number>_<street>_<type>`` -> ``<Number> <Street> <Type>``.

    Returned unchanged when there is nothing to change, so a value that is already a
    sentence — or an address the index could not name, which comes back as itself — is not
    put through a transformation that would make it look like a name.
    """
    text = as_text(token).strip()
    if not text or " " in text:
        return text
    words = [w for w in text.replace("-", " ").replace("_", " ").split(" ") if w]
    if not words:
        return text
    out: list[str] = []
    for word in words:
        lowered = word.lower()
        if lowered in _UPPER:
            out.append(lowered.upper())
        elif word[0].isdigit():
            out.append(word)
        else:
            out.append(word[:1].upper() + word[1:])
    return " ".join(out)


def label_at(names: Any, address: str, level: int) -> tuple[str, str]:
    """``(msn prefix, readable title)`` for ``address``'s ancestor at ``level``.

    Both or neither: an address that does not reach the level has no prefix to filter on
    and no title to show, and returning one without the other would put a labelled option
    in a dropdown that can never match a row.
    """
    prefix = lv.ancestor(address, level)
    if not prefix:
        return "", ""
    return prefix, humanise(names.label(prefix, key_field="msn_id"))


def place_of(names: Any, address: str) -> dict[str, str]:
    """Every place key and title a row's msn can answer for.

    One call per row rather than one per column: `names.label` is a dict lookup, but the
    two levels are read off the SAME address and computing them apart is how a table ends
    up filtering on a county the city it displays does not sit in.
    """
    county_msn, county = label_at(names, address, lv.COUNTY)
    city_msn, city = label_at(names, address, lv.MUNICIPALITY)
    house_msn, house = label_at(names, address, lv.HOUSE)
    return {
        "county_msn": county_msn, "county": county,
        "city_msn": city_msn, "city": city,
        "house_msn": house_msn, "house": house,
    }


def postal(names: Any, address: str) -> str:
    """The address as a person writes it: ``1511 Carriage Hill Drive, Hudson City``.

    The house alone was what the jobs and contacts tables drew, and forty-three rows of
    street addresses with no town in any of them is a list nobody can sort by where the
    work is. The city is DERIVED from the same msn the house came from, so the two halves
    of the cell cannot disagree.
    """
    where = place_of(names, address)
    house = where["house"] or humanise(names.label(as_text(address), key_field="msn_id"))
    city = where["city"]
    if house and city and house != city:
        return f"{house}, {city}"
    return house or city


#: The USPS code of each state, keyed on the registrar's state title. A state title the
#: table does not hold has no code, and the lens says "" rather than guessing one.
STATE_CODES: dict[str, str] = {
    "alabama": "AL", "alaska": "AK", "arizona": "AZ", "arkansas": "AR", "california": "CA",
    "colorado": "CO", "connecticut": "CT", "delaware": "DE", "district_of_columbia": "DC",
    "florida": "FL", "georgia": "GA", "hawaii": "HI", "idaho": "ID", "illinois": "IL",
    "indiana": "IN", "iowa": "IA", "kansas": "KS", "kentucky": "KY", "louisiana": "LA",
    "maine": "ME", "maryland": "MD", "massachusetts": "MA", "michigan": "MI",
    "minnesota": "MN", "mississippi": "MS", "missouri": "MO", "montana": "MT",
    "nebraska": "NE", "nevada": "NV", "new_hampshire": "NH", "new_jersey": "NJ",
    "new_mexico": "NM", "new_york": "NY", "north_carolina": "NC", "north_dakota": "ND",
    "ohio": "OH", "oklahoma": "OK", "oregon": "OR", "pennsylvania": "PA",
    "rhode_island": "RI", "south_carolina": "SC", "south_dakota": "SD", "tennessee": "TN",
    "texas": "TX", "utah": "UT", "vermont": "VT", "virginia": "VA", "washington": "WA",
    "west_virginia": "WV", "wisconsin": "WI", "wyoming": "WY",
}

#: The class word a municipality's title ends with, and whether its postal name is its own.
#: A city's or a village's mail goes to its own name (``hudson_city`` -> Hudson); a
#: township's goes to whichever post office serves it, which its title does not say.
_POSTAL_CLASS = {"city": True, "village": True, "town": True, "township": False}


def address_of(names: Any, address: str) -> dict[str, str]:
    """THE MSN LENS: an address as its parts, read from the registrar's titles alone.

    The operator, 2026-11-29: *"derive an address from an msn_id by using the registrar's
    provided titles for msn_id's"* -- so an export of selected addresses needs no copy of
    them. ``{number, street, house, town, postal_town, county, state, state_code, line,
    msn}``, every part "" when the msn does not reach its level.

    ``town`` and ``line`` keep the registrar's title made readable (*Hudson City*), as every
    surface here does. ``postal_town`` is the one derivation, for a mailer: a city's or
    village's name without its class word, and "" for a township, whose post office its
    title does not name -- never a guess.
    """
    msn = as_text(address)
    where = place_of(names, msn)
    house = where["house"]
    _street_msn, street = label_at(names, msn, lv.STREET)
    number = house.split(" ", 1)[0] if house[:1].isdigit() else ""
    town_title = as_text(names.label(where["city_msn"], key_field="msn_id")) if where["city_msn"] else ""
    head, _sep, word = town_title.rpartition("_")
    postal_town = humanise(head) if head and _POSTAL_CLASS.get(word.lower()) else ""
    state_msn = lv.ancestor(msn, lv.STATE)
    state_title = as_text(names.label(state_msn, key_field="msn_id")) if state_msn else ""
    state_code = STATE_CODES.get(state_title.lower(), "")
    line = ", ".join(part for part in (house or street, where["city"], state_code) if part)
    return {
        "msn": msn, "number": number, "street": street, "house": house,
        "town": where["city"], "postal_town": postal_town, "county": where["county"],
        "state": humanise(state_title) if state_title and state_title != state_msn else "",
        "state_code": state_code, "line": line,
    }


def counties_of(space: Any, state: str) -> list[dict[str, str]]:
    """``[{msn, label}]`` for every named county of ``state``, in name order.

    ``space`` is the registry of places as an address space
    (``address_space_for(names, key_field="msn_id")``). What a trade profile may say it
    serves, and how an open channel names its members' places, are both read from here.
    """
    state = as_text(state)
    if not state:
        return []
    found = []
    for node in space.level(state).get("nodes") or []:
        address = as_text(node.get("address"))
        if node.get("named") and lv.ancestor(address, lv.COUNTY) == address:
            found.append({"msn": address, "label": humanise(as_text(node.get("label")))})
    return sorted(found, key=lambda c: (c["label"].lower(), c["msn"]))


def communities_of(space: Any, county: str) -> list[dict[str, str]]:
    """``[{msn, label}]`` for every named community of ``county`` — each municipality, under
    whichever class the registry files it (cities, villages, townships) — in name order.

    A community is IN its county by address: its msn begins with the county's, which is how
    a channel knows Hudson is in Summit County without being told.
    """
    county = as_text(county)
    if lv.depth_of(county) != lv.COUNTY:
        return []
    found = []
    for filing in space.level(county).get("nodes") or []:
        within = as_text(filing.get("address"))
        if lv.ancestor(within, lv.MUNICIPAL_CLASS) != within:
            continue
        for node in space.level(within).get("nodes") or []:
            address = as_text(node.get("address"))
            if node.get("named") and lv.ancestor(address, lv.MUNICIPALITY) == address:
                found.append({"msn": address, "label": humanise(as_text(node.get("label")))})
    return sorted(found, key=lambda c: (c["label"].lower(), c["msn"]))


__all__ = ["communities_of", "counties_of", "humanise", "label_at", "place_of", "postal"]
