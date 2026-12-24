"""The taxonomy domain: what the `txa` tree's addresses denote, stated once.

The tree itself is a SAMRAS datum (the shared ``taxonomy`` sandbox, document ``txa``); this
package owns the rules read OVER it that are not stored IN it. Today that is one rule:
:mod:`.rank` — the Linnaean level a node stands at, inferred from its name and its
neighbours because no rank column exists yet (2026-10-19).
"""
