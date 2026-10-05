"""Read-aloud button in real Chromium, with speechSynthesis stubbed to mimic Edge/Chrome quirks."""
import os, tempfile, time, unittest
import sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import coach_chat as cc  # noqa: E402
try:
    from playwright.sync_api import sync_playwright
    HAVE_PLAYWRIGHT = True
except ImportError:
    HAVE_PLAYWRIGHT = False

STUB = """
window.__log = []; window.__mode = '%s';
window.SpeechSynthesisUtterance = function(t){ this.text = t; };
const voices = [{lang:'en-US', localService:false, name:'Online US'}, {lang:'en-IN', localService:false, name:'Neerja Online'},
                {lang:'en-IN', localService:true, name:'Heera'}, {lang:'kn-IN', localService:true, name:'Kn'}];
const S = { speaking:false, paused:%s, getVoices:()=>voices,
  cancel(){ window.__log.push('cancel'); this.speaking=false; },
  resume(){ window.__log.push('resume'); this.paused=false; },
  speak(u){ window.__log.push({text:u.text, voice:u.voice && u.voice.name, lang:u.lang});
    if (window.__mode==='stuck' || this.paused) { this.speaking=true; return; }   // queued, never starts
    if (window.__mode==='silent') { return; }                                    // nothing happens at all
    if (window.__mode==='error') { setTimeout(()=>u.onerror && u.onerror({error:'synthesis-failed'}),50); return; }
    this.speaking=true; setTimeout(()=>{ u.onstart&&u.onstart(); setTimeout(()=>{ this.speaking=false; u.onend&&u.onend(); },100); },20);
  } };
Object.defineProperty(window, 'speechSynthesis', {configurable:true, value:S});
"""

def run(text, mode="ok", paused="false", clicks=1, wait=0.6):
    fd, path = tempfile.mkstemp(suffix=".html")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write("<html><body>" + cc.read_aloud_html(text) + "</body></html>")
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page()
            pg.add_init_script(STUB % (mode, paused)); pg.goto("file://" + path)
            for _ in range(clicks):
                pg.click("#say"); time.sleep(0.1)
            time.sleep(wait)
            out = pg.evaluate("({log: window.__log, label: document.getElementById('say').textContent})")
            b.close(); return out
    finally:
        os.remove(path)

@unittest.skipUnless(HAVE_PLAYWRIGHT, "playwright not installed")
class Quirks(unittest.TestCase):
    def test_normal_prefers_local_exact_voice_and_resets_queue(self):
        o = run("Hello there.")
        self.assertEqual(o["log"][:2], ["cancel", "resume"])          # clears a stuck/paused queue first
        self.assertEqual(o["log"][2]["voice"], "Heera")               # local en-IN over online en-IN
        self.assertEqual(o["label"], "🔊 Read aloud")                 # finished -> label restored

    def test_paused_queue_still_speaks(self):
        o = run("Hello there.", paused="true")
        self.assertEqual(o["label"], "🔊 Read aloud")

    def test_long_text_is_chunked(self):
        txt = " ".join(f"This is sentence number {i} about your workout progress." for i in range(12))
        o = run(txt, wait=2.0)
        spoken = [e for e in o["log"] if isinstance(e, dict)]
        self.assertGreater(len(spoken), 2)
        self.assertTrue(all(len(e["text"]) <= 180 for e in spoken))
        self.assertEqual(" ".join(e["text"] for e in spoken).split(), txt.split())

    def test_silent_engine_reports_after_timeout(self):
        o = run("Hello there.", mode="silent", wait=4.6)
        self.assertIn("No sound", o["label"])

    def test_stuck_engine_reports_after_timeout(self):
        o = run("Hello there.", mode="stuck", wait=4.6)
        self.assertIn("No sound", o["label"])
        self.assertEqual(o["log"][-1], "cancel")

    def test_error_is_shown(self):
        o = run("Hello there.", mode="error")
        self.assertIn("synthesis-failed", o["label"])

    def test_second_click_stops(self):
        o = run("Hello there.", mode="stuck", clicks=2)
        self.assertEqual(o["label"], "🔊 Read aloud")
        self.assertEqual(o["log"][-1], "cancel")

    def test_kannada_voice(self):
        o = run("ದಿನಕ್ಕೆ ನೀರು ಕುಡಿಯಿರಿ.")
        self.assertEqual(o["log"][2]["voice"], "Kn")

if __name__ == "__main__":
    unittest.main(verbosity=2)
