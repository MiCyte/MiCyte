"""The registrar tells a contact card from a profile, and both from the types they carry.

TASK-2026-11-10-001. Operator: *"when I use the director application for my registrar
sandbox, there is not a clear distinction or control of contact card entries vs profiles or
profile types"*. Until then the Directory never drew the card at all (``build_profile`` skips
it), drew every other row as one more "entry", and showed the type as text.

What these pin:

* the types are the ``entity_class`` branch of the registrar's own domain, found by LABEL;
  none or two such nodes is no vocabulary rather than a guess;
* the detail draws three parts: the card (dns, email, website editable), the profile (a Type
  select of its kind and that kind's subtypes) and everything else, read-only;
* every disagreement between card and profile is stated, and none is corrected;
* a VISITOR's detail carries no form, a business's email and phone (2026-12-02: a legal
  entity's values are public), and no natural person's profile row or card email;
* the list narrows by type (a kind takes its subtypes), and the Profile types view counts
  cards and profiles per kind and subtype, naming each kind's document and archetype.

Fixture msns in a county that does not exist (99).
"""

from __future__ import annotations

import unittest
from dataclasses import dataclass, field
from typing import Any

from micyte.domains.registry import directory as _dir
from micyte.tools.profile_admin_edit_viewer import (
    AUDIENCE_VISITOR,
    NO_TYPE,
    build_browse_payload,
    build_detail_payload,
)
from micyte.tools.registrar_profile_types import build_types_payload

AUTHORITY = "3-2-3-17-99-1-1-1-1-1"
FARM = "3-2-3-17-99-2-1-1-1-1"          # legal, profile says llc; dns disagrees
GARDEN = "3-2-3-17-99-2-1-1-1-2"        # informal, profile says community_garden
PERSON = "3-2-3-17-99-2-1-1-1-3"        # natural
TOWN = "3-2-3-17-99-2-1-1-1-4"          # administrative
CARDLESS = "3-2-3-17-99-2-1-1-1-5"      # a legal profile with no card
NO_PROFILE = "3-2-3-17-99-2-1-1-1-6"    # a legal card with no profile
MISMATCH = "3-2-3-17-99-2-1-1-1-7"      # card says legal, profile says community_garden

MSN, TITLE, LCL, DNS, EMAIL, WEBSITE = ("rf.3-1-2", "rf.3-1-3", "rf.3-1-13", "rf.3-1-9",
                                        "rf.3-1-8", "rf.3-1-24")
JURISDICTION, REGION = "rf.3-1-10", "rf.3-1-11"
#: A legal row's phone cell. The registrar's vocabulary has no word for it, so it reaches a
#: reader under this marker: a rule that named private fields by word would not see it.
PHONE = "rf.3-1-31"
LEGAL, LLC, CORP = "1-3-1-1-1", "1-3-1-1-1-1", "1-3-1-1-1-2"
INFORMAL, COMMUNITY_GARDEN = "1-3-1-1-2", "1-3-1-1-2-2"
ADMINISTRATIVE, MUNICIPAL = "1-3-1-1-3", "1-3-1-1-3-1"
NATURAL = "1-3-1-1-4"


@dataclass
class Row:
    datum_address: str
    raw: list[Any]


@dataclass
class Doc:
    document_id: str
    rows: tuple[Row, ...]
    document_metadata: dict[str, Any] = field(default_factory=dict)


def _bits(text: str) -> str:
    return "".join(format(byte, "08b") for byte in text.encode("ascii"))


def _doc(name: str, rows: list[Row], **metadata: Any) -> Doc:
    return Doc(f"lv.{AUTHORITY}.registrar.{name}.deadbeef", tuple(rows), dict(metadata))


def _row(address: str, *cells: str, label: str = "") -> Row:
    return Row(address, [[address, *cells], [label or address]])


def _domain(*extra: tuple[str, str]) -> Doc:
    nodes = [("1-3-1-1", "entity_class"), (LEGAL, "legal"), (LLC, "llc"), (CORP, "corporation"),
             (INFORMAL, "informal"), (COMMUNITY_GARDEN, "community_garden"),
             (ADMINISTRATIVE, "administrative"), (MUNICIPAL, "municipal_government"),
             (NATURAL, "natural"), *extra]
    return _doc("lcl_domain", [_row(f"4-2-{i}", LCL, node, TITLE, _bits(label), label=label)
                               for i, (node, label) in enumerate(nodes, 1)])


