"""
Quran SRT Sync - Web Application Server (FastAPI)
Provides modern REST API & Interactive Web Interface for Quran subtitle synchronization.
"""

import os
import sys
import threading
import uuid
import shutil
import numpy as np
from collections import OrderedDict
from html import escape
from typing import Any
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel
import requests

# Ensure core imports work
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
if CURRENT_DIR not in sys.path:
    sys.path.insert(0, CURRENT_DIR)

from core.srt_parser import read_srt_file, write_srt_file, parse_srt_content
from core.aligner import QuranAligner
from core.bulk import pair_bulk_files
from core.quran_db import detect_surah_from_text
from core.audio import load_and_resample_audio, compute_energy_envelope
from core.capcut_timing import (
    Preview,
    apply_preview,
    create_preview,
    resolve_ambiguous_matches,
)
from core.capcut_audio import (
    AudioPreview,
    apply_audio_preview,
    create_audio_preview,
)
from core.quran_generator import QuranGenerator
from core.quran_downloader import QuranDownloader

app = FastAPI(
    title="Quran SRT Sync",
    description="Synchronizes Quran subtitles with recitation audio for video editing",
    version="1.0.0"
)

# Upload and temporary storage
UPLOAD_DIR = os.path.join(CURRENT_DIR, "uploads")
STATIC_DIR = os.path.join(CURRENT_DIR, "static")
SAMPLES_DIR = os.path.join(CURRENT_DIR, "samples")

os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(STATIC_DIR, exist_ok=True)

# Mount static assets
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

# In-memory session store
SESSIONS = {}
CAPCUT_PREVIEWS: OrderedDict[str, Preview] = OrderedDict()
CAPCUT_AUDIO_PREVIEWS: OrderedDict[str, AudioPreview] = OrderedDict()
QURAN_GENERATOR = QuranGenerator()
QURAN_DOWNLOADER = QuranDownloader()
BULK_PROGRESS = {}
BULK_CANCELLATIONS = {}
BULK_PROGRESS_LOCK = threading.Lock()


class BulkSyncCancelled(Exception):
    """Raised at a safe alignment checkpoint when bulk synchronization is stopped."""


@app.get("/", response_class=HTMLResponse)
async def serve_index():
    index_file = os.path.join(STATIC_DIR, "index.html")
    if not os.path.exists(index_file):
        raise HTTPException(status_code=404, detail="UI index.html not found.")
    with open(index_file, "r", encoding="utf-8") as f:
        content = f.read()
    default_srt_dir = escape(os.path.join(CURRENT_DIR, "data", "arabic_srt"), quote=True)
    local_app_data = os.environ.get("LOCALAPPDATA", "")
    default_capcut_dir = escape(
        os.path.join(
            local_app_data,
            "CapCut",
            "User Data",
            "Projects",
            "com.lveditor.draft",
        ),
        quote=True,
    )
    return (
        content.replace("__DEFAULT_ARABIC_SRT_DIR__", default_srt_dir)
        .replace("__DEFAULT_CAPCUT_PROJECTS_DIR__", default_capcut_dir)
    )


@app.get("/favicon.ico", include_in_schema=False)
async def serve_favicon():
    favicon_file = os.path.join(STATIC_DIR, "favicon.svg")
    if not os.path.exists(favicon_file):
        raise HTTPException(status_code=404, detail="Favicon not found.")
    return FileResponse(favicon_file, media_type="image/svg+xml")


@app.get("/api/health")
async def health_check():
    return {"status": "ok", "app": "Quran SRT Sync", "version": "1.0.0"}


@app.get("/api/audio/{filename}")
async def stream_audio(filename: str):
    """Streams audio file for HTML5 playback."""
    # Check upload dir first, then samples dir
    path1 = os.path.join(UPLOAD_DIR, filename)
    path2 = os.path.join(SAMPLES_DIR, filename)

    audio_path = path1 if os.path.exists(path1) else path2
    if not os.path.exists(audio_path):
        raise HTTPException(status_code=404, detail="Audio file not found")

    return FileResponse(audio_path, media_type="audio/mpeg")


