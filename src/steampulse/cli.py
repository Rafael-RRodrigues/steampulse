"""Command-line interface (CLI) for SteamPulse built with Typer and Rich."""

from __future__ import annotations

import asyncio
import subprocess
import sys
from pathlib import Path

import typer
from rich.console import Console
from rich.panel import Panel
from rich.progress import BarColumn, Progress, SpinnerColumn, TextColumn
from rich.table import Table

from steampulse.analytics.sales_estimator import HybridSalesEstimator
from steampulse.analytics.trend_analyzer import MarketTrendAnalyzer
from steampulse.collectors.pipeline import CollectionPipeline
from steampulse.config import DEFAULT_DB_PATH
from steampulse.storage.db import SteamPulseDB

app = typer.Typer(
    name="steampulse",
    help="SteamPulse: Steam Market Intelligence, Hybrid Sales Estimation, and Genre Trend Analysis CLI.",
    add_completion=False,
)
console = Console()


@app.command("collect")
def collect_cmd(
    limit: int = typer.Option(
        100, "--limit", "-n", help="Number of top-selling Steam games to collect."
    ),
    sample_broad: int = typer.Option(
        0,
        "--sample-broad",
        "-b",
        min=0,
        help="Optional count of broader Steam New & Trending / long-tail titles to sample to reduce survivorship bias.",
    ),
    db_path: Path = typer.Option(
        DEFAULT_DB_PATH, "--db", help="Path to the local DuckDB database."
    ),
) -> None:
    """Collect the Top N best-selling games on Steam and enrich with CCU, Reviews, News, and Tags."""
    db = SteamPulseDB(db_path=db_path)
    pipeline = CollectionPipeline(db=db)

    broad_msg = (
        f" + [bold green]{sample_broad}[/bold green] Broad Long-Tail Samples"
        if sample_broad > 0
        else ""
    )
    console.print(
        Panel.fit(
            f"[bold cyan]SteamPulse Live Collector[/bold cyan]\n"
            f"Fetching Top [bold yellow]{limit}[/bold yellow] Steam Top Sellers{broad_msg} + CCU + Reviews + Developer News...",
            border_style="cyan",
        )
    )

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TextColumn("[bold green]{task.completed}/{task.total}[/bold green]"),
        console=console,
    ) as progress:
        task_id = progress.add_task("Enriching games...", total=limit + sample_broad)

        def _on_progress(done: int, total: int, name: str) -> None:
            progress.update(
                task_id,
                completed=done,
                total=total,
                description=f"Enriched [bold]{name[:36]}[/bold]",
            )

        summary = asyncio.run(
            pipeline.collect_top_sellers(
                limit=limit,
                sample_broad=sample_broad,
                progress_callback=_on_progress,
            )
        )

    console.print(
        f"\n[bold green]Collection Complete![/bold green] "
        f"Games: [bold]{summary['games_collected']}[/bold] "
        f"(Broad Sample: [bold]{summary.get('broad_samples_collected', 0)}[/bold]) | "
        f"Tag Links: [bold]{summary['tags_stored']}[/bold] | "
        f"Dev Announcements: [bold]{summary['announcements_analyzed']}[/bold] | "
        f"Sales Estimates: [bold]{summary['sales_estimates_computed']}[/bold] | "
        f"Retries: [bold]{summary.get('retries', 0)}[/bold] | "
        f"SteamSpy Misses: [bold]{summary.get('steamspy_misses', 0)}[/bold]\n"
    )