def _corpus(domain: Doc | None = None) -> list[Doc]:
    return [
        _doc("registry", [
            _row("4-5-1", MSN, FARM, LCL, LEGAL, DNS, "farm.example", EMAIL, "hello@farm.example",
                 WEBSITE, "https://farm.example", label="farm"),
            _row("4-3-2", MSN, GARDEN, LCL, INFORMAL, label="garden"),
            _row("4-3-3", MSN, PERSON, LCL, NATURAL, EMAIL, "person@private.example",
                 label="person"),
            _row("4-2-4", MSN, TOWN, LCL, ADMINISTRATIVE, label="town"),
            _row("4-2-5", MSN, NO_PROFILE, LCL, LEGAL, label="no_profile"),
            _row("4-2-6", MSN, MISMATCH, LCL, LEGAL, label="mismatch"),
        ], note="flat type-agnostic msn contact-card directory"),
        _doc("legal_entity", [
            _row("4-4-1", MSN, FARM, TITLE, "farm", LCL, LLC, DNS, "farm.other", label="farm"),
            _row("4-3-2", MSN, GARDEN, TITLE, "garden", LCL, COMMUNITY_GARDEN, label="garden"),
            _row("4-3-3", MSN, CARDLESS, TITLE, "cardless", LCL, LEGAL, label="cardless"),
            _row("4-3-4", MSN, MISMATCH, TITLE, "mismatch", LCL, COMMUNITY_GARDEN,
                 label="mismatch"),
        ]),
        _doc("natural_entity", [
            _row("4-2-1", MSN, PERSON, EMAIL, "person@private.example", label="person"),
        ]),
        _doc("administrative_entity", [
            _row("4-4-1", MSN, TOWN, TITLE, "town", JURISDICTION, "village", REGION,
                 "3-2-3-17-99-2", label="town"),
        ]),
        _doc("administrative", [
            _row("4-2-1", MSN, "3-2-3-17-99", TITLE, _bits("nowhere_county"), label="nowhere"),
        ]),
        _doc("channels", [
            _row("4-3-1", MSN, FARM, TITLE, "agnet", "rf.3-1-29", "open", label="agnet"),
        ]),
        domain or _domain(),
    ]


class _Corpus(unittest.TestCase):
    def setUp(self) -> None:
        self.documents = _corpus()
        self.by_name = _dir.registrar_documents(self.documents)
        self.model = _dir.build_directory_model(self.documents)

    def _detail(self, msn: str, **kw: Any) -> dict[str, Any]:
        return build_detail_payload(self.by_name, self.model, msn,
                                    all_documents=list(self.documents), **kw)

    @staticmethod
    def _part(payload: dict[str, Any], part: str) -> list[dict[str, Any]]:
        return [e for e in payload["entries"] if e["part"] == part]


class TheTypesAreTheEntityClassBranch(_Corpus):
    def test_kinds_and_subtypes_by_label(self) -> None:
        kinds = {k.label: [label for _, label in k.subtypes] for k in self.model.entity_kinds}
        self.assertEqual(kinds, {"legal": ["llc", "corporation"],
                                 "informal": ["community_garden"],
                                 "administrative": ["municipal_government"], "natural": []})

    def test_kind_of_a_subtype_and_of_a_stranger(self) -> None:
        kinds = self.model.entity_kinds
        self.assertEqual(_dir.kind_of(LLC, kinds).label, "legal")
        self.assertIsNone(_dir.kind_of("1-1-1", kinds))
        self.assertFalse(_dir.kind_of("1-3-1-1-1-9", kinds).holds("1-3-1-1-1-9"))

    def test_two_entity_class_nodes_is_no_vocabulary(self) -> None:
        labels = _dir.local_domain_labels(_dir.registrar_documents(
            _corpus(_domain(("1-1-1", "entity_class")))))
        self.assertEqual(_dir.entity_classes(labels), ())

    def test_each_kind_has_its_document_and_archetype(self) -> None:
        by_kind = {k.label: _dir.profile_document_for(k) for k in self.model.entity_kinds}
        self.assertEqual(by_kind["informal"].document, "legal_entity")
        self.assertEqual(by_kind["natural"].archetype, "natural_entity_profile")
        self.assertEqual(by_kind["administrative"].document, "administrative_entity")


