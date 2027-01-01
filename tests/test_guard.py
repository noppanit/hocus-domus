import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import guard

JPEG = b"\xff\xd8\xff\xe0 picture"


class Guard(unittest.TestCase):
    def blocked(self, name, content=b"hello", approved=None):
        return bool(guard.faults(name, content, approved or {}))

    def test_scans_videos_and_phone_photos_are_never_allowed(self):
        for name in ("a.obj", "a.GLB", "deep/a.usdz", "a.ply", "a.mov", "a.HEIC", "a.zip", "a.blend"):
            self.assertTrue(self.blocked(name), name)

    def test_a_picture_needs_approval_of_its_exact_contents(self):
        good = {"a.jpg": guard.hashlib.sha256(JPEG).hexdigest()}
        self.assertTrue(self.blocked("a.jpg", JPEG))
        self.assertFalse(self.blocked("a.jpg", JPEG, good))
        self.assertTrue(self.blocked("a.jpg", JPEG + b"!", good))

    def test_approval_does_not_excuse_a_location(self):
        photo = JPEG + b"Exif\0\0"
        self.assertTrue(self.blocked("a.jpg", photo, {"a.jpg": guard.hashlib.sha256(photo).hexdigest()}))

    def test_a_picture_under_another_name_is_found(self):
        self.assertTrue(self.blocked("notes.txt", JPEG))

    def test_private_words(self):
        for text in ("IMG" + "_0573", "Scaniverse" + " 2027", "/Us" + "ers/someone/x", "47.12345" + ", -122.12345", "me@" + "example.com"):
            self.assertTrue(self.blocked("a.md", text.encode()), text)
        self.assertFalse(self.blocked("a.md", b"size 1.81, 4.75 and git@github.com:someone"[:22]))

    def test_private_folders(self):
        self.assertTrue(self.blocked("captures/list.json"))

    def test_the_commit_itself_is_stopped(self):
        with tempfile.TemporaryDirectory() as held:
            # Inside a commit hook git names this repository in the environment, which would point the copy back here.
            env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
            run = lambda *a: subprocess.run(a, cwd=held, capture_output=True, text=True, env=env)
            run("git", "init", "-q")
            for folder in ("scripts", ".githooks"):
                (Path(held) / folder).mkdir()
            (Path(held) / "scripts/guard.py").write_bytes((ROOT / "scripts/guard.py").read_bytes())
            hook = Path(held) / ".githooks/pre-commit"
            hook.write_bytes((ROOT / ".githooks/pre-commit").read_bytes())
            hook.chmod(0o755)
            run("git", "config", "core.hooksPath", ".githooks")
            who = ("git", "-c", "user.name=t", "-c", "user.email=t@t")
            run("git", "add", "scripts")
            self.assertEqual(run(*who, "commit", "-m", "code").returncode, 0)
            (Path(held) / "home.obj").write_text("v 0 0 0")
            run("git", "add", "home.obj")
            self.assertNotEqual(run(*who, "commit", "-m", "scan").returncode, 0)

    def test_this_repository(self):
        self.assertEqual(guard.check()[1], [])


if __name__ == "__main__":
    unittest.main()
