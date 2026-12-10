#!/usr/bin/env python3
"""Cut the three reference plates into the layers the composition animates.

    python3 scripts/build_assets.py <dir with 01-chaos / 02-sealing / 03-sealed desktop jpegs>

Writes assets/ and the card markup between the `cards:start` / `cards:end` markers of
compositions/seal.html. Needs numpy, scipy and Pillow.
"""
import re
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi

W, H = 1920, 1080
CX, CY = 960, 540  # centre of the vortex in 02 and of the monolith's seam in 03
HALO = 90  # px of glow around a card that travels with it
SQUASH = 1.45  # the outer swirl of 02 is this much wider than tall; seal.html squashes by 1/this
# Cards that touch in 01 and should still travel alone: a line drawn between them.
CUTS = [
    [(180, 728), (246, 806), (385, 812), (458, 764)],
    [(460, 840), (455, 940), (340, 1000), (300, 1079)],
    [(594, 880), (596, 918), (750, 997), (790, 1000)],
]
ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
SCENE = ROOT / "compositions" / "seal.html"
LUMA = np.array([0.2126, 0.7152, 0.0722], np.float32)


def load(path):
    im = Image.open(path).convert("RGB")
    w, h = im.size
    cw = round(h * W / H)
    x0 = (w - cw) // 2
    im = im.crop((x0, 0, x0 + cw, h)).resize((W, H), Image.LANCZOS)
    return np.asarray(im).astype(np.float32) / 255


def blur(x, s):
    return ndi.gaussian_filter(x, (s, s, 0) if x.ndim == 3 else s)


def spread(src, k, sigmas, mode=("reflect", "reflect")):
    """Normalised blur of the known samples, taking the nearest scale that reaches a hole."""
    out = np.zeros_like(src)
    done = np.zeros_like(k)
    for s in sigmas:
        den = ndi.gaussian_filter(k, s, mode=mode)
        est = ndi.gaussian_filter(src, (*s, 0), mode=(*mode, "nearest")) / np.maximum(den, 1e-4)[..., None]
        w = np.clip(den * 4, 0, 1) * (1 - done)
        out += est * w[..., None]
        done += w
    return out + est * (1 - done)[..., None]