class TheDetailIsInThreeParts(_Corpus):
    def test_the_card_is_drawn_with_its_three_fields_editable(self) -> None:
        card = self._part(self._detail(FARM), "card")
        self.assertEqual(len(card), 1)
        self.assertEqual(card[0]["document"], "registry")
        self.assertEqual({f["field"]: f["value"] for f in card[0]["editable"]},
                         {"dns": "farm.example", "email": "hello@farm.example",
                          "website": "https://farm.example"})

    def test_the_profile_offers_its_kind_and_its_subtypes(self) -> None:
        payload = self._detail(FARM)
        profile = self._part(payload, "profile")
        self.assertEqual([e["document"] for e in profile], ["legal_entity"])
        control = next(f for f in profile[0]["editable"] if f["field"] == "lcl_id")
        self.assertEqual(control["value"], LLC)
        # Its own kind first, then the other kind its document keeps (a kind move, which
        # takes the card's type with it), each option saying its kind. Never a kind kept in
        # another document.
        self.assertEqual([o["value"] for o in control["options"]],
                         [LEGAL, LLC, CORP, INFORMAL, COMMUNITY_GARDEN])
        self.assertEqual({o["value"]: o["kind"] for o in control["options"]}[COMMUNITY_GARDEN],
                         INFORMAL)
        self.assertEqual(control["other_kinds"], ["informal"])
        self.assertEqual(payload["parts"]["profile"]["archetype"], "legal_entity_profile")
        self.assertEqual(payload["parts"]["card"]["archetype"], "msn_contact_card")

    def test_an_informal_profile_is_offered_its_own_kind_first_then_legal(self) -> None:
        profile = self._part(self._detail(GARDEN), "profile")[0]
        control = next(f for f in profile["editable"] if f["field"] == "lcl_id")
        self.assertEqual([o["value"] for o in control["options"]],
                         [INFORMAL, COMMUNITY_GARDEN, LEGAL, LLC, CORP])
        self.assertNotIn(NATURAL, [o["value"] for o in control["options"]])
        self.assertNotIn(ADMINISTRATIVE, [o["kind"] for o in control["options"]])

    def test_everything_else_is_also_on_record_and_read_only(self) -> None:
        also = self._part(self._detail(FARM), "also")
        self.assertEqual([e["document"] for e in also], ["channels"])
        self.assertEqual(also[0]["editable"], [])

    def test_the_type_reads_as_words(self) -> None:
        payload = self._detail(FARM)
        self.assertIn({"label": "type", "value": "legal · llc"}, payload["identity"])
        held = self._part(payload, "profile")[0]["fields"]
        self.assertIn({"field": "lcl_id", "field_label": "type", "marker": LCL,
                       "value": LLC, "display": f"llc ({LLC})"}, held)


class EveryDisagreementIsStated(_Corpus):
    def test_dns_that_differs(self) -> None:
        notes = self._detail(FARM)["notes"]
        self.assertTrue(any("farm.example" in n and "farm.other" in n for n in notes), notes)

    def test_no_card(self) -> None:
        payload = self._detail(CARDLESS)
        self.assertEqual(self._part(payload, "card"), [])
        self.assertTrue(any(n.startswith("No contact card") for n in payload["notes"]))

    def test_no_profile(self) -> None:
        notes = self._detail(NO_PROFILE)["notes"]
        self.assertTrue(any("No profile" in n and "legal_entity" in n for n in notes), notes)

    def test_a_card_and_a_profile_of_two_kinds(self) -> None:
        notes = self._detail(MISMATCH)["notes"]
        self.assertTrue(any("card says legal" in n and "informal type" in n for n in notes),
                        notes)

    def test_an_agreeing_entity_has_no_notes(self) -> None:
        self.assertEqual(self._detail(GARDEN)["notes"], [])


