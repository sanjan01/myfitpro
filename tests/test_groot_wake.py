"""Hands-free "Hey Groot": the browser listener (groot_listener/index.html) in
real Chromium with SpeechRecognition replaced by a scripted fake, plus the
Python helper that de-duplicates commands."""
import json, os, sys, time, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import groot_wake  # noqa: E402
try:
    from playwright.sync_api import sync_playwright
    HAVE_PLAYWRIGHT = True
except ImportError:
    HAVE_PLAYWRIGHT = False

HTML = os.path.join(ROOT, "groot_listener", "index.html")
FAKE_SR = """
window.__sent = []; window.__recs = [];
window.addEventListener('message', e => { if (e.data && e.data.type === 'streamlit:setComponentValue') window.__sent.push(e.data.value); });
class FakeSR { constructor(){ window.__recs.push(this); this.starts = 0; }
  start(){ this.starts++; if (window.__deny) { setTimeout(()=>{ this.onerror && this.onerror({error:'not-allowed'}); this.onend && this.onend(); }, 5); return; }
           setTimeout(()=>this.onstart && this.onstart(), 5); }
  abort(){ this.aborted = true; } stop(){} }
window.SpeechRecognition = FakeSR; window.webkitSpeechRecognition = FakeSR;
window.__say = (text, final) => { const r = window.__recs[window.__recs.length-1];
  const alt = [{transcript: text}]; alt.isFinal = final !== false; r.onresult({resultIndex: 0, results: [alt]}); };
window.__render = (args) => window.postMessage({type: 'streamlit:render', args}, '*');
"""


