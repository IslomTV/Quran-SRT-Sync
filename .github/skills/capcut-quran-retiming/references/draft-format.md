# CapCut draft format — fields this pipeline touches

This describes the subset of the CapCut project format used by the retiming
pipeline. It is based on the 114 Quran projects, all of which used the same
layout version.

## Project folder

```text
<project>\
  draft_content.json           canonical timeline (edit this)
  template-2.tmp               byte-identical mirror
  draft_meta_info.json         project metadata
  draft_settings               key=value settings
  draft_cover.jpg
  performance_opt_info.json
  Timelines\
    4E96246F-6E19-4a5c-BDE0-B25479BBD47C\
      draft_content.json       nested main timeline
      template-2.tmp           nested mirror
```

All four timeline files must be byte-identical. The nested timeline id was the
same for all 114 projects, but verify it per project rather than assuming.

## Top-level `draft_content.json`

Relevant keys:

```json
{
  "duration": 95100000,
  "fps": 30.0,
  "canvas_config": {"width": 1080, "height": 1920},
  "tracks": [],
  "materials": {
    "texts": [],
    "audios": [],
    "videos": [],
    "...": []
  }
}
```

- `duration` is in microseconds.
- `fps` is typically `30.0`; all snapping used 30 fps.
- `tracks` holds audio, video, text, sticker, etc. Only `type == "text"` is
  relevant here.

## Text tracks

```json
{
  "type": "text",
  "attribute": 0,
  "segments": [
    {
      "id": "A1BD79DD-37E1-49be-8570-9CA0F88A2866",
      "material_id": "B76388B1-DFB7-41a3-B448-437173C97F78",
      "target_timerange": {"start": 4869466666, "duration": 53766667},
      "source_timerange": null,
      "visible": true,
      "render_index": 0,
      "track_render_index": 0,
      "extra_material_refs": ["..."],
      "clip": {"scale": {"x": 1.0, "y": 1.0}, "...": "..."}
    }
  ]
}
```

Key facts:

- `attribute != 0` means the track is **hidden** in the UI. A hidden track can
  still contain the correct content.
- `target_timerange.start` and `.duration` are microseconds.
- Text segments normally have `source_timerange: null`.
- `render_index` / `track_render_index` control draw order; preserve them when
  cloning.
- `extra_material_refs` point to animations, effects, and other materials. When
  adding a cue, deep-copy each referenced material and assign fresh UUIDs.
- `visible` should be true for new cues.

## Text materials

Text lives in `materials.texts`:

```json
{
  "id": "B76388B1-DFB7-41a3-B448-437173C97F78",
  "type": "subtitle",
  "content": "{\"text\":\"وَأَقِيمُوا۟ ... ﴿١١٠﴾\",\"styles\":[{\"fill\":{\"content\":{\"render_type\":\"solid\",\"solid\":{\"color\":[0.98,0.77,0.46]}}},\"font\":{\"path\":\".../KFGQPC Uthman Taha Naskh Regular.ttf\",\"id\":\"\"},\"size\":14,\"useLetterColor\":true,\"range\":[0,168]}]}",
  "words": {"start_time": [], "end_time": [], "text": []},
  "current_words": {"start_time": [], "end_time": [], "text": []}
}
```

Important:

- `content` is a **JSON string**, not an object. Parse it, edit `text`/`styles`,
  then serialize it back with `ensure_ascii=False`.
- `styles[].range` is `[start, end]` in **characters of the text**. If you
  replace the text with a different length, rescale both ends:
  `round(old_range * new_len / old_len)`, clamped to `[0, new_len]`.
- `words` / `current_words` are per-character karaoke timing arrays. Clear them
  for added cues; the project does not rely on them for static subtitles.
- Do not change the `font`, `fill`, `size`, or other style fields when adding a
  cue. Clone the donor and only replace the text.

## Segment ↔ material relationship

Each text segment points to exactly one text material via `material_id`.
Multiple segments may not share a text material when their text differs. When
adding a cue, create a new material and a new segment.

## Timebase and frame snapping

- All times are integer microseconds.
- The timeline is 30 fps, so one frame is `1_000_000 / 30 = 33333.333...` µs,
  which is not an integer. Never store fractional microseconds.
- Convert to frames for comparisons:

```python
def frame(t_us):
    return round(t_us / 1_000_000 * 30)

def frame_us(frame):
    return int(round(frame * 1_000_000 / 30))
```

- Boundaries are computed in frame numbers and converted back once. This keeps
  consecutive units gapless even though individual microsecond values do not
  divide evenly.
- CapCut re-saves can change a duration by 1 µs due to JSON float round-tripping.
  Allow a 2 µs tolerance in validators.

### Display lead-in

Exact mode uses `start == speech_start`. The default lead-in keeps the
recitation time and moves only the display boundary:

```json
{
  "name": "ayah2",
  "start": 17.933333,
  "end": 29.2,
  "speech_start": 19.945,
  "speech_end": 28.065,
  "lead_in": 2.0
}
```

