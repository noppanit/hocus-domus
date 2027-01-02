import copy
import json
import math
import sys
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import crown

ROOM = {"room": {"size": [2.0, 4.0, 2.8]}}
DESIGN = {"measured": "exact", "stock": 2.5, "tray": {"from": [0.4, 0.4], "to": [1.6, 3.6], "walls": 2.68},
          "options": [{"name": "a", "runs": [{"where": "walls", "profile": "ogee"}]}]}


def wrong(data=ROOM, **change):
    return crown.mistakes({**copy.deepcopy(DESIGN), **change}, data)


def look(**run):
    return [{"name": "a", "runs": [{"where": "walls", "profile": "ogee", **run}]}]


class Profiles(unittest.TestCase):
    def test_rayne_is_its_published_size(self):
        out, down = crown.size(crown.PROFILES["rayne"]["outline"])
        self.assertAlmostEqual(out / crown.INCH, 2.625, 6)
        self.assertAlmostEqual(down / crown.INCH, 3.5, 6)
        self.assertAlmostEqual(crown.PROFILES["rayne"]["stick"] / crown.INCH, 96)

    def test_orac_crowns_are_the_size_of_the_makers_models(self):
        for name, size in (("dentil", 0.094), ("plain", 0.182)):
            for side in crown.size(crown.PROFILES[name]["outline"]):
                self.assertAlmostEqual(side, size)
            self.assertEqual(crown.PROFILES[name]["stick"], 2)

    def test_filled_curves_stay_on_their_circle(self):
        coarse = crown.arc(0, 0, 100, 100, 0, 90, 8)
        fine = crown.rounded(coarse)
        self.assertEqual(len(fine), 33)
        self.assertLess(max(abs(math.hypot(*p) - 100) for p in fine), 0.01)
        square = [(0, 0), (10, 0), (10, 10)]
        self.assertEqual(crown.rounded(square), square)

    def test_teeth_keep_their_distance_and_clear_the_corners(self):
        cut = crown.TEETH
        for wide, deep in ((1.81, 4.75), (0.5, 0.061), (0.03, 0.03)):
            found = crown.teeth((0, 0, wide, deep), cut)
            for side, long in enumerate((wide, deep, wide, deep)):
                row = [at for s, at in found if s == side]
                for a, b in zip(row, row[1:]):
                    self.assertAlmostEqual(b - a, cut["pitch"])
                if row:
                    self.assertGreaterEqual(row[0] - cut["pitch"] / 2, cut["lip"][0] - 1e-9)
                    self.assertAlmostEqual(row[0], long - row[-1])

    def test_the_parts_of_a_tooth_never_share_their_light(self):
        boxes = []
        for points, places, _ in crown.tooth(crown.TEETH):
            self.assertEqual(len(points), len(places))
            (u0, u1), (v0, v1) = ((min(c), max(c)) for c in zip(*places))
            self.assertTrue(0 < u0 < u1 < crown.TILE and 0 < v0 < v1 < crown.TILE, (u0, u1, v0, v1))
            for a0, a1, b0, b1 in boxes:
                self.assertTrue(u1 <= a0 or a1 <= u0 or v1 <= b0 or b1 <= v0, (u0, u1, v0, v1, a0, a1, b0, b1))
            boxes.append((u0, u1, v0, v1))

    def test_every_profile_starts_in_the_corner_and_touches_wall_and_ceiling(self):
        for name, p in crown.PROFILES.items():
            self.assertEqual(p["outline"][0], (0, 0), name)
            self.assertAlmostEqual(p["outline"][1][1], 0, msg=name)
            self.assertAlmostEqual(p["outline"][-1][0], 0, msg=name)
            self.assertTrue(all(a >= -1e-9 and b >= -1e-9 for a, b in p["outline"]), name)
            self.assertEqual(len({(round(a, 7), round(b, 7)) for a, b in p["outline"]}), len(p["outline"]), name)

    def test_no_profile_crosses_itself(self):
        side = lambda a, b, c: (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
        for name, p in crown.PROFILES.items():
            line = p["outline"]
            edges = list(zip(line, line[1:] + line[:1]))
            for i, (a, b) in enumerate(edges):
                for c, d in edges[i + 2:len(edges) - (i == 0)]:
                    self.assertFalse(side(a, b, c) * side(a, b, d) < -1e-15 and side(c, d, a) * side(c, d, b) < -1e-15, name)


class Sweep(unittest.TestCase):
    def test_closed_and_inside_the_room(self):
        outline = crown.PROFILES["rayne"]["outline"]
        verts, faces = crown.sweep((0, 0, 2, 4), outline, 2.7)
        edges = Counter(frozenset(e) for f in faces for e in zip(f, f[1:] + f[:1]))
        self.assertEqual(set(edges.values()), {2})      # no holes
        self.assertTrue(all(-1e-9 <= x <= 2 + 1e-9 and -1e-9 <= y <= 4 + 1e-9 for x, y, _ in verts))
        self.assertAlmostEqual(max(v[2] for v in verts), 2.7)
        self.assertAlmostEqual(min(v[2] for v in verts), 2.7 - 3.5 * crown.INCH)


class Mistakes(unittest.TestCase):
    def test_a_good_design(self):
        self.assertEqual(wrong(), [])

    def test_found(self):
        for change in ({"measured": "roughly"}, {"options": []}, {"options": look(profile="gold")}, {"options": look(where="floor")},
                       {"options": look(drop=9)}, {"options": look(profile="rayne", drop=0.1)}, {"tray": {"from": [0.05, 0.4], "to": [1.6, 3.6], "walls": 2.68}}, {"stock": 0}, {"ceiling": "white"}, {"trim": "#fff"},
                       {"tray": {"from": [0, 0], "to": [2, 4], "walls": 2.68}}, {"tray": {"from": [0.4, 0.4], "to": [1.6, 3.6], "walls": 3}},
                       {"options": look(where="tray", drop=0.2)}, {"tray": None, "options": look(where="tray")}, {"lights": [[5, 5]]},
                       {"options": [{"name": "../a"}]}, {"options": [{"name": "a"}, {"name": "a"}]}, {"options": [{"name": "a", "runs": look()[0]["runs"] * 2}]},
                       {"passages": [{"wall": "up", "from": 0, "to": 1, "head": 2}]}, {"passages": [{"wall": "east", "from": 1, "to": 9, "head": 2}]}, {"passages": [{"wall": "east", "from": 1, "to": 2, "head": 2, "light": -1}]}):
            self.assertTrue(wrong(**change), change)
        self.assertTrue(crown.mistakes(DESIGN, {"room": {"size": [2, 4]}}))

    def test_examples(self):
        for path in ROOT.glob("examples/*/crown.json"):
            crown.load(path)


class Joinery(unittest.TestCase):
    def test_panels_lie_inside_the_door_and_apart(self):
        panels = crown.door_panels(0.9, 2.0)
        self.assertEqual(len(panels), 6)
        self.assertAlmostEqual(sum(crown.DOOR["panels"]), 1)
        for i, (x0, z0, x1, z1) in enumerate(panels):
            self.assertTrue(0 < x0 < x1 < 0.9 and 0 < z0 < z1 < 2.0)
            self.assertTrue(all(x1 < a or c < x0 or z1 < b or d < z0 for a, b, c, d in panels[i + 1:]))

    def test_casings_never_overlap_or_leave_the_wall(self):
        holes, full = [{"from": 0.11, "to": 1.15}, {"from": 1.23, "to": 1.78}], max(a for a, _ in crown.CASING)
        (a, b), (c, d) = crown.casing_widths(holes, 1.81)
        self.assertEqual(a, 1)
        self.assertLessEqual(1.15 + b * full, 1.23 - c * full + 1e-9)
        self.assertLessEqual(1.78 + d * full, 1.81 + 1e-9)


class Light(unittest.TestCase):
    def test_every_time_sets_every_light(self):
        for time in crown.TIMES:
            self.assertEqual(set(crown.strengths(time)), set(crown.LIGHTS))

    def test_white_looks_white_by_day_and_stays_warm_by_night(self):
        warm = (1.0, 0.8, 0.5)
        day, night = (crown.strengths(t, warm)["ceiling"] for t in ("morning", "night"))
        self.assertAlmostEqual(day[0] * warm[0], day[2] * warm[2], 3)
        self.assertGreater(night[0] * warm[0], night[2] * warm[2])


class Cutting(unittest.TestCase):
    def test_known_saw_settings(self):
        for spring, mitre, bevel in ((38, 31.6, 33.9), (45, 35.3, 30.0)):       # the two printed on every mitre saw
            import math
            crown.PROFILES["test"] = {"sprung": True, "outline": [(0, 0), (math.tan(math.radians(spring)), 0), (0, 1)]}
            got = crown.saw({"profile": "test"})
            del crown.PROFILES["test"]
            self.assertAlmostEqual(got[0], mitre, 1)
            self.assertAlmostEqual(got[1], bevel, 1)

    def test_joined_pieces_cover_the_wall_and_fit_a_stick(self):
        run = {"where": "walls", "profile": "rayne"}
        for size in ([1.81, 4.75, 2.87], [2.0, 12.3, 2.8], [2.4384, 2.44, 2.8]):
            for _, long, pieces in crown.lengths(run, {}, size):
                lap = 0.03 + 2.625 * crown.INCH
                self.assertAlmostEqual(sum(pieces) - lap * (len(pieces) - 1), long)
                self.assertLessEqual(max(pieces), 96 * crown.INCH + 1e-9)

    def test_sticks(self):
        self.assertEqual(crown.sticks([1.2, 1.2, 1.2], 2.5), 2)
        self.assertEqual(crown.sticks([2.5, 2.5], 2.5), 2)
        self.assertEqual(crown.sticks([], 2.5), 0)

    def test_eased_edges_keep_the_size(self):
        for name in crown.PROFILES:
            sharp = crown.profile({"profile": name})
            soft = crown.eased(sharp)
            self.assertGreater(len(soft), len(sharp))
            for a, b in zip(crown.size(sharp), crown.size(soft)):
                self.assertAlmostEqual(a, b, 6)
            self.assertEqual((soft[0], soft[-1]), (sharp[0], sharp[-1]))

    def test_inches(self):
        self.assertEqual([crown.inches(v * crown.INCH) for v in (3.5, 12, 0.0625, 7.999)], ['3 1/2"', '12"', '1/16"', '8"'])

    def test_estimates_carry_a_warning(self):
        self.assertIn("DO NOT CUT", crown.cut_list({**DESIGN, "measured": "estimated"}, ROOM["room"]["size"]))
        self.assertNotIn("DO NOT CUT", crown.cut_list(DESIGN, ROOM["room"]["size"]))

    def test_side_view_cuts_clear_of_every_hole(self):
        room = copy.deepcopy(ROOM)
        self.assertEqual(crown.section(DESIGN, room)["solid"][-4:], [[1.0, 2.8], [0.4, 2.8], [0.4, 2.68], [0, 2.68]])
        room["room"]["openings"] = [{"wall": "west", "from": 1.0, "to": 2.0}]
        cut = crown.section(DESIGN, room)
        self.assertEqual(cut["side"], "west")
        self.assertTrue(cut["at"] < 0.85 or cut["at"] > 2.15)
        room["room"]["openings"][0].update({"from": 0, "to": 4})
        self.assertEqual(crown.section(DESIGN, room)["side"], "east")
        both = {**DESIGN, "passages": [{"wall": "east", "from": 0, "to": 4, "head": 2.4}]}
        self.assertIsNone(crown.section(both, room))

    def test_side_view_knows_the_size_and_teeth(self):
        for name in crown.PROFILES:
            (note,) = crown.notes(look(profile=name)[0], DESIGN, ROOM["room"]["size"])
            self.assertEqual(note["loop"][4], 2.68)
            for axis, size in enumerate(note["size"]):
                self.assertAlmostEqual(max(p[axis] for p in note["outline"]) / 25.4, size, 2)
            self.assertEqual("tooth" in note, name == "dentil")


if __name__ == "__main__":
    unittest.main()
