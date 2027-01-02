import functools
import http.server
import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import publish

WALK = {"lights": ["sun", "sky"], "options": [{"name": "bare", "crowns": {}}, {"name": "ogee", "crowns": {"walls": []}}]}
GLB = b"glTF" + (2).to_bytes(4, "little") + (12).to_bytes(4, "little")
WEBP = b"RIFF" + (4).to_bytes(4, "little") + b"WEBP"


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


class Publish(unittest.TestCase):
    def setUp(self):
        room = tempfile.TemporaryDirectory()
        self.addCleanup(room.cleanup)
        self.online, self.built = Path(room.name) / "online", Path(room.name) / "built"
        for name in publish.files(WALK):
            (self.online / name).parent.mkdir(parents=True, exist_ok=True)
            (self.online / name).write_bytes(json.dumps(WALK).encode() if name == "walk.json" else GLB if name.endswith(".glb") else WEBP)
        (self.online / "index.html").write_text("the old page")
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(self.online)))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.url = f"http://127.0.0.1:{server.server_port}"
        for target in ("time.sleep", "builtins.print"):
            patch = mock.patch(target)
            patch.start()
            self.addCleanup(patch.stop)

    def test_the_room_stays_and_the_page_is_new(self):
        publish.fetch(self.url, self.built)
        built = {p.relative_to(self.built).as_posix() for p in self.built.rglob("*") if p.is_file()}
        self.assertEqual(built, {"index.html", *publish.files(WALK)})
        self.assertEqual((self.built / "index.html").read_bytes(), publish.PAGE.read_bytes())
        self.assertEqual((self.built / "ogee/walls-sun.webp").read_bytes(), WEBP)

    def test_a_front_page_instead_of_a_missing_file_stops_it(self):
        (self.online / "ogee/crown.glb").write_text("<!doctype html>")
        with self.assertRaisesRegex(SystemExit, "ogee/crown.glb"):
            publish.fetch(self.url, self.built)

    def test_half_a_file_stops_it(self):
        (self.online / "room.glb").write_bytes(GLB[:-2])
        with self.assertRaisesRegex(SystemExit, "room.glb"):
            publish.fetch(self.url, self.built)

    def test_no_room_online_stops_it(self):
        (self.online / "walk.json").write_text("<!doctype html>")
        with self.assertRaisesRegex(SystemExit, "no room online"):
            publish.fetch(self.url, self.built)

    def test_a_name_cannot_leave_the_folder(self):
        with self.assertRaisesRegex(SystemExit, "not safe"):
            publish.files({"lights": ["sun"], "options": [{"name": "../up", "crowns": {}}]})

    def test_check_names_the_file_that_differs(self):
        publish.fetch(self.url, self.built)
        with self.assertRaisesRegex(SystemExit, "index.html"):
            publish.check(self.url, self.built)
        (self.online / "index.html").write_bytes(publish.PAGE.read_bytes())
        publish.check(self.url, self.built)


if __name__ == "__main__":
    unittest.main()
