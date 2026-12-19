# Quran SRT Sync

Quran SRT Sync aligns Arabic Quran subtitles with recitation audio and provides tools for working with CapCut projects, generating SRTs, and downloading recitations.

## Features

### Synchronize subtitles

- Upload an audio file (MP3, WAV, or M4A) and an Arabic SRT, or process numbered audio/SRT pairs in bulk.
- Keep the supplied Arabic text and diacritics; speech recognition is used to find timings, not replace the text.
- Choose **Preserve** to keep the original subtitle grouping, **Word** for word-by-word captions, or **Verse** for verse-level captions.
- Adjust the Whisper model, global offset, start/end padding, minimum caption duration, word grouping, and repeated-verse behavior.
- Review playback and subtitle timings, click a subtitle to seek, make manual timing edits, and download the corrected SRT. The sample loader provides an Al-Fatihah demo.
- Low-confidence alignment is reported for review; missed words may receive estimated timings.

### Bulk Synchronization

Match numbered MP3 files to numbered `*_arabic.srt` files in two folders. The web app shows per-file progress and can stop after a safe alignment checkpoint.

- Web results go in an `srt` folder inside the MP3 folder.
- CLI results go in a `corrected` folder inside the SRT folder.
- Existing output files are skipped. The web app scans only the selected folders, not subfolders.

### CapCut Timing Updater

Preview numbered CapCut project/SRT matches, verify subtitle text, and apply timing changes to selected projects.

- Handles split CapCut clips whose combined text matches one SRT entry, and reports unmatched text, extra clips, overlaps, and duration issues.
- Choose how to handle overlaps, project duration, and invalid-duration SRT entries. Resolve ambiguous text matches in the preview.
- Projects that changed after preview or are open/locked in CapCut cannot be applied.
- Applying updates project drafts without creating backups. Back up projects and close CapCut first.

### CapCut Audio + Background

In the CapCut panel, preview numbered MP3/project matches and apply audio and background timing updates.

- Links the selected MP3 externally (it is not copied), updates audio references and metadata in project/timeline drafts, and extends the final contiguous `background.png` clip to the audio end.
- Preserves subtitle text and timing, consolidates duplicate MP3 clips, and can add audio to a timeline draft without an audio track.
- When enabled, removes other project-local MP3 files only if no project JSON references them.
- Requires `ffprobe` on `PATH`. This workflow does not create backups; close CapCut and back up projects before applying.

### Generate SRTs

Select one surah or all 114, a reciter, and a translation. The app runs the configured Quran subtitle-generator script in the background and shows progress and errors. Options include downloading audio, cleaning translation text, and adding ayah numbers. The Uzbek Rowwad Translation Center translation (Quran.com ID 868) is also available; its verse text is retrieved from Quran.com because it is not yet included in the translations API catalog.

The script uses its configured output folder. Existing SRT/CSV files may be overwritten; existing audio files are skipped.

### Download Quran

Download all 114 surahs for a selected QuranicAudio reciter into a reciter folder, or update metadata for an existing MP3 folder. Metadata options include updating tags and removing comments or personal-information tags. Progress and failures are shown in the app.

## Setup

Use Python 3.10 or newer. Install the app dependencies:

```bash
python -m pip install torch soundfile scipy numpy openai-whisper fastapi "uvicorn>=0.36" python-multipart requests mutagen
```

Whisper requires FFmpeg on `PATH`. The CapCut Audio + Background workflow also requires `ffprobe` (included with FFmpeg).

Run the web app on Windows:

```powershell
python run_app.py
```

Or double-click `run_app.bat`. Open <http://127.0.0.1:8000>. Folder paths are on the computer running the server.

### External scripts

The SRT generator and downloader are separate scripts and are not included in this repository:

- Generator default: `C:\GitHub\quran-subtitle-generator\quran_srt_generator.py`. Change `GENERATOR_SCRIPT` in `core/quran_generator.py` if it is elsewhere. Its `requests` and `mutagen` dependencies must be installed in the same Python environment used to run this app.
- Downloader default: `C:\GitHub\quran-subtitle-generator\Telegram\quran_downloader.py`. Override it with `QURAN_DOWNLOADER_SCRIPT`. The script needs `requests`, `tqdm`, `mutagen`, and its `quran.png` cover image.

## Command line

Synchronize one audio/SRT pair:

```bash
python cli.py --audio recitation.mp3 --srt original.srt --output corrected.srt
```

Synchronize numbered files in bulk:

```bash
python cli.py --audio-dir "C:\Quran\mp3" --srt-dir "C:\Quran\srt" --model small
```

Bulk CLI mode matches numbered MP3s with numbered `*_arabic.srt` files, reports missing or ambiguous pairs, and continues with other matches. It writes `{srt-name}_corrected.srt` files in the SRT folder's `corrected` subfolder and skips outputs that already exist.

Useful options:

| Option | Purpose |
| --- | --- |
| `--mode preserve\|word\|verse` | Keep SRT grouping, create word captions, or align by verse |
| `--words-per-sub N` | Number of words per caption in word mode |
| `--model tiny\|base\|small\|medium` | Whisper model size |
| `--offset MS` | Shift all timings |
| `--start-pad MS`, `--end-pad MS` | Padding around speech |
| `--min-dur MS` | Minimum caption duration |
| `--allow-overlaps` | Allow gaps or overlaps between adjacent captions |
| `--repeat-mode encompass\|duplicate\|off` | Keep one caption across a repeated verse, duplicate it, or ignore repetition handling |

Run the test suite with:

```bash
python -m unittest discover -s tests
```
