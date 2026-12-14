"""Every language is complete: setup texts, panel texts and blueprints."""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
COMPONENT = ROOT / "custom_components" / "home_energy_center"
FRONTEND = COMPONENT / "frontend"
BLUEPRINTS = ROOT / "blueprints" / "automation" / "home_energy_center"

TRANSLATIONS = sorted(p.stem for p in (COMPONENT / "translations").glob("*.json"))
PANEL = sorted(p.stem for p in (FRONTEND / "lang").glob("*.js"))


def _flat(node, prefix=""):
    if not isinstance(node, dict):
        return {prefix: sorted(re.findall(r"\{(\w+)\}", node))}
    return {k: v for key, value in node.items() for k, v in _flat(value, f"{prefix}.{key}").items()}


def _json(path):
    return _flat(json.loads(path.read_text(encoding="utf-8")))


def test_same_languages_everywhere():
    codes = re.search(r"const CODES = (\[.*?\]);", (FRONTEND / "i18n.js").read_text(encoding="utf-8"))
    assert sorted(json.loads(codes[1])) == PANEL == TRANSLATIONS


@pytest.mark.parametrize("lang", TRANSLATIONS)
def test_translation_complete(lang):
    assert _json(COMPONENT / "translations" / f"{lang}.json") == _json(COMPONENT / "strings.json")


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_panel_texts_complete():
    script = """
    import { readFileSync } from "node:fs";
    const out = {};
    for (const lang of JSON.parse(process.argv[1])) {
      const src = readFileSync(`${process.argv[2]}/${lang}.js`, "utf8");
      const pack = (await import("data:text/javascript," + encodeURIComponent(src))).default({});
      out[lang] = Object.keys(pack);
    }
    console.log(JSON.stringify(out));
    """
    result = subprocess.run(
        ["node", "--input-type=module", "-e", script, json.dumps(PANEL), str(FRONTEND / "lang")],
        capture_output=True, text=True, check=True,
    )
    keys = {lang: set(found) for lang, found in json.loads(result.stdout).items()}
    for lang in PANEL:
        assert keys[lang] ^ keys["de"] == set(), lang


def test_blueprints_differ_only_in_texts():
    def logic(path):
        text = path.read_text(encoding="utf-8")
        return text[text.index("\nmode:"):text.index("\n    title:")]

    reference, *others = sorted(BLUEPRINTS.glob("pv_surplus_for_ev*.yaml"))
    assert others
    for other in others:
        assert logic(other) == logic(reference), other.name