- `start` / `end` define what CapCut and the SRT display.
- `speech_start` / `speech_end` define when the reciter actually speaks.
- The previous unit's `end` equals this unit's `start`, so there is no gap and
  no overlap.
- Validators compare cue words and recitation spans against `speech_start` /
  `speech_end`, not the display boundary.

Do not add `lead_in` to a cue unless the preceding gap is long enough to leave
at least one second of the previous unit visible after its last word.

## Metadata files

`draft_meta_info.json` (object):

```json
{
  "tm_duration": 95100000,
  "tm_draft_modified": 1765214400000000,
  "tm_draft_create": 1760000000000000
}
```

- `tm_duration` must equal the longest segment end.
- `tm_draft_modified` is in microseconds since the Unix epoch.

`draft_settings` (key=value text):

```text
draft_last_edit_time=1765214400
...
```

- Update `draft_last_edit_time` to seconds since the Unix epoch.
- Preserve all other lines and the file's newline style.

## Audio and background fields (Phase 0)

Phase 0 links the new MP3 and resizes the final `background.png` clip. Relevant
fields:

### MP3 material in `materials.audios[]`

```json
{
  "id": "...",
  "name": "001.mp3",
  "path": "D:/Quran/NewReciter/audio/001.mp3",
  "duration": 99271000,
  "local_material_id": "..."
}
```

- `path` is absolute and external; never copy the MP3 into the project.
- `duration` is the `ffprobe` duration in microseconds.
- After the swap there must be exactly one MP3 material.

### Audio timeline clip

```json
{
  "material_id": "...",
  "source_timerange": {"start": 0, "duration": 99271000},
  "target_timerange": {"start": 0, "duration": 99271000},
  "speed": 1.0
}
```

- Starts at the background start (normally 0).
- Source and target durations must both equal the MP3 duration.
- Duplicate MP3 clips are consolidated into this one full-length clip.

### Background clip

The video material's `path` ends with `/background.png`. Only the **last**
contiguous background segment is resized:

```json
{
  "source_timerange": {"start": 0, "duration": 99271000},
  "target_timerange": {"start": 0, "duration": 99271000}
}
```

- `target start + target duration == audio start + audio duration`.
- Source and target durations are changed together.
- Earlier background segments stay untouched.
- Gaps/overlaps between background segments are a hard error.

### Durations

- `draft["duration"]` must be at least the new audio end.
- `draft_meta_info.json` `tm_duration` must be at least the new audio end.
- After the subtitle retiming apply, both are recomputed from the longest
  remaining segment; a shorter new MP3 may leave an old longer duration until
  then.

## Arabic normalization for matching

Project text and SRT text use different Quranic orthography. Normalize before
comparing, but **never write the normalized form back**:

```python
AR_DIAC = re.compile(r"[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED\u08D3-\u08FF]")

s = AYAH_MARK.sub(" ", s)          # remove ﴿n﴾
s = AR_DIAC.sub("", s)             # remove harakat/quranic marks
s = s.replace("\u0640", "")        # tatweel
s = re.sub(r"[إأآٱ]", "ا", s)      # alif forms
s = s.replace("ى", "ي").replace("ئ", "ي").replace("ؤ", "و")
s = s.replace("ة", "ه")
s = re.sub(r"[^\u0600-\u06FF]+", "", s)
```

Ayah markers are `﴿n﴾`, with Arabic-Indic digits possible. Parse them to detect
which ayah a cue belongs to. A cue without a marker is an intro (basmala or
istiʿādha) or a continuation split; classify it by normalized text similarity.

## Safe editing rules

1. Backup the project folder first.
2. Load JSON with `encoding="utf-8"`.
3. Phase 0 only: replace the MP3 material/clip, resize the final background
   segment, grow durations, and refresh every `template-2.tmp` mirror from the
   root draft. Verify the subtitle fingerprint is unchanged.
4. Subtitle retiming only: edit `target_timerange`, `source_timerange` for
   added cues, and the metadata timestamps.
5. Write compact JSON with `ensure_ascii=False`, no BOM.
6. Write to `.tmp` and `os.replace`.
7. Copy the root bytes to every mirror.
8. Recompute duration after removing cues/tracks.
9. Validate hashes, CLI diagnostics, and text preservation.

## What not to touch

- `canvas_config` and `fps`.
- During subtitle retiming: audio/video materials and segments.
- Font paths, colors, sizes, shadows, and animation materials of kept cues.
- Existing cue text, line breaks, and style ranges.
- The canonical `srt\arabic\` files.
- Any project file while CapCut is running.

## Useful checks

```powershell
# Show the four timeline hashes for one project
Get-FileHash "<project>\draft_content.json",
             "<project>\template-2.tmp",
             "<project>\Timelines\4E96246F-6E19-4a5c-BDE0-B25479BBD47C\draft_content.json",
             "<project>\Timelines\4E96246F-6E19-4a5c-BDE0-B25479BBD47C\template-2.tmp" `
  -Algorithm SHA256
```

All four hashes must match.
