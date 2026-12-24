"""A person's values are addressed, not published (`micyte.domains.registry.addressing`).

The operator, 2026-11-28, confirmed 2026-12-02: a natural entity's values are held as codes
addressed to the universal HIDDEN address, and "if public acess or an instance wants to conect
with that natural entity, they can 'connect' via a contract and that becomes a visable entry via
a lense"; a legal entity's are addressed to the VISIBLE one, which every reader decodes; and
"all the same datum fields and archetypes for docs can stay congruent".

What the public half pins, with a lens that stands in for a host's (the cipher is a host's):

* the entity kind decides the address, and the msn, website, domain, endpoint and signature
  are never addressed;
* a code is the envelope's hash, in one shape; a header and its lines round-trip;
* a code reads as the mask without a lens, through a lens that does not stand for the person,
  and where the lens cannot open it; a plain value reads as itself;
* the directory lists a person by the mask and reads their facts through the lens, never
  falling back to a row's label; a business is read as before;
* Director opens a person's values for a lens that stands for them, and a visitor sees a
  person's row only through such a lens.

Fixture msns in a county that does not exist (99).
"""

from __future__ import annotations

import unittest
from dataclasses import dataclass, field
from typing import Any

from micyte.domains.registry import addressing as ad
from micyte.domains.registry import directory as _dir
from micyte.tools.profile_admin_edit_viewer import (
    AUDIENCE_VISITOR,
    build_detail_payload,
    retitled,
)

AUTHORITY = "3-2-3-17-99-1-1-1-1-1"
PERSON = "3-2-3-17-99-2-1-1-1-3"
SHOP = "3-2-3-17-99-2-1-1-1-4"
FRIEND = "3-2-3-17-99-2-1-1-1-5"
STRANGER = "3-2-3-17-99-2-1-1-1-6"
MSN, TITLE, LCL, EMAIL, WEBSITE, NAME, PHONE = (
    "rf.3-1-2", "rf.3-1-3", "rf.3-1-13", "rf.3-1-8", "rf.3-1-24", "rf.3-1-4", "rf.3-1-31")
LEGAL, NATURAL = "1-3-1-1-1", "1-3-1-1-4"


@dataclass
class Row:
    datum_address: str
    raw: list[Any]


@dataclass
class Doc:
    document_id: str
    rows: tuple[Row, ...]
    document_metadata: dict[str, Any] = field(default_factory=dict)


def _doc(name: str, rows: list[Row]) -> Doc:
    return Doc(f"lv.{AUTHORITY}.registrar.{name}.deadbeef", tuple(rows))


def _row(address: str, *cells: str, label: str = "") -> Row:
    return Row(address, [[address, *cells], [label or address]])


def _code(seed: str) -> str:
    return ad.code_for(seed.encode())


SEALED = {(PERSON, "ruiqi_id", _code("given")): "Pat",
          (PERSON, "ruiqi_id", _code("family")): "Example",
          (PERSON, "email", _code("email")): "pat@example.org",
          (PERSON, "nominal", _code("phone")): "(330) 555-0199"}


class Lens:
    """A host's lens, by table: it stands for whom it is told, and opens what it holds."""

    def __init__(self, *subjects: str) -> None:
        self.subjects = set(subjects)

    def stands(self, subject: str) -> bool:
        return subject in self.subjects

    def open(self, subject: str, field: str, code: str) -> str | None:
        return SEALED.get((subject, field, code)) if self.stands(subject) else None


def _corpus() -> list[Doc]:
    return [
        _doc("registry", [
            _row("4-2-1", MSN, PERSON, LCL, NATURAL, label="person"),
            _row("4-2-2", MSN, SHOP, LCL, LEGAL, label="corner_shop"),
        ]),
        _doc("natural_entity", [
            _row("4-6-1", MSN, PERSON, NAME, _code("given"), NAME, _code("family"),
                 EMAIL, _code("email"), PHONE, _code("phone"), WEBSITE, "pat.example",
                 label="pat_example"),
        ]),
        _doc("legal_entity", [
            _row("4-4-1", MSN, SHOP, TITLE, "corner_shop", LCL, LEGAL, PHONE, "555-0100",
                 label="corner_shop"),
        ]),
        _doc("lcl_domain", [
            _row("4-2-1", LCL, "1-3-1-1", TITLE, "entity_class"),
            _row("4-2-2", LCL, LEGAL, TITLE, "legal"),
            _row("4-2-3", LCL, NATURAL, TITLE, "natural"),
        ]),
    ]


