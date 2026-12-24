"""A region map's BACKDROP is drawn, never counted (`micyte.tools._row_map.region_map`).

A channel map draws every county of the state behind the few its rows name. Counted, the
backdrop made "N of <region_count> have no published outline" read 88 on a map of three
counties, and listed every outline-less backdrop county as a hole the rows left.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from micyte.adapters.sql import open_mos_store
from micyte.tools._row_map import region_map


class ABackdropIsDrawnNotCounted(unittest.TestCase):
    def test_only_the_regions_the_rows_name_are_counted_or_holes(self) -> None:
        rows = [{"county_msn": "9-1-1", "county": "Alpha"}, {"county_msn": "9-1-1", "county": "Alpha"},
                {"county_msn": "9-1-2", "county": "Beta"}, {"county_msn": "", "county": "nowhere"}]
        backdrop = [(f"9-1-{n}", f"County {n}") for n in range(1, 9)]
        with TemporaryDirectory() as tmp:
            out = region_map(rows, store=open_mos_store(Path(tmp) / "mos.sqlite3"),
                             tenant_id="t", backdrop=backdrop)
        self.assertEqual(out["region_count"], 2)
        self.assertEqual(sorted(out["unoutlined"]), ["Alpha", "Beta"])
        self.assertEqual((out["placed"], out["unplaced"]), (3, 1))
        self.assertEqual(len(out["regions"]), 8, "the backdrop is still drawn")


if __name__ == "__main__":
    unittest.main()