class AVisitorSeesNoFormAndNoPrivateField(_Corpus):
    def test_no_form_anywhere_and_a_businesss_card_email(self) -> None:
        """A business's card email is its public contact since 2026-12-02 (`addressing`:
        a legal entity's values are addressed to the VISIBLE address). A person's card
        shows none, whatever it holds."""
        payload = self._detail(FARM, audience=AUDIENCE_VISITOR)
        self.assertTrue(payload["read_only"])
        self.assertEqual([e["editable"] for e in payload["entries"]], [[], []])
        card = self._part(payload, "card")[0]
        self.assertEqual({f["field"]: f["value"] for f in card["fields"]}.get("email"),
                         "hello@farm.example")
        person = self._part(self._detail(PERSON, audience=AUDIENCE_VISITOR), "card")[0]
        self.assertNotIn("email", {f["field"] for f in person["fields"]})
        self.assertEqual(self._part(payload, "also"), [])
        self.assertEqual(payload["notes"], [])

    def test_a_profile_row_gives_a_visitor_its_published_fields_only(self) -> None:
        """The card was narrowed for a visitor and the profile row beside it was not, so the
        day a legal row was given a place for an email and a phone, a visitor could read
        both. The row is held to a list of what is published, as the card is.

        A BUSINESS's email and phone are on that list since 2026-12-02: a legal entity's
        values are addressed to the VISIBLE address, so every reader reads them
        (`addressing`). What stays off it is everything the list does not name; a
        person's row is a different rule (`test_a_natural_persons_profile_row_is_withheld`)."""
        self.documents = [
            _doc("legal_entity", [
                _row("4-7-1", MSN, FARM, TITLE, "farm", LCL, LLC, DNS, "farm.other",
                     EMAIL, "owner@farm.example", PHONE, "555-0100", "rf.3-1-62",
                     "3-2-3-17-99-2-1-1-1-9", label="farm")])
            if ".registrar.legal_entity." in doc.document_id else doc
            for doc in self.documents]
        self.by_name = _dir.registrar_documents(self.documents)
        self.model = _dir.build_directory_model(self.documents)
        payload = self._detail(FARM, audience=AUDIENCE_VISITOR)
        row = self._part(payload, "profile")[0]
        self.assertEqual({f["field"]: f["value"] for f in row["fields"]},
                         {"title": "farm", "lcl_id": LLC, "dns": "farm.other",
                          "email": "owner@farm.example", "nominal": "555-0100"})
        # Not on the list: where its mail goes.
        self.assertNotIn("3-2-3-17-99-2-1-1-1-9", repr(payload))
        # The registrar still reads the whole row, and its form still holds the email.
        whole = self._part(self._detail(FARM), "profile")[0]
        self.assertEqual({f["field"]: f["value"] for f in whole["fields"]}["email"],
                         "owner@farm.example")
        self.assertIn("555-0100", repr(whole["fields"]))
        self.assertEqual({e["field"]: e["value"] for e in whole["editable"]}["email"],
                         "owner@farm.example")

    def test_the_form_holds_a_businesss_phone(self) -> None:
        """The phone is the borrowed ``nominal`` (`rf.3-1-31`). Until 2026-12-02 the row view
        named it by its marker, so the form's Phone box was empty for every business with a
        phone, and Save, which posts every box, would have erased it."""
        self.documents = [
            _doc("legal_entity", [
                _row("4-6-1", MSN, FARM, TITLE, "farm", LCL, LLC, DNS, "farm.other",
                     EMAIL, "owner@farm.example", PHONE, "555-0100", label="farm")])
            if ".registrar.legal_entity." in doc.document_id else doc
            for doc in self.documents]
        self.by_name = _dir.registrar_documents(self.documents)
        self.model = _dir.build_directory_model(self.documents)
        whole = self._part(self._detail(FARM), "profile")[0]
        self.assertEqual({e["field"]: e["value"] for e in whole["editable"]}["nominal"],
                         "555-0100")

    def test_an_administrative_row_keeps_its_type_for_a_visitor(self) -> None:
        payload = self._detail(TOWN, audience=AUDIENCE_VISITOR)
        row = self._part(payload, "profile")[0]
        self.assertEqual([f["field"] for f in row["fields"]],
                         ["type", "title", "jurisdiction_type", "region_polygon_ref"])
        self.assertEqual(row["editable"], [])

    def test_a_natural_persons_profile_row_is_withheld(self) -> None:
        payload = self._detail(PERSON, audience=AUDIENCE_VISITOR)
        self.assertEqual(self._part(payload, "profile"), [])
        self.assertNotIn("person@private.example", repr(payload))


