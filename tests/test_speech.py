"""Server-side Read aloud: engine fallback, language/voice choice, limits."""
import os, sys, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import coach_chat as cc  # noqa: E402

MP3 = b"ID3" + b"\x00" * 1000


def failing(msg):
    def f(text, lang):
        raise OSError(msg)
    return f


class Speech(unittest.TestCase):
    def test_first_engine_used_when_it_works(self):
        seen = []
        audio, eng, errs = cc.synthesize_speech("**Hello** there", engines=[("a", lambda t, l: seen.append((t, l)) or MP3), ("b", failing("x"))])
        self.assertEqual((audio, eng, errs), (MP3, "a", []))
        self.assertEqual(seen, [("Hello there", "en-IN")])          # markdown stripped, Indian English

    def test_falls_back_and_reports(self):
        audio, eng, errs = cc.synthesize_speech("Hi", engines=[("edge-tts", failing("dns")), ("gTTS", lambda t, l: MP3)])
        self.assertEqual(eng, "gTTS"); self.assertIn("edge-tts: OSError: dns", errs[0])

    def test_all_fail(self):
        audio, eng, errs = cc.synthesize_speech("Hi", engines=[("a", failing("1")), ("b", lambda t, l: b"")])
        self.assertIsNone(audio); self.assertIsNone(eng)
        self.assertEqual(len(errs), 2); self.assertIn("empty audio", errs[1])

    def test_language_detection_per_script(self):
        for txt, lang in [("ನೀರು ಕುಡಿಯಿರಿ", "kn-IN"), ("पानी पियो", "hi-IN"), ("தண்ணீர்", "ta-IN"), ("నీళ్ళు", "te-IN")]:
            got = []
            cc.synthesize_speech(txt, engines=[("a", lambda t, l: got.append(l) or MP3)])
            self.assertEqual(got, [lang])
            self.assertIn(lang, cc.EDGE_VOICES); self.assertIn(lang, cc.GTTS_LANGS)

    def test_long_text_capped_and_empty_text(self):
        got = []
        cc.synthesize_speech("word " * 1000, engines=[("a", lambda t, l: got.append(t) or MP3)])
        self.assertLessEqual(len(got[0]), cc.MAX_SPEECH_CHARS)
        self.assertEqual(cc.synthesize_speech("   ", engines=[("a", lambda t, l: MP3)])[0], None)

    def test_default_engine_order(self):
        self.assertEqual([n for n, _ in cc.SPEECH_ENGINES], ["edge-tts", "gTTS"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
