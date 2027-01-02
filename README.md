<h1 align="center">Hocus Domus</h1>

<p align="center"><b>Say the word, see the room.</b><br>
Try crown moulding in your own room, at its true size, and switch it on and off before you cut any wood.</p>

![A made-up hall, four ways: bare, a crown on the walls, a crown in the raised ceiling, and both](examples/demo/demo.jpg)

Describe your room in a short file. Hocus Domus checks that the moulding fits, renders it with real light, bakes a page you can
walk around in, and writes the cutting list.

## Start

You need Python 3.9 or newer, [Blender](https://www.blender.org/download/) 5.0 or newer, and the
[floor-is-lava](https://github.com/noppanit/floor-is-lava) skill, which supplies the exposure meter, the furniture shapes and the fit check.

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
| `walk` | A page to walk around in, where the crown, the ceiling lights and the time of day switch. About 45 minutes for two looks on an M1 | yes |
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
| `passages` | Openings without a door: `wall`, `from`, `to`, `head`, and `light`, 1 being usual and 0 dark. The space behind them is made up |
| `lights` | `[x, y]` of each downlight |
| `boards` | `"x"` or `"y"`: which way the floorboards run |
| `ceiling`, `trim` | Paint colours, such as `"#f7f5f0"`. The walls and the floor have theirs in `room.json` |
| `blinds` | `true` hangs open slats in the windows |
| `window_casing` | `false` if the plaster runs straight into the windows, without a moulding around them |
| `stock` | Length of one stick, for mouldings that are not a product with its own length |
| `options` | The looks to compare. Each has a `name`, a `label` and `runs`: `where` (`walls` or `tray`) and a `profile`. No runs means no crown, which gives the page its off switch |

The page's `Side view` saws through the wall, the ceiling and the crown, clear of doors and windows, and writes down how far the crown comes
down and out. Every crown is seen from the same spot, so a large one looks large.

A camera called `close` gets its own button on the page, for a look at the moulding from a ladder. For a close-up in high definition:

```bash
python3 scripts/hocus.py stills my-room/crown.json --camera close --width 2880 --samples 512
```

These belong to a camera in `room.json`, and every option gets the same:

| Field | What it does |
|---|---|
| `time` | Its own hour. Window light from one side shows the steps of a moulding; ceiling lamps flatten them |
| `expose` | Stops brighter or darker than the room's own exposure |
| `white` | Red, green and blue multiplied into the light: the white balance for this spot |
| `fine` | `true` for less noise, a narrower blur between pixels and light sharpening |
| `blur` | An f-number: what the camera looks at stays sharp and the rest softens |

## How it gets its light

- **Daylight** is a photographed overcast sky, and a sun that comes through trees. `--time evening` renders another hour.
- **White balance** is metered with a white ball in the middle of the room, as a photographer would, so paint keeps its colour under warm lamps.
- **Paint, plaster and oak** come from scans, with their own colour divided out: what you write in the file is the average you get.
- **The page** has each light baked by itself and adds them up, with [sconce.js](https://github.com/noppanit/sconce.js), so lamps and hours fade
  into each other. Floors and door handles reflect the room as you move, and the picture sharpens when you stand still.

To match your own paint, photograph it beside something white in the same light, and compare the two, not the photo's raw colour.

## Online

The `walk` folder is a plain website. Publish it once from your computer, for example with `wrangler pages deploy my-room/out/walk`. After that, a
merge that changes `scripts/viewer` puts the new page in front of the room that is already online (`.github/workflows/deploy.yml`; the secrets it
needs are named at its top). The room itself never enters git, so a new room or a new bake is published from your computer again.

## Mouldings

| Profile | Down the wall | Out along the ceiling | |
|---|---|---|---|
| `rayne` | 3 1/2 in | 2 5/8 in | Ekena Millwork Rayne, MLD04X03X05RA |
| `dentil` | 3 3/4 in | 3 3/4 in | Orac Decor CX129, with every tooth modelled |
| `plain` | 7 1/8 in | 7 1/8 in | Orac Decor C338 |
| `ogee` | 114 mm | 92 mm | The classic S-curve |
| `cove` | 88 mm | 80 mm | One quiet hollow curve |
| `cabinet` | 68 mm | 52 mm | Small and crisp |
| `deco` | 105 mm | 100 mm | Three plain steps |

Add `"drop": 0.15` to a run to scale any of them, except real products. A profile is a list of points in
[`scripts/crown.py`](scripts/crown.py), so adding your own takes a few lines.

The Rayne has its maker's published size. Its curves were drawn by eye from the maker's picture, so they are close, not exact.
The two Orac Decor crowns follow the 3D models on the maker's site, 94 x 94 mm and 182 x 182 mm, so their size and shape are exact. Shops round
them: the CX129 is also sold as 5 5/8 x 3 3/4 in, which does not match the maker's model. This project has no connection to either maker.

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

[Apache License 2.0](LICENSE). The walk-through page loads three.js and sconce.js from the jsDelivr network.
The first picture downloads about 34 MB of scans into `~/.cache/hocus-domus`: plaster, oak and sky from [Poly Haven](https://polyhaven.com), all CC0.
