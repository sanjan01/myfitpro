import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import json
import sys
import unittest
from unittest.mock import patch, MagicMock

import form_analysis as fa


class TestParseResponse(unittest.TestCase):
    def test_parses_good_form(self):
        text = "RATING: Good Form\n\nYour squat depth looks solid and your back stays neutral throughout."
        rating, feedback = fa._parse_response(text)
        self.assertEqual(rating, "Good Form")
        self.assertIn("squat depth", feedback)

    def test_parses_needs_work(self):
        text = "RATING: Needs Work\n\nKnees are caving in on the descent."
        rating, feedback = fa._parse_response(text)
        self.assertEqual(rating, "Needs Work")

    def test_invalid_rating_falls_back_to_unclear(self):
        text = "RATING: Excellent\n\nSome feedback."
        rating, feedback = fa._parse_response(text)
        self.assertEqual(rating, "Unclear")

    def test_missing_rating_line_falls_back_to_unclear(self):
        text = "This video doesn't clearly show the exercise."
        rating, feedback = fa._parse_response(text)
        self.assertEqual(rating, "Unclear")
        self.assertEqual(feedback, text.strip())

    def test_case_insensitive_rating(self):
        text = "rating: Minor Issues\n\nSlight forward lean."
        rating, feedback = fa._parse_response(text)
        self.assertEqual(rating, "Minor Issues")


class TestMimeGuessing(unittest.TestCase):
    def test_mp4(self):
        self.assertEqual(fa._guess_mime("clip.mp4"), "video/mp4")

    def test_mov(self):
        self.assertEqual(fa._guess_mime("clip.MOV"), "video/mov")

    def test_png_default_photo(self):
        self.assertEqual(fa._guess_mime("photo.png"), "image/png")

    def test_jpg_fallback(self):
        self.assertEqual(fa._guess_mime("photo.jpg"), "image/jpeg")


class TestVideoSizeCap(unittest.TestCase):
    def test_raises_on_oversized_video(self):
        big = b"0" * (fa.MAX_VIDEO_BYTES + 1)
        with self.assertRaises(ValueError):
            fa.analyze_form_video(big, "clip.mp4", "Squat", "fake-key")

    @patch("form_analysis._call_gemini_vision", return_value=("Good Form", "Nice depth."))
    def test_accepts_video_under_cap(self, mock_call):
        small = b"0" * 1000
        rating, feedback = fa.analyze_form_video(small, "clip.mp4", "Squat", "fake-key")
        self.assertEqual(rating, "Good Form")
        mock_call.assert_called_once()


class TestGeminiRetry(unittest.TestCase):
    @patch("time.sleep", return_value=None)
    @patch("urllib.request.urlopen")
    def test_retries_then_succeeds(self, mock_urlopen, mock_sleep):
        good_response = MagicMock()
        good_response.read.return_value = json.dumps(
            {"candidates": [{"content": {"parts": [{"text": "RATING: Good Form\n\nLooks great."}]}}]}
        ).encode()
        good_response.__enter__ = lambda s: good_response
        good_response.__exit__ = lambda s, *a: False

        mock_urlopen.side_effect = [Exception("503"), good_response]
        rating, feedback = fa.analyze_form_photo(b"fakebytes", "photo.jpg", "Deadlift", "fake-key")
        self.assertEqual(rating, "Good Form")
        self.assertEqual(mock_urlopen.call_count, 2)

    @patch("time.sleep", return_value=None)
    @patch("urllib.request.urlopen")
    def test_raises_after_exhausting_retries(self, mock_urlopen, mock_sleep):
        mock_urlopen.side_effect = Exception("still overloaded")
        with self.assertRaises(Exception):
            fa.analyze_form_photo(b"fakebytes", "photo.jpg", "Deadlift", "fake-key")
        self.assertEqual(mock_urlopen.call_count, 4)

    @patch("urllib.request.urlopen")
    def test_prompt_includes_exercise_name(self, mock_urlopen):
        good_response = MagicMock()
        good_response.read.return_value = json.dumps(
            {"candidates": [{"content": {"parts": [{"text": "RATING: Good Form\n\nSolid."}]}}]}
        ).encode()
        good_response.__enter__ = lambda s: good_response
        good_response.__exit__ = lambda s, *a: False
        mock_urlopen.return_value = good_response

        fa.analyze_form_photo(b"fakebytes", "photo.jpg", "Bulgarian Split Squat", "fake-key")
        sent_req = mock_urlopen.call_args[0][0]
        sent_payload = json.loads(sent_req.data.decode())
        prompt_text = sent_payload["contents"][0]["parts"][0]["text"]
        self.assertIn("Bulgarian Split Squat", prompt_text)


if __name__ == "__main__":
    unittest.main()