class TheKindDecidesTheAddress(unittest.TestCase):
    def test_a_person_is_hidden_and_a_business_visible(self) -> None:
        self.assertEqual(ad.address_of("natural"), ad.HIDDEN)
        self.assertEqual(ad.address_of("natural_entity"), ad.HIDDEN)
        for kind in ("legal", "legal_entity", "administrative", ""):
            self.assertEqual(ad.address_of(kind), ad.VISIBLE)

    def test_what_is_never_addressed(self) -> None:
        for plain in ("msn_id", "website", "dns", "instance_endpoint", "public_signature"):
            self.assertFalse(ad.is_addressed("natural", plain), plain)
        for sealed in ("ruiqi_id", "email", "nominal", "bio"):
            self.assertTrue(ad.is_addressed("natural", sealed), sealed)
            self.assertFalse(ad.is_addressed("legal", sealed), sealed)


class ACodeIsTheEnvelopesHash(unittest.TestCase):
    def test_one_shape_and_one_envelope(self) -> None:
        code = ad.code_for(b"an envelope")
        self.assertTrue(ad.is_code(code))
        self.assertEqual(len(code), 1 + ad.CODE_CHARS)
        self.assertEqual(code, ad.code_for(b"an envelope"))
        self.assertNotEqual(code, ad.code_for(b"another envelope"))
        for plain in ("pat@example.org", "~short", "", None, "~" + "a" * ad.CODE_CHARS):
            self.assertFalse(ad.is_code(plain), plain)

    def test_a_header_and_its_lines_round_trip(self) -> None:
        envelope = bytes(range(256)) * 3
        code = ad.code_for(envelope)
        line = ad.header(ad.HIDDEN, code, "email")
        self.assertEqual(ad.read_header(line), (ad.HIDDEN, code, "email"))
        self.assertIsNone(ad.read_header("not a header"))
        lines = ad.lines_of(envelope)
        self.assertTrue(all(len(x) <= ad.LINE_CHARS for x in lines))
        self.assertEqual(ad.envelope_of(lines), envelope)


class ACodeReadsAsTheMaskUnlessTheLensOpensIt(unittest.TestCase):
    def test_who_reads_what(self) -> None:
        code = _code("email")
        self.assertEqual(ad.read(code, subject=PERSON, field="email"), ad.MASK)
        self.assertEqual(ad.read(code, subject=PERSON, field="email", lens=Lens(STRANGER)),
                         ad.MASK)
        self.assertEqual(ad.read(code, subject=PERSON, field="email", lens=Lens(PERSON)),
                         "pat@example.org")
        self.assertEqual(ad.read(code, subject=PERSON, field="nominal", lens=Lens(PERSON)),
                         ad.MASK, "a code opens only as its own field")
        self.assertEqual(ad.read("pat.example", subject=PERSON, field="website"),
                         "pat.example")

    def test_the_custodian_is_a_hosts_to_install(self) -> None:
        """The package installs none; a host does, at wiring time (a test process that wired
        a host before this one runs has one, so it is set aside and put back)."""
        held = ad._CUSTODIAN
        try:
            ad.install_custodian(None)
            self.assertIsNone(ad.custodian_lens(object()))
            ad.install_custodian(lambda engine: Lens(PERSON))
            self.assertTrue(ad.custodian_lens(object()).stands(PERSON))
            ad.install_custodian(lambda engine: 1 / 0)
            self.assertIsNone(ad.custodian_lens(object()), "a lens that fails is no lens")
        finally:
            ad.install_custodian(held)