def fill(img, known):
    """Replace the unknown pixels with a soft blur of the known ones (at quarter size)."""
    q = (W // 4, H // 4)
    k = np.asarray(Image.fromarray(known.astype(np.float32)).resize(q, Image.BOX))
    src = np.dstack([np.asarray(Image.fromarray(c).resize(q, Image.BOX)) for c in np.moveaxis(img * known[..., None], 2, 0)])
    est = spread(src, k, [(s, s) for s in (1, 2.5, 6, 15, 40)])
    est = np.dstack([np.asarray(Image.fromarray(c).resize((W, H), Image.BICUBIC)) for c in np.moveaxis(est, 2, 0)])
    return np.where(known[..., None], img, est)


def squash(rho):
    """How much flatter than a circle the swirl of 02 is: round at the iris, SQUASH:1 outside."""
    return 1 + (SQUASH - 1) * np.clip((rho - 200) / 500, 0, 1)


def split_vortex(img, known):
    """Fill the holes the cards leave in the swirl, then split it into the sharp iris (with
    the lime trails) and the soft outer streams, which turn at their own speed."""
    nt, nr = 1440, 660  # quarter degrees by 2 px
    t, rho = np.meshgrid(np.arange(nt) * (2 * np.pi / nt), np.arange(nr) * 2.0, indexing="ij")
    at = [CY + rho * np.sin(t) / squash(rho), CX + rho * np.cos(t)]
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    dx, dy = xx - CX, yy - CY
    rho = np.hypot(dx, dy)
    for _ in range(24):  # invert the squash
        rho = np.hypot(dx, dy * squash(rho))
    back = [np.arctan2(dy * squash(rho), dx) % (2 * np.pi) * (nt / (2 * np.pi)), rho / 2]
    unroll = lambda a: np.dstack([ndi.map_coordinates(c, at, order=1) for c in np.moveaxis(a, 2, 0)])
    roll = lambda a: np.dstack([ndi.map_coordinates(c, back, order=1, mode="grid-wrap") for c in np.moveaxis(a, 2, 0)])

    # blur along the swirl's own rings, so its arms carry on through the holes
    k = unroll(known[..., None].astype(np.float32))[..., 0]
    est = roll(spread(unroll(img * known[..., None]), k, [(s, 1.5) for s in (5, 14, 40, 110)], mode=("wrap", "nearest")))
    # a lime trail that runs behind a card just stops there; a smeared guess would kink it
    est *= 1 - np.clip((est[..., 1] - est[..., 0]) * 8, 0, 1)[..., None]
    soft = blur(known.astype(np.float32), 4)[..., None]
    out = img * soft + est * (1 - soft)

    lime = np.clip((out[..., 1] - out[..., 0]) * 8, 0, 1)[..., None] * soft
    outer = np.clip((rho - 300) / 90, 0, 1)[..., None]
    iris = np.maximum(out * (1 - outer), out * lime)
    # the streams are soft light: smearing them along the rings hides where the guess starts
    smear = ndi.gaussian_filter(unroll(blur(out * (1 - lime), 8)), (18, 2, 0), mode=("wrap", "nearest", "nearest"))
    return iris, roll(smear) * outer


def save(arr, path, quality=90):
    path.parent.mkdir(parents=True, exist_ok=True)
    im = Image.fromarray((np.clip(arr, 0, 1) * 255 + 0.5).astype(np.uint8))
    im.save(path, "WEBP", lossless=quality == 100, quality=quality, method=4)


def find_cards(lum):
    """Label every card: anything clearly brighter than the haze behind it."""
    small = np.asarray(Image.fromarray(lum).resize((W // 8, H // 8), Image.BOX))
    haze = ndi.percentile_filter(small, 10, size=41)
    haze = blur(np.asarray(Image.fromarray(haze).resize((W, H), Image.BICUBIC)), 20)
    lift = blur(lum - haze, 1.2)
    mask = lambda t: ndi.binary_fill_holes(ndi.binary_closing(lift > t, iterations=2))
    # 0.16 traces the sharp cards; 0.10 also catches the out-of-focus ones, and opening
    # it drops the ragged glow it picks up around the bright ones
    body = mask(0.16) | ndi.binary_opening(mask(0.10), iterations=9)
    cuts = Image.new("L", (W, H), 0)
    for line in CUTS:
        ImageDraw.Draw(cuts).line(line, fill=255, width=5)
    body &= np.asarray(cuts) == 0
    labels, n = ndi.label(body)
    areas = ndi.sum(body, labels, range(1, n + 1))
    return ndi.label(np.isin(labels, [i + 1 for i, a in enumerate(areas) if a > 700]))


def main(src):
    src = Path(src)
    chaos = load(src / "01-chaos-desktop.jpeg")
    sealing = load(src / "02-sealing-desktop.jpeg")
    sealed = load(src / "03-sealed-desktop.jpeg")
    rng = np.random.default_rng(7)

    lum = chaos @ LUMA
    labels, n = find_cards(lum)
    body = labels > 0
    dist, (iy, ix) = ndi.distance_transform_edt(~body, return_indices=True)
    owner = labels[iy, ix]  # every pixel belongs to its nearest card
    near = dist <= HALO

    # --- plate A without the cards and their glow ------------------------------------
    plate = fill(chaos, ~near)
    grain = (chaos - blur(chaos, 1.5))[~near].std()  # the fill is smooth: give it the plate's grain
    plate += rng.normal(0, grain, plate.shape).astype(np.float32) * near[..., None]
    edge = np.clip((dist - (HALO - 20)) / 20, 0, 1)[..., None]
    plate = np.clip(chaos * edge + plate * (1 - edge), 0, 1)
    save(plate, ASSETS / "plate-chaos.webp", 100)

    # --- one glass sprite and one graphite sprite per card ---------------------------
    excess = np.clip((chaos - plate).max(axis=2), 0, 1)
    brushed = ndi.gaussian_filter(rng.normal(0, 1, (H, W)).astype(np.float32), (0.6, 14))
    slope = np.hypot(*np.gradient(blur(lum, 1.5)))
    cards = []
    for k, sl in zip(range(1, n + 1), ndi.find_objects(labels)):
        y0, y1 = max(sl[0].start - HALO, 0), min(sl[0].stop + HALO, H)
        x0, x1 = max(sl[1].start - HALO, 0), min(sl[1].stop + HALO, W)
        win = (slice(y0, y1), slice(x0, x1))
        mine = blur(((owner[win] == k) & near[win]).astype(np.float32), 2.5)
        shape = labels[win] == k
        rim = ndi.binary_dilation(shape, iterations=3) & ~ndi.binary_erosion(shape, iterations=3)
        in_focus = np.percentile(slope[win][rim], 75) > 0.04
        solid = blur(shape.astype(np.float32), 1.0 if in_focus else 9.0)
        # glass lets the vortex show through where the card is dark; its glow hides it
        alpha = np.maximum(solid * 0.35, np.clip(excess[win] * 1.6, 0, 1)) * mine
        a3 = alpha[..., None]
        rgb = (chaos[win] - plate[win] * (1 - a3)) / np.maximum(a3, 1e-3)
        save(np.dstack([np.clip(rgb, 0, 1), alpha]), ASSETS / "cards" / f"c{k:02d}-glass.webp")

        shade = 0.07 + 0.2 * lum[win] + 0.05 * brushed[win]
        save(np.dstack([shade * 0.96, shade, shade * 1.05, solid * mine]), ASSETS / "cards" / f"c{k:02d}-graphite.webp")

        cy, cx = ndi.center_of_mass(labels[win] == k)
        cards.append(
            dict(
                id=f"c{k:02d}",
                x=x0 - CX,
                y=y0 - CY,
                w=x1 - x0,
                h=y1 - y0,
                ox=round(float(cx), 1),
                oy=round(float(cy), 1),
                r=round(float(np.hypot(x0 + cx - CX, y0 + cy - CY))),
            )
        )

    # --- the vortex: the light that 02 adds on top of 01 -----------------------------
    light = np.clip(sealing - chaos - 0.012, 0, 1)
    yy, xx = np.mgrid[0:H, 0:W]
    border = np.clip(np.minimum.reduce([xx, yy, W - 1 - xx, H - 1 - yy]) / 90, 0, 1)
    layers = split_vortex(light, ~ndi.binary_dilation(body, iterations=8))  # cards hide it in 02
    for name, layer in zip(("iris", "streams"), layers):
        peak = layer.max(axis=2)
        rgba = np.dstack([layer / np.maximum(peak, 1e-3)[..., None], np.clip(peak * 1.1, 0, 1) * border])
        if name == "streams":  # stored round; the scene squashes it back, so it turns along its ellipse
            rgba = np.asarray(Image.fromarray((rgba * 255).astype(np.uint8)).resize((W, round(H * SQUASH)), Image.BICUBIC)) / 255
        save(rgba, ASSETS / f"vortex-{name}.webp")

    # --- plate C, and the same plate with the seam still dark ------------------------
    save(sealed, ASSETS / "plate-sealed.webp", 100)
    sy0, sy1, sx0, sx1 = seam_box(sealed)
    unlit = sealed.copy()
    pad = 26  # the lime spill reaches this far above and below the line
    rows = slice(sy0 - pad, sy1 + pad)
    top, bot = unlit[sy0 - pad - 2 : sy0 - pad].mean(0), unlit[sy1 + pad : sy1 + pad + 2].mean(0)
    t = np.linspace(0, 1, sy1 - sy0 + 2 * pad)[:, None, None]
    patch = top[None] * (1 - t) + bot[None] * t
    band = unlit[rows]
    # the faces above and below, carried across the band: this drops the lime and its spill
    # but keeps whatever is darker than them
    dim = np.minimum((band @ LUMA) / np.maximum(patch @ LUMA, 1e-3), 1)[..., None]
    from_edge = np.minimum(np.arange(len(band)), np.arange(len(band))[::-1])
    keep = 1 - np.clip(from_edge / 10, 0, 1)[:, None, None]
    band[:] = band * keep + patch * dim * (1 - keep)
    mid = (sy0 + sy1) // 2
    groove = np.clip(np.minimum(xx[0] - sx0, sx1 - xx[0]) / 12, 0, 1)[None, :, None]
    unlit[mid - 1 : mid + 1] *= 1 - 0.35 * groove  # where the two halves meet
    save(unlit, ASSETS / "plate-sealed-unlit.webp", 100)

    write_markup(cards)
    print(f"{len(cards)} cards; seam rows {sy0}-{sy1}, cols {sx0}-{sx1}")


def seam_box(img):
    """Rows of the lit line, and the columns of the glass case it runs across."""
    green = img[..., 1] - np.maximum(img[..., 0], img[..., 2])
    ys, xs = np.nonzero(green > 0.12)
    cols = np.nonzero(green[ys.min() : ys.max() + 1].max(0) > 0.03)[0]
    return int(ys.min()), int(ys.max()) + 1, int(cols.min()), int(cols.max()) + 1


def write_markup(cards):
    rows = [
        f'      <div class="orbit" id="{c["id"]}-orbit" data-r="{c["r"]}">'
        f'<div class="card" id="{c["id"]}" style="left:{c["x"]}px;top:{c["y"]}px;'
        f'width:{c["w"]}px;height:{c["h"]}px;transform-origin:{c["ox"]}px {c["oy"]}px">'
        f'<img class="graphite" id="{c["id"]}-graphite" src="assets/cards/{c["id"]}-graphite.webp" alt="" />'
        f'<img class="glass" id="{c["id"]}-glass" src="assets/cards/{c["id"]}-glass.webp" alt="" />'
        "</div></div>"
        for c in sorted(cards, key=lambda c: c["r"])
    ]
    html = SCENE.read_text()
    block = "<!-- cards:start -->\n" + "\n".join(rows) + "\n      <!-- cards:end -->"
    html, count = re.subn(r"<!-- cards:start -->.*?<!-- cards:end -->", lambda _: block, html, flags=re.S)
    assert count == 1, "compositions/seal.html lost its cards:start / cards:end markers"
    SCENE.write_text(html)


if __name__ == "__main__":
    main(sys.argv[1])
