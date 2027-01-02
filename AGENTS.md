# For AI agents

- Real rooms live outside this folder. Never copy a scan, a photo, a video or a render of someone's home in here.
- `python3 scripts/guard.py` must pass before every commit. Never weaken it, skip its hook, or approve a picture you have not looked at.
- Sizes of a real product come from its maker's page. Name the product and say what was estimated.
- `scripts/crown.py` is plain Python and holds every number. `scripts/conjure.py` runs inside Blender and borrows from floor-is-lava: change shared
  light or materials there, not here.
- `scripts/finish.py` holds what came from a finished living room and floor-is-lava does not have: scans, panelled joinery, photographed sky, leafy sun,
  and the baking of one light at a time. Improvements to the page that any room could use belong in sconce.js.
- The film curve is PBR Neutral on purpose: AgX washes paint out, and here the paint has to match. Judge colour beside something white in both pictures.
- The light on a crown is smoothed along its length, never across it: a denoiser melts its steps together. Teeth are the exception: each
  has its own square, and is averaged only with the same spot on its neighbours. Judge sharpness on a piece cut out at full size.
- The bare and crowned rooms must keep the same light and exposure, or the comparison is worthless.
- Run both files in `tests/` after a change. After a change to `conjure.py`, also look at a `preview` of `examples/demo`.