class TheDirectoryReadsAPersonThroughTheLens(unittest.TestCase):
    def test_a_person_is_listed_by_the_mask_never_by_a_label(self) -> None:
        model = _dir.build_directory_model(_corpus())
        self.assertEqual(model.node(PERSON).title, ad.MASK)
        self.assertEqual(model.node(SHOP).title, "corner_shop")

    def test_facts_without_a_lens_and_with_one(self) -> None:
        masked = _dir.entity_facts(_corpus(), [PERSON])[PERSON]
        self.assertEqual((masked["title"], masked["email"], masked["phone"], masked["website"]),
                         (ad.MASK, ad.MASK, ad.MASK, "pat.example"))
        opened = _dir.entity_facts(_corpus(), [PERSON], lens=Lens(PERSON))[PERSON]
        self.assertEqual((opened["title"], opened["email"], opened["phone"]),
                         ("Pat Example", "pat@example.org", "(330) 555-0199"))
        self.assertEqual(_dir.entity_facts(_corpus(), [SHOP])[SHOP]["phone"], "555-0100")

    def test_the_registrars_list_is_retitled_for_its_custodian(self) -> None:
        model = retitled(_dir.build_directory_model(_corpus()), _corpus(), Lens(PERSON))
        self.assertEqual(model.node(PERSON).title, "Pat Example")
        self.assertEqual(retitled(_dir.build_directory_model(_corpus()), _corpus(),
                                  Lens(STRANGER)).node(PERSON).title, ad.MASK)


class TheKindDecidesWhoIsAPerson(unittest.TestCase):
    """A card typed natural is a person's whether or not a profile row has been written for
    them: the Directory lists them by the mask, and Director offers their card no email."""

    LONER = "3-2-3-17-99-2-1-1-1-7"

    def corpus(self) -> list[Doc]:
        documents = _corpus()
        registry = documents[0]
        documents[0] = Doc(registry.document_id, (*registry.rows, _row(
            "4-2-3", MSN, self.LONER, LCL, NATURAL, label="lee_loner")))
        return documents

    def test_the_directory_lists_them_by_the_mask(self) -> None:
        documents = self.corpus()
        self.assertEqual(_dir.person_msns(_dir.registrar_documents(documents)),
                         {PERSON, self.LONER})
        self.assertEqual(_dir.build_directory_model(documents).node(self.LONER).title, ad.MASK)
        self.assertEqual(_dir.build_directory_model(documents).node(SHOP).title, "corner_shop")

    def test_director_offers_their_card_no_email(self) -> None:
        documents = self.corpus()
        payload = build_detail_payload(_dir.registrar_documents(documents),
                                       _dir.build_directory_model(documents), self.LONER,
                                       all_documents=documents, lens=Lens(self.LONER))
        card = next(e for e in payload["entries"] if e["part"] == "card")
        self.assertNotIn("email", [e["field"] for e in card["editable"]])


class DirectorOpensWhatTheLensStandsFor(unittest.TestCase):
    def _detail(self, lens: Any = None, audience: str = "registrar") -> dict:
        documents = _corpus()
        return build_detail_payload(_dir.registrar_documents(documents),
                                    _dir.build_directory_model(documents), PERSON,
                                    all_documents=documents, audience=audience, lens=lens)

    @staticmethod
    def _profile(payload: dict) -> list[dict]:
        return [e for e in payload["entries"] if e["part"] == "profile"]

    def test_a_persons_card_offers_no_email(self) -> None:
        """A card's cells are plain; a person's email is offered on their row, sealed."""
        card = next(e for e in self._detail(Lens(PERSON))["entries"] if e["part"] == "card")
        self.assertEqual([e["field"] for e in card["editable"]], ["dns", "website"])

    def test_the_registrar_reads_the_values_its_lens_opens(self) -> None:
        payload = self._detail(Lens(PERSON))
        self.assertEqual(payload["title"], "Pat Example")
        row = self._profile(payload)[0]
        editable = {e["field"]: e["value"] for e in row["editable"]}
        self.assertEqual((editable["email"], editable["nominal"]),
                         ("pat@example.org", "(330) 555-0199"))
        self.assertNotIn(_code("email"), repr(payload))

    def test_without_a_lens_the_registrar_reads_the_mask(self) -> None:
        payload = self._detail()
        self.assertEqual(payload["title"], ad.MASK)
        self.assertNotIn("pat@example.org", repr(payload))

    def test_a_visitor_sees_the_row_only_through_a_lens_that_stands(self) -> None:
        self.assertEqual(self._profile(self._detail(audience=AUDIENCE_VISITOR)), [])
        self.assertEqual(self._profile(self._detail(Lens(STRANGER), AUDIENCE_VISITOR)), [])
        row = self._profile(self._detail(Lens(FRIEND, PERSON), AUDIENCE_VISITOR))[0]
        self.assertEqual({f["field"]: f["value"] for f in row["fields"]}["email"],
                         "pat@example.org")
        self.assertEqual(row["editable"], [])