class TheListNarrowsByType(_Corpus):
    def _listed(self, profile_type: str) -> set[str]:
        return {n["msn_id"] for n in
                build_browse_payload(self.model, profile_type=profile_type)["nodes"]}

    def test_a_kind_takes_its_subtypes_and_a_subtype_only_itself(self) -> None:
        self.assertEqual(self._listed(LEGAL), {FARM, NO_PROFILE})
        self.assertEqual(self._listed(LLC), {FARM})
        # The mismatch is listed by its PROFILE's type, the most specific on record.
        self.assertEqual(self._listed(INFORMAL), {GARDEN, MISMATCH})

    def test_the_options_count_what_each_would_list(self) -> None:
        options = {o["value"]: o["count"] for o in
                   build_browse_payload(self.model)["type_options"]}
        self.assertEqual((options[LEGAL], options[LLC], options[CORP]), (2, 1, 0))
        self.assertNotIn(NO_TYPE, options)


class _Archetype:
    def __init__(self, *fields: str) -> None:
        self.declared_fields = fields


class _Library:
    ARCHETYPES = {
        "msn_contact_card": _Archetype("msn_id", "lcl_id", "dns", "website", "email"),
        "legal_entity_profile": _Archetype("msn_id", "title", "lcl_id", "dns"),
        "natural_entity_profile": _Archetype("msn_id", "lcl_id", "email"),
        "administrative_entity_profile": _Archetype("msn_id", "title", "jurisdiction_type",
                                                    "region_polygon_ref"),
    }

    def get(self, name: str) -> _Archetype | None:
        return self.ARCHETYPES.get(name)


class TheProfileTypesView(_Corpus):
    def setUp(self) -> None:
        super().setUp()
        self.payload = build_types_payload(self.by_name, self.model, registry=_Library())
        self.kinds = {k["label"]: k for k in self.payload["kinds"]}

    def test_counts_per_kind(self) -> None:
        legal = self.kinds["legal"]
        self.assertEqual((legal["cards"], legal["profiles"], legal["document"]),
                         (3, 2, "legal_entity"))
        # The mismatch HAS a profile, of another kind: counted as that, not as missing.
        self.assertEqual((legal["cards_without_profile"], legal["profiles_without_card"],
                          legal["cards_with_profile_of_another_kind"]), (1, 1, 1))
        self.assertEqual({s["label"]: s["profiles"] for s in legal["subtypes"]},
                         {"llc": 1, "corporation": 0})
        self.assertEqual(legal["kind_only"], 1)
        self.assertEqual(self.kinds["informal"]["profiles"], 2)

    def test_an_administrative_type_is_read_from_its_jurisdiction(self) -> None:
        # TASK-2026-11-11-001: the row records jurisdiction_type, and its type is the subtype
        # that crosses to. Until then this kind was counted as recording no type at all.
        admin = self.kinds["administrative"]
        self.assertTrue(admin["types_recorded"])
        self.assertEqual(admin["type_from"], "jurisdiction_type")
        municipal = next(s for s in admin["subtypes"] if s["node"] == MUNICIPAL)
        self.assertEqual((municipal["profiles"], municipal["from"]),
                         (1, [{"value": "village", "profiles": 1}]))
        self.assertFalse(any("administrative_entity rows carry no type" in n
                             for n in self.payload["notes"]), self.payload["notes"])

    def test_each_document_with_its_archetype_and_what_it_carries_undeclared(self) -> None:
        docs = {d["document"]: d for d in self.payload["documents"]}
        self.assertEqual(docs["registry"]["archetype"], "msn_contact_card")
        self.assertEqual(docs["registry"]["note"], "flat type-agnostic msn contact-card directory")
        self.assertEqual(docs["legal_entity"]["undeclared"], [])
        self.assertTrue(any("names its archetype" in n for n in self.payload["notes"]))

    def test_choosing_a_type_lists_its_entities(self) -> None:
        chosen = build_types_payload(self.by_name, self.model, registry=_Library(),
                                     selected=LLC)
        self.assertEqual(chosen["selected"], {"node": LLC, "label": "llc", "kind_label": "legal"})
        self.assertEqual([n["msn_id"] for n in chosen["browse"]["nodes"]], [FARM])


