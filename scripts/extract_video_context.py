"""Subtitle-first, cache-aware video context extractor for video-to-ppt.

Implements a 4-tier extraction waterfall to minimize slow manual browser scrubbing:
  Tier 0: Source-verified cache check — reuses `<out_dir>/video_notes.md` only when it matches
          the requested video URL / local source (unless --force).
  Tier 1: Subtitle & chapter extraction via `yt-dlp` (prefers zh-Hans/zh-CN/zh/ai-zh/en CC & AI subs,
          with full suffix-prefix deduplication for YouTube 2-line rolling VTT captions).
  Tier 2: Optional ASR fallback via `faster-whisper` when no subtitles exist (or for local video files).
  Tier 3: Optional `ffmpeg` keyframe extraction: scene-change detection (`gt(scene,thr)`) with
          automatic chapter/uniform-interval fallback for static chalkboard/whiteboard lectures.
  Tier 4: Graceful `browser` subagent fallback — initializes a structured `video_notes.md` skeleton
          and reports missing optional tools without crashing.

Guardrail:
  If yt-dlp encounters a login wall, paywall, anti-bot check, or CAPTCHA on ANY step, this script
  stops immediately with STATUS=BLOCKED_AUTH_OR_CAPTCHA and never attempts to bypass restrictions.

Usage:
    python extract_video_context.py --url "<Bilibili/YouTube URL>" --out-dir "<proj_dir>" [--keyframes]
    python extract_video_context.py --from-subtitle "<subs.vtt|srt|json>" --out-dir "<proj_dir>"
    python extract_video_context.py --from-video "<lecture.mp4>" --out-dir "<proj_dir>" --keyframes
    python extract_video_context.py --check-tools
"""

import argparse
import datetime
import html
import importlib.util
import json
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.parse


AUTH_BLOCK_PATTERNS = [
    "sign in to confirm",
    "confirm you’re not a bot",
    "confirm you're not a bot",
    "login required",
    "members-only",
    "join this channel",
    "private video",
    "captcha",
    "verify you are human",
    "http error 403",
    "http error 412",
    "requires authentication",
    "need login",
    "需要登录",
    "大会员",
    "验证码",
]

_TRACKING_QUERY_PARAMS = {
    "spm_id_from", "vd_source", "from_spmid", "share_source", "share_medium",
    "share_plat", "share_session_id", "share_tag", "bbid", "ts", "si", "feature", "pp", "t",
}


def fmt_ts(seconds: float) -> str:
    sec = max(0, int(round(seconds)))
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    if h > 0:
        return f"{h:02d}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


def fmt_ts_filename(seconds: float) -> str:
    sec = max(0, int(round(seconds)))
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    if h > 0:
        return f"kf_{h:02d}h{m:02d}m{s:02d}s.png"
    return f"kf_{m:02d}m{s:02d}s.png"


def parse_ts_to_seconds(ts: str) -> float:
    ts = ts.strip().replace(",", ".")
    parts = ts.split(":")
    try:
        if len(parts) == 3:
            return int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
        if len(parts) == 2:
            return int(parts[0]) * 60 + float(parts[1])
        return float(parts[0])
    except ValueError:
        return 0.0


def normalize_source_key(url: str | None = None, from_subtitle: str | None = None, from_video: str | None = None) -> str:
    """Build a canonical source key so cache hits only occur for the exact same video/source."""
    parts = []
    if url:
        parsed = urllib.parse.urlsplit(url.strip())
        if parsed.scheme and parsed.netloc:
            kept_q = [
                (k, v)
                for k, v in urllib.parse.parse_qsl(parsed.query, keep_blank_values=False)
                if k.lower() not in _TRACKING_QUERY_PARAMS
            ]
            kept_q.sort()
            norm_path = parsed.path.rstrip("/")
            norm_url = urllib.parse.urlunsplit((
                parsed.scheme.lower(),
                parsed.netloc.lower(),
                norm_path,
                urllib.parse.urlencode(kept_q),
                "",
            ))
            parts.append(f"url:{norm_url}")
        else:
            parts.append(f"url:{url.strip()}")
    if from_subtitle:
        parts.append(f"sub:{pathlib.Path(from_subtitle).resolve()}")
    if from_video:
        parts.append(f"vid:{pathlib.Path(from_video).resolve()}")
    return "|".join(parts)