class WhatIsKeptIsWhatWasTyped(unittest.TestCase):
    """2026-12-03 (review): a form drawn for a reader the lens did not open for shows the mask
    in every box and posts every box back, and a typed code was kept as a code with no
    envelope. Neither is a value."""

    def test_the_mask_and_a_code_are_not_values(self) -> None:
        for value in (ad.MASK, f"x {ad.MASK}", _code("x"), f" {_code('x')} "):
            self.assertTrue(ad.not_a_value(value), value)
        for value in ("", None, "pat@example.org", "~short", f"{_code('x')} and more", "•"):
            self.assertEqual(ad.not_a_value(value), "", value)


class WhatACardHoldsInTheClearIsNotAPersons(unittest.TestCase):
    """2026-12-03 (review). A card's cells are plain and its label is read by everyone who is
    sent the row. A person's card written before their values were addressed could hold an
    email, and one their own instance declared was labelled with a slug of their name."""

    LONER = TheKindDecidesWhoIsAPerson.LONER

    def corpus(self) -> list[Doc]:
        documents = _corpus()
        documents[0] = Doc(documents[0].document_id, (
            _row("4-3-1", MSN, PERSON, LCL, NATURAL, EMAIL, "pat.card@example.org",
                 label="pat_example"),
            _row("4-3-2", MSN, SHOP, LCL, LEGAL, EMAIL, "shop@example.org", label="corner_shop"),
            _row("4-3-3", MSN, self.LONER, LCL, NATURAL, EMAIL, "lee@example.org",
                 label="lee_loner")))
        return documents

    def test_an_email_left_on_a_persons_card_is_not_read_out(self) -> None:
        facts = _dir.entity_facts(self.corpus(), [PERSON, SHOP, self.LONER])
        self.assertNotIn("pat.card@example.org", repr(facts))
        self.assertNotIn("lee@example.org", repr(facts))
        self.assertEqual(facts[PERSON]["email"], ad.MASK, "their row's, sealed")
        self.assertEqual(facts[SHOP]["email"], "shop@example.org", "a business's is public")

    def _card(self, msn: str, audience: str, lens: Any = None) -> dict:
        documents = self.corpus()
        payload = build_detail_payload(_dir.registrar_documents(documents),
                                       _dir.build_directory_model(documents), msn,
                                       all_documents=documents, audience=audience, lens=lens)
        return next(e for e in payload["entries"] if e["part"] == "card")

    def test_a_visitor_is_sent_person_for_a_persons_label(self) -> None:
        for msn in (PERSON, self.LONER):
            self.assertEqual(self._card(msn, AUDIENCE_VISITOR)["label"], "person")
        self.assertEqual(self._card(self.LONER, "registrar")["label"], "lee_loner",
                         "the registrar reads its own rows")
        self.assertEqual(self._card(SHOP, AUDIENCE_VISITOR)["label"], "corner_shop")
        documents = self.corpus()
        payload = build_detail_payload(
            _dir.registrar_documents(documents), _dir.build_directory_model(documents), PERSON,
            all_documents=documents, audience=AUDIENCE_VISITOR, lens=Lens(PERSON))
        self.assertEqual({e["label"] for e in payload["entries"]}, {"person"},
                         "their profile row too, whose label was a slug of the name")


if __name__ == "__main__":
    unittest.main()