class AnAdministrativeTypeIsItsJurisdictionsSubtype(unittest.TestCase):
    """The one crosswalk, ``directory.ADMIN_SUBTYPE_OF_JURISDICTION``, against the registrar's
    own subtype labels (the fixture's are the live branch's, 2026-11-11)."""

    TOWNSHIP, COUNTY = "1-3-1-1-3-3", "1-3-1-1-3-4"
    CITY, HAMLET, SHIRE = ("3-2-3-17-99-2-1-1-1-8", "3-2-3-17-99-2-1-1-1-9",
                           "3-2-3-17-99-2-1-1-1-10")

    def setUp(self) -> None:
        self.documents = _corpus(_domain((self.TOWNSHIP, "township_government"),
                                         (self.COUNTY, "county_government")))
        admin = next(d for d in self.documents if ".administrative_entity." in d.document_id)
        admin.rows = (*admin.rows,
                      _row("4-4-2", MSN, self.CITY, TITLE, "city", JURISDICTION, "city", label="c"),
                      _row("4-4-3", MSN, self.HAMLET, TITLE, "hamlet", JURISDICTION, "township",
                           label="h"),
                      _row("4-4-4", MSN, self.SHIRE, TITLE, "shire", JURISDICTION, "borough",
                           label="s"))
        self.by_name = _dir.registrar_documents(self.documents)
        self.model = _dir.build_directory_model(self.documents)
        self.kinds = self.model.entity_kinds

    def test_each_jurisdiction_crosses_to_its_subtype(self) -> None:
        admin = self.by_name["administrative_entity"].rows
        self.assertEqual([_dir.row_profile_type(r, self.kinds) for r in admin],
                         [MUNICIPAL, MUNICIPAL, self.TOWNSHIP, ""])
        self.assertEqual(self.model.node(TOWN).profile_type, MUNICIPAL)

    def test_a_legal_row_keeps_its_own_lcl_id(self) -> None:
        legal = self.by_name["legal_entity"].rows[0]
        self.assertEqual(_dir.row_profile_type(legal, self.kinds), LLC)

    def test_the_detail_shows_the_type_read_only_with_where_it_came_from(self) -> None:
        payload = build_detail_payload(self.by_name, self.model, TOWN,
                                       all_documents=list(self.documents))
        profile = next(e for e in payload["entries"] if e["part"] == "profile")
        derived = next(f for f in profile["fields"] if f.get("derived"))
        self.assertEqual(derived["value"], MUNICIPAL)
        self.assertEqual(derived["display"], "municipal_government (from jurisdiction_type village)")
        self.assertFalse(any(f["field"] == "lcl_id" for f in profile["editable"]))

    def test_an_unmapped_jurisdiction_is_stated_not_guessed(self) -> None:
        payload = build_detail_payload(self.by_name, self.model, self.SHIRE,
                                       all_documents=list(self.documents))
        self.assertTrue(any("borough has no administrative subtype" in n
                            for n in payload["notes"]), payload["notes"])
        types = build_types_payload(self.by_name, self.model, registry=_Library())
        self.assertTrue(any("borough 1" in n for n in types["notes"]), types["notes"])


