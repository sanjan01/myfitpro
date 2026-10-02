import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import base64
import io
import json
import sys
import unittest
import urllib.error
from unittest.mock import patch, MagicMock

import pandas as pd

import coach_chat as cc

TODAY = pd.Timestamp("2026-10-01")


def ok_response(*texts):
    r = MagicMock()
    r.read.return_value = json.dumps({"candidates": [{"content": {"parts": [{"text": t} for t in texts]}}]}).encode()
    r.__enter__ = lambda s: r
    r.__exit__ = lambda s, *a: False
    return r


def http_error(code):
    return urllib.error.HTTPError("u", code, "err", {}, io.BytesIO(b"{}"))


class Context(unittest.TestCase):
    def full(self):
        workouts = pd.DataFrame({"Date": ["2026-09-20", "2026-09-28", "2026-09-30"],
                                 "Exercise": ["Squat", "Bench Press", "Deadlift"],
                                 "Duration": [40, 45, 50], "CaloriesBurned": [300, 320, 400]})
        weights = pd.DataFrame({"Date": ["2026-09-01", "2026-09-30"], "Weight": [82.0, 80.4]})
        twin = {"physiq_score": 63.4, "sub_scores": {"consistency": 70.0, "body": 55.0, "recovery": None, "nutrition": 60.0}}
        fc = {"ok": True, "slope_per_week": -0.42, "end": {"Date": pd.Timestamp("2026-11-26"), "Mean": 77.1, "Low": 76.0, "High": 78.2}}
        forms = pd.DataFrame({"Date": ["2026-09-29"], "Exercise": ["Squat"], "Type": ["video"],
                              "Rating": ["Minor Issues"], "Feedback": ["knees"]})
        return cc.build_user_context(
            {"goal": "Lose Fat", "fitness_level": "Intermediate", "age": 21, "gender": "Male"},
            {"target_weight": 75, "weekly_workout_goal": 4, "daily_calories_goal": 2200, "daily_sleep_goal": 8, "height_cm": 175},
            workouts, weights, 2, twin, fc, {"FocusArea": "nutrition"}, forms, today=TODAY)

    def test_full_context_has_every_real_fact(self):
        t = "\n".join(self.full())
        for expected in ["goal: Lose Fat", "Intermediate", "target weight 75 kg", "4 workouts/week",
                         "2200 kcal/day", "3 logged in total", "2 workout day(s) in the last 7 days",
                         "current streak 2", "Deadlift on 30 Sep", "Latest logged weight: 80.4 kg",
                         "-0.42 kg/week", "77.1 kg by 26 Nov", "76.0-78.2", "Physiq Score: 63/100",
                         "recovery" , "focus area: nutrition", "Squat - Minor Issues"]:
            if expected == "recovery":
                self.assertNotIn("recovery", t)  # None sub-score is omitted, not shown as 0
                continue
            self.assertIn(expected, t)

    def test_empty_user_gets_no_invented_lines(self):
        self.assertEqual(cc.build_user_context({}, {}, pd.DataFrame(), pd.DataFrame(), None, None,
                                               {"ok": False}, None, pd.DataFrame()), [])
        s = cc.system_instruction("Sanjan", [], "2026-10-01")
        self.assertIn("(no data logged yet)", s)

    def test_system_instruction(self):
        s = cc.system_instruction("Sanjan", self.full(), "2026-10-01")
        self.assertIn(cc.OFF_TOPIC_REPLY, s)
        self.assertIn("talking with Sanjan", s)
        self.assertIn("- Latest logged weight", s)
        self.assertIn("YOU SAID:", s)
        self.assertIn("RANGES", s)


class History(unittest.TestCase):
    def test_roles_images_and_voice_notes(self):
        msgs = [
            {"role": "assistant", "text": "Hi!"},                       # dropped: must start with user
            {"role": "user", "text": "what is this?", "images": [b"x"]},
            {"role": "assistant", "text": "That's a lat pulldown."},
            {"role": "user", "text": "how many sets", "voice": True},
            {"role": "assistant", "text": "3-4 sets."},
        ]
        c = cc.history_to_contents(msgs)
        self.assertEqual([x["role"] for x in c], ["user", "model", "user", "model"])
        self.assertEqual(c[0]["parts"][0]["text"], "[attached 1 photo(s)] what is this?")
        self.assertIn("[spoke this by voice]", c[2]["parts"][0]["text"])
        self.assertTrue(all("inline_data" not in p for x in c for p in x["parts"]))  # photos not re-sent

    def test_trims_to_recent_turns(self):
        msgs = [{"role": "user" if i % 2 == 0 else "assistant", "text": str(i)} for i in range(30)]
        c = cc.history_to_contents(msgs, max_turns=10)
        self.assertLessEqual(len(c), 10)
        self.assertEqual(c[0]["role"], "user")
        self.assertEqual(c[-1]["parts"][0]["text"], "29")


