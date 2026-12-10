"""A lightweight Tkinter time-series plot (no extra dependencies)."""

from collections import deque
import time
import tkinter as tk

from src.models.telemetry import HandTelemetry


class LiveSensorPlot:
    COLORS = ("#2563eb", "#15803d", "#b45309", "#9333ea")

    def __init__(self, parent, index: int, window_s: float, max_points: int, adc_max: int):
        self._index = index
        self._window_s = window_s
        self._adc_max = adc_max
        self._points: deque[tuple[float, int]] = deque(maxlen=max_points)
        self.canvas = tk.Canvas(
            parent, width=320, height=125, background="white", highlightthickness=1,
            highlightbackground="#d0d5dd",
        )

    def add_sample(self, sample: HandTelemetry) -> None:
        if self._index < len(sample.sensors):
            self._points.append((sample.timestamp, sample.sensors[self._index]))

    def redraw(self, now: float | None = None) -> None:
        now = time.time() if now is None else now
        start = now - self._window_s
        while self._points and self._points[0][0] < start:
            self._points.popleft()
        c = self.canvas
        c.delete("all")
        width, height = c.winfo_width(), c.winfo_height()
        if width < 100 or height < 75:
            return

        left, right, top, bottom = 49, width - 12, 12, height - 23
        values = [v for _, v in self._points]
        low = min(0, min(values, default=0))
        high = max(self._adc_max, max(values, default=0), low + 1)
        for frac in (0, 0.5, 1):
            y = bottom - frac * (bottom - top)
            c.create_line(left, y, right, y, fill="#e2e8f0")
            c.create_text(left - 5, y, text=str(round(low + frac * (high - low))),
                          anchor="e", fill="#475569")
        for frac in (0, 0.5, 1):
            x = left + frac * (right - left)
            c.create_line(x, top, x, bottom, fill="#e2e8f0")
            c.create_text(x, bottom + 12, text=f"{(frac - 1) * self._window_s:g}s",
                          fill="#475569")
        c.create_line(left, top, left, bottom, right, bottom, fill="#94a3b8")

        coords = []
        prev = None
        color = self.COLORS[self._index % len(self.COLORS)]
        # Avoid drawing invented intermediate values across a long data gap.
        def draw_segment(points):
            if len(points) >= 4:
                c.create_line(*points, fill=color, width=2)
            elif len(points) == 2:
                x, y = points
                c.create_oval(x-2, y-2, x+2, y+2, fill=color, outline=color)

        for timestamp, value in self._points:
            if not start <= timestamp <= now:
                continue
            if prev is not None and timestamp - prev > 1:
                draw_segment(coords)
                coords = []
            x = left + (timestamp - start) / self._window_s * (right - left)
            y = bottom - (value - low) / (high - low) * (bottom - top)
            coords.extend((x, y))
            prev = timestamp
        draw_segment(coords)
        if not values:
            c.create_text((left + right) / 2, (top + bottom) / 2,
                          text="Waiting for samples", fill="#64748b")
