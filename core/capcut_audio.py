"""Safely link numbered MP3 files to CapCut projects and align background clips."""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import tempfile
import copy
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


PROJECT_NAME = re.compile(r"^(?P<number>\d+)\.")
NUMBERED_MP3 = re.compile(r"^(?P<number>\d+)\.mp3$", re.IGNORECASE)
JSONDecoder = json.JSONDecoder()
JsonPath = tuple[str | int, ...]


@dataclass(frozen=True)
class _JsonArrayEdit:
    remove_indices: frozenset[int] = frozenset()
    replacements: dict[int, Any] = field(default_factory=dict)
    insert_before: dict[int, tuple[Any, ...]] = field(default_factory=dict)


def _fingerprint(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _probe_mp3_duration(path: Path) -> int:
    ffprobe = shutil.which("ffprobe")
    if ffprobe is None:
        raise ValueError(
            "ffprobe is required to read MP3 durations; install FFmpeg and add "
            "its bin folder to PATH"
        )
    try:
        result = subprocess.run(
            [
                ffprobe,
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(path),
            ],
            check=False,
            capture_output=True,
            text=True,
            timeout=60,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise ValueError(f"could not read MP3 duration for {path.name}: {error}") from error
    if result.returncode:
        message = result.stderr.strip() or f"ffprobe exited with {result.returncode}"
        raise ValueError(f"could not read MP3 duration for {path.name}: {message}")
    try:
        seconds = float(result.stdout.strip())
    except ValueError as error:
        raise ValueError(f"ffprobe returned an invalid duration for {path.name}") from error
    if not math.isfinite(seconds) or seconds <= 0:
        raise ValueError(f"MP3 has an invalid duration: {path.name}")
    return round(seconds * 1_000_000)


def _read_json(path: Path) -> tuple[str, dict[str, Any], bool]:
    raw = path.read_bytes()
    has_bom = raw.startswith(b"\xef\xbb\xbf")
    try:
        text = raw.decode("utf-8-sig")
        data = json.loads(text)
    except (UnicodeError, json.JSONDecodeError) as error:
        raise ValueError(f"{path.name} is not valid UTF-8 JSON: {error}") from error
    if not isinstance(data, dict):
        raise ValueError(f"{path.name} JSON root is not an object")
    return text, data, has_bom


def _subtitle_fingerprint(data: dict[str, Any]) -> str:
    materials = data.get("materials")
    if not isinstance(materials, dict):
        raise ValueError("project is missing materials")
    tracks = data.get("tracks")
    if not isinstance(tracks, list):
        raise ValueError("project is missing tracks")
    snapshot = {
        "text_tracks": [track for track in tracks if isinstance(track, dict) and track.get("type") == "text"],
        "text_materials": materials.get("texts"),
    }
    encoded = json.dumps(snapshot, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _skip_whitespace(text: str, index: int) -> int:
    while index < len(text) and text[index].isspace():
        index += 1
    return index


def _object_member_span(text: str, start: int, wanted: str) -> tuple[int, int]:
    index = _skip_whitespace(text, start + 1)
    while index < len(text) and text[index] != "}":
        key, key_end = JSONDecoder.raw_decode(text, index)
        if not isinstance(key, str):
            raise ValueError("invalid JSON object key")
        index = _skip_whitespace(text, key_end)
        if index >= len(text) or text[index] != ":":
            raise ValueError("invalid JSON object")
        value_start = _skip_whitespace(text, index + 1)
        _, value_end = JSONDecoder.raw_decode(text, value_start)
        if key == wanted:
            return value_start, value_end
        index = _skip_whitespace(text, value_end)
        if index < len(text) and text[index] == ",":
            index = _skip_whitespace(text, index + 1)
        elif index < len(text) and text[index] == "}":
            break
        else:
            raise ValueError("invalid JSON object separator")
    raise ValueError(f"JSON property not found: {wanted}")


def _array_item_span(text: str, start: int, wanted: int) -> tuple[int, int]:
    spans = _array_item_spans(text, start)
    if wanted < 0 or wanted >= len(spans):
        raise ValueError(f"JSON array index out of range: {wanted}")
    return spans[wanted]


def _array_item_spans(text: str, start: int) -> list[tuple[int, int]]:
    if start >= len(text) or text[start] != "[":
        raise ValueError("expected JSON array")
    spans: list[tuple[int, int]] = []
    index = _skip_whitespace(text, start + 1)
    while index < len(text) and text[index] != "]":
        _, value_end = JSONDecoder.raw_decode(text, index)
        spans.append((index, value_end))
        index = _skip_whitespace(text, value_end)
        if index < len(text) and text[index] == ",":
            index = _skip_whitespace(text, index + 1)
        elif index < len(text) and text[index] == "]":
            break
        else:
            raise ValueError("invalid JSON array separator")
    return spans


def _patch_array_text(text: str, start: int, edit: _JsonArrayEdit) -> str:
    spans = _array_item_spans(text, start)
    if edit.remove_indices - set(range(len(spans))):
        raise ValueError("JSON array removal index out of range")
    if edit.replacements.keys() - set(range(len(spans))):
        raise ValueError("JSON array replacement index out of range")
    if edit.replacements.keys() & edit.remove_indices:
        raise ValueError("cannot replace a removed JSON array item")
    if edit.insert_before.keys() - set(range(len(spans) + 1)):
        raise ValueError("JSON array insertion index out of range")

    items: list[str] = []
    for index, (item_start, item_end) in enumerate(spans):
        items.extend(
            json.dumps(item, ensure_ascii=False, separators=(",", ":"))
            for item in edit.insert_before.get(index, ())
        )
        if index in edit.remove_indices:
            continue
        replacement = edit.replacements.get(index)
        items.append(
            text[item_start:item_end]
            if replacement is None
            else json.dumps(replacement, ensure_ascii=False, separators=(",", ":"))
        )
    items.extend(
        json.dumps(item, ensure_ascii=False, separators=(",", ":"))
        for item in edit.insert_before.get(len(spans), ())
    )
    return "[" + ",".join(items) + "]"


def _path_span(text: str, path: JsonPath) -> tuple[int, int]:
    start = _skip_whitespace(text, 0)
    end = len(text)
    for component in path:
        if isinstance(component, int):
            if text[start] != "[":
                raise ValueError("expected JSON array")
            start, end = _array_item_span(text, start, component)
        else:
            if text[start] != "{":
                raise ValueError("expected JSON object")
            start, end = _object_member_span(text, start, component)
    return start, end


def _patch_json(text: str, updates: dict[JsonPath, Any]) -> str:
    for path, value in sorted(updates.items(), key=lambda item: len(item[0]), reverse=True):
        start, end = _path_span(text, path)
        replacement = (
            _patch_array_text(text, start, value)
            if isinstance(value, _JsonArrayEdit)
            else json.dumps(value, ensure_ascii=False, separators=(",", ":"))
        )
        text = text[:start] + replacement + text[end:]
    json.loads(text)
    return text


def _int_field(value: Any, label: str) -> int:
    try:
        result = int(value)
    except (TypeError, ValueError) as error:
        raise ValueError(f"{label} is invalid") from error
    return result


def _same_path(left: str, right: str) -> bool:
    return os.path.normcase(left.replace("/", os.sep)) == os.path.normcase(
        right.replace("/", os.sep)
    )


def _lock_reason(project_path: Path) -> str | None:
    if (project_path / ".locked").exists():
        return "CapCut project is currently open or locked; close it and preview again"
    for path in project_path.rglob("*"):
        if path.is_file() and (path.name in {".lock", ".locked"} or path.suffix.lower() == ".lock"):
            return f"project lock exists: {path.name}"
    return None


@dataclass
class AudioProjectPlan:
    number: str
    project_path: Path
    source_path: Path
    source_duration: int
    audio_filename: str
    old_audio_path: str
    audio_start: int
    audio_end: int
    background_start: int
    background_end: int
    background_segments: int
    draft_paths: list[Path]
    metadata_path: Path
    updates: dict[Path, dict[JsonPath, Any]]
    fingerprints: dict[Path, str]
    subtitle_fingerprints: dict[Path, str]
    project_duration: int
    cleanup_path: Path | None = None
    cleanup_paths: list[Path] = field(default_factory=list)
    cleanup_warning: str | None = None
    warnings: list[str] = field(default_factory=list)
    blockers: list[str] = field(default_factory=list)

    @property
    def eligible(self) -> bool:
        return not self.blockers

    def to_dict(self) -> dict[str, Any]:
        return {
            "number": self.number,
            "project_name": self.project_path.name,
            "audio_filename": self.audio_filename,
            "audio_path": self.source_path.as_posix(),
            "old_audio_path": self.old_audio_path,
            "audio_duration_us": self.source_duration,
            "audio_start_us": self.audio_start,
            "audio_end_us": self.audio_end,
            "background_start_us": self.background_start,
            "background_end_us": self.background_end,
            "background_segments": self.background_segments,
            "project_duration_us": self.project_duration,
            "draft_files": len(self.draft_paths),
            "cleanup_old_local_audio": bool(self.cleanup_paths or self.cleanup_path),
            "cleanup_audio_files": [
                path.name for path in self.cleanup_paths
            ] or ([self.cleanup_path.name] if self.cleanup_path else []),
            "cleanup_warning": self.cleanup_warning,
            "warnings": self.warnings,
            "blockers": self.blockers,
            "eligible": self.eligible,
        }


@dataclass
class AudioPreview:
    plans: dict[str, AudioProjectPlan]
    issues: list[str]

    def to_dict(self, preview_id: str) -> dict[str, Any]:
        projects = [plan.to_dict() for plan in self.plans.values()]
        eligible = sum(plan.eligible for plan in self.plans.values())
        return {
            "preview_id": preview_id,
            "projects": projects,
            "issues": self.issues,
            "summary": {
                "pairs": len(projects),
                "eligible": eligible,
                "blocked": len(projects) - eligible,
                "issues": len(self.issues),
            },
        }


@dataclass
class _DraftDetails:
    data: dict[str, Any]
    mp3_material_indexes: list[int]
    mp3_material_ids: set[str]
    audio_track_indexes: list[int]
    mp3_segments: list[tuple[int, int, dict[str, Any]]]
    background_start: int | None
    background_last_start: int | None
    background_end: int | None
    background_segment_count: int
    background_track_index: int | None
    background_segment_index: int | None
    project_duration: int


def _is_mp3(value: Any) -> bool:
    return isinstance(value, str) and value.replace("\\", "/").casefold().endswith(".mp3")


def _inspect_draft(path: Path, require_background: bool = False) -> _DraftDetails:
    _, data, _ = _read_json(path)
    materials = data.get("materials")
    tracks = data.get("tracks")
    if not isinstance(materials, dict) or not isinstance(tracks, list):
        raise ValueError("draft is missing materials or tracks")
    audio_materials = materials.get("audios")
    video_materials = materials.get("videos")
    if not isinstance(audio_materials, list):
        raise ValueError("draft is missing audio materials")
    if not isinstance(video_materials, list):
        video_materials = []

    mp3_material_indexes: list[int] = []
    mp3_material_ids: set[str] = set()
    for index, material in enumerate(audio_materials):
        if not isinstance(material, dict) or not (
            _is_mp3(material.get("name")) or _is_mp3(material.get("path"))
        ):
            continue
        mp3_material_indexes.append(index)
        if isinstance(material.get("id"), str):
            mp3_material_ids.add(material["id"])

    audio_track_indexes: list[int] = []
    mp3_segments: list[tuple[int, int, dict[str, Any]]] = []
    for track_index, track in enumerate(tracks):
        if not isinstance(track, dict) or track.get("type") != "audio":
            continue
        audio_track_indexes.append(track_index)
        segments = track.get("segments")
        if not isinstance(segments, list):
            raise ValueError("audio track has invalid segments")
        for segment_index, segment in enumerate(segments):
            if isinstance(segment, dict) and segment.get("material_id") in mp3_material_ids:
                mp3_segments.append((track_index, segment_index, segment))

    background_material_ids = {
        str(item["id"])
        for item in video_materials
        if isinstance(item, dict)
        and isinstance(item.get("id"), str)
        and isinstance(item.get("path"), str)
        and item["path"].replace("\\", "/").casefold().endswith("/background.png")
    }
    background_segments: list[tuple[int, int, int, int]] = []
    background_tracks: set[int] = set()
    for track_index, track in enumerate(tracks):
        if not isinstance(track, dict) or track.get("type") != "video":
            continue
        for segment_index, video_segment in enumerate(track.get("segments", [])):
            if (
                isinstance(video_segment, dict)
                and str(video_segment.get("material_id")) in background_material_ids
            ):
                timerange = video_segment.get("target_timerange")
                if not isinstance(timerange, dict):
                    raise ValueError("background clip is missing target timing")
                source_timerange = video_segment.get("source_timerange")
                if not isinstance(source_timerange, dict):
                    raise ValueError("background clip is missing source timing")
                start = _int_field(timerange.get("start"), "background target start")
                duration = _int_field(timerange.get("duration"), "background duration")
                if duration <= 0:
                    raise ValueError("background clip has non-positive duration")
                background_segments.append((start, start + duration, track_index, segment_index))
                background_tracks.add(track_index)
    background_segments.sort(key=lambda item: (item[0], item[2], item[3]))
    if background_segments and len(background_tracks) != 1:
        raise ValueError("background.png clips must be present on exactly one video track")
    if require_background and not background_segments:
        raise ValueError("project draft has no background.png timeline clips")
    for previous, current in zip(background_segments, background_segments[1:]):
        if previous[1] != current[0]:
            raise ValueError("background clips contain a gap or overlap")
    if background_segments:
        background_start = background_segments[0][0]
        last_start, background_end, background_track_index, background_segment_index = (
            background_segments[-1]
        )
    else:
        background_start = None
        last_start = None
        background_end = None
        background_track_index = None
        background_segment_index = None
    try:
        project_duration = _int_field(data.get("duration"), "project duration")
    except ValueError:
        project_duration = 0
    return _DraftDetails(
        data=data,
        mp3_material_indexes=mp3_material_indexes,
        mp3_material_ids=mp3_material_ids,
        audio_track_indexes=audio_track_indexes,
        mp3_segments=mp3_segments,
        background_start=background_start,
        background_last_start=last_start,
        background_end=background_end,
        background_segment_count=len(background_segments),
        background_track_index=background_track_index,
        background_segment_index=background_segment_index,
        project_duration=project_duration,
    )


def _metadata_audio_items(
    metadata: dict[str, Any],
) -> list[tuple[int, int, dict[str, Any]]]:
    groups = metadata.get("draft_materials")
    if not isinstance(groups, list):
        raise ValueError("draft_meta_info.json is missing draft_materials")
    music: list[tuple[int, int, dict[str, Any]]] = []
    for group_index, group in enumerate(groups):
        if not isinstance(group, dict) or not isinstance(group.get("value"), list):
            continue
        for item_index, item in enumerate(group["value"]):
            if (
                isinstance(item, dict)
                and str(item.get("metetype", "")).casefold() == "music"
                and (
                    _is_mp3(item.get("extra_info"))
                    or _is_mp3(item.get("file_Path"))
                )
            ):
                music.append((group_index, item_index, item))
    return music


def _candidate_cleanup_paths(
    project_path: Path,
    source_path: Path,
) -> list[Path]:
    try:
        resolved_project = project_path.resolve()
        resolved_source = source_path.resolve()
    except OSError:
        return []
    candidates: list[Path] = []
    for path in project_path.rglob("*.mp3"):
        if not path.is_file():
            continue
        try:
            resolved_path = path.resolve()
            resolved_path.relative_to(resolved_project)
        except (OSError, ValueError):
            continue
        if resolved_path != resolved_source:
            candidates.append(resolved_path)
    return sorted(set(candidates))


def _default_audio_material(
    audio_id: str, metadata_id: str, path: Path, duration: int
) -> dict[str, Any]:
    music_id = str(uuid.uuid4())
    return {
        "id": audio_id,
        "unique_id": uuid.uuid4().hex,
        "type": "extract_music",
        "name": path.name,
        "duration": duration,
        "path": path.as_posix(),
        "category_name": "local",
        "wave_points": [],
        "music_id": music_id,
        "app_id": 0,
        "text_id": "",
        "tone_type": "",
        "source_platform": 0,
        "video_id": "",
        "effect_id": "",
        "resource_id": "",
        "third_resource_id": "",
        "category_id": "",
        "intensifies_path": "",
        "formula_id": "",
        "check_flag": 1,
        "team_id": "",
        "local_material_id": metadata_id,
        "tone_speaker": "",
        "mock_tone_speaker": "",
        "tone_effect_id": "",
        "tone_effect_name": "",
        "tone_platform": "",
        "cloned_model_type": "",
        "tone_category_id": "",
        "tone_category_name": "",
        "tone_second_category_id": "",
        "tone_second_category_name": "",
        "tone_emotion_name_key": "",
        "tone_emotion_style": "",
        "tone_emotion_role": "",
        "tone_emotion_selection": "",
        "tone_emotion_scale": 0.0,
        "moyin_emotion": "",
        "request_id": "",
        "query": "",
        "search_id": "",
        "sound_separate_type": "",
        "is_text_edit_overdub": False,
        "is_ugc": False,
        "is_ai_clone_tone": False,
        "is_ai_clone_tone_post": False,
        "source_from": "",
        "copyright_limit_type": "none",
        "aigc_history_id": "",
        "aigc_item_id": "",
        "music_source": "",
        "pgc_id": "",
        "pgc_name": "",
        "similiar_music_info": {
            "original_song_id": "",
            "original_song_name": "",
        },
        "ai_music_type": 0,
        "ai_music_enter_from": "",
        "lyric_type": 0,
        "tts_task_id": "",
        "tts_generate_scene": "",
        "ai_music_generate_scene": 0,
        "tts_benefit_info": {
            "benefit_type": "none",
            "benefit_log_id": "",
            "benefit_log_extra": "",
            "benefit_amount": -1,
        },
        "tts_language_info": None,
        "is_ai_generate_content": False,
        "aigc_audio_type": "none",
        "aigc_audio_generate_info": None,
    }


def _default_audio_segment(material_id: str, start: int, duration: int) -> dict[str, Any]:
    return {
        "id": str(uuid.uuid4()).upper(),
        "source_timerange": {"start": 0, "duration": duration},
        "target_timerange": {"start": start, "duration": duration},
        "render_timerange": {"start": 0, "duration": 0},
        "desc": "",
        "state": 0,
        "speed": 1.0,
        "is_loop": False,
        "is_tone_modify": False,
        "reverse": False,
        "intensifies_audio": False,
        "cartoon": False,
        "volume": 1.0,
        "last_nonzero_volume": 1.0,
        "clip": None,
        "uniform_scale": None,
        "material_id": material_id,
        "extra_material_refs": [],
        "render_index": 0,
        "keyframe_refs": [],
        "visible": True,
        "track_render_index": 2,
        "is_placeholder": False,
        "template_id": "",
        "template_scene": "default",
        "raw_segment_id": "",
        "source": "segmentsourcenormal",
        "lumi_occlusion": None,
    }


def _default_audio_track(segment: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(uuid.uuid4()).upper(),
        "type": "audio",
        "segments": [segment],
        "flag": 0,
        "attribute": 4,
        "name": "",
        "is_default_name": True,
    }


def _default_audio_metadata(
    metadata_id: str, audio_path: Path, start: int, duration: int
) -> dict[str, Any]:
    return {
        "ai_group_type": "",
        "create_time": 0,
        "duration": duration,
        "enter_from": 0,
        "extra_info": audio_path.name,
        "file_Path": audio_path.as_posix(),
        "height": 0,
        "id": metadata_id,
        "import_time": 0,
        "import_time_ms": 0,
        "item_source": 1,
        "material_color_tag": "",
        "md5": "",
        "metetype": "music",
        "roughcut_time_range": {"duration": duration, "start": start},
        "sub_time_range": {"duration": -1, "start": -1},
        "type": 0,
        "width": 0,
    }


def _make_audio_metadata(
    template: dict[str, Any] | None,
    metadata_id: str,
    audio_path: Path,
    start: int,
    duration: int,
) -> dict[str, Any]:
    item = (
        copy.deepcopy(template)
        if template is not None
        else _default_audio_metadata(metadata_id, audio_path, start, duration)
    )
    item.update({
        "id": metadata_id,
        "metetype": "music",
        "extra_info": audio_path.name,
        "file_Path": audio_path.as_posix(),
        "duration": duration,
        "roughcut_time_range": {"start": start, "duration": duration},
    })
    return item


def _select_audio_metadata(
    metadata_items: list[tuple[int, int, dict[str, Any]]],
    audio_material: dict[str, Any] | None,
    old_audio_paths: set[str],
    old_audio_names: set[str],
) -> tuple[int, int, dict[str, Any]] | None:
    if not metadata_items:
        return None
    local_id = audio_material.get("local_material_id") if audio_material else None
    if isinstance(local_id, str):
        matching_id = [entry for entry in metadata_items if entry[2].get("id") == local_id]
        if matching_id:
            return matching_id[0]
    path_matches = [
        entry
        for entry in metadata_items
        if isinstance(entry[2].get("file_Path"), str)
        and any(_same_path(entry[2]["file_Path"], old_path) for old_path in old_audio_paths)
    ]
    if path_matches:
        return path_matches[0]
    name_matches = [
        entry
        for entry in metadata_items
        if entry[2].get("extra_info") in old_audio_names
    ]
    return name_matches[0] if name_matches else metadata_items[0]


def _make_audio_segment(
    template: dict[str, Any] | None,
    material_id: str,
    start: int,
    duration: int,
    available_material_ids: set[str],
    used_segment_ids: set[str],
) -> dict[str, Any]:
    segment = (
        copy.deepcopy(template)
        if template is not None
        else _default_audio_segment(material_id, start, duration)
    )
    old_id = segment.get("id")
    segment["id"] = (
        old_id if isinstance(old_id, str) and old_id not in used_segment_ids
        else str(uuid.uuid4()).upper()
    )
    segment["material_id"] = material_id
    segment["source_timerange"] = {"start": 0, "duration": duration}
    segment["target_timerange"] = {"start": start, "duration": duration}
    segment["speed"] = 1.0
    segment["is_loop"] = False
    refs = segment.get("extra_material_refs")
    if isinstance(refs, list):
        segment["extra_material_refs"] = [
            item for item in refs
            if isinstance(item, str) and item in available_material_ids
        ]
    else:
        segment["extra_material_refs"] = []
    return segment


def _audio_material_array_edit(
    audio_materials: list[Any],
    mp3_indexes: list[int],
    material_id: str,
    new_material: dict[str, Any],
) -> _JsonArrayEdit:
    matching_indexes = [
        index for index in mp3_indexes
        if isinstance(audio_materials[index], dict)
        and audio_materials[index].get("id") == material_id
    ]
    keep_index = matching_indexes[0] if matching_indexes else None
    remove_indexes = frozenset(
        index for index in mp3_indexes if index != keep_index
    )
    if keep_index is None:
        return _JsonArrayEdit(
            remove_indices=remove_indexes,
            insert_before={len(audio_materials): (new_material,)},
        )
    return _JsonArrayEdit(
        remove_indices=remove_indexes,
        replacements={keep_index: new_material},
    )


def _metadata_updates(
    metadata: dict[str, Any],
    metadata_items: list[tuple[int, int, dict[str, Any]]],
    selected_item: tuple[int, int, dict[str, Any]] | None,
    template_item: dict[str, Any] | None,
    metadata_id: str,
    audio_path: Path,
    start: int,
    duration: int,
    new_project_duration: int,
) -> dict[JsonPath, Any]:
    groups = metadata.get("draft_materials")
    if not isinstance(groups, list):
        raise ValueError("draft_meta_info.json is missing draft_materials")
    updated_item = _make_audio_metadata(
        template_item, metadata_id, audio_path, start, duration
    )
    try:
        current_duration = _int_field(
            metadata.get("tm_duration", 0), "metadata project duration"
        )
    except ValueError:
        current_duration = 0
    updates: dict[JsonPath, Any] = {
        ("tm_duration",): max(current_duration, new_project_duration)
    }
    if selected_item is not None:
        selected_group, selected_index, _ = selected_item
        for group_index, group in enumerate(groups):
            if not isinstance(group, dict) or not isinstance(group.get("value"), list):
                continue
            removals = frozenset(
                item_index
                for item_group, item_index, _ in metadata_items
                if item_group == group_index and (
                    item_group != selected_group or item_index != selected_index
                )
            )
            replacements = (
                {selected_index: updated_item}
                if group_index == selected_group
                else {}
            )
            if removals or replacements:
                updates[("draft_materials", group_index, "value")] = _JsonArrayEdit(
                    remove_indices=removals,
                    replacements=replacements,
                )
        return updates

    insert_group = next(
        (
            index for index, group in enumerate(groups)
            if isinstance(group, dict) and isinstance(group.get("value"), list)
        ),
        None,
    )
    if insert_group is None:
        updates[("draft_materials",)] = _JsonArrayEdit(
            insert_before={
                len(groups): ({"type": 0, "value": [updated_item]},)
            }
        )
    else:
        values = groups[insert_group]["value"]
        updates[("draft_materials", insert_group, "value")] = _JsonArrayEdit(
            insert_before={len(values): (updated_item,)}
        )
    return updates


def _build_plan(
    number: str,
    project_path: Path,
    source_path: Path,
    source_duration: int,
    remove_old_local_audio: bool,
) -> AudioProjectPlan:
    lock_reason = _lock_reason(project_path)
    if lock_reason:
        raise ValueError(lock_reason)
    root_draft = project_path / "draft_content.json"
    if not root_draft.is_file():
        raise ValueError("draft_content.json not found")
    timeline_root = project_path / "Timelines"
    timeline_drafts = (
        sorted(timeline_root.rglob("draft_content.json"))
        if timeline_root.is_dir()
        else []
    )
    draft_paths = [root_draft, *timeline_drafts]
    metadata_path = project_path / "draft_meta_info.json"
    if not metadata_path.is_file():
        raise ValueError("draft_meta_info.json not found")

    details = [
        _inspect_draft(path, require_background=(path == root_draft))
        for path in draft_paths
    ]
    root_detail = details[0]
    if root_detail.background_start is None or root_detail.background_last_start is None:
        raise ValueError("project draft has no background.png timeline clips")
    audio_start = root_detail.background_start
    audio_end = audio_start + source_duration
    if audio_start < 0:
        raise ValueError("background target start is negative")
    if audio_end <= root_detail.background_last_start:
        raise ValueError(
            "new MP3 ends before the final background clip starts; shorten or "
            "consolidate background clips first"
        )
    expected_background = (
        root_detail.background_start,
        root_detail.background_last_start,
        root_detail.background_end,
        root_detail.background_segment_count,
    )
    for detail in details[1:]:
        if detail.background_start is not None:
            shape = (
                detail.background_start,
                detail.background_last_start,
                detail.background_end,
                detail.background_segment_count,
            )
            if shape != expected_background:
                raise ValueError(
                    "root and timeline drafts have different background timing"
                )

    material_templates: list[dict[str, Any]] = []
    segment_templates: list[dict[str, Any]] = []
    track_templates: list[dict[str, Any]] = []
    old_audio_paths: set[str] = set()
    old_audio_names: set[str] = set()
    for detail in details:
        materials = detail.data["materials"]["audios"]
        for index in detail.mp3_material_indexes:
            material = materials[index]
            if isinstance(material.get("path"), str):
                old_audio_paths.add(material["path"])
            if isinstance(material.get("name"), str):
                old_audio_names.add(material["name"])
        if detail.mp3_segments:
            segment_templates.append(detail.mp3_segments[0][2])
            preferred_track = detail.mp3_segments[0][0]
            track_templates.append(detail.data["tracks"][preferred_track])
            material_id = detail.mp3_segments[0][2].get("material_id")
            material_templates.extend(
                item for item in materials
                if isinstance(item, dict) and item.get("id") == material_id
            )
        else:
            if detail.audio_track_indexes:
                track_templates.append(
                    detail.data["tracks"][detail.audio_track_indexes[0]]
                )
            if detail.audio_track_indexes:
                track = detail.data["tracks"][detail.audio_track_indexes[0]]
                segment_templates.extend(
                    segment for segment in track.get("segments", [])
                    if isinstance(segment, dict)
                )
            if not material_templates:
                material_templates.extend(
                    item for item in materials if isinstance(item, dict)
                )
    audio_material_template = material_templates[0] if material_templates else None
    has_mp3_material_template = (
        isinstance(audio_material_template, dict)
        and (
            _is_mp3(audio_material_template.get("name"))
            or _is_mp3(audio_material_template.get("path"))
        )
    )
    audio_material_id = str(uuid.uuid4()).upper()
    if isinstance(audio_material_template, dict) and has_mp3_material_template:
        template_audio_id = audio_material_template.get("id")
        if isinstance(template_audio_id, str):
            audio_material_id = template_audio_id

    meta_text, metadata, _ = _read_json(metadata_path)
    metadata_items = _metadata_audio_items(metadata)
    selected_metadata = _select_audio_metadata(
        metadata_items,
        audio_material_template,
        old_audio_paths,
        old_audio_names,
    )
    all_metadata_items = [
        item
        for group in metadata.get("draft_materials", [])
        if isinstance(group, dict) and isinstance(group.get("value"), list)
        for item in group["value"]
        if isinstance(item, dict)
        and str(item.get("metetype", "")).casefold() == "music"
    ]
    metadata_template = (
        selected_metadata[2]
        if selected_metadata is not None
        else next(iter(all_metadata_items), None)
    )
    metadata_id = str(uuid.uuid4())
    if selected_metadata is not None:
        selected_metadata_id = selected_metadata[2].get("id")
        if isinstance(selected_metadata_id, str):
            metadata_id = selected_metadata_id
    source_capcut_path = source_path.resolve().as_posix()
    new_material = (
        copy.deepcopy(audio_material_template)
        if isinstance(audio_material_template, dict) and has_mp3_material_template
        else _default_audio_material(
            audio_material_id, metadata_id, source_path.resolve(), source_duration
        )
    )
    new_material.update({
        "id": audio_material_id,
        "name": source_path.name,
        "path": source_capcut_path,
        "duration": source_duration,
        "local_material_id": metadata_id,
    })
    segment_template = segment_templates[0] if segment_templates else None
    track_template = track_templates[0] if track_templates else None

    try:
        metadata_project_duration = _int_field(
            metadata.get("tm_duration", 0), "metadata project duration"
        )
    except ValueError:
        metadata_project_duration = 0
    project_duration = max(
        [metadata_project_duration, *(detail.project_duration for detail in details), audio_end]
    )
    metadata_updates = _metadata_updates(
        metadata,
        metadata_items,
        selected_metadata,
        metadata_template,
        metadata_id,
        source_path.resolve(),
        audio_start,
        source_duration,
        project_duration,
    )
    updates: dict[Path, dict[JsonPath, Any]] = {}
    fingerprints: dict[Path, str] = {}
    subtitle_fingerprints: dict[Path, str] = {}
    warnings: list[str] = []
    for draft_path, detail in zip(draft_paths, details):
        draft_updates: dict[JsonPath, Any] = {}
        audio_materials = detail.data["materials"]["audios"]
        draft_updates[("materials", "audios")] = _audio_material_array_edit(
            audio_materials,
            detail.mp3_material_indexes,
            audio_material_id,
            new_material,
        )
        tracks = detail.data["tracks"]
        target_track_index = (
            detail.mp3_segments[0][0]
            if detail.mp3_segments
            else (detail.audio_track_indexes[0] if detail.audio_track_indexes else None)
        )
        used_segment_ids = {
            segment["id"]
            for track in tracks
            if isinstance(track, dict)
            for segment in track.get("segments", [])
            if isinstance(segment, dict)
            and isinstance(segment.get("id"), str)
            and not (
                track.get("type") == "audio"
                and segment.get("material_id") in detail.mp3_material_ids
            )
        }
        available_material_ids = {
            str(item["id"])
            for values in detail.data["materials"].values()
            if isinstance(values, list)
            for item in values
            if isinstance(item, dict) and isinstance(item.get("id"), str)
            and not (
                values is audio_materials
                and item.get("id") in detail.mp3_material_ids
            )
        }
        available_material_ids.add(audio_material_id)
        target_segment_template = next(
            (
                segment
                for track_index, _, segment in detail.mp3_segments
                if track_index == target_track_index
            ),
            segment_template,
        )
        new_segment = _make_audio_segment(
            target_segment_template,
            audio_material_id,
            audio_start,
            source_duration,
            available_material_ids,
            used_segment_ids,
        )
        if target_track_index is None:
            if track_template is None:
                new_track = _default_audio_track(new_segment)
            else:
                new_track = copy.deepcopy(track_template)
                new_track["type"] = "audio"
                new_track["segments"] = [new_segment]
                track_id = new_track.get("id")
                existing_track_ids = {
                    track.get("id") for track in tracks if isinstance(track, dict)
                }
                if not isinstance(track_id, str) or track_id in existing_track_ids:
                    new_track["id"] = str(uuid.uuid4()).upper()
            draft_updates[("tracks",)] = _JsonArrayEdit(
                insert_before={len(tracks): (new_track,)}
            )
        else:
            for track_index in detail.audio_track_indexes:
                track = tracks[track_index]
                segments = track["segments"]
                remove_indices = frozenset(
                    segment_index
                    for segment_track, segment_index, _ in detail.mp3_segments
                    if segment_track == track_index
                )
                insertions: dict[int, tuple[Any, ...]] = {}
                if track_index == target_track_index:
                    insert_at = len(segments)
                    for index, segment in enumerate(segments):
                        if index in remove_indices or not isinstance(segment, dict):
                            continue
                        target = segment.get("target_timerange")
                        start_value = target.get("start") if isinstance(target, dict) else 0
                        try:
                            existing_start = int(start_value) if start_value is not None else 0
                        except (TypeError, ValueError):
                            existing_start = 0
                        if existing_start > audio_start:
                            insert_at = index
                            break
                    insertions[insert_at] = (new_segment,)
                if remove_indices or insertions:
                    draft_updates[("tracks", track_index, "segments")] = _JsonArrayEdit(
                        remove_indices=remove_indices,
                        insert_before=insertions,
                    )

        if detail.background_track_index is not None:
            if (
                detail.background_last_start is None
                or detail.background_segment_index is None
            ):
                raise ValueError(
                    f"{draft_path.name} has incomplete background timing data"
                )
            remaining_background_duration = audio_end - detail.background_last_start
            draft_updates[(
                "tracks",
                detail.background_track_index,
                "segments",
                detail.background_segment_index,
                "source_timerange",
                "duration",
            )] = remaining_background_duration
            draft_updates[(
                "tracks",
                detail.background_track_index,
                "segments",
                detail.background_segment_index,
                "target_timerange",
                "duration",
            )] = remaining_background_duration
        draft_updates[("duration",)] = max(detail.project_duration, audio_end)
        updates[draft_path] = draft_updates

        text, data, _ = _read_json(draft_path)
        staged_text = _patch_json(text, draft_updates)
        _, staged_data, _ = _read_json_from_text(staged_text, draft_path.name)
        if _subtitle_fingerprint(staged_data) != _subtitle_fingerprint(data):
            raise ValueError("subtitle data changed during preview staging")
        fingerprints[draft_path] = _fingerprint(draft_path)
        subtitle_fingerprints[draft_path] = _subtitle_fingerprint(data)
        if len(detail.mp3_segments) != 1:
            action = "insert" if not detail.mp3_segments else "replace duplicate clips"
            warnings.append(
                f"{draft_path.name}: found {len(detail.mp3_segments)} MP3 timeline clips; "
                f"apply will {action} so this draft has one full-length clip"
            )
        if len(detail.mp3_material_indexes) != 1:
            warnings.append(
                f"{draft_path.name}: found {len(detail.mp3_material_indexes)} MP3 materials; "
                "apply will keep only the replacement material"
            )

    metadata_updates = dict(metadata_updates)
    updates[metadata_path] = metadata_updates
    patched_metadata = _patch_json(meta_text, metadata_updates)
    _read_json_from_text(patched_metadata, metadata_path.name)
    fingerprints[metadata_path] = _fingerprint(metadata_path)
    fingerprints[source_path.resolve()] = _fingerprint(source_path)
    if len(metadata_items) != 1:
        warnings.append(
            f"draft_meta_info.json: found {len(metadata_items)} MP3 metadata entries; "
            "apply will keep one replacement entry"
        )

    cleanup_paths = (
        _candidate_cleanup_paths(project_path, source_path)
        if remove_old_local_audio
        else []
    )
    for path in cleanup_paths:
        fingerprints[path] = _fingerprint(path)
    if cleanup_paths:
        warnings.append(
            f"Apply will remove {len(cleanup_paths)} other project-local MP3 file(s) "
            "after checking that no project JSON still references them"
        )

    old_audio_path = (
        str(audio_material_template.get("path", ""))
        if audio_material_template is not None
        else ""
    )
    return AudioProjectPlan(
        number=number,
        project_path=project_path,
        source_path=source_path.resolve(),
        source_duration=source_duration,
        audio_filename=source_path.name,
        old_audio_path=old_audio_path,
        audio_start=audio_start,
        audio_end=audio_end,
        background_start=audio_start,
        background_end=audio_end,
        background_segments=root_detail.background_segment_count,
        draft_paths=draft_paths,
        metadata_path=metadata_path,
        updates=updates,
        fingerprints=fingerprints,
        subtitle_fingerprints=subtitle_fingerprints,
        project_duration=project_duration,
        cleanup_path=cleanup_paths[0] if cleanup_paths else None,
        cleanup_paths=cleanup_paths,
        warnings=warnings,
    )


def create_audio_preview(
    audio_directory: str | Path,
    projects_directory: str | Path,
    remove_old_local_audio: bool = True,
) -> AudioPreview:
    audio_root = Path(audio_directory).expanduser().resolve()
    projects_root = Path(projects_directory).expanduser().resolve()
    if not audio_root.is_dir():
        raise NotADirectoryError(f"MP3 directory not found: {audio_root}")
    if not projects_root.is_dir():
        raise NotADirectoryError(f"CapCut projects directory not found: {projects_root}")

    project_map: dict[str, list[Path]] = {}
    for path in projects_root.iterdir():
        match = PROJECT_NAME.match(path.name) if path.is_dir() else None
        if match:
            project_map.setdefault(str(int(match.group("number"))), []).append(path)
    audio_map: dict[str, list[Path]] = {}
    for path in audio_root.iterdir():
        match = NUMBERED_MP3.fullmatch(path.name) if path.is_file() else None
        if match:
            audio_map.setdefault(str(int(match.group("number"))), []).append(path)

    plans: dict[str, AudioProjectPlan] = {}
    issues: list[str] = []
    for number, project_paths in sorted(project_map.items(), key=lambda item: min(item[1]).name):
        project_path = project_paths[0]
        if len(project_paths) != 1:
            issues.append(
                f"ambiguous CapCut project folders beginning with {number}: "
                + ", ".join(sorted(path.name for path in project_paths))
            )
            continue
        candidates = audio_map.get(number, [])
        if not candidates:
            issues.append(f"{project_path.name}: no matching numbered MP3 for surah {number}")
            continue
        if len(candidates) != 1:
            issues.append(
                f"{project_path.name}: ambiguous numbered MP3 files: "
                + ", ".join(sorted(path.name for path in candidates))
            )
            continue
        source_path = candidates[0]
        try:
            source_duration = _probe_mp3_duration(source_path)
            plan = _build_plan(
                number,
                project_path,
                source_path,
                source_duration,
                remove_old_local_audio,
            )
        except (OSError, UnicodeError, TypeError, ValueError) as error:
            issues.append(f"{project_path.name} -> {source_path.name}: {error}")
            continue
        plans[number] = plan
    return AudioPreview(plans=plans, issues=issues)


def _files_unchanged(preview: AudioPreview, selected_numbers: list[str]) -> bool:
    try:
        return all(
            _plan_files_unchanged(preview.plans[number])
            for number in selected_numbers
        )
    except OSError:
        return False


def _plan_files_unchanged(
    plan: AudioProjectPlan, ignored_paths: set[Path] | None = None
) -> bool:
    ignored = ignored_paths or set()
    return all(
        path in ignored or (path.is_file() and _fingerprint(path) == digest)
        for path, digest in plan.fingerprints.items()
    )


def _encode_text(text: str, has_bom: bool) -> bytes:
    encoded = text.encode("utf-8")
    return (b"\xef\xbb\xbf" + encoded) if has_bom else encoded


def _atomic_restore(path: Path, contents: bytes) -> None:
    temp_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=f".{path.name}.", suffix=".rollback", delete=False) as temp:
            temp_path = temp.name
            temp.write(contents)
        os.replace(temp_path, path)
        temp_path = None
    finally:
        if temp_path is not None:
            try:
                os.unlink(temp_path)
            except FileNotFoundError:
                pass


def _has_other_local_audio_references(
    project_path: Path, candidate_path: Path, ignored_paths: set[Path]
) -> bool:
    candidate_name = candidate_path.name.casefold()
    candidate_normalized = candidate_path.as_posix().casefold()
    for path in project_path.rglob("*.json"):
        if path in ignored_paths:
            continue
        try:
            contents = path.read_text(encoding="utf-8-sig").casefold()
            normalized_contents = contents.replace("\\", "/")
            if candidate_normalized in normalized_contents or candidate_name in contents:
                return True
        except (OSError, UnicodeError):
            return True
    return False


def apply_audio_preview(
    preview: AudioPreview, selected_numbers: list[str]
) -> dict[str, list[dict[str, Any]]]:
    if not selected_numbers:
        raise ValueError("Select at least one eligible project")
    if len(set(selected_numbers)) != len(selected_numbers):
        raise ValueError("Duplicate project selections are not allowed")
    unknown = set(selected_numbers) - set(preview.plans)
    if unknown:
        raise ValueError("Unknown project selection: " + ", ".join(sorted(unknown)))
    ineligible = [
        number for number in selected_numbers if not preview.plans[number].eligible
    ]
    if ineligible:
        raise ValueError("Cannot apply blocked projects: " + ", ".join(sorted(ineligible)))
    if not _files_unchanged(preview, selected_numbers):
        raise RuntimeError(
            "MP3 or CapCut files changed since preview; scan again before applying"
        )

    updated: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    for number in selected_numbers:
        plan = preview.plans[number]
        try:
            lock_reason = _lock_reason(plan.project_path)
            if lock_reason:
                raise RuntimeError(lock_reason)
            staged: list[tuple[Path, bytes, bytes]] = []
            for path, updates in plan.updates.items():
                original_bytes = path.read_bytes()
                if _fingerprint(path) != plan.fingerprints[path]:
                    raise RuntimeError(
                        "MP3 or CapCut files changed since preview; scan again before applying"
                    )
                has_bom = original_bytes.startswith(b"\xef\xbb\xbf")
                original_text = original_bytes.decode("utf-8-sig")
                patched_text = _patch_json(original_text, updates)
                _, patched_data, _ = _read_json_from_text(patched_text, path.name)
                expected_subtitles = plan.subtitle_fingerprints.get(path)
                if expected_subtitles and _subtitle_fingerprint(patched_data) != expected_subtitles:
                    raise ValueError("subtitle data changed during audio update")
                _validate_updated_file(plan, path, patched_data)
                staged.append((path, original_bytes, _encode_text(patched_text, has_bom)))

            written: list[tuple[Path, bytes]] = []
            try:
                for path, original_bytes, new_bytes in staged:
                    lock_reason = _lock_reason(plan.project_path)
                    if lock_reason:
                        raise RuntimeError(lock_reason)
                    if not _plan_files_unchanged(
                        plan, {written_path for written_path, _ in written}
                    ):
                        raise RuntimeError(
                            "MP3 or CapCut files changed since preview; scan again before applying"
                        )
                    _replace_bytes(path, new_bytes)
                    written.append((path, original_bytes))
            except (OSError, RuntimeError):
                for path, original_bytes in reversed(written):
                    _atomic_restore(path, original_bytes)
                raise

            removed_audio_files: list[str] = []
            cleanup_messages: list[str] = []
            for cleanup_path in plan.cleanup_paths or (
                [plan.cleanup_path] if plan.cleanup_path else []
            ):
                if not cleanup_path.is_file():
                    continue
                expected_fingerprint = plan.fingerprints.get(cleanup_path)
                if (
                    expected_fingerprint is None
                    or _fingerprint(cleanup_path) != expected_fingerprint
                ):
                    cleanup_messages.append(
                        f"{cleanup_path.name} changed after preview; it was kept"
                    )
                elif _has_other_local_audio_references(
                    plan.project_path,
                    cleanup_path,
                    set(plan.updates),
                ):
                    cleanup_messages.append(
                        f"{cleanup_path.name} is still referenced by project JSON; it was kept"
                    )
                else:
                    try:
                        cleanup_path.unlink()
                        removed_audio_files.append(cleanup_path.name)
                    except OSError as error:
                        cleanup_messages.append(
                            f"{cleanup_path.name} could not be removed: {error}"
                        )
            updated.append({
                "number": plan.number,
                "project_name": plan.project_path.name,
                "audio_filename": plan.audio_filename,
                "audio_duration_us": plan.source_duration,
                "updated_background_segments": plan.background_segments,
                "updated_draft_files": len(plan.draft_paths),
                "removed_old_local_audio": bool(removed_audio_files),
                "removed_local_mp3_count": len(removed_audio_files),
                "removed_local_mp3_files": removed_audio_files,
                "cleanup_message": "; ".join(cleanup_messages) or None,
            })
        except (
            OSError,
            RuntimeError,
            UnicodeError,
            TypeError,
            ValueError,
            json.JSONDecodeError,
        ) as error:
            errors.append({
                "number": plan.number,
                "project_name": plan.project_path.name,
                "message": str(error),
            })
    return {"updated": updated, "errors": errors}


def _read_json_from_text(text: str, name: str) -> tuple[str, dict[str, Any], bool]:
    try:
        data = json.loads(text)
    except json.JSONDecodeError as error:
        raise ValueError(f"{name} could not be parsed after update: {error}") from error
    if not isinstance(data, dict):
        raise ValueError(f"{name} JSON root is not an object")
    return text, data, False


def _validate_updated_file(
    plan: AudioProjectPlan, path: Path, data: dict[str, Any]
) -> None:
    if path == plan.metadata_path:
        groups = data.get("draft_materials")
        if not isinstance(groups, list):
            raise ValueError("updated metadata is missing draft_materials")
        music = [
            item
            for group in groups
            if isinstance(group, dict) and isinstance(group.get("value"), list)
            for item in group["value"]
            if isinstance(item, dict)
            and item.get("extra_info") == plan.audio_filename
            and str(item.get("metetype", "")).casefold() == "music"
        ]
        if len(music) != 1:
            raise ValueError("updated metadata does not identify one linked MP3")
        item = music[0]
        roughcut = item.get("roughcut_time_range")
        if (
            item.get("file_Path") != plan.source_path.as_posix()
            or int(item.get("duration", -1)) != plan.source_duration
            or not isinstance(roughcut, dict)
            or int(roughcut.get("start", -1)) != plan.audio_start
            or int(roughcut.get("duration", -1)) != plan.source_duration
            or int(data.get("tm_duration", 0)) < plan.audio_end
        ):
            raise ValueError("updated audio metadata failed validation")
        return

    details = _inspect_draft_from_data(data, plan)
    if (
        details["audio_path"] != plan.source_path.as_posix()
        or details["audio_name"] != plan.audio_filename
        or details["source_duration"] != plan.source_duration
        or details["audio_start"] != plan.audio_start
        or details["audio_end"] != plan.audio_end
        or details["project_duration"] < plan.audio_end
    ):
        raise ValueError("updated MP3/background timeline failed validation")
    if details["background_end"] is not None and (
        details["background_end"] != plan.audio_end
        or details["background_start"] != plan.audio_start
        or details["background_source_duration"] != details["background_target_duration"]
    ):
        raise ValueError("updated background timing failed validation")


def _inspect_draft_from_data(data: dict[str, Any], plan: AudioProjectPlan) -> dict[str, Any]:
    materials = data.get("materials", {})
    tracks = data.get("tracks", [])
    audio_materials = materials.get("audios", [])
    target_materials = [
        material
        for material in audio_materials
        if isinstance(material, dict)
        and material.get("path") == plan.source_path.as_posix()
        and material.get("name") == plan.audio_filename
    ]
    mp3_materials = [
        material
        for material in audio_materials
        if isinstance(material, dict)
        and (_is_mp3(material.get("name")) or _is_mp3(material.get("path")))
    ]
    if len(target_materials) != 1 or len(mp3_materials) != 1:
        raise ValueError("updated draft does not contain only the replacement MP3 material")
    audio_material = target_materials[0]
    matching_segments = [
        segment
        for track in tracks
        if isinstance(track, dict) and track.get("type") == "audio"
        for segment in track.get("segments", [])
        if isinstance(segment, dict)
        and segment.get("material_id") == audio_material.get("id")
    ]
    if len(matching_segments) != 1:
        raise ValueError("updated draft does not contain one replacement audio clip")
    segment = matching_segments[0]
    audio_start = int(segment["target_timerange"]["start"])
    audio_end = audio_start + int(segment["target_timerange"]["duration"])
    if (
        int(segment["source_timerange"]["start"]) != 0
        or int(segment["source_timerange"]["duration"]) != plan.source_duration
        or int(segment["target_timerange"]["duration"]) != plan.source_duration
        or int(audio_material["duration"]) != plan.source_duration
    ):
        raise ValueError("updated audio source/target ranges failed validation")

    background_ids = {
        item.get("id")
        for item in materials.get("videos", [])
        if isinstance(item, dict)
        and isinstance(item.get("path"), str)
        and item["path"].replace("\\", "/").casefold().endswith("/background.png")
    }
    backgrounds = [
        segment
        for track in tracks
        if isinstance(track, dict) and track.get("type") == "video"
        for segment in track.get("segments", [])
        if isinstance(segment, dict) and segment.get("material_id") in background_ids
    ]
    backgrounds.sort(key=lambda item: int(item["target_timerange"]["start"]))
    if backgrounds:
        last_background = backgrounds[-1]
        background_end = (
            int(last_background["target_timerange"]["start"])
            + int(last_background["target_timerange"]["duration"])
        )
        background_source_duration = int(last_background["source_timerange"]["duration"])
        background_target_duration = int(last_background["target_timerange"]["duration"])
        background_start = int(backgrounds[0]["target_timerange"]["start"])
    else:
        background_end = None
        background_source_duration = None
        background_target_duration = None
        background_start = None
    return {
        "audio_path": audio_material.get("path"),
        "audio_name": audio_material.get("name"),
        "source_duration": int(segment["source_timerange"]["duration"]),
        "audio_start": audio_start,
        "audio_end": audio_end,
        "background_start": background_start,
        "background_end": background_end,
        "background_source_duration": background_source_duration,
        "background_target_duration": background_target_duration,
        "project_duration": int(data.get("duration", 0)),
    }


def _write_temp(path: Path, contents: bytes) -> str:
    with tempfile.NamedTemporaryFile(
        dir=path.parent,
        prefix=f".{path.name}.",
        suffix=".tmp",
        delete=False,
    ) as temp:
        temp.write(contents)
        return temp.name


def _replace_bytes(path: Path, contents: bytes) -> None:
    temp_path = _write_temp(path, contents)
    try:
        os.replace(temp_path, path)
    finally:
        if os.path.exists(temp_path):
            os.unlink(temp_path)
