# CapCut MP3 and Background Synchronization

Use the **Audio + Background** controls in the CapCut Timing Updater when numbered CapCut projects need to link to a new numbered MP3 directory and their `background.png` timeline clips need to cover the full recitation.

## Inputs and matching

- Choose the CapCut projects root and the folder containing the replacement MP3s.
- Projects are matched by the leading number in names such as `1. Fotiha - الفاتحة`.
- MP3s are matched by their numeric filename, including zero padding: `1.mp3` or `001.mp3` both match project 1. If more than one file has the same number, the project is reported as ambiguous and is not changed.
- The Arabic SRT folder remains separate and is not used by this workflow.

## Preview and apply

1. Close CapCut and choose **Preview Audio + Background**. The preview does not write or copy files.
2. Review the project-to-MP3 matches, probed MP3 durations, background endpoints, blocked projects, and any local-file cleanup notices.
3. Select only the eligible projects you intend to change and confirm **Apply Audio Updates**.
4. The apply action writes the active `draft_content.json`, each `Timelines\*\draft_content.json`, and `draft_meta_info.json` directly without creating backups. It reports per-project failures and which project-local MP3 files were removed or retained.

## Changes made

- Link the audio material and metadata to the selected MP3's absolute path. The MP3 stays in the chosen folder; it is never copied into a CapCut project.
- Probe the MP3 duration with `ffprobe`, then replace duplicate MP3 clips/materials with one full-length clip. If a timeline draft has no MP3 clip or audio track, insert one using the project's existing audio-track structure when available.
- Extend the last contiguous `background.png` clip to the audio clip's timeline end, updating its source and target ranges together. Existing contiguous background segments remain in place.
- Extend project and metadata durations when necessary; never shorten them.
- Do not change subtitle text, subtitle timings, unrelated tracks, or unrelated project assets. Targeted JSON edits preserve the original text and formatting outside the fields being updated.
- When enabled, remove other MP3 files located inside the project folder only after replacing their MP3 clips/materials and checking that no other project JSON references them. The selected source remains in its source folder; referenced or externally stored files are kept and reported.

## Safety and verification

- Projects with a CapCut lock marker, ambiguous project-to-MP3 matches, a missing root `background.png` timeline, non-contiguous background clips, or inconsistent root/timeline background timing are blocked rather than guessed. Timeline copies without a background are allowed; their audio is inserted or replaced without adding a background.
- The preview fingerprints source MP3s and project files. If any change between preview and apply, run a new preview.
- The app validates updated JSON, audio/background end times, metadata, and unchanged subtitle data before replacing project files. Replacements are atomic per file; a project is restored if one of its related writes fails.
- There is no automatic backup. Keep CapCut closed and make a separate backup before applying if you need recovery copies.
- `ffprobe` must be installed and available on `PATH` on the computer running the web app.
