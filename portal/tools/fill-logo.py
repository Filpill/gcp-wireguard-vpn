"""Prepare the WireGuard mark for the ASCII renderer.

The SVG's dragon is a cut-out (transparent), so render it on white and then
paint everything outside the red circle black: the renderer draws bright areas
with dense glyphs, so the dragon comes out solid and the background blank.
Usage: fill-logo.py in.png out.png
"""
import sys

from PIL import Image

img = Image.open(sys.argv[1]).convert("RGB")
w, h = img.size
px = img.load()
for y in range(h):
    xs = [x for x in range(w) if (lambda p: p[0] > 100 and p[1] < 80 and p[2] < 80)(px[x, y])]
    lo, hi = (min(xs), max(xs)) if xs else (w, -1)
    for x in range(w):
        if not lo <= x <= hi:
            px[x, y] = (0, 0, 0)
img.save(sys.argv[2])