@app.command("analyze")
def analyze_cmd(
    top_n: int = typer.Option(20, "--top", "-t", help="Number of rows to display per table."),
    db_path: Path = typer.Option(
        DEFAULT_DB_PATH, "--db", help="Path to the local DuckDB database."
    ),
) -> None:
    """Run hybrid sales estimation, genre trend analysis, and tag synergy reports."""
    db = SteamPulseDB(db_path=db_path)
    games_df = db.fetch_games_df()
    if games_df.is_empty():
        console.print(
            "[bold red]Database is empty![/bold red] Run `steampulse collect --limit 100` first."
        )
        raise typer.Exit(code=1)

    anns_df = db.fetch_announcements_df()
    estimator = HybridSalesEstimator()
    estimates = estimator.estimate_catalog(games_df, anns_df)
    db.upsert_sales_estimates(estimates)
    cal = dict(estimator.calibration_metrics)
    db.upsert_calibration_metrics(cal)

    if cal.get("status") == "calibrated_residual_cv":
        console.print(
            Panel.fit(
                f"[bold cyan]Residual ML Calibration ({cal['cv_folds']}-Fold Cross-Validation)[/bold cyan]\n"
                f"Model: [bold]{cal['model_name']}[/bold] | "
                f"Verified Anchors: [bold green]{cal['n_anchors']}[/bold green] "
                f"(excluded outliers: {cal.get('excluded_outliers', 0)})\n"
                f"OOF CV MAE: [bold yellow]{float(cal['cv_mae'] or 0):,.0f}[/bold yellow] owners | "
                f"OOF CV MAPE: [bold green]{float(cal['cv_mape_pct'] or 0):.2f}%[/bold green] | "
                f"OOF CV RMSLE: [bold cyan]{float(cal['cv_rmsle'] or 0):.4f}[/bold cyan]\n"
                f"Boxleiter Baseline — MAPE: [dim]{float(cal['baseline_mape_pct'] or 0):.2f}%[/dim] | "
                f"RMSLE: [dim]{float(cal['baseline_rmsle'] or 0):.4f}[/dim]",
                border_style="cyan",
            )
        )
    else:
        n_anc = int(cal.get("n_anchors") or 0)
        req_anc = int(cal.get("min_anchors_required") or 10)
        base_str = (
            f" | Anchor Baseline MAPE: [yellow]{float(cal['baseline_mape_pct']):.2f}%[/yellow], "
            f"RMSLE: [cyan]{float(cal['baseline_rmsle']):.4f}[/cyan]"
            if cal.get("baseline_mape_pct") is not None and cal.get("baseline_rmsle") is not None
            else ""
        )
        console.print(
            Panel.fit(
                f"[bold yellow]Dynamic Boxleiter Calibration (Fallback Mode)[/bold yellow]\n"
                f"Verified Anchors: [bold]{n_anc}/{req_anc}[/bold] required for K-fold residual ML"
                f"{base_str}",
                border_style="yellow",
            )
        )

    enriched_df = db.fetch_enriched_games_df()
    tags_df = db.fetch_tags_df()
    analyzer = MarketTrendAnalyzer()

    # 1. Top Sellers & Estimated Sales Table
    games_table = Table(
        title=f"Steam Top Sellers — Hybrid Sales & Revenue Estimates (Top {top_n})",
        show_lines=False,
        header_style="bold cyan",
    )
    games_table.add_column("Rank", justify="right", style="dim")
    games_table.add_column("Game", style="bold white")
    games_table.add_column("Year", justify="center")
    games_table.add_column("Price", justify="right")
    games_table.add_column("Reviews", justify="right")
    games_table.add_column("Live CCU", justify="right", style="green")
    games_table.add_column("Est. Owners (P50)", justify="right", style="bold yellow")
    games_table.add_column("Net Revenue (USD)", justify="right", style="bold green")
    games_table.add_column("Top Tags", style="dim")

    for r in enriched_df.head(top_n).to_dicts():
        price_str = "Free" if r.get("is_free") or float(r.get("price_usd") or 0) == 0 else f"${float(r['price_usd']):.2f}"
        tags_short = ", ".join(str(r.get("top_tags") or "").split(", ")[:3])
        games_table.add_row(
            f"#{r.get('top_seller_rank') or '-'}",
            str(r["name"])[:34],
            str(r.get("release_year") or "-"),
            price_str,
            f"{int(r.get('total_reviews') or 0):,}",
            f"{int(r.get('current_ccu') or 0):,}",
            f"{int(r.get('estimated_owners_p50') or 0):,}",
            f"${float(r.get('net_revenue_usd') or 0.0):,.0f}",
            tags_short,
        )
    console.print(games_table)
    console.print()

    # 2. Genre / Tag Trend Radar Table
    trends_df = analyzer.analyze_tag_trends(enriched_df, tags_df, min_games=3)
    if not trends_df.is_empty():
        trends_table = Table(
            title=f"Genre & Tag Market Intelligence Radar (Top {top_n} by Opportunity Score)",
            header_style="bold magenta",
        )
        trends_table.add_column("Tag / Subgenre", style="bold white")
        trends_table.add_column("Games", justify="right")
        trends_table.add_column("Median Owners", justify="right", style="yellow")
        trends_table.add_column("Median Net Rev", justify="right", style="green")
        trends_table.add_column("Avg CCU", justify="right")
        trends_table.add_column("Hit Rate (>100k)", justify="right")
        trends_table.add_column("Blue Ocean Score", justify="right", style="bold cyan")
        trends_table.add_column("Market Quadrant")

        for r in trends_df.head(top_n).to_dicts():
            trends_table.add_row(
                str(r["tag"]),
                str(r["game_count"]),
                f"{int(r['median_owners']):,}",
                f"${float(r['median_net_revenue_usd']):,.0f}",
                f"{int(r['avg_current_ccu']):,}",
                f"{float(r['hit_rate_100k_pct']):.1f}%",
                f"{float(r['blue_ocean_score']):.1f}",
                str(r["market_quadrant"]),
            )
        console.print(trends_table)
        console.print()

    # 3. Tag Synergy Matrix Table
    synergy_df = analyzer.analyze_tag_synergies(enriched_df, tags_df, min_pair_count=3)
    if not synergy_df.is_empty():
        syn_table = Table(
            title="Top Mechanic & Tag Synergies (Highest Sales Multiplier Lift)",
            header_style="bold green",
        )
        syn_table.add_column("Tag Combination", style="bold white")
        syn_table.add_column("Count", justify="right")
        syn_table.add_column("Pair Median Owners", justify="right", style="yellow")
        syn_table.add_column("Single-Tag Baseline", justify="right", style="dim")
        syn_table.add_column("Synergy Lift", justify="right", style="bold green")
        syn_table.add_column("Hit Rate (>100k)", justify="right")
        syn_table.add_column("Notable Games", style="dim")

        for r in synergy_df.head(12).to_dicts():
            syn_table.add_row(
                str(r["pair_label"]),
                str(r["co_occurrence_count"]),
                f"{int(r['pair_median_owners']):,}",
                f"{int(r['baseline_single_tag_owners']):,}",
                f"{float(r['synergy_lift']):.2f}x",
                f"{float(r['pair_hit_rate_100k_pct']):.1f}%",
                str(r["top_example_games"])[:48],
            )
        console.print(syn_table)
        console.print()

    # 4. Celebratory Sales & Player Milestones Table
    import polars as pl
    milestone_posts = (
        anns_df.filter(pl.col("extracted_sales_milestone").is_not_null())
        .join(games_df.select(["app_id", "name"]), on="app_id", how="inner")
        .sort(["extracted_sales_milestone", "published_at"], descending=[True, True])
    )
    if not milestone_posts.is_empty():
        ms_table = Table(
            title="Verified Celebratory Sales & Player Milestones (ISteamNews Official Ground-Truth)",
            header_style="bold yellow",
        )
        ms_table.add_column("Game / Expansion", style="bold white")
        ms_table.add_column("Confirmed Milestone", justify="right", style="bold green")
        ms_table.add_column("Kind", justify="center", style="cyan")
        ms_table.add_column("Published Date", justify="center", style="dim")
        ms_table.add_column("Official Announcement Title", style="yellow")

        for r in milestone_posts.head(25).to_dicts():
            dt_str = str(r.get("published_at") or "")[:10]
            ms_table.add_row(
                str(r["name"])[:32],
                f"{int(r['extracted_sales_milestone']):,}",
                str(r.get("extracted_milestone_kind") or "milestone"),
                dt_str,
                str(r["title"])[:64],
            )
        console.print(ms_table)