class TheSelfTitleRowIsNotACard(unittest.TestCase):
    def _types(self, *extra: Row) -> dict[str, Any]:
        documents = _corpus()
        registry = documents[0]
        registry.rows = (*extra, *registry.rows)
        return build_types_payload(_dir.registrar_documents(documents),
                                   _dir.build_directory_model(documents), registry=_Library())

    def test_the_documents_own_title_is_counted_apart(self) -> None:
        title = _row("4-1-1", TITLE, "registry", label="registry")
        self.assertTrue(_dir.is_self_title_row(title))
        payload = self._types(title)
        self.assertEqual(payload["card"]["title_rows"], 1)
        self.assertFalse(any("no msn_id" in n for n in payload["notes"]), payload["notes"])
        self.assertFalse(any("repeating an msn" in n for n in payload["notes"]), payload["notes"])

    def test_a_card_that_lost_its_msn_is_still_said(self) -> None:
        stray = _row("4-2-9", LCL, LEGAL, DNS, "stray.example", label="stray")
        self.assertFalse(_dir.is_self_title_row(stray))
        payload = self._types(stray)
        self.assertTrue(any("no msn_id: 1" in n for n in payload["notes"]), payload["notes"])


class APlaceholderMsnIsSaidSo(unittest.TestCase):
    PLACEHOLDER = "3-2-3-17-0-0-0-0-0-0"

    def test_only_a_place_followed_by_zeros_is_a_placeholder(self) -> None:
        self.assertTrue(_dir.is_placeholder_msn(self.PLACEHOLDER))
        for msn in (FARM, "3-2-3-17-0-0-0-0-0-3", "3-2-3-17", ""):
            with self.subTest(msn=msn):
                self.assertFalse(_dir.is_placeholder_msn(msn))

    def test_people_under_one_placeholder_are_told_apart_not_split(self) -> None:
        documents = _corpus()
        natural = next(d for d in documents if ".natural_entity." in d.document_id)
        natural.rows = (*natural.rows,
                        _row("4-2-2", MSN, self.PLACEHOLDER, EMAIL, "a@private.example", label="a"),
                        _row("4-2-3", MSN, self.PLACEHOLDER, EMAIL, "b@private.example", label="b"))
        by_name = _dir.registrar_documents(documents)
        model = _dir.build_directory_model(documents)
        payload = build_detail_payload(by_name, model, self.PLACEHOLDER,
                                       all_documents=list(documents))
        self.assertTrue(any("placeholder" in n and "2 profile rows" in n
                            for n in payload["notes"]), payload["notes"])
        types = build_types_payload(by_name, model, registry=_Library())
        self.assertTrue(any(f"{self.PLACEHOLDER} (2)" in n for n in types["notes"]),
                        types["notes"])


class TheArchetypeInTheMetadataIsRead(unittest.TestCase):
    def _types(self, **archetypes: str) -> dict[str, Any]:
        documents = _corpus()
        for document in documents:
            name = document.document_id.split(".")[3]
            if name in archetypes:
                document.document_metadata["archetype"] = archetypes[name]
        return build_types_payload(_dir.registrar_documents(documents),
                                   _dir.build_directory_model(documents), registry=_Library())

    def test_every_document_named_says_nothing(self) -> None:
        payload = self._types(registry="msn_contact_card", legal_entity="legal_entity_profile",
                              natural_entity="natural_entity_profile",
                              administrative_entity="administrative_entity_profile")
        self.assertFalse(any("metadata" in n for n in payload["notes"]), payload["notes"])
        self.assertTrue(all(d["declared_in_metadata"] == d["archetype"]
                            for d in payload["documents"]))

    def test_a_document_naming_another_archetype_is_said(self) -> None:
        payload = self._types(registry="msn_contact_card", legal_entity="text_note",
                              natural_entity="natural_entity_profile",
                              administrative_entity="administrative_entity_profile")
        self.assertTrue(any("legal_entity names text_note in its metadata" in n
                            for n in payload["notes"]), payload["notes"])

    def test_one_left_unnamed_among_named_ones_is_said(self) -> None:
        payload = self._types(registry="msn_contact_card", legal_entity="legal_entity_profile")
        self.assertTrue(any("natural_entity names no archetype" in n
                            for n in payload["notes"]), payload["notes"])


if __name__ == "__main__":
    unittest.main()
