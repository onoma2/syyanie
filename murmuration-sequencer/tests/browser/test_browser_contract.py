"""Zero-dependency static and contract checks for the browser simulator."""

from html.parser import HTMLParser
from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "web"


class DocumentParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = set()
        self.inputs = []
        self.scripts = []
        self.links = []
        self.buttons = []
        self.landmarks = set()

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if "id" in attributes:
            self.ids.add(attributes["id"])
        if tag == "input":
            self.inputs.append(attributes)
        elif tag == "script":
            self.scripts.append(attributes)
        elif tag == "link":
            self.links.append(attributes)
        elif tag == "button":
            self.buttons.append(attributes)
        if tag in {"header", "main", "footer"}:
            self.landmarks.add(tag)


class BrowserContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = (WEB / "index.html").read_text(encoding="utf-8")
        cls.app = (WEB / "app.js").read_text(encoding="utf-8")
        cls.worklet = (WEB / "dsp-worklet.js").read_text(encoding="utf-8")
        cls.styles = (WEB / "styles.css").read_text(encoding="utf-8")
        cls.document = DocumentParser()
        cls.document.feed(cls.html)

    def test_zero_build_entrypoint_and_local_assets_exist(self):
        self.assertTrue((WEB / "index.html").is_file())
        self.assertTrue((WEB / "app.js").is_file())
        self.assertTrue((WEB / "dsp-worklet.js").is_file())
        self.assertTrue((WEB / "styles.css").is_file())
        self.assertIn({"src": "./app.js", "type": "module"}, self.document.scripts)
        self.assertTrue(any(link.get("href") == "./styles.css" for link in self.document.links))
        combined = self.html + self.app + self.worklet + self.styles
        self.assertNotRegex(combined, r"https?://|node_modules|import\s+.+\s+from")

    def test_accessible_controls_and_landmarks(self):
        self.assertEqual(self.document.landmarks, {"header", "main", "footer"})
        required_ids = {
            "start-audio", "bypass", "mute", "audio-status", "source-error",
            "visualizer", "murmuration-controls", "phrygian-controls",
            "step-number", "step-interval",
        }
        self.assertTrue(required_ids.issubset(self.document.ids))
        self.assertIn('role="radiogroup"', self.html)
        self.assertIn('aria-live="polite"', self.html)
        self.assertIn('role="alert"', self.html)
        self.assertTrue(all(button.get("type") == "button" for button in self.document.buttons))
        self.assertTrue(all("aria-pressed" in button for button in self.document.buttons if button.get("id") in {"bypass", "mute"}))

    def test_all_required_sources_and_modes_are_present(self):
        source_values = {
            item.get("value") for item in self.document.inputs if item.get("name") == "source"
        }
        mode_values = {
            item.get("value") for item in self.document.inputs if item.get("name") == "mode"
        }
        self.assertEqual(source_values, {"sine", "noise", "microphone", "file"})
        self.assertEqual(mode_values, {"murmuration", "phrygian"})
        file_inputs = [item for item in self.document.inputs if item.get("type") == "file"]
        self.assertEqual(len(file_inputs), 1)
        self.assertEqual(file_inputs[0].get("accept"), "audio/*")
        self.assertIn("replace-file", self.document.ids)
        self.assertRegex(self.html, r'<audio[^>]+id="file-player"[^>]+loop')
        self.assertIn("getUserMedia", self.app)
        self.assertIn("createMediaElementSource", self.app)
        self.assertIn("ui.fileInput.value = \"\"", self.app)
        self.assertIn("ui.filePlayer.loop = true", self.app)
        self.assertIn("for (const channel of inputChannels)", self.worklet)
        self.assertIn("channel[frame]", self.worklet)
        self.assertNotIn("inputChannels[channel][frame]", self.worklet)

    def test_contract_control_ranges(self):
        controls = {item.get("id"): item for item in self.document.inputs if item.get("id")}
        expected = {
            "delayMs": ("5", "600"),
            "delaySpreadMs": ("0", "200"),
            "feedback": ("0", "0.92"),
            "shiftHz": ("0", "240"),
            "convergence": ("0", "1"),
            "motion": ("0", "1"),
            "bpm": ("30", "240"),
            "glide": ("0", "1"),
            "gate": ("0.05", "1"),
            "mix": ("0", "1"),
        }
        for control_id, (minimum, maximum) in expected.items():
            with self.subTest(control=control_id):
                self.assertEqual(controls[control_id].get("min"), minimum)
                self.assertEqual(controls[control_id].get("max"), maximum)
        consonances = {
            item.get("value") for item in self.document.inputs if item.get("name") == "consonance"
        }
        directions = {
            item.get("value") for item in self.document.inputs if item.get("name") == "direction"
        }
        self.assertEqual(consonances, {"0", "7", "12"})
        self.assertEqual(directions, {"forward", "reverse", "pingpong"})

    def test_phrygian_intervals_and_dual_read_heads(self):
        match = re.search(r"const PHRYGIAN\s*=\s*\[([^\]]+)\]", self.worklet)
        self.assertIsNotNone(match)
        intervals = [int(item.strip()) for item in match.group(1).split(",")]
        self.assertEqual(intervals, [0, 1, 3, 5, 7, 8, 10, 12])
        self.assertIn("dualHeadPitch", self.worklet)
        self.assertIn("(phase + 0.5) % 1", self.worklet)
        self.assertIn("2 ** (PHRYGIAN[stepIndex] / 12)", self.worklet)

    def test_murmuration_has_three_safe_feedback_voices(self):
        self.assertRegex(self.worklet, r"for\s*\(let voice = 0; voice < 3; voice\+\+\)")
        self.assertIn("frequencyShiftStyle", self.worklet)
        self.assertIn("singleSidebandShift", self.worklet)
        self.assertIn("hilbertCoefficients", self.worklet)
        self.assertIn("params.convergence", self.worklet)
        self.assertIn("filteredFeedback", self.worklet)
        self.assertIn("clamp(gain, 0, 0.92)", self.worklet)
        self.assertIn("Math.tanh", self.worklet)
        self.assertIn("Number.isFinite", self.worklet)

    def test_musical_clock_is_sample_frame_driven(self):
        self.assertIn("currentFrame", self.worklet)
        self.assertIn("sampleRate", self.worklet)
        self.assertIn("this.stepPhase +=", self.worklet)
        self.assertNotIn("requestAnimationFrame", self.worklet)
        self.assertNotRegex(self.worklet, r"\bset(?:Interval|Timeout)\b")
        self.assertIn("requestAnimationFrame(drawVisualization)", self.app)

    def test_bypass_mute_and_visualization_are_wired(self):
        self.assertIn('type: "bypass"', self.app)
        self.assertIn('type: "mute"', self.app)
        self.assertIn("this.bypass", self.worklet)
        self.assertIn("this.muted ? 0", self.worklet)
        self.assertIn("getByteTimeDomainData", self.app)
        self.assertIn("getByteFrequencyData", self.app)
        self.assertIn("type: \"step\"", self.worklet)


if __name__ == "__main__":
    unittest.main()
