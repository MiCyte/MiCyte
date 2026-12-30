# The Hyphae Bus reference, carried

These files are not the package's. They are MiCyte/Hardware's, carried unedited at the
commit `COPY.sha256` names, so that the package's bus adapter is held to the same vectors
as a board's firmware:

| File | What it is |
|---|---|
| `check_hbi.py` | that repository's own check of an implementation against its vectors |
| `reference/conversation.py` | the conversation the check plays, frame by frame |
| `vectors/hbi.json` | the vectors |

`test_the_bus_adapter_gives_the_hardware_vectors.py` runs the check against
`micyte.adapters.hbi.wire`. The standard itself, `hyphae-bus.md`, stays in MiCyte/Hardware
and is not copied here.

THE KEYS IN `vectors/hbi.json` ARE PUBLISHED. They are for checking an implementation and
must never be put on a board.

A change is made in MiCyte/Hardware and carried here whole by
`scripts/carry_hbi_reference.py`. Nothing here is edited by hand.