@unittest.skipUnless(HAVE_PLAYWRIGHT, "Playwright not installed")
class Listener(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch()

    @classmethod
    def tearDownClass(cls):
        cls.browser.close(); cls.pw.stop()

    def page(self, deny=False):
        pg = self.browser.new_page()
        pg.add_init_script(FAKE_SR + ("window.__deny = true;" if deny else ""))
        pg.goto("file://" + HTML)
        pg.evaluate("window.__render({lang: 'en-IN', active: true})")
        time.sleep(0.1)
        return pg

    def say(self, pg, text, final=True):
        pg.evaluate("([t, f]) => window.__say(t, f)", [text, final]); time.sleep(0.05)

    def sent(self, pg):
        time.sleep(0.05)
        return [v["text"] for v in pg.evaluate("window.__sent")]

    def test_wake_word_variants(self):
        pg = self.page()
        cases = {
            "Hey Groot, I drank two glasses of water": "I drank two glasses of water",
            "hey grout log my weight 72 kg": "log my weight 72 kg",
            "OK groot how is my week": "how is my week",
            "hey root open form check": "open form check",           # mis-heard, but after "hey"
            "Groot.": "",
        }
        for said, after in cases.items():
            w = pg.evaluate("t => window.__findWake(t)", said)
            self.assertIsNotNone(w, said); self.assertEqual(w["after"], after, said)
        for said in ["the root of the problem", "take the usual route home", "our group workout",
                     "I drank water", "great job"]:
            self.assertIsNone(pg.evaluate("t => window.__findWake(t)", said), said)
        self.assertEqual(pg.evaluate("t => window.__findWake(t).after", "ಹೇ ಗ್ರೂಟ್ ಎರಡು ಲೋಟ ನೀರು"), "ಎರಡು ಲೋಟ ನೀರು")
        self.assertEqual(pg.evaluate("t => window.__findWake(t).after", "हे ग्रूट आज का प्लान"), "आज का प्लान")

    def test_starts_listening_and_sends_command_in_one_breath(self):
        pg = self.page()
        self.assertEqual(pg.evaluate("window.__recs.length"), 1)
        rec = pg.evaluate("({lang: window.__recs[0].lang, c: window.__recs[0].continuous})")
        self.assertEqual(rec, {"lang": "en-IN", "c": True})
        self.assertIn("Listening", pg.inner_text("#msg"))
        self.say(pg, "so I was saying")                    # ordinary talk: ignored
        self.say(pg, "hey groot I drank two glasses", final=False)   # interim: not yet
        self.assertEqual(self.sent(pg), [])
        self.say(pg, "Hey Groot, I drank two glasses of water")
        self.assertEqual(self.sent(pg), ["I drank two glasses of water"])
        v = pg.evaluate("window.__sent[0]")
        self.assertEqual(v["lang"], "en-IN"); self.assertIsInstance(v["ts"], int)

    def test_wake_then_command(self):
        pg = self.page()
        self.say(pg, "Hey Groot")
        self.assertEqual(pg.evaluate("window.__state()"), "awake")
        self.assertIn("listening", pg.inner_text("#msg").lower())
        self.assertEqual(self.sent(pg), [])
        self.say(pg, "how many workouts this week")
        self.assertEqual(self.sent(pg), ["how many workouts this week"])
        self.assertEqual(pg.evaluate("window.__state()"), "listening")

    def test_two_commands_get_different_ids(self):
        pg = self.page()
        self.say(pg, "hey groot log 2 glasses of water"); time.sleep(0.01)
        self.say(pg, "hey groot log 2 glasses of water")
        ts = [v["ts"] for v in pg.evaluate("window.__sent")]
        self.assertEqual(len(ts), 2); self.assertNotEqual(ts[0], ts[1])

    def test_ignores_groots_own_voice(self):
        pg = self.page()
        pg.evaluate("""() => { const a = document.createElement('audio'); document.body.appendChild(a);
                      Object.defineProperty(a, 'paused', {get: () => window.__playing !== true});
                      window.__playing = true; }""")
        time.sleep(0.3)
        self.say(pg, "Hey Groot I logged your water")       # heard from the speakers
        self.assertEqual(self.sent(pg), [])
        pg.evaluate("window.__playing = false"); time.sleep(1.5)   # after the echo window
        self.say(pg, "hey groot log my sleep 7 hours")
        self.assertEqual(self.sent(pg), ["log my sleep 7 hours"])

    def test_restarts_after_browser_stops_it(self):
        pg = self.page()
        pg.evaluate("window.__recs[0].onend()"); time.sleep(1.8)   # ended right after starting: backs off 1.5 s
        self.assertGreaterEqual(pg.evaluate("window.__recs[0].starts"), 2)

    def test_language_change_and_turning_off(self):
        pg = self.page()
        pg.evaluate("window.__render({lang: 'kn-IN', active: true})"); time.sleep(0.1)
        self.assertEqual(pg.evaluate("window.__recs[window.__recs.length-1].lang"), "kn-IN")
        pg.evaluate("window.__render({lang: 'kn-IN', active: false})"); time.sleep(0.1)
        self.assertTrue(pg.evaluate("window.__recs[window.__recs.length-1].aborted"))
        self.assertIn("off", pg.inner_text("#msg"))

    def test_microphone_blocked_shows_start_button(self):
        pg = self.page(deny=True); time.sleep(0.3)
        self.assertIn("Microphone blocked", pg.inner_text("#msg"))
        self.assertTrue(pg.is_visible("#btn"))
        starts = pg.evaluate("window.__recs.length"); time.sleep(0.5)
        self.assertEqual(pg.evaluate("window.__recs.length"), starts)   # no retry loop

    def test_unsupported_browser_message(self):
        pg = self.browser.new_page()
        pg.add_init_script("delete window.webkitSpeechRecognition; window.SpeechRecognition = undefined; window.webkitSpeechRecognition = undefined;")
        pg.goto("file://" + HTML)
        pg.evaluate("window.postMessage({type:'streamlit:render', args:{lang:'en-IN', active:true}}, '*')"); time.sleep(0.1)
        self.assertIn("Chrome or Edge", pg.inner_text("#msg"))


class NewCommand(unittest.TestCase):
    def test_dedupes_and_cleans(self):
        nc = groot_wake.new_command
        self.assertEqual(nc({"text": " log 2 glasses ", "ts": 1}, None), "log 2 glasses")
        self.assertIsNone(nc({"text": "log", "ts": 1}, 1))                 # already handled
        for bad in [None, "x", 3, {"text": "hi"}, {"text": "  ", "ts": 2}]:
            self.assertIsNone(nc(bad, 1))
        self.assertEqual(len(nc({"text": "x" * 900, "ts": 3}, 1)), 500)

    def test_languages(self):
        self.assertEqual(set(groot_wake.WAKE_LANGS.values()), {"en-IN", "kn-IN", "hi-IN", "ta-IN", "te-IN"})


if __name__ == "__main__":
    unittest.main(verbosity=2)
