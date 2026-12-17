"""A Braille canvas: each terminal cell is a 2x4 grid of dots, each cell carries one truecolour.

Points add light: a cell's colour is the intensity-weighted mean of the points in it, its brightness the
strongest of them, so a dense cluster reads brighter than a lone point without anything being invented.
"""
from __future__ import annotations

import numpy as np

# Unicode Braille: dot (col, row) -> bit
_BITS = np.array([[0x01, 0x08], [0x02, 0x10], [0x04, 0x20], [0x40, 0x80]], dtype=np.uint8)


class Canvas:
    def __init__(self, cols: int, rows: int):
        self.cols, self.rows = max(1, cols), max(1, rows)
        self.w, self.h = self.cols * 2, self.rows * 4
        self.mask = np.zeros((self.rows, self.cols), dtype=np.uint8)
        self.col = np.zeros((self.rows, self.cols, 3), dtype=np.float32)
        self.wsum = np.zeros((self.rows, self.cols), dtype=np.float32)
        self.peak = np.zeros((self.rows, self.cols), dtype=np.float32)

    def clear(self) -> None:
        self.mask[:] = 0
        self.col[:] = 0
        self.wsum[:] = 0
        self.peak[:] = 0

    def points(self, x, y, rgb, intensity) -> None:
        """Plot dots at pixel coordinates x, y (arrays). rgb: (N,3) or (3,); intensity: (N,) or scalar 0..1."""
        x = np.asarray(x, dtype=np.float32)
        y = np.asarray(y, dtype=np.float32)
        n = x.shape[0]
        if n == 0:
            return
        xi = np.round(x).astype(np.int32)
        yi = np.round(y).astype(np.int32)
        inten = np.broadcast_to(np.asarray(intensity, dtype=np.float32), (n,))
        ok = (xi >= 0) & (xi < self.w) & (yi >= 0) & (yi < self.h) & (inten > 0.01)
        if not ok.any():
            return
        xi, yi, inten = xi[ok], yi[ok], inten[ok]
        rgb = np.asarray(rgb, dtype=np.float32)
        rgb = np.broadcast_to(rgb, (n, 3))[ok] if rgb.ndim == 2 else np.broadcast_to(rgb, (xi.shape[0], 3))
        cx, cy = xi >> 1, yi >> 2
        np.bitwise_or.at(self.mask, (cy, cx), _BITS[yi & 3, xi & 1])
        np.add.at(self.col, (cy, cx), rgb * inten[:, None])
        np.add.at(self.wsum, (cy, cx), inten)
        np.maximum.at(self.peak, (cy, cx), inten)

    def line(self, x0, y0, x1, y1, rgb, intensity, dash: int = 0) -> None:
        n = int(max(abs(x1 - x0), abs(y1 - y0))) + 1
        if n <= 1:
            return
        t = np.linspace(0.0, 1.0, n, dtype=np.float32)
        if dash:
            t = t[(np.arange(n) // dash) % 2 == 0]
        self.points(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, rgb, intensity)

    def cells(self, bg=(5, 4, 3)):
        """Yield (row, col, char, (r,g,b)) for every lit cell, colour already composited over bg."""
        lit = np.nonzero(self.mask)
        if lit[0].size == 0:
            return
        w = self.wsum[lit][:, None]
        mean = self.col[lit] / np.maximum(w, 1e-6)
        b = np.clip(self.peak[lit], 0.0, 1.0)[:, None]
        bgv = np.asarray(bg, dtype=np.float32)
        out = np.clip(bgv + (mean - bgv) * (0.18 + 0.82 * b), 0, 255).astype(np.int32)
        chars = self.mask[lit].astype(np.int32) + 0x2800
        for r, c, ch, rgb in zip(lit[0].tolist(), lit[1].tolist(), chars.tolist(), out.tolist()):
            yield r, c, chr(ch), (rgb[0], rgb[1], rgb[2])
