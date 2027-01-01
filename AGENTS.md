# For AI agents

- Real rooms live outside this folder. Never copy a scan, a photo, a video or a render of someone's home in here.
- `python3 scripts/guard.py` must pass before every commit. Never weaken it, skip its hook, or approve a picture you have not looked at.
- Sizes of a real product come from its maker's page. Name the product and say what was estimated.
- `scripts/crown.py` is plain Python and holds every number. `scripts/conjure.py` runs inside Blender and borrows from floor-is-lava: change shared
  light or materials there, not here.
- The bare and crowned rooms must keep the same light and exposure, or the comparison is worthless.
- Run both files in `tests/` after a change. After a change to `conjure.py`, also look at a `preview` of `examples/demo`.
