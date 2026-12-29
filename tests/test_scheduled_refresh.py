from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path


WRAPPER = Path(__file__).resolve().parents[1] / "scripts" / "model-carte-refresh-scheduled"


@unittest.skipUnless(os.name == "posix", "the scheduled wrapper requires Bash and flock")
class ScheduledRefreshTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "refresh data"
        self.root.mkdir()
        self.marker = self.root / "source-refresh.lock"
        self.lock_file = self.root / "source-refresh.flock"
        self.env = {
            "HOME": temp.name,
            "PATH": str(Path(sys.executable).parent) + os.pathsep + os.environ["PATH"],
        }

    def command(self, wrapper: Path, run: str) -> list[str]:
        return [
            str(wrapper), "--root", str(self.root), "--db", str(self.root / "registry.sqlite"),
            "--dry-run", "--run-dir", str(self.root / run),
        ]

    def invoke(self, run: str, *extra: str) -> dict:
        result = subprocess.run(
            [*self.command(WRAPPER, run), *extra], env=self.env, text=True,
            capture_output=True, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_manual_lock_is_preserved(self) -> None:
        self.marker.mkdir()
        self.assertEqual(self.invoke("manual")["status"], "locked")
        self.assertTrue(self.marker.is_dir())
        self.assertFalse((self.root / "manual").exists())
        self.marker.rmdir()
        self.marker.write_text("manual hold", encoding="utf-8")
        self.assertEqual(self.invoke("manual")["status"], "locked")
        self.assertEqual(self.marker.read_text(encoding="utf-8"), "manual hold")

    def test_live_stage_blocks_overlap_and_killed_run_can_be_retried(self) -> None:
        # Make the first stage wait so contention and SIGKILL are deterministic.
        wrapper = self.root / WRAPPER.name
        shutil.copy2(WRAPPER, wrapper)
        fake_cli = self.root / "model-carte"
        fake_cli.write_text(
            "#!/usr/bin/env python3\n"
            "import pathlib, signal\n"
            "pathlib.Path(__file__).with_name('started').touch()\n"
            "signal.pause()\n",
            encoding="utf-8",
        )
        fake_cli.chmod(0o755)
        started = self.root / "started"
        holder = subprocess.Popen(self.command(wrapper, "holder"), env=self.env, start_new_session=True)
        try:
            deadline = time.monotonic() + 10
            while not started.exists() and holder.poll() is None and time.monotonic() < deadline:
                time.sleep(0.02)
            self.assertTrue(started.exists())
            self.assertTrue(self.marker.samefile(self.lock_file))
            self.assertEqual(self.invoke("overlap")["status"], "locked")
            self.assertFalse((self.root / "overlap").exists())
            holder.kill()
            holder.wait(timeout=5)
            self.assertEqual(self.invoke("orphan-stage")["status"], "locked")
        finally:
            try:
                os.killpg(holder.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            holder.wait(timeout=5)

        self.assertTrue(self.marker.exists())
        retry = self.invoke("retry")
        self.assertEqual(retry["status"], "completed")
        self.assertFalse(retry["live"])
        self.assertFalse(retry["retention_apply"])
        self.assertFalse(self.marker.exists())
        self.assertTrue(self.lock_file.is_file())
        self.assertEqual(self.invoke("again", "--source", "openrouter-models", "--no-import")["status"], "completed")