def detect_tools() -> dict:
    yt_dlp_bin = shutil.which("yt-dlp")
    yt_dlp_mod = importlib.util.find_spec("yt_dlp") is not None
    ffmpeg_bin = shutil.which("ffmpeg")
    ffprobe_bin = shutil.which("ffprobe")
    faster_whisper_mod = importlib.util.find_spec("faster_whisper") is not None
    return {
        "yt_dlp_cmd": [yt_dlp_bin] if yt_dlp_bin else ([sys.executable, "-m", "yt_dlp"] if yt_dlp_mod else None),
        "has_yt_dlp": bool(yt_dlp_bin or yt_dlp_mod),
        "ffmpeg_bin": ffmpeg_bin,
        "ffprobe_bin": ffprobe_bin,
        "has_ffmpeg": bool(ffmpeg_bin),
        "has_faster_whisper": faster_whisper_mod,
    }


def _looks_auth_blocked(output: str) -> bool:
    low = (output or "").lower()
    return any(pat in low for pat in AUTH_BLOCK_PATTERNS)


def _run_cmd(cmd: list[str], timeout: int = 120):
    """Run an external command safely with UTF-8 decoding and timeout protection."""
    try:
        res = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
        return res.returncode, res.stdout or "", res.stderr or "", False
    except subprocess.TimeoutExpired as exc:
        out = exc.stdout if isinstance(exc.stdout, str) else ""
        err = exc.stderr if isinstance(exc.stderr, str) else ""
        return 124, out, f"{err}\n[TIMEOUT] Command exceeded {timeout}s: {' '.join(cmd[:4])}".strip(), True


