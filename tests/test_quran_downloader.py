import io
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from core.quran_downloader import QuranDownloader


class TestQuranDownloader(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.script_path = self.root / "quran_downloader.py"
        self.script_path.write_text("# test script\n", encoding="utf-8")
        self.downloader = QuranDownloader(self.script_path)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_options_lists_only_downloadable_reciters(self):
        response = SimpleNamespace(
            json=lambda: [
                {"name": "Mishari", "relative_path": "mishari/"},
                {"name": "Unavailable", "relative_path": None},
                {"relative_path": "missing-name/"},
            ],
            raise_for_status=lambda: None,
        )
        with patch("core.quran_downloader.requests.get", return_value=response):
            options = self.downloader.options()

        self.assertEqual(options["reciters"], [{"name": "Mishari"}])
        self.assertEqual(options["output_root"], r"C:\QuroniKarim")
        self.assertEqual(options["script_path"], str(self.script_path))

    def test_download_invokes_script_and_reports_progress(self):
        self.downloader._catalog = {"reciters": [{"name": "Mishari Abkar"}]}
        self.downloader._catalog_loaded_at = time.monotonic()
        output_root = self.root / "downloads"
        (self.root / "quran.png").write_bytes(b"cover")
        process = SimpleNamespace(stdout=io.StringIO("Downloading\nComplete\n"), wait=lambda: 0)
        with patch("core.quran_downloader.subprocess.Popen", return_value=process) as popen:
            started = self.downloader.start(
                action="download",
                reciter_name="Mishari Abkar",
                output_root=str(output_root),
                auto_update_metadata=False,
            )
            status = self._wait_for_terminal_status(started["job_id"])

        self.assertEqual(status["status"], "completed")
        self.assertEqual(status["completed"], 114)
        self.assertEqual(status["output_folder"], str(output_root / "Mishari_Abkar"))
        command = popen.call_args.args[0]
        self.assertIn("--reciter_name", command)
        self.assertIn("Mishari Abkar", command)
        self.assertIn("--skip-metadata-update", command)
        self.assertEqual(popen.call_args.kwargs["cwd"], str(output_root))
        self.assertFalse((output_root / "quran.png").exists())

    def test_download_creates_reciter_folder_inside_selected_root(self):
        self.downloader._catalog = {"reciters": [{"name": "Idrees Abkar"}]}
        self.downloader._catalog_loaded_at = time.monotonic()
        output_root = self.root / "custom_downloads"
        process = SimpleNamespace(stdout=io.StringIO("Downloading\n"), wait=lambda: 0)
        with patch("core.quran_downloader.subprocess.Popen", return_value=process) as popen:
            started = self.downloader.start(
                action="download",
                reciter_name="Idrees Abkar",
                output_root=str(output_root),
                auto_update_metadata=False,
            )
            status = self._wait_for_terminal_status(started["job_id"])

        self.assertEqual(status["status"], "completed")
        self.assertEqual(started["output_root"], str(output_root.resolve()))
        self.assertEqual(
            started["output_folder"],
            str(output_root.resolve() / "Idrees_Abkar"),
        )
        self.assertEqual(popen.call_args.kwargs["cwd"], str(output_root.resolve()))

    def test_metadata_update_passes_selected_cleanup_options(self):
        folder = self.root / "existing"
        folder.mkdir()
        (folder / "001.mp3").touch()
        (folder / "002.MP3").touch()
        process = SimpleNamespace(stdout=io.StringIO("Updated\n"), wait=lambda: 0)
        with patch("core.quran_downloader.subprocess.Popen", return_value=process) as popen:
            started = self.downloader.start(
                action="metadata",
                folder=str(folder),
                remove_comments=False,
                remove_personal_tags=False,
            )
            status = self._wait_for_terminal_status(started["job_id"])

        self.assertEqual(status["status"], "completed")
        self.assertEqual(status["total"], 2)
        command = popen.call_args.args[0]
        self.assertIn("--update_metadata", command)
        self.assertIn(str(folder), command)
        self.assertIn("--keep_comments", command)
        self.assertIn("--keep_personal_tags", command)

    def test_rejects_reciter_not_in_quranicaudio_catalog(self):
        self.downloader._catalog = {"reciters": [{"name": "Mishari"}]}
        self.downloader._catalog_loaded_at = time.monotonic()

        with self.assertRaisesRegex(ValueError, "loaded QuranicAudio list"):
            self.downloader.start(action="download", reciter_name="Unknown")

    def test_reports_partial_download_when_script_logs_missing_surahs(self):
        (self.root / "quran.png").write_bytes(b"cover")
        process = SimpleNamespace(
            stdout=io.StringIO("Failed: 001.mp3\nDownload completed\n"),
            wait=lambda: 0,
        )
        self.downloader._catalog = {"reciters": [{"name": "Mishari"}]}
        self.downloader._catalog_loaded_at = time.monotonic()
        with patch("core.quran_downloader.subprocess.Popen", return_value=process):
            started = self.downloader.start(action="download", reciter_name="Mishari")
            status = self._wait_for_terminal_status(started["job_id"])

        self.assertEqual(status["status"], "failed")
        self.assertEqual(status["failures"], ["Failed: 001.mp3"])

    def _wait_for_terminal_status(self, job_id):
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            status = self.downloader.status(job_id)
            if status["status"] in {"completed", "failed"}:
                return status
            time.sleep(0.01)
        self.fail("Downloader job did not reach a terminal status.")


if __name__ == "__main__":
    unittest.main()
