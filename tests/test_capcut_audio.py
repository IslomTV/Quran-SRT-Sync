import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core.capcut_audio import apply_audio_preview, create_audio_preview


class TestCapCutAudio(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.projects_dir = self.root / "projects"
        self.audio_dir = self.root / "audio"
        self.project_dir = self.projects_dir / "1. Fotiha - الفاتحة"
        self.timeline_dir = self.project_dir / "Timelines" / "timeline-id"
        self.projects_dir.mkdir()
        self.audio_dir.mkdir()
        self.timeline_dir.mkdir(parents=True)
        self.source = self.audio_dir / "001.mp3"
        self.source.write_bytes(b"new mp3")
        self.old_local_audio = self.project_dir / "001.mp3"
        self.old_local_audio.write_bytes(b"old mp3")
        self.draft_path = self.project_dir / "draft_content.json"
        self.timeline_path = self.timeline_dir / "draft_content.json"
        self.metadata_path = self.project_dir / "draft_meta_info.json"
        self._write_project(self.draft_path)
        self._write_project(self.timeline_path)
        self._write_metadata()

    def tearDown(self):
        self.temp_dir.cleanup()

    def _project_data(self):
        return {
            "duration": 4_000_000,
            "materials": {
                "audios": [
                    {
                        "id": "audio-material",
                        "name": "001.mp3",
                        "path": self.old_local_audio.as_posix(),
                        "duration": 2_000_000,
                    }
                ],
                "videos": [
                    {
                        "id": "background-material",
                        "path": "C:/assets/background.png",
                        "duration": 10_800_000_000,
                    }
                ],
                "texts": [
                    {
                        "id": "ayah-1",
                        "type": "subtitle",
                        "content": json.dumps({"text": "بِسْمِ اللَّهِ"}, ensure_ascii=False),
                    }
                ],
            },
            "tracks": [
                {
                    "type": "audio",
                    "segments": [
                        {
                            "id": "audio-segment",
                            "material_id": "audio-material",
                            "speed": 1.0,
                            "source_timerange": {"start": 0, "duration": 2_000_000},
                            "target_timerange": {"start": 0, "duration": 2_000_000},
                        }
                    ],
                },
                {
                    "type": "video",
                    "segments": [
                        {
                            "id": "background-segment",
                            "material_id": "background-material",
                            "source_timerange": {"start": 0, "duration": 1_000_000},
                            "target_timerange": {"start": 0, "duration": 1_000_000},
                        }
                    ],
                },
                {
                    "type": "text",
                    "segments": [
                        {
                            "material_id": "ayah-1",
                            "target_timerange": {"start": 500_000, "duration": 500_000},
                        }
                    ],
                },
            ],
        }

    def _write_project(self, path):
        data = self._project_data()
        path.write_text(
            json.dumps(data, ensure_ascii=False, separators=(",", ":")),
            encoding="utf-8",
        )

    def _write_metadata(self):
        self.metadata_path.write_text(
            json.dumps(
                {
                    "tm_duration": 4_000_000,
                    "draft_materials": [
                        {
                            "type": 0,
                            "value": [
                                {
                                    "id": "music-metadata",
                                    "metetype": "music",
                                    "extra_info": "001.mp3",
                                    "file_Path": self.old_local_audio.as_posix(),
                                    "duration": 2_000_000,
                                    "roughcut_time_range": {
                                        "start": 0,
                                        "duration": 2_000_000,
                                    },
                                }
                            ],
                        }
                    ],
                },
                separators=(",", ":"),
            ),
            encoding="utf-8",
        )

    def _preview(self, remove_old_local_audio=True):
        with patch("core.capcut_audio._probe_mp3_duration", return_value=5_000_000):
            return create_audio_preview(
                self.audio_dir,
                self.projects_dir,
                remove_old_local_audio=remove_old_local_audio,
            )

    def test_preview_is_read_only_and_matches_numbered_mp3_to_project(self):
        original = self.draft_path.read_bytes()

        preview = self._preview()

        self.assertEqual(preview.issues, [])
        self.assertTrue(preview.plans["1"].eligible)
        self.assertTrue(preview.plans["1"].cleanup_path)
        self.assertEqual(preview.plans["1"].audio_end, 5_000_000)
        self.assertEqual(self.draft_path.read_bytes(), original)
        self.assertTrue(self.old_local_audio.exists())

    def test_apply_links_mp3_updates_all_drafts_and_matches_background(self):
        preview = self._preview()
        subtitle_json = json.dumps({"text": "بِسْمِ اللَّهِ"}, ensure_ascii=False)

        result = apply_audio_preview(preview, ["1"])

        self.assertEqual(result["errors"], [])
        self.assertEqual(len(result["updated"]), 1)
        self.assertTrue(result["updated"][0]["removed_old_local_audio"])
        self.assertFalse(self.old_local_audio.exists())
        for path in (self.draft_path, self.timeline_path):
            updated_text = path.read_text(encoding="utf-8")
            updated = json.loads(updated_text)
            material = updated["materials"]["audios"][0]
            audio = updated["tracks"][0]["segments"][0]
            background = updated["tracks"][1]["segments"][0]
            subtitle = updated["materials"]["texts"][0]["content"]
            self.assertIn(
                json.dumps(subtitle_json, ensure_ascii=False),
                updated_text,
            )
            self.assertEqual(material["path"], self.source.resolve().as_posix())
            self.assertEqual(material["duration"], 5_000_000)
            self.assertEqual(audio["source_timerange"], {"start": 0, "duration": 5_000_000})
            self.assertEqual(audio["target_timerange"], {"start": 0, "duration": 5_000_000})
            self.assertEqual(background["target_timerange"], {"start": 0, "duration": 5_000_000})
            self.assertEqual(subtitle, subtitle_json)
            self.assertEqual(updated["duration"], 5_000_000)

        metadata = json.loads(self.metadata_path.read_text(encoding="utf-8"))
        audio_metadata = metadata["draft_materials"][0]["value"][0]
        self.assertEqual(audio_metadata["file_Path"], self.source.resolve().as_posix())
        self.assertEqual(audio_metadata["duration"], 5_000_000)
        self.assertEqual(audio_metadata["roughcut_time_range"]["duration"], 5_000_000)
        self.assertEqual(metadata["tm_duration"], 5_000_000)

    def test_apply_refuses_files_changed_after_preview(self):
        preview = self._preview()
        self.source.write_bytes(b"changed mp3")

        with self.assertRaisesRegex(RuntimeError, "changed since preview"):
            apply_audio_preview(preview, ["1"])

    def test_apply_consolidates_duplicate_mp3_clips_and_removes_other_local_mp3s(self):
        extra_local_audio = self.project_dir / "assets" / "audio" / "extra.mp3"
        extra_local_audio.parent.mkdir(parents=True)
        extra_local_audio.write_bytes(b"extra local audio")
        for path in (self.draft_path, self.timeline_path):
            data = json.loads(path.read_text(encoding="utf-8"))
            duplicate_material = dict(data["materials"]["audios"][0])
            duplicate_material["id"] = "duplicate-audio-material"
            data["materials"]["audios"].append(duplicate_material)
            duplicate_segment = dict(data["tracks"][0]["segments"][0])
            duplicate_segment["id"] = "duplicate-audio-segment"
            duplicate_segment["material_id"] = duplicate_material["id"]
            data["tracks"][0]["segments"].append(duplicate_segment)
            path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        metadata = json.loads(self.metadata_path.read_text(encoding="utf-8"))
        duplicate_metadata = dict(metadata["draft_materials"][0]["value"][0])
        duplicate_metadata["id"] = "duplicate-audio-metadata"
        duplicate_metadata["file_Path"] = "C:/old/duplicate.mp3"
        metadata["draft_materials"][0]["value"].append(duplicate_metadata)
        self.metadata_path.write_text(json.dumps(metadata), encoding="utf-8")

        preview = self._preview()
        self.assertTrue(preview.plans["1"].eligible)
        self.assertEqual(len(preview.plans["1"].cleanup_paths), 2)

        result = apply_audio_preview(preview, ["1"])

        self.assertEqual(result["errors"], [])
        self.assertEqual(result["updated"][0]["removed_local_mp3_count"], 2)
        self.assertFalse(self.old_local_audio.exists())
        self.assertFalse(extra_local_audio.exists())
        for path in (self.draft_path, self.timeline_path):
            data = json.loads(path.read_text(encoding="utf-8"))
            mp3_materials = [
                material for material in data["materials"]["audios"]
                if material["name"].casefold().endswith(".mp3")
            ]
            mp3_segments = [
                segment
                for track in data["tracks"] if track["type"] == "audio"
                for segment in track["segments"]
                if segment["material_id"] == mp3_materials[0]["id"]
            ]
            self.assertEqual(len(mp3_materials), 1)
            self.assertEqual(len(mp3_segments), 1)
            self.assertEqual(mp3_materials[0]["path"], self.source.resolve().as_posix())
        metadata = json.loads(self.metadata_path.read_text(encoding="utf-8"))
        mp3_metadata = [
            item
            for group in metadata["draft_materials"]
            for item in group["value"]
            if item.get("metetype") == "music"
            and str(item.get("extra_info", "")).endswith(".mp3")
        ]
        self.assertEqual(len(mp3_metadata), 1)
        self.assertEqual(mp3_metadata[0]["file_Path"], self.source.resolve().as_posix())

    def test_apply_inserts_mp3_when_a_timeline_has_no_audio_material_or_background(self):
        data = json.loads(self.timeline_path.read_text(encoding="utf-8"))
        data["tracks"] = [
            track for track in data["tracks"] if track["type"] not in {"audio", "video"}
        ]
        data["materials"]["audios"] = []
        data["materials"]["videos"] = []
        self.timeline_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

        preview = self._preview()
        self.assertTrue(preview.plans["1"].eligible)
        result = apply_audio_preview(preview, ["1"])

        self.assertEqual(result["errors"], [])
        updated = json.loads(self.timeline_path.read_text(encoding="utf-8"))
        audio_tracks = [track for track in updated["tracks"] if track["type"] == "audio"]
        self.assertEqual(len(audio_tracks), 1)
        self.assertEqual(len(audio_tracks[0]["segments"]), 1)
        material = updated["materials"]["audios"][0]
        self.assertEqual(material["path"], self.source.resolve().as_posix())
        self.assertEqual(
            audio_tracks[0]["segments"][0]["material_id"],
            material["id"],
        )
        self.assertEqual(
            json.loads(updated["materials"]["texts"][0]["content"])["text"],
            "بِسْمِ اللَّهِ",
        )

    def test_apply_creates_audio_material_and_track_when_project_has_none(self):
        for path in (self.draft_path, self.timeline_path):
            data = json.loads(path.read_text(encoding="utf-8"))
            data["tracks"] = [
                track for track in data["tracks"] if track["type"] != "audio"
            ]
            data["materials"]["audios"] = []
            path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

        preview = self._preview()
        self.assertTrue(preview.plans["1"].eligible)
        result = apply_audio_preview(preview, ["1"])

        self.assertEqual(result["errors"], [])
        for path in (self.draft_path, self.timeline_path):
            updated = json.loads(path.read_text(encoding="utf-8"))
            material = updated["materials"]["audios"][0]
            audio_tracks = [track for track in updated["tracks"] if track["type"] == "audio"]
            self.assertEqual(len(audio_tracks), 1)
            self.assertEqual(len(audio_tracks[0]["segments"]), 1)
            self.assertEqual(material["path"], self.source.resolve().as_posix())
            self.assertEqual(audio_tracks[0]["segments"][0]["material_id"], material["id"])

    def test_preview_blocks_project_locked_after_plan_creation(self):
        preview = self._preview()
        (self.project_dir / ".locked").touch()

        result = apply_audio_preview(preview, ["1"])

        self.assertEqual(result["updated"], [])
        self.assertIn("open or locked", result["errors"][0]["message"])
        self.assertEqual(
            json.loads(self.draft_path.read_text(encoding="utf-8"))["materials"]["audios"][0]["path"],
            self.old_local_audio.as_posix(),
        )

    def test_unchecked_cleanup_keeps_previous_local_audio(self):
        preview = self._preview(remove_old_local_audio=False)

        result = apply_audio_preview(preview, ["1"])

        self.assertEqual(result["errors"], [])
        self.assertFalse(result["updated"][0]["removed_old_local_audio"])
        self.assertTrue(self.old_local_audio.exists())

    def test_contiguous_background_segments_keep_their_boundary(self):
        for path in (self.draft_path, self.timeline_path):
            data = json.loads(path.read_text(encoding="utf-8"))
            data["tracks"][1]["segments"][0]["source_timerange"]["duration"] = 400_000
            data["tracks"][1]["segments"][0]["target_timerange"]["duration"] = 400_000
            data["tracks"][1]["segments"].append({
                "id": "background-segment-2",
                "material_id": "background-material",
                "source_timerange": {"start": 0, "duration": 600_000},
                "target_timerange": {"start": 400_000, "duration": 600_000},
            })
            path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

        result = apply_audio_preview(self._preview(), ["1"])

        self.assertEqual(result["errors"], [])
        for path in (self.draft_path, self.timeline_path):
            data = json.loads(path.read_text(encoding="utf-8"))
            background = data["tracks"][1]["segments"]
            self.assertEqual(background[0]["target_timerange"], {
                "start": 0,
                "duration": 400_000,
            })
            self.assertEqual(background[1]["target_timerange"], {
                "start": 400_000,
                "duration": 4_600_000,
            })

    def test_local_mp3_referenced_by_another_project_json_is_kept(self):
        (self.project_dir / "key_value.json").write_text(
            json.dumps({"last_audio": "001.mp3"}),
            encoding="utf-8",
        )

        result = apply_audio_preview(self._preview(), ["1"])

        self.assertEqual(result["errors"], [])
        self.assertFalse(result["updated"][0]["removed_old_local_audio"])
        self.assertIn("referenced", result["updated"][0]["cleanup_message"])
        self.assertTrue(self.old_local_audio.exists())


if __name__ == "__main__":
    unittest.main()
