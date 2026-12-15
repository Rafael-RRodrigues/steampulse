"""Packaging bounds, PEP 561 typing metadata, CI gate, and type-safety helper tests."""

from __future__ import annotations

import importlib.metadata
import tomllib
from datetime import date
from decimal import Decimal
from pathlib import Path

from packaging.requirements import Requirement
from packaging.version import Version

import steampulse
from steampulse.analytics.sales_estimator import CalibrationMetrics
from steampulse.dashboard.state import as_float, as_int
from steampulse.storage.db import SteamPulseDB

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_pyproject_version_and_bounded_dependencies_match_environment() -> None:
    pyproject = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    project = pyproject["project"]

    assert project["version"] == steampulse.__version__
    assert project["requires-python"] == ">=3.11"

    runtime_deps: list[str] = project["dependencies"]
    dev_deps: list[str] = project["optional-dependencies"]["dev"]
    assert len(runtime_deps) >= 12
    assert any(Requirement(dep).name == "mypy" for dep in dev_deps)

    for raw_dep in [*runtime_deps, *dev_deps]:
        req = Requirement(raw_dep)
        ops = {spec.operator for spec in req.specifier}
        assert ">=" in ops, f"Dependency {raw_dep} must specify a lower bound (>="
        assert "<" in ops, f"Dependency {raw_dep} must specify an upper bound (<)"

        try:
            installed_ver = importlib.metadata.version(req.name)
        except importlib.metadata.PackageNotFoundError:
            # Optional external CLI tool (e.g. mypy installed outside .venv via pipx)
            assert req.name == "mypy"
            continue
        assert req.specifier.contains(Version(installed_ver), prereleases=True), (
            f"Installed {req.name}=={installed_ver} violates {req.specifier}"
        )


def test_mypy_config_pep561_marker_and_ci_gates() -> None:
    pyproject = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    package_data = pyproject["tool"]["setuptools"]["package-data"]["steampulse"]
    assert "py.typed" in package_data
    assert (REPO_ROOT / "src" / "steampulse" / "py.typed").is_file()

    mypy_cfg = pyproject["tool"]["mypy"]
    assert mypy_cfg["python_version"] == "3.11"
    assert mypy_cfg["warn_return_any"] is True
    assert mypy_cfg["warn_unused_ignores"] is True
    assert mypy_cfg["disallow_untyped_defs"] is True
    assert mypy_cfg["check_untyped_defs"] is True
    assert mypy_cfg["no_implicit_optional"] is True
    assert mypy_cfg["strict_equality"] is True

    overrides = mypy_cfg["overrides"]
    assert any("sklearn.*" in ov["module"] and "plotly.*" in ov["module"] for ov in overrides)

    ci_text = (REPO_ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "ruff check src tests" in ci_text
    assert "mypy src" in ci_text
    assert "pytest" in ci_text


def test_scalar_coercion_helpers_and_typed_dict_persistence(tmp_path: Path) -> None:
    assert as_int(None, 7) == 7
    assert as_int(True, 7) == 7
    assert as_int(False, 7) == 7
    assert as_int(42) == 42
    assert as_int(42.9) == 42
    assert as_int(Decimal("19")) == 19
    assert as_int(date(2026, 12, 15), 5) == 5

    assert as_float(None, 29.99) == 29.99
    assert as_float(True, 29.99) == 29.99
    assert as_float(False, 29.99) == 29.99
    assert as_float(12) == 12.0
    assert as_float(14.99) == 14.99
    assert as_float(Decimal("24.50")) == 24.5
    assert as_float("bad", 3.5) == 3.5

    db = SteamPulseDB(db_path=tmp_path / "typed_cal.duckdb")
    cal: CalibrationMetrics = {
        "status": "calibrated_residual_cv",
        "model_name": "Ridge(alpha=10) Log-Residual",
        "n_anchors": 12,
        "min_anchors_required": 10,
        "cv_folds": 5,
        "cv_mae": 250_000.0,
        "cv_mape_pct": 16.2,
        "cv_rmsle": 0.195,
        "baseline_mae": 400_000.0,
        "baseline_mape_pct": 24.8,
        "baseline_rmsle": 0.31,
        "excluded_outliers": 0,
    }
    db.upsert_calibration_metrics(cal)
    loaded = db.fetch_latest_calibration_metrics()
    assert loaded is not None
    assert loaded["n_anchors"] == 12
    assert loaded["cv_folds"] == 5