@app.command("simulate")
def simulate_cmd(
    tags: str = typer.Option(
        "Action,RPG,Co-op", "--tags", "-t", help="Comma-separated list of Steam tags."
    ),
    price: float = typer.Option(24.99, "--price", "-p", help="Target launch price in USD."),
    score: float = typer.Option(86.0, "--score", "-s", help="Target review score percentage."),
    updates: int = typer.Option(6, "--updates", "-u", help="Planned major updates per year."),
    cohort: str = typer.Option(
        "auto",
        "--cohort",
        "-c",
        help="Comparison cohort scope: 'auto', 'top-sellers', or 'broad-sample'.",
    ),
    db_path: Path = typer.Option(
        DEFAULT_DB_PATH, "--db", help="Path to the local DuckDB database."
    ),
) -> None:
    """Simulate expected sales and net revenue for a hypothetical game based on tags and price."""
    db = SteamPulseDB(db_path=db_path)
    enriched_df = db.fetch_enriched_games_df()
    tags_df = db.fetch_tags_df()
    if enriched_df.is_empty():
        console.print("[bold red]No data found.[/bold red] Run `steampulse collect` first.")
        raise typer.Exit(code=1)

    tag_list = [t.strip() for t in tags.split(",") if t.strip()]
    analyzer = MarketTrendAnalyzer()
    res = analyzer.simulate_new_game(
        enriched_df,
        tags_df,
        selected_tags=tag_list,
        price_usd=price,
        target_review_score=score,
        planned_updates_per_year=updates,
        cohort_scope=cohort,
    )

    risk = str(res.get("survivorship_bias_risk") or "high").upper()
    risk_style = "green" if risk == "LOW" else ("yellow" if risk == "MODERATE" else "red")
    console.print(
        Panel.fit(
            f"[bold cyan]Market Potential Simulation — {res.get('cohort_label', 'Top-Seller Cohort')}[/bold cyan]\n"
            f"Tags: [bold yellow]{', '.join(tag_list)}[/bold yellow] | "
            f"Price: [bold green]${price:.2f}[/bold green] | "
            f"Target Review Score: [bold]{score:.0f}%[/bold] | "
            f"Comparable Titles: [bold]{res['comparable_count']}/{res.get('catalog_total_count', res['comparable_count'])}[/bold] | "
            f"Bias Risk: [bold {risk_style}]{risk}[/bold {risk_style}]\n\n"
            f"• Conservative (P25): [bold]{res['owners_p25']:,}[/bold] copies  "
            f"([green]${res['net_revenue_p25_usd']:,.0f}[/green] Net USD)\n"
            f"• Expected Median (P50): [bold yellow]{res['owners_p50']:,}[/bold yellow] copies  "
            f"([bold green]${res['net_revenue_p50_usd']:,.0f}[/bold green] Net USD)\n"
            f"• Strong Hit (P75): [bold]{res['owners_p75']:,}[/bold] copies  "
            f"([green]${res['net_revenue_p75_usd']:,.0f}[/green] Net USD)\n"
            f"• Breakout Hit (P90): [bold cyan]{res['owners_p90']:,}[/bold cyan] copies  "
            f"([bold green]${res['net_revenue_p90_usd']:,.0f}[/bold green] Net USD)\n\n"
            f"[dim]{res.get('cohort_disclaimer', '')}[/dim]",
            border_style="green",
        )
    )


