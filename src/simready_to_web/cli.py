"""Command-line interface for simready-to-web."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any, Sequence

from . import __version__
from .catalog import catalog_stats, resolve_assets, search
from .doctor import format_doctor_text, run_doctor
from .export import build_report, dry_run_batch, ensure_export_tooling, export_one
from .presets import list_presets
from .render import render_sheet, render_thumbs
from .tools import ToolingError
from .util import dump_json, eprint, write_json


EXIT_OK = 0
EXIT_USAGE = 2
EXIT_TOOLING = 3
EXIT_PARTIAL = 4
EXIT_FAILED = 1


def _add_json_flag(p: argparse.ArgumentParser) -> None:
    p.add_argument(
        "--json",
        action="store_true",
        help="Emit machine-readable JSON on stdout (diagnostics on stderr)",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="simready-to-web",
        description=(
            "Turn NVIDIA SimReady USD robotics assets into compact Three.js GLBs "
            "with Safe USD transform restoration and attribute-aware simplification."
        ),
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    # doctor
    p_doc = sub.add_parser("doctor", help="Check Python / USD / Blender / Node prerequisites")
    _add_json_flag(p_doc)

    # search
    p_search = sub.add_parser("search", help="Offline search over the bundled 3,285-asset catalog")
    p_search.add_argument("query", help="Substring to match against asset names / categories")
    p_search.add_argument("--category", "-c", help="Filter by category prefix")
    p_search.add_argument("--limit", "-n", type=int, default=25, help="Max results (default: 25)")
    _add_json_flag(p_search)

    # export
    p_exp = sub.add_parser(
        "export",
        help="Selective HF download + Safe USD→GLB export",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Presets (ladder: original → safe → balanced → retro):\n"
            "  original 512px WebP, no Meshopt (full triangles)\n"
            "  safe     256px WebP, error=0.008, lock borders (default)\n"
            "  balanced 192px WebP, slightly stronger simplification\n"
            "  retro    128px WebP, PS2-leaning decimation\n"
        ),
    )
    p_exp.add_argument("assets", nargs="*", help="Asset name(s) from the SimReady catalog")
    p_exp.add_argument("--from-file", type=Path, help="Text file with one asset name per line")
    p_exp.add_argument(
        "--preset",
        choices=["original", "safe", "balanced", "retro"],
        default="safe",
        help="Quality preset: original|safe|balanced|retro (default: safe)",
    )
    p_exp.add_argument("--tex-size", type=int, help="Override texture size (px)")
    p_exp.add_argument("--webp-quality", type=int, help="Override WebP quality 1-100")
    p_exp.add_argument("--error", type=float, help="Override Meshopt relative error")
    p_exp.add_argument("--out", type=Path, default=Path("./out"), help="Output directory (default: ./out)")
    p_exp.add_argument("--max-mb", type=float, default=200.0, help="Per-asset selective download cap")
    p_exp.add_argument("--thumbs", action="store_true", help="Render 256×256 transparent WebP thumbnails")
    p_exp.add_argument("--sheet", action="store_true", help="Render a Three.js contact sheet of the batch")
    p_exp.add_argument(
        "--dry-run",
        action="store_true",
        help="Estimate selective vs full download MB without downloading or running Blender",
    )
    p_exp.add_argument(
        "--offline",
        action="store_true",
        help="Reuse cached HF trees + local raw files (no network)",
    )
    _add_json_flag(p_exp)

    # presets (convenience)
    p_presets = sub.add_parser("presets", help="List built-in export presets")
    _add_json_flag(p_presets)

    return parser


def cmd_doctor(args: argparse.Namespace) -> int:
    report = run_doctor()
    if args.json:
        print(dump_json(report.to_dict()))
    else:
        print(format_doctor_text(report))
    return EXIT_OK if report.ok else EXIT_TOOLING


def cmd_search(args: argparse.Namespace) -> int:
    try:
        hits = search(args.query, category=args.category, limit=args.limit)
    except ValueError as exc:
        eprint(f"error: {exc}")
        return EXIT_USAGE
    stats = catalog_stats()
    payload = {
        "query": args.query,
        "category": args.category,
        "limit": args.limit,
        "count": len(hits),
        "catalog_asset_count": stats["asset_count"],
        "results": [h.to_dict() for h in hits],
    }
    if args.json:
        print(dump_json(payload))
    else:
        if not hits:
            print("No matches.")
            return EXIT_OK
        # group by category
        by_cat: dict[str, list[str]] = {}
        for h in hits:
            by_cat.setdefault(h.category, []).append(h.name)
        for cat, names in by_cat.items():
            print(f"[{cat}]")
            for n in names:
                print(f"  {n}")
        print(f"\n{len(hits)} result(s) · catalog {stats['asset_count']} assets")
    return EXIT_OK


def cmd_presets(args: argparse.Namespace) -> int:
    presets = [p.to_dict() for p in list_presets()]
    if args.json:
        print(dump_json({"presets": presets}))
    else:
        for p in presets:
            print(f"{p['name']:10}  tex={p['tex_size']}px  error={p['error']}  {p['description']}")
    return EXIT_OK


def cmd_export(args: argparse.Namespace) -> int:
    try:
        assets = resolve_assets(args.assets, from_file=args.from_file)
    except ValueError as exc:
        eprint(f"error: {exc}")
        return EXIT_USAGE

    if args.error is not None and not (0 <= args.error <= 1):
        eprint("error: --error must be between 0 and 1")
        return EXIT_USAGE
    if args.tex_size is not None and args.tex_size < 16:
        eprint("error: --tex-size must be >= 16")
        return EXIT_USAGE

    out = args.out.resolve()
    raw_dir = out / "raw"
    work_dir = out / "work"
    originals_dir = out / "originals"
    glb_dir = out / "glb"
    tree_cache = out / "trees"

    if args.dry_run:
        payload = dry_run_batch(assets, offline=args.offline, tree_cache=tree_cache)
        if args.json:
            print(dump_json(payload))
        else:
            for item in payload["items"]:
                if item.get("status") == "ok":
                    print(
                        f"{item['asset']}: selective {item['selective_download_mb']} MB "
                        f"(full {item['full_download_mb']} MB, saves {item['savings_mb']} MB)"
                    )
                else:
                    print(f"{item['asset']}: FAILED — {item.get('error')}")
            t = payload["totals"]
            print(
                f"\nTotals: selective {t['selective_download_mb']} MB · "
                f"full {t['full_download_mb']} MB · saves {t['savings_mb']} MB"
            )
        failed = payload["totals"]["failed"]
        if failed == 0:
            return EXIT_OK
        return EXIT_PARTIAL if failed < len(assets) else EXIT_FAILED

    try:
        ensure_export_tooling()
    except ToolingError as exc:
        eprint(str(exc))
        eprint("Run: simready-to-web doctor")
        if args.json:
            print(dump_json({"ok": False, "error": str(exc)}))
        return EXIT_TOOLING

    records: list[dict[str, Any]] = []
    for asset in assets:
        rec = export_one(
            asset,
            out_dir=glb_dir,
            raw_dir=raw_dir,
            work_dir=work_dir,
            originals_dir=originals_dir,
            preset_name=args.preset,
            tex_size=args.tex_size,
            webp_quality=args.webp_quality,
            error=args.error,
            offline=args.offline,
            max_mb=args.max_mb,
            tree_cache=tree_cache,
        )
        records.append(rec)
        # Persist partial report after every item
        report = build_report(records)
        write_json(out / "report.json", report)

    report = build_report(records)

    thumbs_meta = []
    sheet_path = None
    if args.thumbs:
        try:
            thumbs_meta = render_thumbs(records, out / "thumbs")
            report["thumbs"] = thumbs_meta
        except Exception as exc:  # noqa: BLE001
            eprint(f"thumbs failed: {exc}")
            report.setdefault("issues", []).append(f"thumbs: {exc}")

    if args.sheet:
        try:
            sheet_path = out / "sheet.png"
            render_sheet(out / "report.json", glb_dir, sheet_path)
            report["sheet"] = str(sheet_path)
        except Exception as exc:  # noqa: BLE001
            eprint(f"sheet failed: {exc}")
            report.setdefault("issues", []).append(f"sheet: {exc}")

    write_json(out / "report.json", report)

    if args.json:
        # Keep stdout lean — drop bulky validation matrices
        lean_items = []
        for item in report["items"]:
            lean = {k: v for k, v in item.items() if k not in {"validation"}}
            if "verification" in lean:
                lean["verification"] = {
                    "bounds_passed": lean["verification"].get("bounds", {}).get("passed"),
                    "textures_passed": lean["verification"].get("textures", {}).get("passed"),
                    "draco": lean["verification"].get("compression", {}).get("draco"),
                    "triangles": lean["verification"].get("triangles"),
                }
            lean_items.append(lean)
        print(
            dump_json(
                {
                    "ok": report["totals"]["failed"] == 0,
                    "preset": args.preset,
                    "out": str(out),
                    "items": lean_items,
                    "totals": report["totals"],
                    "thumbs": thumbs_meta or None,
                    "sheet": str(sheet_path) if sheet_path else None,
                }
            )
        )
    else:
        for item in records:
            if item["status"] == "ok":
                print(
                    f"OK  {item['asset']}: {item.get('safe_tris')} tris · "
                    f"{item.get('final_glb_kb')} KB · {item.get('export_seconds')}s"
                )
            else:
                print(f"ERR {item['asset']}: {'; '.join(item.get('issues') or [])}")
        t = report["totals"]
        print(
            f"\nTotals: {t['ok']} ok / {t['failed']} failed · "
            f"{t['final_glb_kb']} KB · avg {t['average_final_glb_kb']} KB · "
            f"{t['export_seconds']}s"
        )
        print(f"Report: {out / 'report.json'}")

    failed = report["totals"]["failed"]
    if failed == 0:
        return EXIT_OK
    return EXIT_PARTIAL if failed < len(assets) else EXIT_FAILED


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    handlers = {
        "doctor": cmd_doctor,
        "search": cmd_search,
        "export": cmd_export,
        "presets": cmd_presets,
    }
    return handlers[args.command](args)


if __name__ == "__main__":
    raise SystemExit(main())
