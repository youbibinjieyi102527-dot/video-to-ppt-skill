"""Safe PPTX delivery, OOXML validation, word-budget & de-AI hygiene audit for video-to-ppt.

Solves three recurring presentation-delivery headaches on Windows:
1. Windows file-lock & WPS safety: checks Office/WPS lock files (`~$*.pptx`, `.~*.pptx`),
   handles same-file in-place verification without SameFileError, writes atomically via temp file +
   os.replace, falls back to an incremented sibling version (*_v2.pptx, *_v3.pptx...) if locked,
   and verifies SHA-256 integrity.
2. Deep recursive slide audit: walks GroupShapes, native tables, and speaker notes to check
   per-slide character budgets (visual slides <= 180 chars, table slides <= 420 chars by default),
   AI-cliché blacklist (strict 0-hit blocking by default, with --allow whitelist for domain terms),
   and word-boundary-aware --ban / --ban-regex tokens (e.g. residual video IDs / single-letter notation).
3. Optional OOXML validation via the installed `pptx` skill validator (UTF-8 safe).

Usage:
    python safe_deliver_pptx.py --src <exported.pptx> --dest <target.pptx> \\
        [--ban BV1xxxx 视频 k] [--allow 冷启动 锚点] \\
        [--max-visual-chars 180] [--max-table-chars 420] [--validate-ooxml] [--no-strict]
"""

import argparse
import hashlib
import os
import pathlib
import re
import shutil
import subprocess
import sys
import zipfile
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE

DEFAULT_AI_CLICHES = [
    "冷启动", "闭环", "痛点", "核心鸿沟", "跨越", "制胜", "算力账本",
    "双刃剑", "翻车模式", "和稀泥", "锚点", "范式", "反直觉",
    "震撼", "赋能", "抓手", "值得注意的是",
]

DEFAULT_MAX_VISUAL_CHARS = 180
DEFAULT_MAX_TABLE_CHARS = 420

def _discover_ooxml_validator() -> pathlib.Path:
    """Locate pptx skill's OOXML validator across common Agent Skills roots."""
    home = pathlib.Path.home()
    candidates = [
        pathlib.Path(__file__).resolve().parents[2] / "pptx" / "scripts" / "office" / "validate.py",
        home / ".agents" / "skills" / "pptx" / "scripts" / "office" / "validate.py",
        home / ".claude" / "skills" / "pptx" / "scripts" / "office" / "validate.py",
        home / ".gemini" / "config" / "skills" / "pptx" / "scripts" / "office" / "validate.py",
    ]
    for p in candidates:
        if p.exists():
            return p
    return candidates[0]


DEFAULT_OOXML_VALIDATOR = _discover_ooxml_validator()