@app.command("dashboard")
def dashboard_cmd(
    port: int = typer.Option(8501, "--port", "-p", help="Port to run the Streamlit server on."),
) -> None:
    """Launch the interactive SteamPulse Streamlit web dashboard."""
    app_path = Path(__file__).resolve().parent / "dashboard" / "app.py"
    cmd = [sys.executable, "-m", "streamlit", "run", str(app_path), "--server.port", str(port)]
    console.print(f"[bold cyan]Starting SteamPulse Dashboard on port {port}...[/bold cyan]")
    subprocess.run(cmd, check=True)


@app.command("export-site")
def export_site_cmd(
    output_dir: Path = typer.Option(
        Path("_site"), "--out", "-o", help="Output directory for the static GitHub Pages bundle."
    ),
    db_path: Path = typer.Option(
        DEFAULT_DB_PATH, "--db", help="Path to the local DuckDB database."
    ),
    collect: bool = typer.Option(
        False, "--collect/--no-collect", help="Run live Steam collection before exporting."
    ),
    limit: int = typer.Option(
        100, "--limit", "-n", help="Number of top sellers to collect when --collect is enabled."
    ),
    demo_fallback: bool = typer.Option(
        True,
        "--demo-fallback/--no-demo-fallback",
        help="Use a representative sample catalog if the database is empty.",
    ),
) -> None:
    """Export a standalone interactive HTML/JS dashboard ready for GitHub Pages."""
    from steampulse.dashboard.static_exporter import export_static_site

    if collect:
        db = SteamPulseDB(db_path=db_path)
        pipeline = CollectionPipeline(db=db)
        console.print(
            f"[bold cyan]Collecting Top {limit} Steam Top Sellers before static export...[/bold cyan]"
        )
        asyncio.run(pipeline.collect_top_sellers(limit=limit))

    index_path = export_static_site(
        db_path=db_path,
        output_dir=output_dir,
        allow_demo_fallback=demo_fallback,
    )
    console.print(
        f"[bold green]Static site exported![/bold green] Open [bold]{index_path}[/bold] "
        f"or deploy [bold]{output_dir}[/bold] to GitHub Pages."
    )


if __name__ == "__main__":
    app()