class Parts(unittest.TestCase):
    def test_text_image_audio(self):
        p = cc.new_turn_parts("hi", [(b"img", "image/jpeg")], b"wav", "audio/wav")
        self.assertEqual(p[0], {"text": "hi"})
        self.assertEqual(p[1]["inline_data"], {"mime_type": "image/jpeg", "data": base64.b64encode(b"img").decode()})
        self.assertEqual(p[2]["inline_data"]["mime_type"], "audio/wav")

    def test_audio_only_adds_voice_instruction(self):
        p = cc.new_turn_parts(None, None, b"wav")
        self.assertIn("VOICE instruction", p[-1]["text"])

    def test_nothing_raises(self):
        with self.assertRaises(ValueError):
            cc.new_turn_parts("", [], None)


class Gemini(unittest.TestCase):
    @patch("urllib.request.urlopen")
    def test_payload_shape_and_reply(self, uo):
        uo.return_value = ok_response("Part one. ", "Part two.")
        out = cc.chat_reply([{"role": "user", "parts": [{"text": "a"}]}, {"role": "model", "parts": [{"text": "b"}]}],
                            [{"text": "c"}], "SYSTEM", "k")
        self.assertEqual(out, "Part one. Part two.")
        body = json.loads(uo.call_args[0][0].data)
        self.assertEqual(body["system_instruction"]["parts"][0]["text"], "SYSTEM")
        self.assertEqual([c["role"] for c in body["contents"]], ["user", "model", "user"])
        self.assertEqual(uo.call_args[0][0].get_header("X-goog-api-key"), "k")

    @patch("time.sleep", return_value=None)
    @patch("urllib.request.urlopen")
    def test_retries_503_then_succeeds(self, uo, _):
        uo.side_effect = [http_error(503), ok_response("ok")]
        self.assertEqual(cc.chat_reply([], [{"text": "x"}], "S", "k"), "ok")
        self.assertEqual(uo.call_count, 2)

    @patch("time.sleep", return_value=None)
    @patch("urllib.request.urlopen")
    def test_429_is_friendly_and_not_retried(self, uo, _):
        uo.side_effect = [http_error(429)]
        with self.assertRaises(cc.QuotaError):
            cc.chat_reply([], [{"text": "x"}], "S", "k")
        self.assertEqual(uo.call_count, 1)  # retrying would only burn more quota

    @patch("time.sleep", return_value=None)
    @patch("urllib.request.urlopen")
    def test_400_not_retried(self, uo, _):
        uo.side_effect = [http_error(400)]
        with self.assertRaises(urllib.error.HTTPError):
            cc.chat_reply([], [{"text": "x"}], "S", "k")
        self.assertEqual(uo.call_count, 1)

    @patch("urllib.request.urlopen")
    def test_blocked_or_empty_reply(self, uo):
        r = MagicMock()
        r.read.return_value = json.dumps({"candidates": [{"finishReason": "SAFETY"}]}).encode()
        r.__enter__ = lambda s: r
        r.__exit__ = lambda s, *a: False
        uo.return_value = r
        with self.assertRaisesRegex(ValueError, "SAFETY"):
            cc.chat_reply([], [{"text": "x"}], "S", "k")