def _clean_caption_text(raw: str) -> str:
    # Remove WebVTT inline timing tags (<00:01:02.345>) and HTML markup
    s = re.sub(r"<\d{2}:\d{2}:\d{2}\.\d{3}>", "", raw)
    s = re.sub(r"</?[^>]+>", "", s)
    s = html.unescape(s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _has_non_ascii(s: str) -> bool:
    return any(ord(ch) > 127 for ch in s)


def _strip_rolling_overlap(prev: str, curr: str) -> str:
    """Remove exact, prefix, and suffix-prefix rolling-caption overlap (e.g. YouTube 2-line VTT)."""
    if not prev:
        return curr
    if curr == prev or curr in prev:
        return ""
    if curr.startswith(prev):
        return curr[len(prev):].strip()

    max_k = min(len(prev), len(curr))
    for k in range(max_k, 3, -1):
        prefix = curr[:k]
        if not prev.endswith(prefix):
            continue
        # For pure ASCII/Latin text, require clean word boundaries so words aren't chopped in half
        if not _has_non_ascii(prefix):
            prev_boundary = (k == len(prev)) or prev[len(prev) - k - 1].isspace()
            curr_boundary = (k == len(curr)) or curr[k].isspace()
            if not (prev_boundary and curr_boundary):
                continue
        return curr[k:].strip()
    return curr


def _dedup_and_merge_cues(cues: list[tuple[float, str]], group_window_s: float = 20.0) -> list[tuple[float, str]]:
    """Remove rolling-caption duplicates and merge short consecutive fragments into readable blocks."""
    cleaned = []
    prev_text = ""
    for start_s, text in cues:
        t = _clean_caption_text(text)
        if not t:
            continue
        delta = _strip_rolling_overlap(prev_text, t)
        prev_text = t
        if delta:
            cleaned.append((start_s, delta))

    if not cleaned:
        return []

    merged = []
    block_start, first_txt = cleaned[0]
    buf = [first_txt]
    buf_len = len(first_txt)
    for start_s, txt in cleaned[1:]:
        if (start_s - block_start) >= group_window_s or buf_len >= 120:
            merged.append((block_start, " ".join(buf)))
            block_start = start_s
            buf = [txt]
            buf_len = len(txt)
        else:
            buf.append(txt)
            buf_len += len(txt) + 1
    if buf:
        merged.append((block_start, " ".join(buf)))
    return merged


def parse_subtitle_file(sub_path: pathlib.Path) -> list[tuple[float, str]]:
    """Parse .vtt, .srt, YouTube .json3, or Bilibili subtitle .json into [(start_sec, text), ...]."""
    suffix = sub_path.suffix.lower()
    raw = sub_path.read_text(encoding="utf-8", errors="replace")
    cues: list[tuple[float, str]] = []

    if suffix in (".json", ".json3"):
        data = json.loads(raw)
        if isinstance(data, dict) and "events" in data:
            for ev in data["events"]:
                segs = ev.get("segs") or []
                txt = "".join(str(s.get("utf8", "")) for s in segs).strip()
                if txt:
                    cues.append((float(ev.get("tStartMs", 0)) / 1000.0, txt))
        elif isinstance(data, dict) and "body" in data:
            for item in data["body"]:
                txt = str(item.get("content", "")).strip()
                if txt:
                    cues.append((float(item.get("from", 0.0)), txt))
        elif isinstance(data, list):
            for item in data:
                if isinstance(item, dict) and "content" in item:
                    cues.append((float(item.get("from", item.get("start", 0.0))), str(item["content"])))
        return _dedup_and_merge_cues(cues)

    # VTT / SRT parser
    lines = raw.splitlines()
    time_re = re.compile(
        r"(\d{1,2}:\d{2}:\d{2}[.,]\d{3}|\d{1,2}:\d{2}[.,]\d{3})\s*-->\s*(\d{1,2}:\d{2}:\d{2}[.,]\d{3}|\d{1,2}:\d{2}[.,]\d{3})"
    )
    i = 0
    n = len(lines)
    while i < n:
        m = time_re.search(lines[i])
        if m:
            start_s = parse_ts_to_seconds(m.group(1))
            i += 1
            txt_lines = []
            while i < n and lines[i].strip():
                txt_lines.append(lines[i].strip())
                i += 1
            if txt_lines:
                cues.append((start_s, " ".join(txt_lines)))
        else:
            i += 1
    return _dedup_and_merge_cues(cues)


def _probe_video_duration(video_path: pathlib.Path, ffmpeg_bin: str, ffprobe_bin: str | None = None, timeout: int = 30) -> float:
    """Probe local video duration in seconds via ffprobe or ffmpeg stderr."""
    if ffprobe_bin:
        rc, out, _, _ = _run_cmd(
            [ffprobe_bin, "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(video_path)],
            timeout=timeout,
        )
        if rc == 0 and out.strip():
            try:
                return max(0.0, float(out.strip().splitlines()[0]))
            except ValueError:
                pass
    _, _, err, _ = _run_cmd([ffmpeg_bin, "-hide_banner", "-i", str(video_path)], timeout=timeout)
    m = re.search(r"Duration:\s*(\d{2}:\d{2}:\d{2}\.\d+)", err)
    if m:
        return parse_ts_to_seconds(m.group(1))
    return 0.0


def extract_keyframes_ffmpeg(
    video_path: pathlib.Path,
    frames_dir: pathlib.Path,
    ffmpeg_bin: str,
    ffprobe_bin: str | None = None,
    scene_threshold: float = 0.30,
    max_keyframes: int = 24,
    min_keyframes: int = 3,
    chapters: list[dict] | None = None,
    duration_hint: float = 0.0,
    timeout: int = 300,
) -> list[tuple[float, pathlib.Path]]:
    """Run ffmpeg scene-change detection with chapter/interval fallback for static whiteboard videos."""
    frames_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="v2p_kf_") as tmp:
        tmp_dir = pathlib.Path(tmp)
        pattern = str(tmp_dir / "raw_%05d.png")
        vf = f"select='gt(scene,{scene_threshold:.2f})',showinfo"
        cmd = [
            ffmpeg_bin, "-hide_banner", "-i", str(video_path),
            "-vf", vf, "-vsync", "vfr", pattern,
        ]
        _, _, err, timed_out = _run_cmd(cmd, timeout=timeout)
        if timed_out:
            print(f"[WARN] ffmpeg scene detection timed out after {timeout}s.", file=sys.stderr)

        raw_files = sorted(tmp_dir.glob("raw_*.png"))
        pts_matches = [float(x) for x in re.findall(r"pts_time:([\d.]+)", err)]

        paired: list[tuple[float, pathlib.Path]] = []
        for idx, fpath in enumerate(raw_files):
            ts = pts_matches[idx] if idx < len(pts_matches) else float(idx)
            paired.append((ts, fpath))

        # Static-whiteboard fallback: when scene cuts are sparse (< min_keyframes), sample by chapters or uniform intervals
        if len(paired) < min_keyframes:
            dur = duration_hint if duration_hint > 0 else _probe_video_duration(video_path, ffmpeg_bin, ffprobe_bin)
            fallback_ts: list[float] = []
            if chapters and len(chapters) >= min_keyframes:
                for ch in chapters:
                    st = float(ch.get("start_time", 0.0))
                    ed = float(ch.get("end_time", st))
                    fallback_ts.append(st + min(8.0, max(0.0, (ed - st) * 0.35)))
            elif dur > 0:
                n_fb = min(max_keyframes, max(6, int(dur // 30)))
                fallback_ts = [dur * (0.05 + 0.90 * i / max(n_fb - 1, 1)) for i in range(n_fb)]

            if len(fallback_ts) > max_keyframes and max_keyframes > 0:
                step = len(fallback_ts) / float(max_keyframes)
                fallback_ts = [fallback_ts[int(i * step)] for i in range(max_keyframes)]

            existing_ts = [ts for ts, _ in paired]
            for fb_i, ts in enumerate(fallback_ts):
                if any(abs(ts - ets) < 3.0 for ets in existing_ts):
                    continue
                fb_path = tmp_dir / f"fb_{fb_i:04d}.png"
                rc_fb, _, _, _ = _run_cmd(
                    [ffmpeg_bin, "-hide_banner", "-y", "-ss", f"{ts:.2f}", "-i", str(video_path), "-frames:v", "1", str(fb_path)],
                    timeout=30,
                )
                if rc_fb == 0 and fb_path.exists():
                    paired.append((ts, fb_path))
                    existing_ts.append(ts)
            paired.sort(key=lambda item: item[0])

        # Thin evenly if frame count exceeds max_keyframes
        if len(paired) > max_keyframes and max_keyframes > 0:
            step = len(paired) / float(max_keyframes)
            paired = [paired[int(i * step)] for i in range(max_keyframes)]

        saved = []
        used_names = set()
        for ts, fpath in paired:
            name = fmt_ts_filename(ts)
            if name in used_names:
                stem = pathlib.Path(name).stem
                k = 2
                while f"{stem}_{k}.png" in used_names:
                    k += 1
                name = f"{stem}_{k}.png"
            used_names.add(name)
            dst = frames_dir / name
            shutil.copy2(fpath, dst)
            saved.append((ts, dst))
        return saved


def transcribe_faster_whisper(audio_or_video: pathlib.Path, model_size: str = "base", lang: str | None = None):
    """Fallback ASR transcription via faster-whisper returning [(start_sec, text), ...]."""
    from faster_whisper import WhisperModel  # type: ignore

    model = WhisperModel(model_size, device="auto", compute_type="int8")
    segments, _ = model.transcribe(str(audio_or_video), language=lang or None, vad_filter=True)
    cues = [(float(seg.start), seg.text.strip()) for seg in segments if seg.text and seg.text.strip()]
    return _dedup_and_merge_cues(cues, group_window_s=20.0)


def _clean_single_line(s: str) -> str:
    return re.sub(r"[\r\n]+", " ", str(s or "")).strip()


def _parse_notes_header(notes_text: str) -> dict:
    """Extract EXTRACT_STATUS and SOURCE_KEY from the video_notes.md metadata comment."""
    info = {"status": "", "source_key": ""}
    m = re.search(r"<!--\s*(.*?)\s*-->", notes_text)
    if not m:
        return info
    for part in m.group(1).split("|"):
        if ":" in part:
            k, v = part.split(":", 1)
            key = k.strip().upper()
            val = v.strip()
            if key == "EXTRACT_STATUS":
                info["status"] = val
            elif key == "SOURCE_KEY":
                info["source_key"] = val
    return info


def _purge_stale_cache(cache_dir: pathlib.Path, purge_keyframes: bool = False):
    """Remove stale downloaded subs/audio/video before a forced or source-changed extraction."""
    sub_dir = cache_dir / "subs"
    if sub_dir.exists():
        shutil.rmtree(sub_dir, ignore_errors=True)
    for pattern in ("audio.*", "video_lowres.*"):
        for p in cache_dir.glob(pattern):
            try:
                p.unlink()
            except OSError:
                pass
    if purge_keyframes:
        kf_dir = cache_dir / "keyframes"
        if kf_dir.exists():
            shutil.rmtree(kf_dir, ignore_errors=True)


def write_video_notes(
    notes_path: pathlib.Path,
    meta: dict,
    source_key: str,
    cues: list[tuple[float, str]],
    keyframes: list[tuple[float, pathlib.Path]],
    transcript_path: pathlib.Path | None,
    method: str,
    status: str,
    missing_tools: list[str],
):
    """Write or refresh structured `video_notes.md` cache with timestamp provenance."""
    out_dir = notes_path.parent
    chapters = meta.get("chapters") or []
    dur_s = meta.get("duration")
    dur_str = fmt_ts(dur_s) if isinstance(dur_s, (int, float)) and dur_s > 0 else "未知"
    now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")

    title_clean = _clean_single_line(meta.get("title")) or "（待补充）"
    url_clean = _clean_single_line(meta.get("url")) or "（本地素材）"
    uploader_clean = _clean_single_line(meta.get("uploader")) or "（待补充）"

    lines = [
        "# 视频提炼笔记与溯源缓存",
        "",
        f"<!-- EXTRACT_STATUS: {status} | SOURCE_KEY: {source_key} | METHOD: {method} | UPDATED: {now_str} -->",
        "",
        f"- **视频标题**：{title_clean}",
        f"- **视频链接 / 来源**：{url_clean}",
        f"- **创作者**：{uploader_clean}",
        f"- **总时长**：{dur_str}",
        f"- **提取方式**：`{method}`",
        f"- **提取状态**：`{status}`",
    ]
    if transcript_path and transcript_path.exists():
        rel_tr = transcript_path.relative_to(out_dir).as_posix()
        lines.append(f"- **完整带时间戳文字稿**：`{rel_tr}`（共 {len(cues)} 段）")
    if keyframes:
        lines.append(f"- **关键帧目录**：`video_cache/keyframes/`（共 {len(keyframes)} 帧）")
    if missing_tools:
        lines.append(f"- **未安装的可选加速工具**：`{', '.join(missing_tools)}`（已自动降级，不影响流程）")

    lines.extend(["", "---", "", "## 一、章节分段与时间轴", ""])
    if chapters:
        lines.append("| 序号 | 时间范围 | 章节标题 | 核心内容一句话 |")
        lines.append("| :---: | :---: | :--- | :--- |")
        for idx, ch in enumerate(chapters, 1):
            st = fmt_ts(ch.get("start_time", 0))
            ed = fmt_ts(ch.get("end_time", 0))
            ctitle = _clean_single_line(ch.get("title", "")).replace("|", "｜")
            lines.append(f"| {idx} | `{st}–{ed}` | {ctitle} | （结合文字稿补充） |")
    else:
        lines.append("| 序号 | 时间范围 | 章节标题 | 核心内容一句话 |")
        lines.append("| :---: | :---: | :--- | :--- |")
        lines.append("| 1 | `00:00–` | （待按字幕或视频分段补充） | |")

    lines.extend([
        "",
        "---",
        "",
        "## 二、结构化素材提炼（每条必带 `[MM:SS]` 时间戳）",
        "",
        "### 1. 通俗类比（Analogy）",
        "- `[00:00]` （从文字稿或板书提炼生活类比）",
        "",
        "### 2. 手绘板书与数字算例（Whiteboard / Toy Example）",
        "- `[00:00]` （记录矩阵尺寸、具体算例数字与手绘关系）",
        "",
        "### 3. 核心代码讲解（Code Walkthrough）",
        "- `[00:00]` （记录关键类/函数、核心行号与对应公式）",
        "",
        "### 4. 核心金句与直觉结论（Key Insights）",
        "- `[00:00]` （提炼讲者最顺口的直觉总结）",
        "",
        "---",
        "",
        "## 三、关键帧索引与画面分流",
        "",
        "| 时间点 | 关键帧文件 | 画面内容简述 | Step 2 分流去向 |",
        "| :---: | :--- | :--- | :--- |",
    ])
    if keyframes:
        for ts, kf in keyframes:
            rel_kf = kf.relative_to(out_dir).as_posix()
            lines.append(f"| `[{fmt_ts(ts)}]` | `{rel_kf}` | （`read_file` 审图后填写） | 黑板重绘 / 代码卡 / 跳过 |")
    else:
        lines.append("| `[00:00]` | （未抽帧或由 `browser` 读屏记录） | | |")

    lines.extend([
        "",
        "---",
        "",
        "## 四、幻灯片与配图溯源映射（Step 4–5 完成后回填）",
        "",
        "| 页码 | 幻灯片标题 | 配图文件 | 来源视频时间点 | 符号对齐备注（模式 A） |",
        "| :---: | :--- | :--- | :---: | :--- |",
        "| Slide 01 | （待回填） | | `[00:00]` | |",
    ])

    if cues:
        lines.extend(["", "---", "", "## 五、带时间戳文字稿摘录（完整版见 `video_cache/transcript.txt`）", ""])
        preview = cues[:40]
        for ts, text in preview:
            lines.append(f"- `[{fmt_ts(ts)}]` {text}")
        if len(cues) > len(preview):
            lines.append(f"- ……（余下 {len(cues) - len(preview)} 段见 `video_cache/transcript.txt`）")

    notes_path.parent.mkdir(parents=True, exist_ok=True)
    notes_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _write_transcript_file(transcript_path: pathlib.Path, cues: list[tuple[float, str]]):
    transcript_path.parent.mkdir(parents=True, exist_ok=True)
    body = "\n".join(f"[{fmt_ts(ts)}] {txt}" for ts, txt in cues)
    transcript_path.write_text(body + ("\n" if body else ""), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description="Subtitle-first, cache-aware video context extractor for video-to-ppt")
    parser.add_argument("--url", help="Video URL (Bilibili, YouTube, etc.)")
    parser.add_argument("--from-subtitle", metavar="SUB_FILE", help="Offline mode: parse a local .vtt/.srt/.json subtitle file")
    parser.add_argument("--from-video", metavar="VIDEO_FILE", help="Offline mode: extract keyframes/ASR from a local video file")
    parser.add_argument("--out-dir", help="Target project/workspace directory where video_notes.md will be cached")
    parser.add_argument("--notes-file", default="video_notes.md", help="Notes filename inside --out-dir (default: video_notes.md)")
    parser.add_argument("--keyframes", action="store_true", help="Extract scene-change (or fallback interval) keyframes via ffmpeg")
    parser.add_argument("--scene-threshold", type=float, default=0.30, help="ffmpeg scene change threshold (default: 0.30)")
    parser.add_argument("--max-keyframes", type=int, default=24, help="Maximum keyframes to retain (default: 24)")
    parser.add_argument("--asr", action="store_true", help="Enable faster-whisper ASR fallback when no subtitles exist")
    parser.add_argument("--whisper-model", default="base", help="faster-whisper model size (default: base)")
    parser.add_argument("--lang", default=None, help="Optional ASR language hint (e.g. zh, en)")
    parser.add_argument("--timeout", type=int, default=120, help="Per-command timeout in seconds for yt-dlp metadata/subs (default: 120)")
    parser.add_argument("--force", action="store_true", help="Ignore existing video_notes.md cache and re-extract")
    parser.add_argument("--check-tools", action="store_true", help="Check availability of yt-dlp, ffmpeg, faster-whisper and exit")
    args = parser.parse_args()

    tools = detect_tools()
    if args.check_tools:
        print(json.dumps({
            "yt_dlp": tools["has_yt_dlp"],
            "ffmpeg": tools["has_ffmpeg"],
            "ffprobe": bool(tools["ffprobe_bin"]),
            "faster_whisper": tools["has_faster_whisper"],
            "install_hints": {
                "yt_dlp": "pip install yt-dlp",
                "faster_whisper": "pip install faster-whisper",
                "ffmpeg": "winget install Gyan.FFmpeg",
            },
        }, ensure_ascii=False, indent=2))
        return

    if not args.out_dir:
        parser.error("--out-dir is required unless --check-tools is passed.")
    if not (args.url or args.from_subtitle or args.from_video):
        parser.error("Provide one of --url, --from-subtitle, or --from-video.")

    out_dir = pathlib.Path(args.out_dir).resolve()
    cache_dir = out_dir / "video_cache"
    notes_path = out_dir / args.notes_file
    transcript_path = cache_dir / "transcript.txt"
    frames_dir = cache_dir / "keyframes"
    source_key = normalize_source_key(args.url, args.from_subtitle, args.from_video)

    # Tier 0: Source-verified cache hit check
    if notes_path.exists() and not args.force:
        existing = notes_path.read_text(encoding="utf-8", errors="replace")
        hdr = _parse_notes_header(existing)
        if existing.strip() and hdr["status"] != "PENDING_BROWSER_FALLBACK":
            if hdr["source_key"] == source_key:
                print("STATUS=CACHE_HIT")
                print(f"VIDEO_NOTES={notes_path}")
                if transcript_path.exists():
                    print(f"TRANSCRIPT={transcript_path}")
                print("[INFO] Reusing source-matched cached video_notes.md. Pass --force to re-extract.")
                return
            else:
                backup = notes_path.with_name(f"{notes_path.stem}.prev{notes_path.suffix}")
                shutil.copy2(notes_path, backup)
                print(
                    f"[WARN] Existing {notes_path.name} belongs to a different source "
                    f"({hdr['source_key'] or 'unknown'}); backed up to {backup.name} and refreshing.",
                    file=sys.stderr,
                )

    # Purge stale media artifacts before forced or fresh extraction
    if cache_dir.exists():
        _purge_stale_cache(cache_dir, purge_keyframes=args.keyframes)

    missing_tools = []
    if not tools["has_yt_dlp"]:
        missing_tools.append("yt-dlp")
    if not tools["has_ffmpeg"]:
        missing_tools.append("ffmpeg")
    if not tools["has_faster_whisper"]:
        missing_tools.append("faster-whisper")

    sources_display = " + ".join(x for x in (args.url, args.from_subtitle, args.from_video) if x)
    meta = {"url": sources_display, "title": "", "uploader": "", "duration": 0, "chapters": []}
    cues: list[tuple[float, str]] = []
    keyframes: list[tuple[float, pathlib.Path]] = []
    methods: list[str] = []
    media_timeout = max(300, args.timeout * 2)

    # Offline Mode A: Local subtitle file
    if args.from_subtitle:
        sub_p = pathlib.Path(args.from_subtitle).resolve()
        if not sub_p.exists():
            print(f"[ERROR] Subtitle file not found: {sub_p}", file=sys.stderr)
            sys.exit(2)
        meta["title"] = sub_p.stem
        cues = parse_subtitle_file(sub_p)
        methods.append("local-subtitle")

    # Offline Mode B: Local video file (keyframes + optional ASR)
    if args.from_video:
        vid_p = pathlib.Path(args.from_video).resolve()
        if not vid_p.exists():
            print(f"[ERROR] Video file not found: {vid_p}", file=sys.stderr)
            sys.exit(2)
        meta["title"] = meta["title"] or vid_p.stem
        if args.keyframes and tools["has_ffmpeg"]:
            keyframes = extract_keyframes_ffmpeg(
                vid_p, frames_dir, tools["ffmpeg_bin"],
                ffprobe_bin=tools["ffprobe_bin"],
                scene_threshold=args.scene_threshold,
                max_keyframes=args.max_keyframes,
                timeout=media_timeout,
            )
            if keyframes:
                methods.append("ffmpeg-keyframes")
        if not cues and tools["has_faster_whisper"]:
            cues = transcribe_faster_whisper(vid_p, model_size=args.whisper_model, lang=args.lang)
            if cues:
                methods.append(f"faster-whisper ({args.whisper_model})")

    # Online Mode: Tier 1 (yt-dlp metadata + subtitles) -> Tier 2 (ASR) -> Tier 3 (keyframes) -> Tier 4 (browser fallback)
    if args.url and not cues:
        if tools["has_yt_dlp"]:
            cache_dir.mkdir(parents=True, exist_ok=True)
            yt_cmd = tools["yt_dlp_cmd"]

            # 1a. Metadata & chapters JSON
            rc_m, out_m, err_m, to_m = _run_cmd(
                yt_cmd + ["--dump-single-json", "--skip-download", "--no-warnings", args.url],
                timeout=args.timeout,
            )
            if to_m:
                print("STATUS=TIMEOUT")
                print(f"DETAIL={err_m[:400]}")
                sys.exit(4)
            if rc_m != 0 and _looks_auth_blocked(out_m + "\n" + err_m):
                print("STATUS=BLOCKED_AUTH_OR_CAPTCHA")
                print(f"DETAIL={err_m.strip()[:400]}")
                print("[STOP] Video requires login/CAPTCHA/membership. Report to user and do NOT bypass.")
                sys.exit(3)

            if rc_m == 0 and out_m.strip():
                try:
                    info = json.loads(out_m)
                    meta["title"] = info.get("title") or ""
                    meta["uploader"] = info.get("uploader") or info.get("channel") or ""
                    meta["duration"] = info.get("duration") or 0
                    meta["chapters"] = info.get("chapters") or []
                    (cache_dir / "metadata.json").write_text(
                        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
                    )
                except json.JSONDecodeError:
                    pass

            # 1b. Subtitles download (CC + AI captions, prefer Chinese then English)
            sub_dir = cache_dir / "subs"
            sub_dir.mkdir(parents=True, exist_ok=True)
            rc_s, out_s, err_s, to_s = _run_cmd(
                yt_cmd + [
                    "--skip-download",
                    "--write-subs",
                    "--write-auto-subs",
                    "--sub-langs", "zh-Hans,zh-CN,zh,ai-zh,en.*,en",
                    "--sub-format", "vtt/srt/json3/best",
                    "--no-warnings",
                    "-o", str(sub_dir / "video.%(ext)s"),
                    args.url,
                ],
                timeout=args.timeout,
            )
            if to_s:
                print("STATUS=TIMEOUT")
                print(f"DETAIL={err_s[:400]}")
                sys.exit(4)
            if rc_s != 0 and _looks_auth_blocked(out_s + "\n" + err_s):
                print("STATUS=BLOCKED_AUTH_OR_CAPTCHA")
                print(f"DETAIL={err_s.strip()[:400]}")
                sys.exit(3)

            sub_files = sorted(
                [p for p in sub_dir.glob("*") if p.suffix.lower() in (".vtt", ".srt", ".json3", ".json")],
                key=lambda p: (0 if "zh" in p.name.lower() else 1, p.name),
            )
            if sub_files:
                cues = parse_subtitle_file(sub_files[0])
                methods.append(f"yt-dlp-subs ({sub_files[0].name})")

            # Tier 2: Optional faster-whisper ASR if no subs available
            if not cues and args.asr and tools["has_faster_whisper"]:
                audio_tpl = str(cache_dir / "audio.%(ext)s")
                rc_a, out_a, err_a, to_a = _run_cmd(
                    yt_cmd + ["-f", "bestaudio/best", "--no-warnings", "-o", audio_tpl, args.url],
                    timeout=media_timeout,
                )
                if to_a:
                    print("STATUS=TIMEOUT")
                    print(f"DETAIL={err_a[:400]}")
                    sys.exit(4)
                if rc_a != 0 and _looks_auth_blocked(out_a + "\n" + err_a):
                    print("STATUS=BLOCKED_AUTH_OR_CAPTCHA")
                    print(f"DETAIL={err_a.strip()[:400]}")
                    sys.exit(3)
                aud_files = sorted(cache_dir.glob("audio.*"))
                if rc_a == 0 and aud_files:
                    cues = transcribe_faster_whisper(aud_files[0], model_size=args.whisper_model, lang=args.lang)
                    if cues:
                        methods.append(f"faster-whisper ({args.whisper_model})")

            # Tier 3: Optional ffmpeg scene-change / fallback interval keyframes
            if args.keyframes and tools["has_ffmpeg"]:
                vid_tpl = str(cache_dir / "video_lowres.%(ext)s")
                rc_v, out_v, err_v, to_v = _run_cmd(
                    yt_cmd + [
                        "-f", "bestvideo[height<=720][ext=mp4]/best[height<=720]/worst",
                        "--no-warnings",
                        "-o", vid_tpl,
                        args.url,
                    ],
                    timeout=media_timeout,
                )
                if to_v:
                    print("STATUS=TIMEOUT")
                    print(f"DETAIL={err_v[:400]}")
                    sys.exit(4)
                if rc_v != 0 and _looks_auth_blocked(out_v + "\n" + err_v):
                    print("STATUS=BLOCKED_AUTH_OR_CAPTCHA")
                    print(f"DETAIL={err_v.strip()[:400]}")
                    sys.exit(3)
                vid_files = sorted(cache_dir.glob("video_lowres.*"))
                if rc_v == 0 and vid_files:
                    keyframes = extract_keyframes_ffmpeg(
                        vid_files[0], frames_dir, tools["ffmpeg_bin"],
                        ffprobe_bin=tools["ffprobe_bin"],
                        scene_threshold=args.scene_threshold,
                        max_keyframes=args.max_keyframes,
                        chapters=meta.get("chapters"),
                        duration_hint=float(meta.get("duration") or 0),
                        timeout=media_timeout,
                    )
                    if keyframes:
                        methods.append("ffmpeg-keyframes")

    method = " + ".join(methods) if methods else "browser-fallback-needed"
    if cues:
        _write_transcript_file(transcript_path, cues)
        status = "READY"
    elif keyframes:
        status = "PARTIAL_KEYFRAMES_ONLY"
    else:
        status = "PENDING_BROWSER_FALLBACK"

    write_video_notes(
        notes_path=notes_path,
        meta=meta,
        source_key=source_key,
        cues=cues,
        keyframes=keyframes,
        transcript_path=transcript_path if cues else None,
        method=method,
        status=status,
        missing_tools=missing_tools,
    )

    print(f"STATUS={status}")
    print(f"METHOD={method}")
    print(f"SOURCE_KEY={source_key}")
    print(f"VIDEO_NOTES={notes_path}")
    if cues:
        print(f"TRANSCRIPT={transcript_path} (segments={len(cues)})")
    if keyframes:
        print(f"KEYFRAMES={frames_dir} (count={len(keyframes)})")
    if status == "PENDING_BROWSER_FALLBACK":
        print(f"MISSING_TOOLS={missing_tools}")
        print(
            "NEXT_STEP=Delegate to `browser` subagent (check in-page CC/AI subtitles first, "
            "then scrub chapter keyframes) and write findings into video_notes.md."
        )


if __name__ == "__main__":
    main()
