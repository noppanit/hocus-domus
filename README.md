<h1 align="center">Hocus Domus</h1>

<p align="center"><b>Say the word, see the room.</b><br>
Try crown moulding in your own room, at its true size, and switch it on and off before you cut any wood.</p>

![A made-up hall, four ways: bare, a crown on the walls, a crown in the raised ceiling, and both](examples/demo/demo.jpg)

Describe your room in a short file. Hocus Domus checks that the moulding fits, renders it with real light, bakes a page you can
walk around in, and writes the cutting list.

## Start

You need Python 3.9 or newer, [Blender](https://www.blender.org/download/) 5.0 or newer, and the
[floor-is-lava](https://github.com/noppanit/floor-is-lava) skill, which supplies the light, the materials and the fit check.

```bash
git clone https://github.com/noppanit/floor-is-lava ~/.claude/skills/floor-is-lava
git clone https://github.com/noppanit/hocus-domus && cd hocus-domus
python3 scripts/hocus.py preview examples/hallway/crown.json
```

If floor-is-lava is somewhere else, put its folder in the `FLOOR_IS_LAVA` variable.

| Command | What you get | Needs Blender |
|---|---|---|
| `profiles` | The mouldings to choose from | |
| `check` | Does every option fit? | |
| `cuts` | What to buy, the length of each side, and the saw angles | |
| `preview` | One sheet: a row for each option, a column for each camera | yes |
| `stills` | The finished pictures. Carries on where it stopped | yes |
| `walk` | A page to walk around in, where the crown switches on and off | yes |
| `view` | Opens that page on your computer | |

## Describe your room

Keep your own room **outside this folder**. Copy `examples/hallway/` somewhere else and change it.

- `room.json` is the room, in the [format of floor-is-lava](https://github.com/noppanit/floor-is-lava/blob/main/references/room-file.md).
  A phone's LiDAR scan can give you the sizes: `lava.py scan my-room --from scan.glb`.
- `crown.json` is what this project adds. All sizes are in metres:

| Field | Meaning |
|---|---|
| `measured` | `"exact"` if you taped every side, otherwise `"estimated"` |
| `tray` | For a raised ceiling: `from` and `to`, two corners of the raised part, and `walls`, the height of the lower ceiling. The room's own height is then the top of the raised part |
| `passages` | Openings without a door: `wall`, `from`, `to`, `head`. The space behind them is made up |
| `lights` | `[x, y]` of each downlight |
| `boards` | `"x"` or `"y"`: which way the floorboards run |
| `stock` | Length of one stick, for mouldings that are not a product with its own length |
| `options` | The looks to compare. Each has a `name`, a `label` and `runs`: `where` (`walls` or `tray`) and a `profile`. No runs means no crown, which gives the page its off switch |

## Mouldings

| Profile | Down the wall | Out along the ceiling | |
|---|---|---|---|
| `rayne` | 3 1/2 in | 2 5/8 in | Ekena Millwork Rayne, MLD04X03X05RA |
| `ogee` | 114 mm | 92 mm | The classic S-curve |
| `cove` | 88 mm | 80 mm | One quiet hollow curve |
| `cabinet` | 68 mm | 52 mm | Small and crisp |
| `deco` | 105 mm | 100 mm | Three plain steps |

Add `"drop": 0.15` to a run to scale any of them, except real products. A profile is a list of points in
[`scripts/crown.py`](scripts/crown.py), so adding your own takes a few lines.

The Rayne has its maker's published size. Its curves were drawn by eye from the maker's picture, so they are close, not exact.
This project has no connection to Ekena Millwork.

## Before you cut

- Tape every side. Scans are often off by a percent or two, and the list says so until you set `measured` to `exact`.
- The angles assume square corners. Real corners rarely are, so test on scrap.
- Rooms are rectangular, with at most one raised part in the ceiling.

## Nobody's home belongs in git

`scripts/guard.py` refuses scans, videos and phone photos, pictures nobody has approved, and text that gives away a location, an email address or a
folder on someone's computer. It runs on GitHub for every change. To run it before every commit too:

```bash
git config core.hooksPath .githooks
```

## Tests

```bash
python3 tests/test_crown.py && python3 tests/test_guard.py
```

[Apache License 2.0](LICENSE). The walk-through page loads three.js from the jsDelivr network.
