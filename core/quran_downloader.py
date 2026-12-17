from __future__ import annotations

import os
import queue
import shutil
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path
from typing import Any

import requests


DOWNLOADER_SCRIPT = Path(
    os.environ.get(
        "QURAN_DOWNLOADER_SCRIPT",
        r"C:\GitHub\quran-subtitle-generator\Telegram\quran_downloader.py",
    )
).expanduser()
RECITERS_API = "https://quranicaudio.com/api/qaris"
TOTAL_SURAHS = 114
DEFAULT_DOWNLOAD_ROOT = Path(r"C:\QuroniKarim")


class QuranDownloader:
    def __init__(self, script_path: Path = DOWNLOADER_SCRIPT):
        self.script_path = Path(script_path).expanduser().resolve()
        self._lock = threading.Lock()
        self._catalog: dict[str, Any] | None = None
        self._catalog_loaded_at = 0.0
        self._job: dict[str, Any] | None = None

    def options(self, force_refresh: bool = False) -> dict[str, Any]:
        if not self.script_path.is_file():
            raise FileNotFoundError(f"Quran downloader not found: {self.script_path}")

        with self._lock:
            if (
                self._catalog is not None
                and not force_refresh
                and time.monotonic() - self._catalog_loaded_at < 3600
            ):
                return self._catalog

        response = requests.get(RECITERS_API, timeout=15)
        response.raise_for_status()
        reciters = [
            {"name": item["name"]}
            for item in response.json()
            if isinstance(item, dict)
            and item.get("name")
            and item.get("relative_path")
        ]
        if not reciters:
            raise RuntimeError("QuranicAudio returned no downloadable reciters.")

        result = {
            "reciters": reciters,
            "output_root": str(DEFAULT_DOWNLOAD_ROOT.resolve()),
            "script_path": str(self.script_path.resolve()),
        }
        with self._lock:
            self._catalog = result
            self._catalog_loaded_at = time.monotonic()
        return result

    def start(
        self,
        *,
        action: str,
        reciter_name: str | None = None,
        folder: str | None = None,
        output_root: str = str(DEFAULT_DOWNLOAD_ROOT),
        auto_update_metadata: bool = True,
        remove_comments: bool = True,
        remove_personal_tags: bool = True,
    ) -> dict[str, Any]:
        if action not in {"download", "metadata"}:
            raise ValueError("Choose either a download or metadata update.")
        if not self.script_path.is_file():
            raise FileNotFoundError(f"Quran downloader not found: {self.script_path}")

        if action == "download":
            if not reciter_name:
                raise ValueError("Choose a reciter before downloading.")
            if not output_root or not output_root.strip():
                raise ValueError("Choose a folder for the Quran downloads.")
            catalog = self.options()
            if reciter_name not in {item["name"] for item in catalog["reciters"]}:
                raise ValueError("Choose a reciter from the loaded QuranicAudio list.")
            download_root = Path(output_root).expanduser().resolve()
            output_folder = (download_root / reciter_name.replace(" ", "_")).resolve()
            if output_folder.parent != download_root:
                raise ValueError("The reciter folder must be directly inside the download folder.")
            total = TOTAL_SURAHS
        else:
            if not folder or not folder.strip():
                raise ValueError("Choose a folder containing Quran MP3 files.")
            output_folder = Path(folder).expanduser().resolve()
            if not output_folder.is_dir():
                raise NotADirectoryError(f"Metadata folder does not exist: {output_folder}")
            total = sum(
                path.is_file() and path.suffix.lower() == ".mp3"
                for path in output_folder.iterdir()
            )

        job_id = str(uuid.uuid4())
        job = {
            "job_id": job_id,
            "action": action,
            "status": "queued",
            "total": total,
            "completed": 0,
            "output_folder": str(output_folder),
            "output_root": str(output_folder.parent if action == "download" else output_folder),
            "failures": [],
            "log": [],
        }
        with self._lock:
            if self._job and self._job["status"] in {"queued", "running"}:
                raise RuntimeError("A Quran downloader job is already running.")
            self._job = job

        arguments = {
            "action": action,
            "reciter_name": reciter_name,
            "folder": str(output_folder),
            "output_root": str(output_folder.parent if action == "download" else self.script_path.parent),
            "auto_update_metadata": auto_update_metadata,
            "remove_comments": remove_comments,
            "remove_personal_tags": remove_personal_tags,
        }
        threading.Thread(
            target=self._run_job,
            args=(job_id, arguments),
            name=f"quran-downloader-{job_id[:8]}",
            daemon=True,
        ).start()
        return self.status(job_id)

    def status(self, job_id: str) -> dict[str, Any]:
        with self._lock:
            if not self._job or self._job["job_id"] != job_id:
                raise KeyError("Quran downloader job not found.")
            return {
                **self._job,
                "failures": list(self._job["failures"]),
                "log": list(self._job["log"]),
            }

    def _append_log(self, job_id: str, line: str) -> None:
        line = line.rstrip()
        if not line:
            return
        with self._lock:
            if self._job and self._job["job_id"] == job_id:
                self._job["log"].append(line)
                self._job["log"] = self._job["log"][-500:]
                if line.startswith("Failed: ") or "Metadata update failed:" in line:
                    self._job["failures"].append(line)

    def _update_progress(self, job_id: str, folder: str, action: str) -> None:
        if action != "download":
            return
        completed = sum(
            path.is_file() and path.suffix.lower() == ".mp3"
            for path in Path(folder).iterdir()
        ) if Path(folder).is_dir() else 0
        with self._lock:
            if self._job and self._job["job_id"] == job_id:
                self._job["completed"] = min(self._job["total"], completed)

    def _run_job(self, job_id: str, arguments: dict[str, Any]) -> None:
        with self._lock:
            if not self._job or self._job["job_id"] != job_id:
                return
            self._job["status"] = "running"

        command = [sys.executable, "-u", str(self.script_path)]
        if arguments["action"] == "download":
            command.extend(["--reciter_name", arguments["reciter_name"]])
            if not arguments["auto_update_metadata"]:
                command.append("--skip-metadata-update")
        else:
            command.extend(["--update_metadata", "--folder", arguments["folder"]])
            if not arguments["remove_comments"]:
                command.append("--keep_comments")
            if not arguments["remove_personal_tags"]:
                command.append("--keep_personal_tags")

        environment = dict(os.environ)
        environment["PYTHONIOENCODING"] = "utf-8"
        temporary_cover: Path | None = None
        try:
            if arguments["action"] == "download":
                output_root = Path(arguments["output_root"])
                output_root.mkdir(parents=True, exist_ok=True)
                source_cover = self.script_path.parent / "quran.png"
                output_cover = output_root / "quran.png"
                if source_cover.is_file() and not output_cover.exists():
                    shutil.copyfile(source_cover, output_cover)
                    temporary_cover = output_cover
                elif arguments["auto_update_metadata"] and not output_cover.is_file():
                    raise FileNotFoundError(
                        f"Quran cover image not found: {source_cover}"
                    )

                command_cwd = output_root
            else:
                command_cwd = self.script_path.parent
            process = subprocess.Popen(
                command,
                cwd=str(command_cwd),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                env=environment,
            )
            stdout = process.stdout
            if stdout is None:
                raise RuntimeError("Could not read Quran downloader output.")

            output: queue.Queue[str | None] = queue.Queue()

            def read_output() -> None:
                try:
                    for line in stdout:
                        output.put(line)
                finally:
                    output.put(None)

            reader = threading.Thread(target=read_output, daemon=True)
            reader.start()
            output_finished = False
            while not output_finished or not output.empty():
                try:
                    line = output.get(timeout=0.5)
                except queue.Empty:
                    self._update_progress(job_id, arguments["folder"], arguments["action"])
                    continue
                if line is None:
                    output_finished = True
                else:
                    self._append_log(job_id, line)
            return_code = process.wait()
            reader.join()
        except Exception as error:
            with self._lock:
                if self._job and self._job["job_id"] == job_id:
                    self._job["failures"].append(str(error))
                    self._job["status"] = "failed"
                    self._job["log"].append(f"Quran downloader failed: {error}")
            return
        finally:
            if temporary_cover is not None:
                temporary_cover.unlink(missing_ok=True)

        self._update_progress(job_id, arguments["folder"], arguments["action"])
        with self._lock:
            if not self._job or self._job["job_id"] != job_id:
                return
            job = self._job
            if return_code != 0:
                failure = f"Downloader exited with code {return_code}."
                job["failures"].append(failure)
                if not job["log"]:
                    job["log"].append(failure)
            elif not job["failures"]:
                job["completed"] = job["total"]
                job["status"] = "completed"
            if job["failures"]:
                job["status"] = "partial" if job["completed"] else "failed"
            else:
                job["status"] = "completed"
