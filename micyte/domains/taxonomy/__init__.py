"""The taxonomy domain: what the `txa` tree's addresses denote, stated once.

The tree itself is a SAMRAS datum (the shared ``taxonomy`` sandbox, document ``txa``); this
package owns the rules read OVER it that are not stored IN it:

* :mod:`.rank` — the level a node stands at, inferred from its name and its neighbours
  where no record states it (2026-10-19);
* :mod:`.classifiers` — what a taxon is marked as by a row beside the tree (that everything
  beneath it can interbreed, that it is a group of breeds), and the view attached at a group
  for that reason (2026-12-28);
* :mod:`.credits` — what a photograph somebody else took is owed, and the licences one may
  be kept under (2026-12-28).
"""
