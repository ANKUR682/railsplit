"""UI integration tests for RailSplit Streamlit application using AppTest."""
from __future__ import annotations

import unittest
from pathlib import Path

from streamlit.testing.v1 import AppTest

APP_PATH = str(Path(__file__).resolve().parent.parent / "app.py")


class TestRailSplitApp(unittest.TestCase):
    """Verify UI controls, festival rush toggle, and Plotly map outputs."""

    def test_initial_load_and_controls(self) -> None:
        at = AppTest.from_file(APP_PATH, default_timeout=15).run()
        self.assertFalse(at.exception)
        self.assertGreaterEqual(len(at.metric), 4)
        self.assertGreaterEqual(len(at.html), 3)
        self.assertEqual(len(at.get("plotly_chart")), 1)
        self.assertEqual(len(at.dataframe), 0)

        # Change origin & destination
        at.selectbox(key="src_stn").select("KGP").run()
        self.assertFalse(at.exception)
        at.selectbox(key="dst_stn").select("NDLS").run()
        self.assertFalse(at.exception)
        self.assertEqual(at.session_state["src_stn"], "KGP")
        self.assertEqual(at.session_state["dst_stn"], "NDLS")

        # Toggle Festival Rush
        at.toggle(key="festival_rush").set_value(True).run()
        self.assertFalse(at.exception)
        self.assertTrue(at.session_state["festival_rush"])

        # Switch travel class to SL
        at.segmented_control(key="travel_class").set_value("SL").run()
        self.assertFalse(at.exception)
        self.assertEqual(at.session_state["travel_class"], "SL")


if __name__ == "__main__":
    unittest.main()
