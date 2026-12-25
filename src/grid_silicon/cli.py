"""Command-line interface for the grid-silicon v0.1 pilot."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .ercot import (
    compare_system_load,
    default_fixture_dir,
    load_evidence,
    load_observations,
    load_queue,
    require_live_fetch_allowed,
)
from .report import read_jsonl, write_jsonl
from .scoring import build_report_rows
from .validation import validate_reports


def _repo_root() -> Path:
    return Path.cwd()


def _latest_report(root: Path) -> Path | None:
    reports = sorted((root / "reports").glob("*.jsonl"))
    return reports[-1] if reports else None


def _run_system_load(args: argparse.Namespace) -> int:
    path = _repo_root() / "data/ercot-approved-load.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    print(data["scope"])
    if args.compare:
        try:
            print(compare_system_load(data["observations"], *args.compare))
        except ValueError as exc:
            raise SystemExit(str(exc)) from exc
    print(f"{'month':<9}{'approved MW':>13}{'sum of peaks MW':>18}{'remainder MW':>16}")
    for row in data["observations"]:
        approved = row["approved_mw"]
        observed = row["observed_peak_sum_mw"]
        print(f"{row['month']:<9}{approved:>13,}{observed:>18,}{approved - observed:>16,}")
    print(f"Source: {data['source_title']} ({data['published_on']})\n{data['source_url']}")
    print(f"November observation (published 2026-12-17): {data['november_source']}")
    notice = data["approval_notice"]
    print(f"Approvals (notice of {notice['published_on']}): {notice['finding']} {notice['limit']}\n{notice['source_url']}")
    return 0


def _run_show(args: argparse.Namespace) -> int:
    """Print a readable, ranked view of a generated report (no args needed)."""
    root = _repo_root()
    path = Path(args.report) if args.report else _latest_report(root)
    if path is None or not path.is_file():
        raise SystemExit("no report found under reports/*.jsonl — run `ingest --month <m> --dry-run` first")
    try:
        rows = read_jsonl(path)
    except (OSError, ValueError) as exc:
        raise SystemExit(f"cannot read report {path}: {exc}") from None
    if not rows:
        raise SystemExit(f"{path} has no report rows")
    rows.sort(key=lambda r: r.get("phantom_mw", 0), reverse=True)
    print(f"grid-silicon — datacenter-load realness, {path.stem} ({rows[0].get('iso', '?').upper()})")
    if all(r.get("source_mode") == "fixture" for r in rows):
        print("Illustrative project fixture. Read ERCOT's published system observations with `system-load`.")
    print(f"{len(rows)} project(s), ranked by phantom MW (announced minus observed-energized)\n")
    header = f"{'project':<28} {'county':<10} {'announced':>10} {'energized':>10} {'phantom':>9} {'realness':>9}  status"
    print(header)
    print("-" * len(header))
    for r in rows:
        print(
            f"{r.get('project_name', r['project_id'])[:28]:<28} "
            f"{r.get('county', '?')[:10]:<10} "
            f"{r.get('mw_announced', 0):>8.0f}MW "
            f"{r.get('mw_observed_energized', 0):>8.0f}MW "
            f"{r.get('phantom_mw', 0):>7.0f}MW "
            f"{r.get('realness_score', 0):>8}/100  "
            f"{r.get('status_code', '?')}"
        )
    worst = rows[0]
    print(
        f"\nbiggest gap: {worst.get('project_name', worst['project_id'])} in {worst.get('county')} county — "
        f"{worst.get('phantom_mw', 0):.0f}MW announced but not yet energized "
        f"({len(worst.get('evidence_ids', []))} sourced evidence rows). realness {worst.get('realness_score')}/100."
    )
    return 0



def _as_number(row: dict[str, object], key: str) -> float:
    value = row.get(key, 0)
    if isinstance(value, (int, float)):
        return float(value)
    return 0.0


def _rows_by_project(rows: list[dict[str, object]]) -> dict[str, dict[str, object]]:
    out: dict[str, dict[str, object]] = {}
    for row in rows:
        project_id = row.get("project_id")
        if isinstance(project_id, str) and project_id:
            out[project_id] = row
    return out


def _run_compare(args: argparse.Namespace) -> int:
    before_path = Path(args.before)
    after_path = Path(args.after)
    try:
        before_rows = read_jsonl(before_path)
        after_rows = read_jsonl(after_path)
    except (OSError, ValueError) as exc:
        raise SystemExit(f"cannot read comparison report: {exc}") from None
    before_by_project = _rows_by_project(before_rows)
    after_by_project = _rows_by_project(after_rows)
    project_ids = sorted(set(before_by_project) & set(after_by_project))
    if not project_ids:
        raise SystemExit("no overlapping project_id values between the two reports")

    before_month = before_rows[0].get("month", before_path.stem) if before_rows else before_path.stem
    after_month = after_rows[0].get("month", after_path.stem) if after_rows else after_path.stem
    total_before = sum(_as_number(row, "phantom_mw") for row in before_by_project.values())
    total_after = sum(_as_number(row, "phantom_mw") for row in after_by_project.values())
    total_delta = total_after - total_before

    comparisons = []
    for project_id in project_ids:
        previous = before_by_project[project_id]
        current = after_by_project[project_id]
        comparisons.append((
            abs(_as_number(current, "phantom_mw") - _as_number(previous, "phantom_mw")),
            project_id,
            previous,
            current,
        ))
    comparisons.sort(reverse=True)

    print(f"grid-silicon - month-over-month delta, {before_month} -> {after_month}")
    print(f"{len(project_ids)} overlapping project(s); total phantom delta {total_delta:+.0f}MW\n")
    header = f"{'project':<28} {'energized':>18} {'phantom':>18} {'score':>13}  movement"
    print(header)
    print("-" * len(header))
    for _magnitude, project_id, previous, current in comparisons:
        observed_delta = _as_number(current, "mw_observed_energized") - _as_number(previous, "mw_observed_energized")
        phantom_delta = _as_number(current, "phantom_mw") - _as_number(previous, "phantom_mw")
        score_delta = _as_number(current, "realness_score") - _as_number(previous, "realness_score")
        if phantom_delta < 0:
            movement = "less phantom"
        elif phantom_delta > 0:
            movement = "more phantom"
        else:
            movement = "flat"
        print(
            f"{str(current.get('project_name', project_id))[:28]:<28} "
            f"{observed_delta:>+15.0f}MW "
            f"{phantom_delta:>+15.0f}MW "
            f"{score_delta:>+10.0f}pts  "
            f"{movement}"
        )
    return 0


def _run_ingest(args: argparse.Namespace) -> int:
    root = _repo_root()
    if args.iso != "ercot":
        raise SystemExit("v0.1 supports --iso ercot only")
    if not args.dry_run:
        require_live_fetch_allowed(user_agent=args.user_agent)
    fixture_dir = Path(args.fixture_dir) if args.fixture_dir else default_fixture_dir(root, args.month)
    try:
        queue = load_queue(fixture_dir / "queue.csv")
        observations = load_observations(fixture_dir / "energization.csv")
        evidence = load_evidence(fixture_dir / "evidence.csv")
    except FileNotFoundError as exc:
        # missing dir/file: point the caller at how to supply fixtures rather than dumping a traceback
        raise SystemExit(
            f"fixture not found: {exc}. Pass --fixture-dir or place CSVs under "
            f"data/fixtures/ercot/<month>/"
        ) from None
    except (OSError, ValueError) as exc:
        # unreadable path (e.g. a dir where a CSV was expected) or a bad CSV value
        raise SystemExit(f"cannot read fixture in {fixture_dir}: {exc}") from None
    rows = build_report_rows(
        month=args.month,
        projects=queue,
        observations=observations,
        evidence_by_project=evidence,
        source_mode="fixture" if args.dry_run else "live",
    )
    out = Path(args.out) if args.out else root / "reports" / f"{args.month}.jsonl"
    write_jsonl(rows, out)
    print(f"wrote {len(rows)} row(s) to {out}")
    for row in rows:
        print(
            f"{row.project_id}: score={row.realness_score} "
            f"announced={row.mw_announced:.0f}MW observed={row.mw_observed_energized:.0f}MW"
        )
    return 0


def _run_validate(_args: argparse.Namespace) -> int:
    errors = validate_reports(_repo_root())
    if errors:
        for error in errors:
            print(f"ERROR: {error}")
        return 1
    print("valid: reports")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="grid_silicon")
    sub = parser.add_subparsers(dest="command", required=True)
    ingest = sub.add_parser("ingest", help="ingest ERCOT fixture or future live source")
    ingest.add_argument("--iso", default="ercot")
    ingest.add_argument("--month", required=True)
    ingest.add_argument("--dry-run", action="store_true", help="use committed fixture data")
    ingest.add_argument("--fixture-dir", default=None)
    ingest.add_argument("--out", default=None)
    ingest.add_argument(
        "--user-agent",
        default="grid-silicon/0.1 contact: github.com/AthenaTheOwl/grid-silicon",
    )
    ingest.set_defaults(func=_run_ingest)
    validate = sub.add_parser("validate", help="validate generated reports")
    validate.set_defaults(func=_run_validate)
    show = sub.add_parser("show", help="print a readable ranked view of the latest report")
    show.add_argument("--report", default=None, help="path to a report jsonl (default: latest under reports/)")
    show.set_defaults(func=_run_show)
    system = sub.add_parser("system-load", help="show ERCOT's measured aggregate load and approved MW by month")
    system.add_argument("--compare", nargs=2, metavar=("START", "END"), help="compare months in YYYY-MM format")
    system.set_defaults(func=_run_system_load)
    compare = sub.add_parser("compare", help="compare two monthly reports by project_id")
    compare.add_argument("--before", required=True, help="earlier reports/<month>.jsonl file")
    compare.add_argument("--after", required=True, help="later reports/<month>.jsonl file")
    compare.set_defaults(func=_run_compare)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))
