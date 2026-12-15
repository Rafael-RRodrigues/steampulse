"""CLI smoke and functional tests using Typer CliRunner."""

from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from steampulse.cli import app
from steampulse.dashboard.static_exporter import _seed_demo_catalog
from steampulse.storage.db import SteamPulseDB

runner = CliRunner()


def test_cli_help_lists_core_commands() -> None:
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    for cmd in ("collect", "analyze", "simulate", "dashboard", "export-site"):
        assert cmd in result.stdout


def test_cli_analyze_and_simulate_exit_nonzero_on_empty_db(tmp_path: Path) -> None:
    empty_db = tmp_path / "empty.duckdb"

    res_analyze = runner.invoke(app, ["analyze", "--db", str(empty_db)])
    assert res_analyze.exit_code == 1
    assert "empty" in res_analyze.stdout.lower()

    res_sim = runner.invoke(app, ["simulate", "--db", str(empty_db)])
    assert res_sim.exit_code == 1
    assert "no data found" in res_sim.stdout.lower()


def test_cli_analyze_simulate_and_export_site_on_populated_db(tmp_path: Path) -> None:
    db_path = tmp_path / "populated.duckdb"
    db = SteamPulseDB(db_path=db_path)
    _seed_demo_catalog(db)

    res_analyze = runner.invoke(app, ["analyze", "--top", "5", "--db", str(db_path)])
    assert res_analyze.exit_code == 0
    assert "OOF CV MAPE" in res_analyze.stdout
    assert "OOF CV RMSLE" in res_analyze.stdout
    assert "Steam Top Sellers" in res_analyze.stdout
    assert "ELDEN RING" in res_analyze.stdout
    assert "Live CCU Historical Momentum" in res_analyze.stdout
    assert "Subgenre Yearly Trajectory" in res_analyze.stdout

    res_analyze_tags = runner.invoke(
        app, ["analyze", "--top", "5", "--tags", "Roguelike", "--db", str(db_path)]
    )
    assert res_analyze_tags.exit_code == 0
    assert "Roguelike" in res_analyze_tags.stdout

    res_collect_help = runner.invoke(app, ["collect", "--help"])
    assert res_collect_help.exit_code == 0
    assert "--sample-broad" in res_collect_help.stdout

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
    assert "Market Potential Simulation" in res_sim.stdout
    assert "Top-Seller Cohort Benchmark" in res_sim.stdout
    assert "Bias Risk:" in res_sim.stdout
    assert "Expected Median (P50)" in res_sim.stdout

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