def sha256_file(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest().upper()


def walk_shapes(shapes):
    texts = []
    tables = 0
    for sh in shapes:
        if sh.shape_type == MSO_SHAPE_TYPE.GROUP:
            t, c = walk_shapes(sh.shapes)
            texts.extend(t)
            tables += c
        elif getattr(sh, "has_table", False) and sh.has_table:
            tables += 1
            for row in sh.table.rows:
                for cell in row.cells:
                    texts.append(cell.text)
        elif getattr(sh, "has_text_frame", False) and sh.has_text_frame:
            texts.append(sh.text_frame.text)
    return texts, tables


def _compile_ban_matcher(token: str) -> re.Pattern:
    """Compile boundary-aware matcher for ASCII identifiers/notation and substring matcher for CJK/phrases."""
    if re.fullmatch(r"[A-Za-z0-9_]+", token):
        # Single-letter notation (e.g. 'k') stays case-sensitive so '100K' / 'Q/K/V' aren't false-flagged
        flags = 0 if len(token) == 1 else re.IGNORECASE
        return re.compile(rf"(?<![A-Za-z0-9_]){re.escape(token)}(?![A-Za-z0-9_])", flags)
    return re.compile(re.escape(token), re.IGNORECASE)


def audit_pptx(
    pptx_path: pathlib.Path,
    banned_tokens: list[str],
    max_visual_chars: int = DEFAULT_MAX_VISUAL_CHARS,
    max_table_chars: int = DEFAULT_MAX_TABLE_CHARS,
    allowed_terms: list[str] | None = None,
    banned_regexes: list[str] | None = None,
):
    prs = Presentation(str(pptx_path))
    with zipfile.ZipFile(pptx_path) as zf:
        media_files = [n for n in zf.namelist() if n.startswith("ppt/media/")]

    allow_set = set(allowed_terms or [])
    active_cliches = [c for c in DEFAULT_AI_CLICHES if c not in allow_set]
    ban_matchers = [(tok, _compile_ban_matcher(tok)) for tok in (banned_tokens or []) if tok]
    for rx in (banned_regexes or []):
        if rx:
            ban_matchers.append((f"/{rx}/", re.compile(rx)))

    cliche_hits = []
    banned_hits = []
    verbose_visual_slides = []
    verbose_table_slides = []
    total_tables = 0
    notes_count = 0
    per_slide = []
    total_slides = len(prs.slides)

    for idx, slide in enumerate(prs.slides, 1):
        texts, tbls = walk_shapes(slide.shapes)
        total_tables += tbls
        sbody = " ".join(texts)
        non_ws = len(re.sub(r"\s+", "", sbody))

        ntext = ""
        if slide.has_notes_slide and slide.notes_slide.notes_text_frame:
            ntext = slide.notes_slide.notes_text_frame.text.strip()
            if ntext:
                notes_count += 1

        is_edge = idx in (1, total_slides) and total_slides > 1
        if tbls > 0:
            limit = max_table_chars
            kind = "table"
            over = non_ws > max_table_chars
            if over:
                verbose_table_slides.append((idx, non_ws))
        else:
            limit = max_visual_chars
            kind = "edge" if is_edge else "visual"
            over = (not is_edge) and (non_ws > max_visual_chars)
            if over:
                verbose_visual_slides.append((idx, non_ws))

        per_slide.append((idx, non_ws, tbls, len(re.sub(r"\s+", "", ntext)), kind, limit, over))

        for c in active_cliches:
            if c in sbody:
                cliche_hits.append((f"Slide {idx}", c))
            if c in ntext:
                cliche_hits.append((f"Notes {idx}", c))

        for label, pat in ban_matchers:
            if pat.search(sbody):
                banned_hits.append((f"Slide {idx}", label))
            if pat.search(ntext):
                banned_hits.append((f"Notes {idx}", label))

    return {
        "slides": total_slides,
        "tables": total_tables,
        "media": len(media_files),
        "notes": notes_count,
        "per_slide": per_slide,
        "cliche_hits": cliche_hits,
        "banned_hits": banned_hits,
        "verbose_slides": verbose_visual_slides,
        "verbose_visual_slides": verbose_visual_slides,
        "verbose_table_slides": verbose_table_slides,
        "allowed_terms": sorted(allow_set),
    }


def next_version_path(dest: pathlib.Path) -> pathlib.Path:
    stem = re.sub(r"_v\d+$", "", dest.stem)
    for ver in range(2, 100):
        cand = dest.with_name(f"{stem}_v{ver}{dest.suffix}")
        if not cand.exists():
            return cand
    raise RuntimeError(f"Could not find free version filename for {dest}")


def _has_office_lockfile(dest: pathlib.Path) -> pathlib.Path | None:
    """Detect PowerPoint / WPS Office lock siblings (`~$name.pptx` or `.~name.pptx`)."""
    for cand in (dest.with_name(f"~${dest.name}"), dest.with_name(f".~{dest.name}")):
        if cand.exists():
            return cand
    return None


def safe_copy(src: pathlib.Path, dest: pathlib.Path):
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and src.resolve() == dest.resolve():
        return dest, "IN_PLACE_VERIFIED"

    # Proactive WPS / Office lock-file guard
    if dest.exists() and _has_office_lockfile(dest) is not None:
        alt = next_version_path(dest)
        shutil.copy2(src, alt)
        return alt, "VERSIONED_LOCKFILE_FALLBACK"

    # Atomic replace via sibling temp file, with Windows lock fallback
    tmp_path = dest.with_name(f".{dest.stem}.v2p_tmp_{os.getpid()}{dest.suffix}")
    try:
        shutil.copy2(src, tmp_path)
        try:
            os.replace(tmp_path, dest)
            return dest, "OVERWROTE"
        except (PermissionError, OSError):
            alt = next_version_path(dest)
            os.replace(tmp_path, alt)
            return alt, "VERSIONED_FALLBACK"
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass


def main():
    parser = argparse.ArgumentParser(description="Safe PPTX delivery + de-AI & OOXML audit")
    parser.add_argument("--src", required=True, help="Source exported .pptx path")
    parser.add_argument("--dest", required=True, help="Target destination .pptx path")
    parser.add_argument(
        "--ban",
        nargs="*",
        default=[],
        help="Extra banned tokens (ASCII identifiers/letters use word boundaries; CJK/phrases use substring)",
    )
    parser.add_argument("--ban-regex", nargs="*", default=[], help="Extra raw regex patterns to ban")
    parser.add_argument(
        "--allow",
        nargs="*",
        default=[],
        help="Domain terms to exempt from DEFAULT_AI_CLICHES (e.g. --allow 冷启动 锚点 范式)",
    )
    parser.add_argument(
        "--max-visual-chars",
        type=int,
        default=DEFAULT_MAX_VISUAL_CHARS,
        help=f"Advisory char threshold for non-table content slides (default: {DEFAULT_MAX_VISUAL_CHARS})",
    )
    parser.add_argument(
        "--max-table-chars",
        type=int,
        default=DEFAULT_MAX_TABLE_CHARS,
        help=f"Advisory char threshold for native-table content slides (default: {DEFAULT_MAX_TABLE_CHARS})",
    )
    parser.add_argument("--validate-ooxml", action="store_true", help="Run pptx skill OOXML validator")
    strict_grp = parser.add_mutually_exclusive_group()
    strict_grp.add_argument(
        "--strict",
        dest="strict",
        action="store_true",
        help="Block delivery if AI clichés or banned tokens are found (default: enabled)",
    )
    strict_grp.add_argument(
        "--no-strict",
        dest="strict",
        action="store_false",
        help="Warn only instead of blocking delivery when AI clichés or banned tokens are found",
    )
    parser.set_defaults(strict=True)
    args = parser.parse_args()

    src = pathlib.Path(args.src)
    dest = pathlib.Path(args.dest)
    if not src.exists():
        print(f"[ERROR] Source PPTX not found: {src}", file=sys.stderr)
        sys.exit(2)

    if args.validate_ooxml:
        if DEFAULT_OOXML_VALIDATOR.exists():
            try:
                res = subprocess.run(
                    [sys.executable, str(DEFAULT_OOXML_VALIDATOR), str(src)],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=60,
                )
            except subprocess.TimeoutExpired:
                print("[ERROR] OOXML validator timed out after 60s.", file=sys.stderr)
                sys.exit(4)
            print("=== OOXML Validation ===")
            print((res.stdout or res.stderr).strip())
            if res.returncode != 0:
                sys.exit(res.returncode)
        else:
            print(f"[WARN] OOXML validator not found at {DEFAULT_OOXML_VALIDATOR}")

    report = audit_pptx(
        src,
        args.ban,
        max_visual_chars=args.max_visual_chars,
        max_table_chars=args.max_table_chars,
        allowed_terms=args.allow,
        banned_regexes=args.ban_regex,
    )
    print("\n=== Hygiene & Structure Audit ===")
    print(
        f"Slides={report['slides']} | NativeTables={report['tables']} "
        f"| Media={report['media']} | Notes={report['notes']} | Strict={args.strict}"
    )
    if report["allowed_terms"]:
        print(f"ALLOWED_DOMAIN_TERMS={report['allowed_terms']}")
    for idx, chars, tbls, nchars, kind, limit, over in report["per_slide"]:
        if kind == "edge":
            budget_tag = "edge"
        else:
            budget_tag = f"{kind} >{limit} OVER" if over else f"{kind} <={limit} OK"
        print(
            f"  Slide {idx:02d}: on-slide={chars:3d} chars [{budget_tag}] "
            f"| tables={tbls} | notes={nchars:3d} chars"
        )
    print(f"AI_CLICHES={report['cliche_hits']}")
    print(f"BANNED_HITS={report['banned_hits']}")
    if report["verbose_visual_slides"]:
        print(f"[ADVISORY] Visual slides > {args.max_visual_chars} chars: {report['verbose_visual_slides']}")
    if report["verbose_table_slides"]:
        print(f"[ADVISORY] Table slides > {args.max_table_chars} chars: {report['verbose_table_slides']}")

    if args.strict and (report["cliche_hits"] or report["banned_hits"]):
        print(
            "[ERROR] Strict hygiene check failed (delivery blocked). "
            "Fix the matched phrases above, whitelist domain terms via --allow, or pass --no-strict for drafts.",
            file=sys.stderr,
        )
        sys.exit(1)

    saved, mode = safe_copy(src, dest)
    h_src = sha256_file(src)
    h_dst = sha256_file(saved)
    print("\n=== Safe Delivery ===")
    print(f"SAVE_MODE={mode}")
    print(f"SAVED_PATH={saved}")
    print(f"SHA256_MATCH={h_src == h_dst} ({h_dst})")


if __name__ == "__main__":
    main()
