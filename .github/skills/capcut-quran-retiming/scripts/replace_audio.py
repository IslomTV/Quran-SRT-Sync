"""Phase 0: swap numbered CapCut Quran projects to a new MP3 set and match the
background image to the new audio length.

This is a safety wrapper around the tested ``Audio + Background`` engine in
``C:\\GitHub\\quran-srt-sync``.  The engine already links the MP3, consolidates
duplicate audio clips/materials, resizes the last ``background.png`` clip, and
updates metadata in the root and timeline drafts.  The engine writes without
backups, so this wrapper backs up every selected project first, then verifies
the swap and writes ``audio_swap_summary.json``.

Usage:
    python replace_audio.py --audio-dir <new mp3 dir> --projects-dir <capcut projects>
    python replace_audio.py --audio-dir <new mp3 dir> --projects-dir <capcut projects> --apply
    python replace_audio.py ... --apply --surahs 1 100
    python replace_audio.py ... --apply --remove-old-local-audio

Environment:
    QRT_AUDIO_ENGINE   quran-srt-sync checkout (default C:\\GitHub\\quran-srt-sync)
    QRT_WORK_DIR       work/log directory
    QRT_BACKUPS_DIR    backup directory (default <audio-dir>\\capcut_backups)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

DEFAULT_ENGINE = r"C:\GitHub\quran-srt-sync"
DEFAULT_WORK = os.environ.get(
    "QRT_WORK_DIR", r"C:\Users\Family\AppData\Local\Temp\opencode"
)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _load_engine(root: str):
    root = str(Path(root).expanduser().resolve())
    if not os.path.isdir(os.path.join(root, "core")):
        raise SystemExit(
            f"Audio + Background engine not found under {root}. "
            "Set QRT_AUDIO_ENGINE to the quran-srt-sync checkout."
        )
    if root not in sys.path:
        sys.path.insert(0, root)
    try:
        from core.capcut_audio import (  # type: ignore
            apply_audio_preview,
            create_audio_preview,
        )
    except Exception as error:  # pragma: no cover - environment problem
        raise SystemExit(f"Could not import the Audio + Background engine: {error}")
    return create_audio_preview, apply_audio_preview


def _capcut_running() -> bool:
    for exe in ("CapCut.exe", "Jianying.exe"):
        try:
            result = subprocess.run(
                ["tasklist", "/FI", f"IMAGENAME eq {exe}", "/NH"],
                capture_output=True,
                text=True,
                timeout=15,
            )
        except (OSError, subprocess.TimeoutExpired):
            # If the process list cannot be read, fail closed.
            return True
        output = (result.stdout or "").strip().lower()
        if exe.lower() in output:
            return True
    return False


def _timeline_files(project: Path) -> list[Path]:
    files: list[Path] = []
    root_draft = project / "draft_content.json"
    if root_draft.is_file():
        files.append(root_draft)
    timelines = project / "Timelines"
    if timelines.is_dir():
        files.extend(sorted(timelines.rglob("draft_content.json")))
    result: list[Path] = []
    seen: set[Path] = set()
    for draft in files:
        for item in (draft, draft.parent / "template-2.tmp"):
            if item.is_file() and item not in seen:
                seen.add(item)
                result.append(item)
    return result


def _check_mirrors(project: Path) -> tuple[bool, dict[str, str]]:
    files = _timeline_files(project)
    hashes = {str(path.relative_to(project)): _sha256(path) for path in files}
    return (len(files) >= 2 and len(set(hashes.values())) == 1), hashes


def _subtitle_fingerprint(project: Path) -> str:
    """Hash subtitle text, styling, and timing from the root draft."""
    draft = json.loads((project / "draft_content.json").read_text(encoding="utf-8-sig"))
    texts = {
        item.get("id"): item
        for item in draft.get("materials", {}).get("texts", [])
    }
    rows = []
    for track in draft.get("tracks", []):
        if track.get("type") != "text":
            continue
        for segment in track.get("segments", []):
            material = texts.get(segment.get("material_id"), {})
            rows.append(
                {
                    "start": segment.get("target_timerange", {}).get("start"),
                    "duration": segment.get("target_timerange", {}).get("duration"),
                    "content": material.get("content"),
                    "style": material.get("style"),
                    "font_path": material.get("font_path"),
                    "font_size": material.get("font_size"),
                    "text_color": material.get("text_color"),
                    "extra_material_refs": segment.get("extra_material_refs"),
                }
            )
    return hashlib.sha256(
        json.dumps(rows, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest()


def _sync_template_mirrors(project: Path) -> list[str]:
    """Refresh ``template-2.tmp`` mirrors from the updated root draft.

    The Audio + Background engine updates the ``draft_content.json`` files but
    not their ``template-2.tmp`` mirrors.  The retiming pipeline requires every
    mirror to be byte-identical, so copy the updated root bytes into each
    mirror.  Refuse to sync if a nested draft differs from the root.
    """
    root = project / "draft_content.json"
    if not root.is_file():
        return ["root draft_content.json is missing"]
    root_bytes = root.read_bytes()
    drafts = [root]
    timelines = project / "Timelines"
    if timelines.is_dir():
        drafts.extend(sorted(timelines.rglob("draft_content.json")))
    issues = [
        f"{draft.relative_to(project)} differs from the root draft"
        for draft in drafts[1:]
        if draft.read_bytes() != root_bytes
    ]
    if issues:
        return issues
    for draft in drafts:
        mirror = draft.parent / "template-2.tmp"
        if mirror.is_file() and mirror.read_bytes() == root_bytes:
            continue
        temp = mirror.with_name(mirror.name + ".tmp")
        temp.write_bytes(root_bytes)
        os.replace(temp, mirror)
    return []


def _backup_project(project: Path, backups_root: Path, stamp: str) -> Path:
    backups_root.mkdir(parents=True, exist_ok=True)
    destination = backups_root / f"{project.name}_backup_{stamp}"
    suffix = 1
    while destination.exists():
        destination = backups_root / f"{project.name}_backup_{stamp}_{suffix}"
        suffix += 1
    shutil.copytree(project, destination)
    return destination


def _replace_bytes(path: Path, text: str, has_bom: bool) -> None:
    encoded = text.encode("utf-8")
    path.write_bytes((b"\xef\xbb\xbf" + encoded) if has_bom else encoded)


def _touch_edit_times(project: Path, now_s: int) -> None:
    meta = project / "draft_meta_info.json"
    if meta.is_file():
        raw = meta.read_bytes()
        has_bom = raw.startswith(b"\xef\xbb\xbf")
        text = raw.decode("utf-8-sig")
        updated = re.sub(
            r'("tm_draft_modified"\s*:\s*)\d+',
            lambda match: match.group(1) + str(now_s * 1_000_000),
            text,
            count=1,
        )
        if updated != text:
            _replace_bytes(meta, updated, has_bom)
    settings = project / "draft_settings"
    if settings.is_file():
        raw = settings.read_bytes()
        has_bom = raw.startswith(b"\xef\xbb\xbf")
        text = raw.decode("utf-8-sig")
        updated = re.sub(
            r"(?m)^draft_last_edit_time=.*$",
            f"draft_last_edit_time={now_s}",
            text,
            count=1,
        )
        if updated != text:
            _replace_bytes(settings, updated, has_bom)


def _verify_swap(project: Path, plan) -> tuple[bool, list[str]]:
    issues: list[str] = []
    draft_path = project / "draft_content.json"
    try:
        draft = json.loads(draft_path.read_text(encoding="utf-8-sig"))
    except Exception as error:
        return False, [f"cannot read root draft: {error}"]

    materials = draft.get("materials", {}).get("audios", [])
    target = [
        item
        for item in materials
        if item.get("path") == plan.source_path.as_posix()
        and item.get("name") == plan.audio_filename
    ]
    if len(target) != 1:
        issues.append(f"expected one audio material for {plan.audio_filename}, found {len(target)}")
        return False, issues
    mp3s = [
        item
        for item in materials
        if str(item.get("path", "")).lower().replace("\\", "/").endswith(".mp3")
    ]
    if len(mp3s) != 1:
        issues.append(f"expected one MP3 material, found {len(mp3s)}")
    if int(target[0].get("duration", -1)) != plan.source_duration:
        issues.append("audio material duration does not match the new MP3")

    audio_segments = [
        segment
        for track in draft.get("tracks", [])
        if track.get("type") == "audio"
        for segment in track.get("segments", [])
        if segment.get("material_id") == target[0].get("id")
    ]
    if len(audio_segments) != 1:
        issues.append(f"expected one audio clip, found {len(audio_segments)}")
        return False, issues
    segment = audio_segments[0]
    target_range = segment.get("target_timerange", {})
    source_range = segment.get("source_timerange", {})
    if int(target_range.get("start", -1)) != plan.audio_start:
        issues.append("audio clip start does not match the background start")
    if int(target_range.get("duration", -1)) != plan.source_duration:
        issues.append("audio clip target duration does not match the new MP3")
    if int(source_range.get("duration", -1)) != plan.source_duration:
        issues.append("audio clip source duration does not match the new MP3")

    background_ids = {
        item.get("id")
        for item in draft.get("materials", {}).get("videos", [])
        if isinstance(item.get("path"), str)
        and item["path"].replace("\\", "/").lower().endswith("/background.png")
    }
    backgrounds = [
        segment
        for track in draft.get("tracks", [])
        if track.get("type") == "video"
        for segment in track.get("segments", [])
        if segment.get("material_id") in background_ids
    ]
    if not backgrounds:
        issues.append("no background.png clips found")
    else:
        backgrounds.sort(key=lambda item: int(item["target_timerange"]["start"]))
        last = backgrounds[-1]
        last_end = int(last["target_timerange"]["start"]) + int(
            last["target_timerange"]["duration"]
        )
        if last_end != plan.audio_end:
            issues.append(
                f"background ends at {last_end / 1e6:.3f}s, audio ends at "
                f"{plan.audio_end / 1e6:.3f}s"
            )
        if int(last["source_timerange"]["duration"]) != int(
            last["target_timerange"]["duration"]
        ):
            issues.append("last background source/target durations differ")

    if int(draft.get("duration", 0)) < plan.audio_end:
        issues.append("project duration is shorter than the new audio")

    meta_path = project / "draft_meta_info.json"
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8-sig"))
        if int(meta.get("tm_duration", 0)) < plan.audio_end:
            issues.append("draft_meta_info.json duration is shorter than the new audio")
    except Exception as error:
        issues.append(f"cannot read draft_meta_info.json: {error}")

    mirrors_ok, hashes = _check_mirrors(project)
    if not mirrors_ok:
        issues.append(f"timeline mirrors differ: {hashes}")
    return not issues, issues


def _summary_path(work_dir: Path) -> Path:
    work_dir.mkdir(parents=True, exist_ok=True)
    return work_dir / "audio_swap_summary.json"


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Swap numbered CapCut projects to new MP3s and match background.png to the audio."
    )
    parser.add_argument("--audio-dir", required=True, help="folder with 001.mp3, 002.mp3, ...")
    parser.add_argument("--projects-dir", required=True, help="CapCut projects root")
    parser.add_argument(
        "--surahs",
        nargs="*",
        type=int,
        default=None,
        help="only these surah numbers (default: every eligible project)",
    )
    parser.add_argument(
        "--exclude",
        nargs="*",
        type=int,
        default=[],
        help="never touch these surah numbers (optional; normally leave empty)",
    )
    parser.add_argument("--apply", action="store_true", help="write changes (default: preview only)")
    parser.add_argument(
        "--remove-old-local-audio",
        action="store_true",
        help="remove unreferenced project-local MP3s after the swap (default: keep them)",
    )
    parser.add_argument("--backup-dir", default=None, help="default: <audio-dir>\\capcut_backups")
    parser.add_argument("--engine", default=os.environ.get("QRT_AUDIO_ENGINE", DEFAULT_ENGINE))
    parser.add_argument("--work-dir", default=DEFAULT_WORK)
    args = parser.parse_args()

    audio_dir = Path(args.audio_dir).expanduser().resolve()
    projects_dir = Path(args.projects_dir).expanduser().resolve()
    if not audio_dir.is_dir():
        raise SystemExit(f"audio directory not found: {audio_dir}")
    if not projects_dir.is_dir():
        raise SystemExit(f"projects directory not found: {projects_dir}")
    if args.apply and _capcut_running():
        raise SystemExit("CapCut is running. Close it completely, then run again.")

    create_preview, apply_preview = _load_engine(args.engine)
    preview = create_preview(
        audio_dir,
        projects_dir,
        remove_old_local_audio=args.remove_old_local_audio,
    )
    plans = {int(number): plan for number, plan in preview.plans.items()}
    eligible = sorted(int(number) for number, plan in plans.items() if plan.eligible)

    print(
        f"Matched {len(plans)} project(s); {len(eligible)} eligible; "
        f"{len(preview.issues)} issue(s)."
    )
    for number in sorted(plans, key=int):
        plan = plans[int(number)]
        state = "ready" if plan.eligible else "BLOCKED"
        print(
            f"  {int(number):03d}  {plan.project_path.name}  [{state}]\n"
            f"       {plan.audio_filename}  {plan.source_duration / 1e6:.3f}s  "
            f"audio {plan.audio_start / 1e6:.3f}-{plan.audio_end / 1e6:.3f}s  "
            f"background {plan.background_segments} clip(s)"
        )
        for warning in plan.warnings:
            print(f"       warning: {warning}")
        for blocker in plan.blockers:
            print(f"       blocked: {blocker}")
    for issue in preview.issues:
        print(f"  issue: {issue}")

    excluded = sorted(set(args.exclude))
    if excluded:
        known_excluded = [number for number in excluded if number in plans]
        unknown_excluded = [number for number in excluded if number not in plans]
        if known_excluded:
            print(f"Excluded by request: {known_excluded}")
        if unknown_excluded:
            print(f"Excluded surah(s) not available: {unknown_excluded}")

    if args.surahs is not None:
        requested = sorted(set(args.surahs))
        overlap = sorted(set(requested) & set(excluded))
        if overlap:
            print(f"requested surah(s) also excluded: {overlap}")
            return 2
        unavailable = [number for number in requested if number not in plans]
        blocked = [number for number in requested if number in plans and not plans[number].eligible]
        if unavailable or blocked:
            if unavailable:
                print(f"requested surah(s) not available: {unavailable}")
            if blocked:
                print(f"requested surah(s) blocked: {blocked}")
            return 2
        selected = requested
    else:
        selected = [number for number in eligible if number not in excluded]

    if not selected:
        print("No eligible project selected; nothing to do.")
        return 0
    if not args.apply:
        print("\nPreview only. Re-run with --apply to write the changes.")
        return 0

    backup_root = (
        Path(args.backup_dir).expanduser().resolve()
        if args.backup_dir
        else Path(os.environ.get("QRT_BACKUPS_DIR", str(audio_dir / "capcut_backups")))
        .expanduser()
        .resolve()
    )
    stamp = time.strftime("%Y%m%d_%H%M%S")
    backups: dict[int, str] = {}
    print(f"\nBacking up {len(selected)} project(s) to {backup_root}")
    for number in selected:
        project = plans[number].project_path
        try:
            backups[number] = str(_backup_project(project, backup_root, stamp))
        except Exception as error:
            raise SystemExit(f"backup failed for {project.name}: {error}; no files changed")

    if _capcut_running():
        raise SystemExit(
            "CapCut started while backups were being made; close it and rerun. "
            "No project files were changed."
        )

    subtitles_before = {
        number: _subtitle_fingerprint(plans[number].project_path) for number in selected
    }
    result = apply_preview(preview, [str(number) for number in selected])

    now_s = int(time.time())
    verification: dict[int, dict] = {}
    for item in result.get("updated", []):
        number = int(item["number"])
        project = plans[number].project_path
        mirror_issues = _sync_template_mirrors(project)
        _touch_edit_times(project, now_s)
        ok, issues = _verify_swap(project, plans[number])
        if mirror_issues:
            ok = False
            issues = mirror_issues + issues
        if _subtitle_fingerprint(project) != subtitles_before[number]:
            ok = False
            issues = issues + ["subtitle text/style/timing fingerprint changed"]
        verification[number] = {"ok": ok, "issues": issues}

    print(f"\nUpdated {len(result.get('updated', []))} project(s).")
    for item in result.get("updated", []):
        print(
            f"  {int(item['number']):03d}  {item['project_name']}  "
            f"{item['audio_filename']}  {item['audio_duration_us'] / 1e6:.3f}s  "
            f"{item['updated_draft_files']} draft(s)"
        )
    for item in result.get("errors", []):
        print(f"  ERROR {int(item['number']):03d}  {item['project_name']}: {item['message']}")
    for number, check in sorted(verification.items()):
        if check["ok"]:
            print(f"  verified {number:03d}")
        else:
            print(f"  VERIFY FAILED {number:03d}: " + "; ".join(check["issues"]))

    summary = {
        "time": time.strftime("%Y-%m-%d %H:%M:%S"),
        "audio_dir": str(audio_dir),
        "projects_dir": str(projects_dir),
        "engine": str(Path(args.engine).expanduser().resolve()),
        "remove_old_local_audio": args.remove_old_local_audio,
        "preview": preview.to_dict("preview")["summary"],
        "issues": preview.issues,
        "excluded": excluded,
        "selected": selected,
        "backups": {str(number): path for number, path in backups.items()},
        "updated": result.get("updated", []),
        "errors": result.get("errors", []),
        "verification": {str(number): check for number, check in verification.items()},
    }
    summary_path = _summary_path(Path(args.work_dir).expanduser().resolve())
    summary_path.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"\nSummary: {summary_path}")

    failed = bool(result.get("errors")) or any(
        not check["ok"] for check in verification.values()
    )
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
