"""The search for the base load tells a device that went off from the noise of the house."""

import json
from pathlib import Path
import random
import shutil
import subprocess

import pytest

MODULE = Path(__file__).parent.parent / "custom_components" / "home_energy_center" / "frontend" / "base-watch.js"
pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="needs node")

SCRIPT = """
const { look, metered } = await import(process.argv[1]);
const { readFileSync } = await import("node:fs");
const cases = JSON.parse(readFileSync(0, "utf8"));
// Every second of a trace: what was said over time, without repeats.
const run = ({ trace, pace }) => { const out = []; for (let i = 1; i <= trace.length; i++) { const r = look(trace.slice(Math.max(0, i - 120), i), pace); if (r.state !== out.at(-1)?.state) out.push(r); if (r.state === "found") break; } return out; };
console.log(JSON.stringify(cases.map((c) => (c.trace ? run(c) : metered(c.w, c.was, c.now)))));
"""


def ask(*cases):
    # The traces go in over stdin: as an argument they are too long for Linux.
    res = subprocess.run(["node", "--input-type=module", "-e", SCRIPT, str(MODULE)], input=json.dumps(cases), capture_output=True, text=True, check=True)
    return json.loads(res.stdout)


def noise(level, n, wide, seed=1, every=1):
    rnd, out, v = random.Random(seed), [], level
    for k in range(n):
        if k % every == 0:
            v = level + rnd.uniform(-wide, wide)
        out.append(v)
    return out


@pytest.mark.parametrize("seed", range(20))
def test_a_drop_is_found_with_its_watts(seed):
    (seen,) = ask({"trace": noise(352, 60, 4, seed) + noise(314, 60, 4, seed + 100), "pace": 2})
    assert seen[-1]["state"] == "found" and abs(seen[-1]["w"] - 38) <= 4
    assert [x["state"] for x in seen][0:2] == ["wait", "ready"]


def test_noise_alone_finds_nothing():
    for seen in ask(*({"trace": noise(350, 300, w, s), "pace": 2} for s in range(25) for w in (0, 1, 5, 15, 30))):
        assert "found" not in [x["state"] for x in seen]


def test_the_smallest_device_in_a_quiet_house():
    a, b = ask({"trace": [200.0] * 40 + [197.0] * 40, "pace": 2}, {"trace": [200.0] * 40 + [198.0] * 40, "pace": 2})
    assert a[-1] == {"state": "found", "w": 3, "before": 200, "after": 197, "ago": 23}
    assert b[-1]["state"] == "ready"


def test_too_restless_is_said_and_no_value_guessed():
    (seen,) = ask({"trace": noise(350, 60, 90) + noise(312, 60, 90, 2), "pace": 2})
    assert seen[-1]["state"] == "noisy" and all(x["state"] != "found" for x in seen)


def test_off_and_on_again_is_nothing_found():
    (seen,) = ask({"trace": noise(350, 40, 3) + noise(300, 5, 3) + noise(350, 60, 3), "pace": 2})
    assert "found" not in [x["state"] for x in seen]


def test_something_that_comes_on_is_nothing_found():
    (seen,) = ask({"trace": noise(300, 60, 3) + noise(360, 100, 3), "pace": 2})
    assert "found" not in [x["state"] for x in seen]


def test_a_slow_meter_takes_longer_but_finds_it():
    (seen,) = ask({"trace": noise(352, 100, 2, 1, 10) + noise(314, 100, 2, 2, 10), "pace": 10})
    assert seen[-1]["state"] == "found" and abs(seen[-1]["w"] - 38) <= 3


def test_a_device_with_its_own_meter_is_recognised():
    was = {"tv": 60, "server": 45}
    assert ask({"w": 62, "was": was, "now": {"tv": 0, "server": 45}}, {"w": 38, "was": was, "now": was},
               {"w": 38, "was": {}, "now": {}}, {"w": 60, "was": was, "now": {"tv": None, "server": 45}}) == ["tv", None, None, None]
