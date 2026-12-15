"""CLI smoke and functional tests using Typer CliRunner."""

from __future__ import annotations

import re
from pathlib import Path

from typer.testing import CliRunner

from steampulse.cli import app
from steampulse.dashboard.static_exporter import _seed_demo_catalog
from steampulse.storage.db import SteamPulseDB

_ANSI_ESCAPE_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
runner = CliRunner(env={"NO_COLOR": "1", "TERM": "dumb"})


def _plain(output: str) -> str:
    """Remove ANSI escape sequences so Rich/Typer assertions stay CI-safe."""
    return _ANSI_ESCAPE_RE.sub("", output)


def test_cli_help_lists_core_commands() -> None:
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    stdout = _plain(result.stdout)
    for cmd in ("collect", "analyze", "simulate", "dashboard", "export-site"):
        assert cmd in stdout


def test_cli_analyze_and_simulate_exit_nonzero_on_empty_db(tmp_path: Path) -> None:
    empty_db = tmp_path / "empty.duckdb"

    res_analyze = runner.invoke(app, ["analyze", "--db", str(empty_db)])
    assert res_analyze.exit_code == 1
    assert "empty" in _plain(res_analyze.stdout).lower()

    res_sim = runner.invoke(app, ["simulate", "--db", str(empty_db)])
    assert res_sim.exit_code == 1
    assert "no data found" in _plain(res_sim.stdout).lower()


def test_cli_analyze_simulate_and_export_site_on_populated_db(tmp_path: Path) -> None:
    db_path = tmp_path / "populated.duckdb"
    db = SteamPulseDB(db_path=db_path)
    _seed_demo_catalog(db)

    res_analyze = runner.invoke(app, ["analyze", "--top", "5", "--db", str(db_path)])
    assert res_analyze.exit_code == 0
    analyze_out = _plain(res_analyze.stdout)
    assert "OOF CV MAPE" in analyze_out
    assert "OOF CV RMSLE" in analyze_out
    assert "Steam Top Sellers" in analyze_out
    assert "ELDEN RING" in analyze_out
    assert "Live CCU Historical Momentum" in analyze_out
    assert "Subgenre Yearly Trajectory" in analyze_out

    res_analyze_tags = runner.invoke(
        app, ["analyze", "--top", "5", "--tags", "Roguelike", "--db", str(db_path)]
    )
    assert res_analyze_tags.exit_code == 0
    assert "Roguelike" in _plain(res_analyze_tags.stdout)

    res_collect_help = runner.invoke(app, ["collect", "--help"])
    assert res_collect_help.exit_code == 0
    assert "--sample-broad" in _plain(res_collect_help.stdout)

    res_sim = runner.invoke(
        app,
        [
            "simulate",
            "--tags",
            "Roguelike,Deckbuilding",
            "--price",
            "19.99",
            "--score",
            "90",
            "--cohort",
            "top-sellers",
            "--db",
            str(db_path),
        ],
    )
    assert res_sim.exit_code == 0
    sim_out = _plain(res_sim.stdout)
    assert "Market Potential Simulation" in sim_out
    assert "Top-Seller Cohort Benchmark" in sim_out
    assert "Bias Risk:" in sim_out
    assert "Expected Median (P50)" in sim_out

    site_dir = tmp_path / "site_out"
    res_export = runner.invoke(
        app,
        [
            "export-site",
            "--out",
            str(site_dir),
            "--db",
            str(db_path),
            "--no-collect",
        ],
    )
    assert res_export.exit_code == 0
    assert (site_dir / "index.html").exists()
    assert (site_dir / ".nojekyll").exists()