@app.get("/api/download/{filename}")
async def download_file(filename: str):
    """Downloads synchronized SRT file."""
    file_path = os.path.join(UPLOAD_DIR, filename)
    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="Requested file not found")

    return FileResponse(
        file_path,
        media_type="application/x-subrip",
        filename=filename,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'}
    )


@app.get("/api/load-sample")
async def load_sample():
    """Loads bundled Al-Fatiha sample for instant one-click testing."""
    sample_mp3 = os.path.join(SAMPLES_DIR, "al_fatiha.mp3")
    sample_srt = os.path.join(SAMPLES_DIR, "al_fatiha_original.srt")

    if not os.path.exists(sample_mp3) or not os.path.exists(sample_srt):
        raise HTTPException(status_code=404, detail="Sample files not found on disk")

    session_id = str(uuid.uuid4())
    audio_copy_name = f"{session_id}_sample.mp3"
    audio_copy_path = os.path.join(UPLOAD_DIR, audio_copy_name)
    shutil.copyfile(sample_mp3, audio_copy_path)

    entries = read_srt_file(sample_srt)
    all_text = " ".join(e['text'] for e in entries)
    surah_info = detect_surah_from_text(all_text)

    # Compute quick waveform envelope
    audio_16k, duration, _ = load_and_resample_audio(audio_copy_path, target_sr=16000)
    rms, _ = compute_energy_envelope(audio_16k, frame_ms=100.0, hop_ms=100.0)
    # Downsample waveform to ~100 peaks for smooth UI visualization
    peaks = [float(np.round(p, 4)) for p in rms]
    step = max(1, len(peaks) // 100)
    waveform_summary = peaks[::step][:100]

    SESSIONS[session_id] = {
        'audio_path': audio_copy_path,
        'audio_filename': audio_copy_name,
        'entries': entries,
        'surah_info': surah_info,
        'duration': duration
    }

    return {
        "status": "success",
        "session_id": session_id,
        "audio_url": f"/api/audio/{audio_copy_name}",
        "audio_filename": "al_fatiha.mp3",
        "audio_duration": round(duration, 2),
        "waveform": waveform_summary,
        "entries": entries,
        "total_subtitles": len(entries),
        "surah_info": surah_info
    }


@app.post("/api/upload")
async def upload_files(
    audio_file: UploadFile = File(...),
    srt_file: UploadFile = File(...)
):
    """Handles audio & SRT uploads and returns previews."""
    session_id = str(uuid.uuid4())
    
    # Save audio file
    source_audio_filename = audio_file.filename or "audio.mp3"
    audio_ext = os.path.splitext(source_audio_filename)[1].lower() or ".mp3"
    audio_filename = f"{session_id}_audio{audio_ext}"
    audio_path = os.path.join(UPLOAD_DIR, audio_filename)

    with open(audio_path, "wb") as f:
        content = await audio_file.read()
        f.write(content)

    # Read SRT file content
    srt_bytes = await srt_file.read()
    # Decode with fallback encodings
    srt_text = None
    for enc in ['utf-8-sig', 'utf-8', 'cp1256', 'iso-8859-6', 'latin-1']:
        try:
            srt_text = srt_bytes.decode(enc)
            if any('\u0600' <= c <= '\u06FF' for c in srt_text):
                break
        except UnicodeDecodeError:
            continue

    if srt_text is None:
        srt_text = srt_bytes.decode('utf-8', errors='replace')

    entries = parse_srt_content(srt_text)
    if not entries:
        raise HTTPException(status_code=400, detail="Could not find valid SRT subtitle entries in the uploaded file.")

    # Process audio duration & waveform
    try:
        audio_16k, duration, _ = load_and_resample_audio(audio_path, target_sr=16000)
        rms, _ = compute_energy_envelope(audio_16k, frame_ms=100.0, hop_ms=100.0)
        peaks = [float(np.round(p, 4)) for p in rms]
        step = max(1, len(peaks) // 100)
        waveform_summary = peaks[::step][:100]
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Audio processing failed: {str(e)}")

    all_text = " ".join(e['text'] for e in entries)
    surah_info = detect_surah_from_text(all_text)

    SESSIONS[session_id] = {
        'audio_path': audio_path,
        'audio_filename': audio_filename,
        'entries': entries,
        'surah_info': surah_info,
        'duration': duration,
        'orig_srt_filename': srt_file.filename or "subtitles.srt"
    }

    return {
        "status": "success",
        "session_id": session_id,
        "audio_url": f"/api/audio/{audio_filename}",
        "audio_filename": source_audio_filename,
        "audio_duration": round(duration, 2),
        "waveform": waveform_summary,
        "entries": entries,
        "total_subtitles": len(entries),
        "surah_info": surah_info
    }


class SyncOptionsRequest(BaseModel):
    mode: str = "preserve"              # 'preserve', 'word', 'verse'
    words_per_sub: int = 1
    whisper_model: str = "small"        # 'tiny', 'base', 'small'
    global_offset_ms: float = 0.0
    start_padding_ms: float = 60.0
    end_padding_ms: float = 120.0
    min_duration_ms: float = 600.0
    prevent_overlaps: bool = True
    repetition_mode: str = "encompass"   # 'encompass' (default), 'duplicate', 'off'


class SyncRequest(SyncOptionsRequest):
    session_id: str


class BulkDirectoriesRequest(BaseModel):
    audio_dir: str
    srt_dir: str


class BulkPairSyncRequest(SyncOptionsRequest):
    session_id: str | None = None
    audio_dir: str
    srt_dir: str
    audio_filename: str
    srt_filename: str
    progress_id: str | None = None


class CapCutPreviewRequest(BaseModel):
    projects_dir: str
    srt_dir: str
    allow_overlaps: bool = True
    extend_project_duration: bool = True
    skip_invalid_durations: bool = False


class CapCutAudioPreviewRequest(BaseModel):
    projects_dir: str
    audio_dir: str
    remove_old_local_audio: bool = True


class CapCutAudioApplyRequest(BaseModel):
    preview_id: str
    selected_numbers: list[str]


class CapCutApplyRequest(BaseModel):
    preview_id: str
    selected_numbers: list[str]


class CapCutMatchResolution(BaseModel):
    number: str
    srt_index: int
    capcut_indices: list[int]


class CapCutResolveRequest(BaseModel):
    preview_id: str
    resolutions: list[CapCutMatchResolution]


class QuranGeneratorRequest(BaseModel):
    surah: int | None = None
    all_surahs: bool = False
    reciter_id: int
    translation_id: int
    download_audio: bool = False
    clean_translation: bool = True
    add_numbers: bool = True


class QuranDownloaderRequest(BaseModel):
    action: str = "download"
    reciter_name: str | None = None
    folder: str | None = None
    output_root: str = r"C:\QuroniKarim"
    auto_update_metadata: bool = True
    remove_comments: bool = True
    remove_personal_tags: bool = True


@app.post("/api/capcut/preview")
def preview_capcut_timing(req: CapCutPreviewRequest):
    """Checks numbered SRT/project pairs and returns a non-destructive timing preview."""
    try:
        preview = create_preview(
            srt_directory=req.srt_dir,
            projects_directory=req.projects_dir,
            allow_overlaps=req.allow_overlaps,
            extend_project_duration=req.extend_project_duration,
            skip_invalid_durations=req.skip_invalid_durations,
        )
    except (NotADirectoryError, OSError, ValueError) as error:
        raise HTTPException(status_code=400, detail=str(error)) from error

    preview_id = str(uuid.uuid4())
    CAPCUT_PREVIEWS[preview_id] = preview
    while len(CAPCUT_PREVIEWS) > 3:
        CAPCUT_PREVIEWS.popitem(last=False)
    return preview.to_dict(preview_id)


@app.post("/api/capcut/audio/preview")
def preview_capcut_audio(req: CapCutAudioPreviewRequest):
    """Previews numbered MP3 links and matching CapCut background timing."""
    try:
        preview = create_audio_preview(
            audio_directory=req.audio_dir,
            projects_directory=req.projects_dir,
            remove_old_local_audio=req.remove_old_local_audio,
        )
    except (NotADirectoryError, OSError, TypeError, ValueError) as error:
        raise HTTPException(status_code=400, detail=str(error)) from error

    preview_id = str(uuid.uuid4())
    CAPCUT_AUDIO_PREVIEWS[preview_id] = preview
    while len(CAPCUT_AUDIO_PREVIEWS) > 3:
        CAPCUT_AUDIO_PREVIEWS.popitem(last=False)
    return preview.to_dict(preview_id)


@app.post("/api/capcut/audio/apply")
def apply_capcut_audio(req: CapCutAudioApplyRequest):
    """Applies selected MP3 links and background timing from an unchanged preview."""
    preview = CAPCUT_AUDIO_PREVIEWS.pop(req.preview_id, None)
    if preview is None:
        raise HTTPException(
            status_code=400,
            detail="Preview expired or already used. Scan the folders again before applying.",
        )
    try:
        result = apply_audio_preview(preview, req.selected_numbers)
    except (OSError, RuntimeError, TypeError, ValueError) as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    return {
        "status": "partial" if result["errors"] else "success",
        "updated": result["updated"],
        "errors": result["errors"],
    }


@app.post("/api/capcut/resolve")
def resolve_capcut_matches(req: CapCutResolveRequest):
    """Applies explicit user choices to ambiguous matches in a read-only preview."""
    preview = CAPCUT_PREVIEWS.get(req.preview_id)
    if preview is None:
        raise HTTPException(
            status_code=400,
            detail="Preview expired or already used. Scan the folders again before resolving.",
        )
    try:
        resolve_ambiguous_matches(
            preview,
            [
                (item.number, item.srt_index, tuple(item.capcut_indices))
                for item in req.resolutions
            ],
        )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    return preview.to_dict(req.preview_id)


@app.get("/api/quran-generator/options")
def quran_generator_options(refresh: bool = False):
    try:
        return QURAN_GENERATOR.options(force_refresh=refresh)
    except FileNotFoundError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except (requests.RequestException, ImportError, RuntimeError) as error:
        raise HTTPException(
            status_code=502,
            detail=f"Could not load Quran.com reciter and translation choices: {error}",
        ) from error


@app.post("/api/quran-generator/start")
def start_quran_generation(req: QuranGeneratorRequest):
    try:
        return QURAN_GENERATOR.start(
            surah=req.surah,
            all_surahs=req.all_surahs,
            reciter_id=req.reciter_id,
            translation_id=req.translation_id,
            download_audio=req.download_audio,
            clean_translation=req.clean_translation,
            add_numbers=req.add_numbers,
        )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except FileNotFoundError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except RuntimeError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@app.get("/api/quran-generator/status/{job_id}")
def quran_generation_status(job_id: str):
    try:
        return QURAN_GENERATOR.status(job_id)
    except KeyError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error


@app.get("/api/quran-downloader/options")
def quran_downloader_options(refresh: bool = False):
    try:
        return QURAN_DOWNLOADER.options(force_refresh=refresh)
    except FileNotFoundError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except (requests.RequestException, RuntimeError) as error:
        raise HTTPException(
            status_code=502,
            detail=f"Could not load QuranicAudio reciters: {error}",
        ) from error


@app.post("/api/quran-downloader/start")
def start_quran_downloader(req: QuranDownloaderRequest):
    try:
        return QURAN_DOWNLOADER.start(
            action=req.action,
            reciter_name=req.reciter_name,
            folder=req.folder,
            output_root=req.output_root,
            auto_update_metadata=req.auto_update_metadata,
            remove_comments=req.remove_comments,
            remove_personal_tags=req.remove_personal_tags,
        )
    except (NotADirectoryError, ValueError) as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except FileNotFoundError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except requests.RequestException as error:
        raise HTTPException(
            status_code=502,
            detail=f"Could not validate QuranicAudio reciter: {error}",
        ) from error
    except RuntimeError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@app.get("/api/quran-downloader/status/{job_id}")
def quran_downloader_status(job_id: str):
    try:
        return QURAN_DOWNLOADER.status(job_id)
    except KeyError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error


@app.post("/api/capcut/apply")
def apply_capcut_timing(req: CapCutApplyRequest):
    """Applies selected eligible projects from an unchanged preview."""
    preview = CAPCUT_PREVIEWS.pop(req.preview_id, None)
    if preview is None:
        raise HTTPException(
            status_code=400,
            detail="Preview expired or already used. Scan the folders again before applying.",
        )
    try:
        result = apply_preview(preview, req.selected_numbers)
    except (OSError, RuntimeError, ValueError) as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    has_skipped_timings = any(
        item["skipped_invalid_duration_subtitles"] for item in result["updated"]
    )
    return {
        "status": (
            "partial" if result["errors"] or has_skipped_timings else "success"
        ),
        "updated": result["updated"],
        "errors": result["errors"],
    }


@app.post("/api/bulk/pairs")
def preview_bulk_pairs(req: BulkDirectoriesRequest):
    """Previews numbered MP3 and *_arabic.srt pairs from local directories."""
    try:
        pairing = pair_bulk_files(req.audio_dir, req.srt_dir)
    except (NotADirectoryError, OSError) as error:
        raise HTTPException(status_code=400, detail=str(error)) from error

    return {
        "matches": [
            {"audio_filename": audio.name, "srt_filename": subtitle.name}
            for audio, subtitle in pairing.matches
        ],
        "issues": pairing.errors,
        "output_dir": os.path.join(os.path.abspath(req.audio_dir), "srt")
    }


@app.post("/api/bulk/synchronize")
def synchronize_bulk_pair(req: BulkPairSyncRequest) -> dict[str, Any]:
    """Synchronizes one verified pair and writes the Arabic SRT to the audio directory's srt folder."""
    try:
        pairing = pair_bulk_files(req.audio_dir, req.srt_dir)
    except (NotADirectoryError, OSError) as error:
        raise HTTPException(status_code=400, detail=str(error)) from error

    pair = next(
        (
            (audio, subtitle)
            for audio, subtitle in pairing.matches
            if audio.name == req.audio_filename and subtitle.name == req.srt_filename
        ),
        None
    )
    if pair is None:
        raise HTTPException(status_code=400, detail="The selected audio and SRT are not a valid numbered pair.")

    audio_path, srt_path = pair
    output_dir = os.path.join(os.path.abspath(req.audio_dir), "srt")
    output_filename = f"{srt_path.stem}.srt"
    output_path = os.path.join(output_dir, output_filename)
    if os.path.isfile(output_path):
        return {
            "status": "skipped",
            "audio_filename": audio_path.name,
            "srt_filename": srt_path.name,
            "output_filename": output_filename,
            "output_path": output_path,
        }

    if req.progress_id:
        with BULK_PROGRESS_LOCK:
            BULK_PROGRESS[req.progress_id] = {
                "step": 0.0,
                "total": 6,
                "message": "Starting synchronization..."
            }
            cancellation_event = threading.Event()
            BULK_CANCELLATIONS[req.progress_id] = cancellation_event
    else:
        cancellation_event = None

    try:
        entries = read_srt_file(str(srt_path))
        if not entries:
            raise ValueError(f"No valid subtitle entries found in {srt_path.name}")
        aligner_options = {}
        event = cancellation_event
        if req.progress_id and event is not None:
            progress_id = req.progress_id

            def report_progress(
                step: float,
                total: int,
                message: str,
                event: threading.Event = event,
            ):
                if event.is_set():
                    raise BulkSyncCancelled()
                with BULK_PROGRESS_LOCK:
                    BULK_PROGRESS[progress_id] = {
                        "step": step,
                        "total": total,
                        "message": message
                    }

            aligner_options["progress_callback"] = report_progress

        result = QuranAligner(
            whisper_model_name=req.whisper_model,
            **aligner_options
        ).synchronize(
            audio_path=str(audio_path),
            srt_entries=entries,
            mode=req.mode,
            words_per_sub=req.words_per_sub,
            global_offset_ms=req.global_offset_ms,
            start_padding_ms=req.start_padding_ms,
            end_padding_ms=req.end_padding_ms,
            min_duration_ms=req.min_duration_ms,
            prevent_overlaps=req.prevent_overlaps,
            repetition_mode=req.repetition_mode
        )
        if cancellation_event and cancellation_event.is_set():
            raise BulkSyncCancelled()
        os.makedirs(output_dir, exist_ok=True)
        write_srt_file(output_path, result['synced_entries'])
    except BulkSyncCancelled:
        return {
            "status": "cancelled",
            "audio_filename": audio_path.name,
            "srt_filename": srt_path.name
        }
    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to synchronize {srt_path.name}: {error}"
        ) from error
    finally:
        if req.progress_id:
            with BULK_PROGRESS_LOCK:
                BULK_PROGRESS.pop(req.progress_id, None)
                BULK_CANCELLATIONS.pop(req.progress_id, None)

    return {
        "status": "success",
        "audio_filename": audio_path.name,
        "srt_filename": srt_path.name,
        "output_filename": output_filename,
        "output_path": output_path,
        "stats": result['stats']
    }


@app.get("/api/bulk/progress/{progress_id}")
def get_bulk_sync_progress(progress_id: str):
    with BULK_PROGRESS_LOCK:
        progress = BULK_PROGRESS.get(progress_id)
    if progress is None:
        raise HTTPException(status_code=404, detail="Bulk synchronization progress not found.")
    return progress


@app.post("/api/bulk/cancel/{progress_id}")
def cancel_bulk_sync(progress_id: str):
    with BULK_PROGRESS_LOCK:
        cancellation_event = BULK_CANCELLATIONS.get(progress_id)
        if cancellation_event is None:
            raise HTTPException(status_code=404, detail="No active bulk synchronization found.")
        cancellation_event.set()
    return {"status": "cancellation_requested"}


@app.post("/api/synchronize")
async def synchronize_subtitles(req: SyncRequest):
    """Runs forced alignment and generates corrected timestamps."""
    session = SESSIONS.get(req.session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session expired or not found. Please upload files again.")

    audio_path = session['audio_path']
    entries = session['entries']

    aligner = QuranAligner(whisper_model_name=req.whisper_model)

    try:
        result = aligner.synchronize(
            audio_path=audio_path,
            srt_entries=entries,
            mode=req.mode,
            words_per_sub=req.words_per_sub,
            global_offset_ms=req.global_offset_ms,
            start_padding_ms=req.start_padding_ms,
            end_padding_ms=req.end_padding_ms,
            min_duration_ms=req.min_duration_ms,
            prevent_overlaps=req.prevent_overlaps,
            repetition_mode=req.repetition_mode
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Synchronization failed: {str(e)}")

    synced_entries = result['synced_entries']
    stats = result['stats']

    # Generate output SRT file
    orig_name = session.get('orig_srt_filename', 'quran_subtitles.srt')
    base_name, _ = os.path.splitext(orig_name)
    out_filename = f"{base_name}_corrected.srt"
    out_path = os.path.join(UPLOAD_DIR, f"{req.session_id}_{out_filename}")
    write_srt_file(out_path, synced_entries)

    session['synced_entries'] = synced_entries
    session['out_filename'] = f"{req.session_id}_{out_filename}"
    session['download_name'] = out_filename

    return {
        "status": "success",
        "synced_entries": synced_entries,
        "stats": stats,
        "vad_info": result['vad_info'],
        "download_url": f"/api/download/{req.session_id}_{out_filename}",
        "download_filename": out_filename
    }


class SaveEditsRequest(BaseModel):
    session_id: str
    entries: list[dict]


@app.post("/api/save-edits")
async def save_manual_edits(req: SaveEditsRequest):
    """Saves user manual adjustments from the interactive table into the SRT."""
    session = SESSIONS.get(req.session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found.")

    out_filename = session.get('out_filename', f"{req.session_id}_edited.srt")
    out_path = os.path.join(UPLOAD_DIR, out_filename)
    write_srt_file(out_path, req.entries)

    return {
        "status": "success",
        "download_url": f"/api/download/{out_filename}"
    }
