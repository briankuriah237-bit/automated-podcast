#!/usr/bin/env python3
"""Automated technical and editorial release QC for a finished documentary.

Uses ffprobe/ffmpeg when installed. The report distinguishes hard blockers from
warnings; missing evidence or missing rights proof never silently passes.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

def _run(command: list[str], timeout: int = 1800) -> subprocess.CompletedProcess:
    return subprocess.run(command, capture_output=True, text=True, timeout=timeout, check=False)

def _timestamp(value: str) -> float | None:
    value = value.strip().replace(",", ".")
    match = re.match(r"^(?:(\d{2}):)?(\d{2}):(\d{2})\.(\d{1,3})$", value)
    if not match:
        return None
    hours = int(match.group(1) or 0)
    minutes = int(match.group(2))
    seconds = int(match.group(3))
    millis = int((match.group(4) + "000")[:3])
    return hours * 3600 + minutes * 60 + seconds + millis / 1000

def inspect_subtitles(paths: list[Path], media_duration: float | None) -> dict:
    cues = []
    errors, warnings = [], []
    files_seen = []
    for path in paths:
        if not path.is_file() or path.suffix.lower() not in {".srt", ".vtt"}:
            continue
        files_seen.append(str(path))
        try:
            text = path.read_text(encoding="utf-8-sig", errors="replace")
        except OSError as exc:
            errors.append(f"Could not read subtitle file {path}: {exc}")
            continue
        if path.suffix.lower() == ".vtt":
            text = re.sub(r"^WEBVTT[^\n]*\n", "", text, flags=re.I)
        for block in re.split(r"\n\s*\n", text.replace("\r\n", "\n").replace("\r", "\n")):
            lines = [line.strip() for line in block.splitlines() if line.strip()]
            time_index = next((i for i, line in enumerate(lines) if "-->" in line), None)
            if time_index is None:
                continue
            left, right = [part.strip().split()[0] for part in lines[time_index].split("-->", 1)]
            start, end = _timestamp(left), _timestamp(right)
            payload = " ".join(lines[time_index + 1:]).strip()
            payload = re.sub(r"<[^>]+>", "", payload)
            payload = re.sub(r"\{[^}]+\}", "", payload)
            if start is None or end is None or end <= start:
                errors.append(f"Invalid subtitle cue timing in {path.name}.")
                continue
            if not payload:
                warnings.append(f"Empty subtitle cue in {path.name} at {start:.2f}s.")
            duration = end - start
            cps = len(payload) / duration if duration else 0
            if cps > 22:
                warnings.append(f"Fast subtitle reading speed ({cps:.1f} chars/s) in {path.name} at {start:.2f}s.")
            if any(len(line) > 46 for line in lines[time_index + 1:]):
                warnings.append(f"Long subtitle line in {path.name} at {start:.2f}s.")
            cues.append({"file": str(path), "start": start, "end": end, "text": payload, "cps": round(cps, 2)})
    cues.sort(key=lambda item: (item["file"], item["start"]))
    previous_by_file = {}
    for cue in cues:
        previous = previous_by_file.get(cue["file"])
        if previous and cue["start"] < previous["end"] - 0.05:
            errors.append(f"Overlapping subtitle cues in {Path(cue['file']).name} at {cue['start']:.2f}s.")
        if media_duration is not None and cue["end"] > media_duration + 1.0:
            errors.append(f"Subtitle cue ends after media duration in {Path(cue['file']).name}.")
        previous_by_file[cue["file"]] = cue
    return {
        "files": files_seen,
        "cue_count": len(cues),
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors[:100],
        "warnings": warnings[:100],
        "status": "pass" if cues and not errors else "needs_attention" if errors else "not_supplied",
    }

def inspect_rights_ledger(path: Path | None) -> dict:
    if not path or not path.is_file():
        return {"status": "blocked_missing", "asset_count": 0, "cleared_count": 0,
                "blocked_assets": ["Asset rights ledger was not supplied."]}
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            headers = {str(x or "").strip().lower().replace(" ", "_") for x in (reader.fieldnames or [])}
            aliases = {
                "source": {"source_url", "url", "provider", "source"},
                "creator": {"creator", "author", "owner", "rights_holder"},
                "licence": {"licence", "license", "license_type", "rights_basis", "legal_basis"},
                "status": {"rights_status", "status", "permission_status"},
            }
            mapped = {key: next((name for name in (reader.fieldnames or []) if str(name or "").strip().lower().replace(" ", "_") in names), None)
                      for key, names in aliases.items()}
            missing_columns = [key for key, value in mapped.items() if value is None]
            rows = list(reader)
    except (OSError, csv.Error) as exc:
        return {"status": "blocked_unreadable", "asset_count": 0, "cleared_count": 0,
                "blocked_assets": [f"Rights ledger could not be read: {exc}"]}
    blocked = []
    cleared = 0
    for index, row in enumerate(rows, start=2):
        values = {key: str(row.get(column) or "").strip() if column else "" for key, column in mapped.items()}
        status = values["status"].lower()
        has_basis = bool(values["licence"])
        permitted_status = status in {"cleared", "verified", "approved", "public_domain", "licensed"}
        if not values["source"] or not values["creator"] or not has_basis or not permitted_status:
            blocked.append(f"Row {index}: source, creator, licence/legal basis and cleared status are all required.")
        else:
            cleared += 1
    if missing_columns:
        blocked.insert(0, "Missing required columns: " + ", ".join(missing_columns))
    if not rows:
        blocked.append("Rights ledger contains no asset records.")
    return {
        "status": "cleared" if not blocked else "blocked",
        "asset_count": len(rows),
        "cleared_count": cleared,
        "blocked_assets": blocked[:100],
    }

def _parse_ffmpeg_events(stderr: str, pattern: str, fields: tuple[str, ...]) -> list[dict]:
    events = []
    for match in re.finditer(pattern, stderr):
        item = {}
        for field in fields:
            value = re.search(field + r":([0-9.]+)", match.group(0))
            item[field] = float(value.group(1)) if value else None
        events.append(item)
    return events

def _parse_interval_events(stderr: str, start_key: str, end_key: str, duration_key: str,
                          *, fallback_end: float | None = None) -> list[dict]:
    """Pair FFmpeg interval events even when start/end diagnostics are on separate lines."""
    starts = list(re.finditer(re.escape(start_key) + r":\s*([0-9.]+)", stderr))
    events = []
    for index, match in enumerate(starts):
        start = float(match.group(1))
        segment_end = starts[index + 1].start() if index + 1 < len(starts) else len(stderr)
        segment = stderr[match.end():segment_end]
        end_match = re.search(re.escape(end_key) + r":\s*([0-9.]+)", segment)
        duration_match = re.search(re.escape(duration_key) + r":\s*([0-9.]+)", segment)
        end = float(end_match.group(1)) if end_match else fallback_end
        measured_duration = float(duration_match.group(1)) if duration_match else (
            max(0.0, end - start) if end is not None else None
        )
        events.append({
            start_key: start,
            end_key: end,
            duration_key: measured_duration,
            "interval_closed": end_match is not None,
        })
    return events


def inspect_media(media_path: Path, *, min_minutes: float = 20, max_minutes: float = 30,
                  preferred_min_minutes: float = 24, preferred_max_minutes: float = 26,
                  run_deep_analysis: bool = True) -> dict:
    findings = []
    report: dict[str, Any] = {
        "media_path": str(media_path),
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "probe_status": "not_run",
        "duration_seconds": None,
        "streams": [],
        "findings": findings,
        "analysis": {},
    }
    ffprobe, ffmpeg = shutil.which("ffprobe"), shutil.which("ffmpeg")
    if not media_path.is_file():
        findings.append({"severity": "critical", "code": "media_missing", "message": "Final media file is missing."})
        report["status"] = "blocked"
        return report
    if not ffprobe:
        findings.append({"severity": "critical", "code": "ffprobe_missing", "message": "ffprobe is required for final media validation."})
        report["status"] = "blocked"
        return report
    probe = _run([ffprobe, "-v", "error", "-show_format", "-show_streams", "-of", "json", str(media_path)], timeout=120)
    if probe.returncode != 0:
        findings.append({"severity": "critical", "code": "ffprobe_failed", "message": probe.stderr[-2000:]})
        report["status"] = "blocked"
        return report
    try:
        data = json.loads(probe.stdout)
    except json.JSONDecodeError:
        findings.append({"severity": "critical", "code": "ffprobe_invalid_json", "message": "ffprobe did not return valid JSON."})
        report["status"] = "blocked"
        return report
    fmt = data.get("format", {})
    try:
        duration = float(fmt.get("duration"))
    except (TypeError, ValueError):
        duration = None
    streams = data.get("streams", [])
    videos = [s for s in streams if s.get("codec_type") == "video"]
    audios = [s for s in streams if s.get("codec_type") == "audio"]
    report.update({
        "probe_status": "pass",
        "file_size_bytes": int(fmt.get("size") or media_path.stat().st_size),
        "duration_seconds": duration,
        "format_name": fmt.get("format_name"),
        "streams": [{
            "codec_type": s.get("codec_type"), "codec_name": s.get("codec_name"),
            "width": s.get("width"), "height": s.get("height"),
            "avg_frame_rate": s.get("avg_frame_rate"),
            "sample_rate": s.get("sample_rate"), "channels": s.get("channels"),
            "duration": s.get("duration"),
        } for s in streams],
    })
    if not videos:
        findings.append({"severity": "critical", "code": "video_stream_missing", "message": "No video stream in final export."})
    if not audios:
        findings.append({"severity": "critical", "code": "audio_stream_missing", "message": "No audio stream in final export."})
    if duration is None or duration <= 0:
        findings.append({"severity": "critical", "code": "duration_invalid", "message": "Media duration is missing or invalid."})
    else:
        minutes = duration / 60
        if minutes < min_minutes or minutes > max_minutes:
            findings.append({"severity": "major", "code": "runtime_out_of_range", "message": f"Runtime is {minutes:.2f} minutes; expected {min_minutes}-{max_minutes} minutes."})
        elif minutes < preferred_min_minutes or minutes > preferred_max_minutes:
            findings.append({"severity": "warning", "code": "runtime_outside_preferred", "message": f"Runtime is {minutes:.2f} minutes; preferred target is {preferred_min_minutes}-{preferred_max_minutes} minutes."})
    if videos:
        video = videos[0]
        width, height = int(video.get("width") or 0), int(video.get("height") or 0)
        report["resolution"] = f"{width}x{height}"
        if width < 1920 or height < 1080:
            findings.append({"severity": "major", "code": "resolution_below_1080p", "message": f"Export resolution is {width}x{height}; minimum is 1920x1080."})
        ratio = width / height if height else 0
        if ratio and abs(ratio - (16 / 9)) > 0.03:
            findings.append({"severity": "major", "code": "unexpected_aspect_ratio", "message": f"Aspect ratio {ratio:.4f}; expected 16:9."})
        try:
            fps_parts = str(video.get("avg_frame_rate", "0/1")).split("/")
            fps = float(fps_parts[0]) / float(fps_parts[1])
        except (ValueError, ZeroDivisionError):
            fps = 0
        report["frame_rate"] = round(fps, 3)
        if fps < 23 or fps > 61:
            findings.append({"severity": "major", "code": "frame_rate_out_of_range", "message": f"Unusual frame rate {fps:.3f} fps."})
    if videos and audios:
        vd = float(videos[0].get("duration") or duration or 0)
        ad = float(audios[0].get("duration") or duration or 0)
        report["audio_video_duration_delta_seconds"] = round(abs(vd - ad), 3)
        if vd and ad and abs(vd - ad) > 1.5:
            findings.append({"severity": "major", "code": "audio_video_duration_mismatch", "message": "Audio and video stream durations differ by more than 1.5 seconds."})

    if run_deep_analysis and ffmpeg:
        video_cmd = [
            ffmpeg, "-hide_banner", "-nostats", "-i", str(media_path),
            "-vf", "blackdetect=d=2:pix_th=0.10,freezedetect=n=-50dB:d=5",
            "-an", "-f", "null", "-"
        ]
        video_check = _run(video_cmd, timeout=3600)
        black = _parse_ffmpeg_events(video_check.stderr, r"black_start:[^\n]*", ("black_start", "black_end", "black_duration"))
        freeze = _parse_interval_events(
            video_check.stderr, "freeze_start", "freeze_end", "freeze_duration",
            fallback_end=duration,
        )
        report["analysis"]["black_events"] = black[:100]
        report["analysis"]["freeze_events"] = freeze[:100]
        if video_check.returncode != 0:
            findings.append({"severity": "warning", "code": "black_freeze_analysis_failed", "message": video_check.stderr[-1000:]})
        for event in black:
            if (event.get("black_duration") or 0) >= 5:
                findings.append({"severity": "major", "code": "long_black_segment", "message": "Black segment of at least five seconds detected."})
        for event in freeze:
            if (event.get("freeze_duration") or 0) >= 5:
                findings.append({"severity": "major", "code": "long_frozen_segment", "message": "Frozen segment of at least five seconds detected."})
        if audios:
            silence = _run([
                ffmpeg, "-hide_banner", "-nostats", "-i", str(media_path),
                "-map", "0:a:0", "-af", "silencedetect=noise=-55dB:d=2",
                "-f", "null", "-"
            ], timeout=3600)
            silences = _parse_interval_events(
                silence.stderr, "silence_start", "silence_end", "silence_duration",
                fallback_end=duration,
            )
            report["analysis"]["silence_events"] = silences[:100]
            if any((item.get("silence_duration") or 0) >= 8 for item in silences):
                findings.append({"severity": "major", "code": "long_audio_silence", "message": "Audio silence of at least eight seconds detected."})
            loudness = _run([
                ffmpeg, "-hide_banner", "-nostats", "-i", str(media_path),
                "-map", "0:a:0",
                "-af", "loudnorm=I=-16:TP=-1.5:LRA=11:print_format=json",
                "-f", "null", "-"
            ], timeout=3600)
            matches = list(re.finditer(r"\{\s*\"input_i\".*?\}", loudness.stderr, flags=re.S))
            if matches:
                try:
                    measured = json.loads(matches[-1].group(0))
                    report["analysis"]["loudness"] = measured
                    integrated = float(measured.get("input_i"))
                    true_peak = float(measured.get("input_tp"))
                    if integrated < -18 or integrated > -14:
                        findings.append({"severity": "major", "code": "integrated_loudness_out_of_range", "message": f"Integrated loudness {integrated:.2f} LUFS; expected -16 LUFS ±2."})
                    if true_peak > -1.0:
                        findings.append({"severity": "major", "code": "true_peak_too_high", "message": f"True peak {true_peak:.2f} dBTP; maximum allowed is -1 dBTP."})
                except (ValueError, TypeError, json.JSONDecodeError):
                    findings.append({"severity": "warning", "code": "loudness_parse_failed", "message": "Could not parse FFmpeg loudness measurement."})
            else:
                findings.append({"severity": "warning", "code": "loudness_measurement_missing", "message": "FFmpeg did not emit a loudness measurement."})
    elif run_deep_analysis:
        findings.append({"severity": "warning", "code": "ffmpeg_missing", "message": "Deep black/freeze/audio QC skipped because ffmpeg is unavailable."})

    critical = sum(x["severity"] == "critical" for x in findings)
    major = sum(x["severity"] == "major" for x in findings)
    report["critical_count"] = critical
    report["major_count"] = major
    report["warning_count"] = sum(x["severity"] == "warning" for x in findings)
    report["status"] = "blocked" if critical else "repair_required" if major else "pass"
    return report

def run_documentary_qc(media_path: Path, *, subtitle_paths=None, rights_ledger=None,
                       source_verification_path=None, output_path=None, require_subtitles=True,
                       deep_analysis=True) -> dict:
    media = inspect_media(media_path, run_deep_analysis=deep_analysis)
    subs = inspect_subtitles([Path(p) for p in (subtitle_paths or [])], media.get("duration_seconds"))
    rights = inspect_rights_ledger(Path(rights_ledger) if rights_ledger else None)
    findings = list(media.get("findings", []))
    if require_subtitles and subs["cue_count"] == 0:
        findings.append({"severity": "critical", "code": "subtitles_missing", "message": "No readable subtitle cues supplied."})
    elif subs["error_count"]:
        findings.append({"severity": "major", "code": "subtitle_integrity_failed", "message": f"{subs['error_count']} subtitle integrity errors."})
    if rights["status"] != "cleared":
        findings.append({"severity": "critical", "code": "asset_rights_not_cleared", "message": f"Asset rights ledger status: {rights['status']}."})

    evidence = {"status": "not_supplied"}
    if source_verification_path and Path(source_verification_path).is_file():
        try:
            evidence = json.loads(Path(source_verification_path).read_text(encoding="utf-8"))
            evidence = evidence.get("verification", evidence)
        except (OSError, json.JSONDecodeError):
            evidence = {"status": "unreadable"}
    if evidence.get("status") != "reviewed_with_support":
        findings.append({"severity": "critical", "code": "factual_evidence_not_cleared", "message": f"Claim evidence status: {evidence.get('status', 'not_supplied')}."})

    critical = sum(x["severity"] == "critical" for x in findings)
    major = sum(x["severity"] == "major" for x in findings)
    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "media": media,
        "subtitles": subs,
        "rights": rights,
        "source_verification": evidence,
        "findings": findings,
        "critical_count": critical,
        "major_count": major,
        "warning_count": sum(x["severity"] == "warning" for x in findings),
        "status": "blocked" if critical else "repair_required" if major else "pass",
        "publishable": critical == 0 and major == 0,
        "policy": "No human approval is requested. The autonomous pipeline must repair and rerun. Unresolved critical findings block publishing.",
    }
    if output_path:
        dest = Path(output_path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return report

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--media", type=Path, required=True)
    parser.add_argument("--subtitles", nargs="*", type=Path, default=[])
    parser.add_argument("--rights-ledger", type=Path)
    parser.add_argument("--source-verification", type=Path)
    parser.add_argument("--output", type=Path, default=Path("reports/documentary-qc/final_qc.json"))
    parser.add_argument("--no-deep-analysis", action="store_true")
    parser.add_argument("--subtitles-optional", action="store_true")
    args = parser.parse_args()
    report = run_documentary_qc(
        args.media, subtitle_paths=args.subtitles, rights_ledger=args.rights_ledger,
        source_verification_path=args.source_verification, output_path=args.output,
        require_subtitles=not args.subtitles_optional, deep_analysis=not args.no_deep_analysis,
    )
    print(json.dumps({
        "status": report["status"], "publishable": report["publishable"],
        "critical": report["critical_count"], "major": report["major_count"],
        "warnings": report["warning_count"], "report": str(args.output),
    }, indent=2))
    return 0 if report["publishable"] else 2

if __name__ == "__main__":
    raise SystemExit(main())