class Voice(unittest.TestCase):
    def test_parse_basic(self):
        t, a = cc.parse_voice_reply("YOU SAID: how many push ups should I do\n\nStart with 3 sets of 10.")
        self.assertEqual(t, "how many push ups should I do")
        self.assertEqual(a, "Start with 3 sets of 10.")

    def test_parse_bold_and_quotes(self):
        t, a = cc.parse_voice_reply('**YOU SAID:** "best protein after gym?"\nEggs or paneer work well.')
        self.assertEqual(t, "best protein after gym?")
        self.assertEqual(a, "Eggs or paneer work well.")

    def test_parse_kannada(self):
        t, a = cc.parse_voice_reply("YOU SAID: ನಾನು ಎಷ್ಟು ನೀರು ಕುಡಿಯಬೇಕು?\n\nದಿನಕ್ಕೆ 2-3 ಲೀಟರ್.")
        self.assertEqual(t, "ನಾನು ಎಷ್ಟು ನೀರು ಕುಡಿಯಬೇಕು?")
        self.assertEqual(a, "ದಿನಕ್ಕೆ 2-3 ಲೀಟರ್.")

    def test_no_transcript_line(self):
        self.assertEqual(cc.parse_voice_reply("Just an answer."), (None, "Just an answer."))

    def test_languages(self):
        self.assertEqual(cc.speech_lang("ದಿನಕ್ಕೆ ನೀರು"), "kn-IN")
        self.assertEqual(cc.speech_lang("रोज़ पानी पियो"), "hi-IN")
        self.assertEqual(cc.speech_lang("தண்ணீர் குடி"), "ta-IN")
        self.assertEqual(cc.speech_lang("నీళ్ళు తాగండి"), "te-IN")
        self.assertEqual(cc.speech_lang("Drink water"), "en-IN")

    def test_markdown_stripped_for_speech(self):
        self.assertEqual(cc.plain_text_for_speech("**Do** this:\n- 3 sets\n- [link](http://x)"), "Do this: 3 sets link")


try:
    import playwright.sync_api  # noqa: F401
    HAVE_PLAYWRIGHT = True
except ImportError:
    HAVE_PLAYWRIGHT = False


@unittest.skipUnless(HAVE_PLAYWRIGHT, "playwright not installed (pip install playwright && playwright install chromium)")
class ReadAloudInRealBrowser(unittest.TestCase):
    def speak_in_chromium(self, reply):
        from playwright.sync_api import sync_playwright
        page_html = "<html><body>" + cc.read_aloud_html(reply) + "</body></html>"
        stub = """
          window.__spoken = []; window.__alerts = 0; window.alert = () => window.__alerts++;
          window.SpeechSynthesisUtterance = function(t){ this.text = t; };
          // speechSynthesis is a read-only getter in Chrome: plain assignment is silently ignored.
          Object.defineProperty(window, 'speechSynthesis', { configurable: true, value: {
            speaking:false, getVoices:()=>[{lang:'kn-IN'},{lang:'en-IN'}],
            speak(u){ window.__spoken.push({text:u.text, lang:u.lang, voice:u.voice && u.voice.lang}); },
            cancel(){} } });
        """
        import tempfile, os
        fd, path = tempfile.mkstemp(suffix=".html")
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(page_html)
        try:
            with sync_playwright() as p:
                b = p.chromium.launch()
                pg = b.new_page()
                pg.add_init_script(stub)       # runs on real navigations (not set_content)
                pg.goto("file://" + path)
                pg.click("#say")
                out = pg.evaluate("({spoken: window.__spoken, alerts: window.__alerts, "
                                  "buttons: document.querySelectorAll('button').length})")
                b.close()
        finally:
            os.remove(path)
        return out

    def test_tricky_text_is_spoken_exactly_and_cannot_inject(self):
        reply = 'Say "hi" — it\'s fine.\nNext line </script><script>alert(1)</script> done'
        out = self.speak_in_chromium(reply)
        self.assertEqual(out["alerts"], 0)           # injected script never ran
        self.assertEqual(out["buttons"], 1)
        self.assertEqual(len(out["spoken"]), 1)
        self.assertEqual(out["spoken"][0]["text"], cc.plain_text_for_speech(reply))
        self.assertEqual(out["spoken"][0]["lang"], "en-IN")

    def test_kannada_reply_picks_kannada_voice(self):
        out = self.speak_in_chromium("ದಿನಕ್ಕೆ **2-3 ಲೀಟರ್** ನೀರು ಕುಡಿಯಿರಿ.")
        self.assertEqual(out["spoken"][0]["lang"], "kn-IN")
        self.assertEqual(out["spoken"][0]["voice"], "kn-IN")


if __name__ == "__main__":
    unittest.main()
