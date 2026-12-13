#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""Compose the three-model SparkQwen cards from the 0.4.0 cards.

    make_cards.py BASE_DIR FONT.ttf OUT_DIR

BASE_DIR holds the 0.4.0 `banner.png` and `social-preview.png` (this
directory at commit a0d38a3). The frame, starfield, logo, title lettering,
tunnel and URL are kept as they are; the version, subtitle, metric columns
and supporting lines are painted out and the new text is set in Press Start 2P
(SIL OFL 1.1, not shipped here). Needs Pillow. The JPEG is a format export
of the social card.
"""
import random
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

WHITE, YELLOW, ORANGE = (255, 255, 255), (255, 232, 26), (255, 150, 40)
PURPLE, VIOLET, DIM = (190, 120, 255), (150, 90, 235), (170, 170, 190)
STAR_COLORS = [WHITE] * 5 + [YELLOW] * 3 + [(170, 100, 255), (90, 220, 255)]


class Card:
    def __init__(self, base, font_path):
        self.im = Image.open(base).convert("RGB")
        self.font_path = font_path
        self.draw = ImageDraw.Draw(self.im)
        self.cleared, self.inked = [], []

    def font(self, size):
        return ImageFont.truetype(self.font_path, size)

    def clear(self, box):
        """Paint a region black; `stars` refills it once the text is set."""
        self.draw.rectangle(box, fill=(0, 0, 0))
        self.cleared.append(box)

    def clear_warm(self, box, stars=None):
        """Paint out only a region's warm pixels (the old version and its
        orange glow), so the tunnel's dim blue haze beside it keeps no edge.
        `stars` is the part that gets new stars."""
        region = self.im.crop(box)
        r, _, b = region.split()
        ink = ImageChops.subtract(r, b).point(lambda v: 255 if v > 2 else 0)
        region.paste((0, 0, 0), mask=ink.filter(ImageFilter.MaxFilter(9)))
        self.im.paste(region, box[:2])
        self.draw = ImageDraw.Draw(self.im)
        if stars:
            self.cleared.append(stars)

    def stars(self, seed, pad=14):
        """Scatter stars over the cleared regions at the base card's density, clear of the text."""
        rng = random.Random(seed)
        for x0, y0, x1, y1 in self.cleared:
            if x1 - x0 < 40 or y1 - y0 < 40:
                continue
            for _ in range(max(1, (x1 - x0) * (y1 - y0) // 24000)):
                s = rng.choice([3, 3, 4, 5])
                x, y = rng.randrange(x0 + 6, x1 - s - 6), rng.randrange(y0 + 6, y1 - s - 6)
                if not any(a - pad < x < c + pad and b - pad < y < d + pad for a, b, c, d in self.inked):
                    self.draw.rectangle((x, y, x + s, y + s), fill=rng.choice(STAR_COLORS))

    def text(self, xy, parts, size, color, glow=None, gap=None):
        """Draw `parts` left to right from `xy`, a square dot between them."""
        font = self.font(size)
        gap = size if gap is None else gap
        width = sum(int(font.getlength(p)) for p in parts) + 2 * gap * (len(parts) - 1)
        self.draw.rectangle((xy[0] - 8, xy[1] - 8, xy[0] + width + 8, xy[1] + size + 8), fill=(0, 0, 0))
        layer = Image.new("RGB", self.im.size, (0, 0, 0))
        d = ImageDraw.Draw(layer)
        x, y = xy
        for i, part in enumerate(parts):
            if i:
                dot = max(3, size // 5)
                cy = y + size // 2
                d.rectangle((x + gap - dot // 2, cy - dot // 2, x + gap + dot - dot // 2, cy + dot - dot // 2), fill=color)
                x += 2 * gap
            d.text((x, y), part, font=font, fill=color)
            x += int(font.getlength(part))
        if glow:
            tint = Image.new("RGB", self.im.size, glow)
            mask = layer.convert("L").point(lambda v: 255 if v else 0)
            halo = Image.composite(tint, Image.new("RGB", self.im.size, (0, 0, 0)), mask)
            halo = halo.filter(ImageFilter.GaussianBlur(max(2, size // 5)))
            self.im = ImageChops.screen(self.im, halo)
        self.im = ImageChops.lighter(self.im, layer) if not glow else Image.composite(
            layer, self.im, layer.convert("L").point(lambda v: 255 if v else 0))
        self.draw = ImageDraw.Draw(self.im)
        self.inked.append((xy[0], y, x, y + size))
        return x

    def rule(self, x, y0, y1):
        self.draw.rectangle((x, y0, x + 2, y1), fill=(170, 60, 230))
        self.inked.append((x, y0, x + 2, y1))


def lanes(card, cols, y, sizes, ky):
    """Three lanes placed at explicit column x-starts (with rules between them)."""
    label_sz, name_sz, cmd_sz, detail_sz, detail_gap = sizes
    lane = [
        (["ONE SPARK", "TP=1"], "Qwen4-35B-A3B", "./start.sh --model qwen4",
         ["NVFP4+QTIP", "DSpark-16", "1M"]),
        (["TWO SPARKS", "TP=2"], "Qwen3.8-Flash-Next", "./start.sh --model flash-next",
         ["FP4-Local", "native MTP", "262K"]),
        (["ONE SPARK", "TP=1"], "Qwen3.8-27B", "./start.sh --model 27b",
         ["NVFP4-QAD", "DFlash2", "262K"]),
    ]
    rule_h = int(156 * ky)
    for idx, ((x, rule_x), (label, name, command, detail)) in enumerate(zip(cols, lane)):
        if rule_x is not None:
            card.rule(rule_x, y, y + rule_h)
        card.text((x, y), label, label_sz, PURPLE, gap=max(6, label_sz * 2 // 3))
        card.text((x, y + int(36 * ky)), [name], name_sz, YELLOW, glow=ORANGE)
        card.text((x, y + int(92 * ky)), [command], cmd_sz, WHITE)
        card.text((x, y + int(134 * ky)), detail, detail_sz, VIOLET, gap=detail_gap)


def banner(base, font, out):
    c = Card(base, font)
    c.clear_warm((1062, 60, 1540, 244), (1075, 70, 1480, 240))  # the version
    c.clear((75, 244, 1510, 520))         # subtitle and three model columns
    c.clear((150, 521, 1340, 700))        # supporting lines (icons stay)
    c.text((1100, 118), ["ONE REPO"], 30, ORANGE, glow=(255, 90, 30))
    c.text((1100, 168), ["THREE MODELS"], 30, YELLOW, glow=ORANGE)
    c.text((88, 258), ["Qwen4 & Qwen3.8 on DGX Spark", "switch with --model"], 23, WHITE)
    lanes(c, [(90, None), (498, 474), (1034, 1010)], 322, (16, 27, 15, 13, 9), 1.0)
    for y, parts in ((537, ["Qwen4-35B-A3B (TP=1): 203.1 code", "423.1 C8", "10,846 prefill"]),
                     (580, ["Flash-Next    (TP=2): 129.9 code", "310.0 C8", " 6,368 prefill"]),
                     (624, ["Qwen3.8-27B   (TP=1):  82.5 code", "157.9 C8", " 1,808 prefill"])):
        c.text((172, y), parts, 19, WHITE, gap=14)
    c.text((172, 668), ["0.9.3", "Atlas engine", "prefix cache", "tool guard", "SparkModelBench v2", "tok/s"], 14, DIM, gap=10)
    c.stars(1)
    c.im.save(out, optimize=True)


def social(base, font, out):
    c = Card(base, font)
    c.clear_warm((866, 130, 1215, 250), (880, 140, 1150, 285))  # the version,
    c.clear_warm((866, 250, 1185, 268))                         # stepped along
    c.clear_warm((866, 268, 1160, 292))                         # the tunnel's edge
    c.clear_warm((1185, 250, 1202, 260))
    c.clear_warm((1160, 268, 1174, 280))
    c.clear((70, 292, 1136, 585))         # subtitle and three model columns
    c.clear((150, 596, 1045, 815))        # supporting lines (icons stay)
    c.text((888, 180), ["ONE REPO"], 22, ORANGE, glow=(255, 90, 30))
    c.text((888, 218), ["THREE MODELS"], 22, YELLOW, glow=ORANGE)
    c.text((82, 308), ["Qwen4 & Qwen3.8 on DGX Spark", "switch with --model"], 19, WHITE)
    lanes(c, [(78, None), (378, 360), (776, 758)], 384, (12, 20, 11, 10, 7), 1.08)
    for y, parts in ((618, ["Qwen4-35B-A3B (TP=1): 203.1 code", "423.1 C8", "10,846 prefill"]),
                     (668, ["Flash-Next    (TP=2): 129.9 code", "310.0 C8", " 6,368 prefill"]),
                     (718, ["Qwen3.8-27B   (TP=1):  82.5 code", "157.9 C8", " 1,808 prefill"])):
        c.text((170, y), parts, 15, WHITE, gap=10)
    c.text((170, 770), ["0.9.3", "Atlas", "prefix cache", "tool guard", "SparkModelBench v2", "tok/s"], 12, DIM, gap=8)
    c.stars(2)
    c.im.save(out, optimize=True)
    c.im.save(Path(out).with_suffix(".jpg"), quality=90)


if __name__ == "__main__":
    base, font, out = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
    banner(base / "banner.png", font, out / "banner.png")
    social(base / "social-preview.png", font, out / "social-preview.png")
