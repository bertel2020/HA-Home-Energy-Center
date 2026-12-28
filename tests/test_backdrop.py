"""The background of the page "Now": which source gives the colour."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

MODULE = Path(__file__).parent.parent / "custom_components" / "home_energy_center" / "frontend" / "backdrop-v2.js"


def _snap(pv=0, bat=0, grid=0, **more):
    return {"house": pv + bat + grid, "pv_to_house": pv, "battery_to_house": bat, "grid_to_house": grid, **more}


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
@pytest.mark.parametrize(("snapshot", "was", "source"), [
    (_snap(pv=700, grid=300), "", "pv"),
    (_snap(bat=800, grid=650), "", "bat"),
    (_snap(pv=700, grid=1950), "pv", "grid"),
    (_snap(pv=480, grid=520), "pv", "pv"),  # about equal: the colour stays
    (_snap(pv=480, grid=520), "", "grid"),
    (_snap(), "pv", ""),
    (_snap(pv=500, estimated=True), "pv", ""),
    ({"house": None}, "grid", ""),
    (None, "grid", ""),
])
def test_main_source(snapshot, was, source):
    script = """
    import { readFileSync } from "node:fs";
    const { mainSource } = await import("data:text/javascript," + encodeURIComponent(readFileSync(process.argv[1], "utf8")));
    console.log(mainSource(...JSON.parse(process.argv[2])));
    """
    result = subprocess.run(
        ["node", "--input-type=module", "-e", script, str(MODULE), json.dumps([snapshot, was])],
        capture_output=True, text=True, check=True,
    )
    assert result.stdout.strip() == source
