import unittest
from unittest.mock import patch, MagicMock

from src.models.telemetry import HandTelemetry
from src.ui.live_sensor_plot import LiveSensorPlot


class PlotTest(unittest.TestCase):
    def test_graph_uses_own_sensor_and_rolling_time_window(self):
        canvas = MagicMock()
        canvas.winfo_width.return_value = 320
        canvas.winfo_height.return_value = 125
        with patch("src.ui.live_sensor_plot.tk.Canvas", return_value=canvas):
            plot = LiveSensorPlot(None, 2, 10.0, 100, 4095)
        plot.add_sample(HandTelemetry(sensors=[10, 20, 30, 40], timestamp=80))
        plot.add_sample(HandTelemetry(sensors=[11, 21, 31, 41], timestamp=99))
        plot.add_sample(HandTelemetry(sensors=[12, 22, 32, 42], timestamp=99.5))
        plot.redraw(now=100)
        self.assertEqual(list(plot._points), [(99, 31), (99.5, 32)])
        self.assertTrue(any(call.kwargs.get("fill") == plot.COLORS[2]
                            for call in canvas.create_line.call_args_list))
        plot.redraw(now=111)
        self.assertEqual(list(plot._points), [])
        self.assertTrue(any(call.kwargs.get("text") == "Waiting for samples"
                            for call in canvas.create_text.call_args_list))
