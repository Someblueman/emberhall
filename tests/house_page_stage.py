"""Shared Python entry point for the Node house-page renderer test stage."""

from __future__ import annotations

from collections.abc import Sequence
import json
from pathlib import Path
import shutil
import subprocess

STAGE_JS = Path(__file__).with_name("house_page_stage.js")
DEFAULT_HOUSE_JS = Path(__file__).resolve().parents[1] / "site" / "house.js"


def node_available() -> bool:
    """Return True when the local Node runtime is available."""
    return shutil.which("node") is not None


def execute_stage(
    scenario_js: str,
    *,
    source: Path | str | None = DEFAULT_HOUSE_JS,
    extra_scripts: Sequence[Path | str] = (),
    mount: Sequence[str] = (),
    location_hash: str = "",
    timeout: float = 30.0,
) -> subprocess.CompletedProcess[str]:
    """Run a scenario against the shared Node renderer stage and return CompletedProcess."""
    payload = json.dumps(
        {
            "stagePath": str(STAGE_JS),
            "source": None if source is None else str(Path(source)),
            "extraScripts": [str(Path(p)) for p in extra_scripts],
            "mount": list(mount),
            "locationHash": location_hash,
            "scenario": scenario_js,
        }
    )
    bootstrap = (
        "const config = JSON.parse(process.argv[1]);\n"
        "const stageMod = require(config.stagePath);\n"
        "const stage = stageMod.createStage({\n"
        "  source: config.source,\n"
        "  extraScripts: config.extraScripts,\n"
        "  mount: config.mount,\n"
        "  locationHash: config.locationHash,\n"
        "});\n"
        "const AsyncFunction = Object.getPrototypeOf(async function () {}).constructor;\n"
        "const fn = new AsyncFunction(\n"
        "  'stage', 'assert', 'document', 'window', 'ctx', 'run', 'mount', 'mountIds',\n"
        "  'all', 'find', 'findOne', 'duplicateIds', 'assertUniqueIds',\n"
        "  'toggle', 'deliverToggle', 'focus', 'redraw',\n"
        "  config.scenario\n"
        ");\n"
        "Promise.resolve(fn(\n"
        "  stage, stage.assert, stage.document, stage.window, stage.ctx, stage.run,\n"
        "  stage.mount, stage.mountIds, stage.all, stage.find, stage.findOne,\n"
        "  stage.duplicateIds, stage.assertUniqueIds, stage.toggle, stage.deliverToggle,\n"
        "  stage.focus, stage.redraw\n"
        ")).catch(err => { console.error(err && err.stack ? err.stack : err); process.exit(1); });\n"
    )
    return subprocess.run(
        ["node", "-e", bootstrap, payload],
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def run_stage(
    scenario_js: str,
    *,
    source: Path | str | None = DEFAULT_HOUSE_JS,
    extra_scripts: Sequence[Path | str] = (),
    mount: Sequence[str] = (),
    location_hash: str = "",
    timeout: float = 30.0,
) -> str:
    """Run a scenario on the shared stage and fail loudly with Node diagnostics on error."""
    result = execute_stage(
        scenario_js,
        source=source,
        extra_scripts=extra_scripts,
        mount=mount,
        location_hash=location_hash,
        timeout=timeout,
    )
    if result.returncode != 0:
        details = "\n".join(
            part for part in (result.stderr.strip(), result.stdout.strip()) if part
        )
        raise AssertionError(
            f"House page stage failed (exit {result.returncode}):\n{details}"
        )
    return result.stdout


def run_node_with_stage(
    script_js: str,
    *,
    source: Path | str = DEFAULT_HOUSE_JS,
    timeout: float = 30.0,
) -> subprocess.CompletedProcess[str]:
    """Run a Node script with the stage module exports and HOUSE_JS path preloaded."""
    payload = json.dumps(
        {
            "stagePath": str(STAGE_JS),
            "houseJs": str(Path(source)),
            "script": script_js,
        }
    )
    bootstrap = (
        "const config = JSON.parse(process.argv[1]);\n"
        "const assert = require('node:assert/strict');\n"
        "const stageMod = require(config.stagePath);\n"
        "const AsyncFunction = Object.getPrototypeOf(async function () {}).constructor;\n"
        "const fn = new AsyncFunction(\n"
        "  'assert', 'HOUSE_JS', 'stageMod', 'createStage', 'Element', 'TextNode',\n"
        "  'matchesSelector', 'duplicateIds', 'assertUniqueIds', 'loadHouseSource',\n"
        "  config.script\n"
        ");\n"
        "Promise.resolve(fn(\n"
        "  assert, config.houseJs, stageMod, stageMod.createStage, stageMod.Element,\n"
        "  stageMod.TextNode, stageMod.matchesSelector, stageMod.duplicateIds,\n"
        "  stageMod.assertUniqueIds, stageMod.loadHouseSource\n"
        ")).catch(err => { console.error(err && err.stack ? err.stack : err); process.exit(1); });\n"
    )
    return subprocess.run(
        ["node", "-e", bootstrap, payload],
        capture_output=True,
        text=True,
        timeout=timeout,
    )
