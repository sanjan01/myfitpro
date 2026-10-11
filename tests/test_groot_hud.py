"""Groot's Dashboard panel (groot_hud/index.html) in real Chromium, with the
browser's speech recognition and audio replaced by scripted fakes, plus the
Python helpers behind it."""
import os, sys, time, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import groot, groot_hud  # noqa: E402
try:
    from playwright.sync_api import sync_playwright
    HAVE_PLAYWRIGHT = True
except ImportError:
    HAVE_PLAYWRIGHT = False

HTML = os.path.join(ROOT, "groot_hud", "index.html")
FAKES = """
window.__sent = []; window.__recs = []; window.__audios = []; window.__blockPlay = false;
window.addEventListener('message', e => { if (e.data && e.data.type === 'streamlit:setComponentValue') window.__sent.push(e.data.value); });
class FakeSR { constructor(){ window.__recs.push(this); this.starts = 0; this.aborts = 0; }
  start(){ this.starts++; this.on = true; if (window.__deny) { setTimeout(()=>{ this.onerror && this.onerror({error:'not-allowed'}); this.onend && this.onend(); }, 5); return; }
           setTimeout(()=>this.onstart && this.onstart(), 5); }
  abort(){ this.aborts++; this.on = false; } stop(){} }
window.SpeechRecognition = FakeSR; window.webkitSpeechRecognition = FakeSR;
window.__say = (text) => { const r = window.__recs[window.__recs.length-1]; const alt = [{transcript: text}]; alt.isFinal = true;
  r.onresult && r.onresult({resultIndex: 0, results: [alt]}); };
class FakeAudio { constructor(src){ this.src = src; this.paused = true; this.playbackRate = 1; window.__audios.push(this); }
  play(){ if (window.__blockPlay) return Promise.reject(new Error('NotAllowedError'));
          this.paused = false; setTimeout(()=>{ this.paused = true; this.onended && this.onended(); }, 250); return Promise.resolve(); }
  pause(){ this.paused = true; } }
window.Audio = FakeAudio;
window.__render = (args) => window.postMessage({type: 'streamlit:render', args}, '*');
"""


def reply(rid, text="Done. Two glasses of water logged.", **kw):
    r = {"id": rid, "user": "I drank two glasses of water", "text": text, "nav": None, "lang": "en-IN",
         "fresh": True, "silent": False, "deepen": False, "audio": "SUQz",
         "actions": [{"summary": "Water: +2 glasses (today)", "ok": True, "undoable": True, "undone": False}]}
    r.update(kw)
    return r


@unittest.skipUnless(HAVE_PLAYWRIGHT, "Playwright not installed")
class Panel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch()

    @classmethod
    def tearDownClass(cls):
        cls.browser.close(); cls.pw.stop()

    def page(self, deny=False, awake=True):
        ctx = self.browser.new_context()
        pg = ctx.new_page()
        pg.add_init_script(FAKES + ("window.__deny = true;" if deny else ""))
        pg.goto("file://" + HTML)
        pg.evaluate("a => window.__render(a)", {"today": 0.4, "reply": None, "awake": awake})
        time.sleep(0.15)
        return pg

    def sent(self, pg):
        return pg.evaluate("window.__sent")

    def say(self, pg, text):
        pg.evaluate("t => window.__say(t)", text); time.sleep(0.05)

    def render(self, pg, r, **kw):
        a = {"today": 0.5, "reply": r, "awake": True}; a.update(kw)
        pg.evaluate("a => window.__render(a)", a); time.sleep(0.1)

    def test_listens_all_the_time_without_wake_word(self):
        pg = self.page()
        rec = pg.evaluate("({n: __recs.length, c: __recs[0].continuous, lang: __recs[0].lang, on: __recs[0].on})")
        self.assertEqual(rec, {"n": 1, "c": True, "lang": "en-IN", "on": True})
        self.assertEqual(pg.inner_text("#mic").strip(), "Listening")
        self.say(pg, "I drank two glasses of water")
        s = self.sent(pg)
        self.assertEqual([(x["type"], x["text"], x["via"]) for x in s], [("say", "I drank two glasses of water", "always")])
        # nothing on screen changes while Groot works — no "thinking"
        self.assertEqual(pg.inner_text("#you"), ""); self.assertEqual(pg.inner_text("#say"), "Talk. I'm listening.")
        self.assertEqual(pg.inner_text("#note"), "")
        self.assertEqual(pg.evaluate("document.getElementById('hud').dataset.state"), "listening")
        self.assertNotIn("hink", pg.inner_text("body"))
        # and the microphone is paused so nothing else is sent meanwhile
        self.assertFalse(pg.evaluate("__recs[0].on"))
        self.say(pg, "another thing entirely")
        self.assertEqual(len(self.sent(pg)), 1)

    def test_short_noise_ignored_but_undo_works(self):
        pg = self.page()
        self.say(pg, "yeah")
        self.assertEqual(self.sent(pg), [])
        self.say(pg, "undo")
        self.assertEqual(self.sent(pg)[0]["text"], "undo")

    def test_hey_groot_is_optional_and_stripped(self):
        pg = self.page()
        self.say(pg, "Hey Groot, log my weight 72 kg")
        s = self.sent(pg)[0]
        self.assertEqual((s["text"], s["via"]), ("log my weight 72 kg", "wake"))

    def test_reply_is_spoken_then_listening_resumes(self):
        pg = self.page()
        self.say(pg, "I drank two glasses of water")
        self.render(pg, reply(1))
        self.assertIn("Done. Two glasses", pg.inner_text("#say"))
        self.assertIn("I drank two glasses of water", pg.inner_text("#you"))
        self.assertIn("Water: +2 glasses", pg.inner_text("#acts"))
        self.assertEqual(pg.evaluate("__audios.length"), 1)
        self.assertTrue(pg.evaluate("__audios[0].src.startsWith('data:audio/mpeg;base64,SUQz')"))
        self.assertEqual(pg.evaluate("window.__hud.state()"), "speaking")
        self.assertFalse(pg.evaluate("__recs[__recs.length-1].on"))        # never hears its own voice
        time.sleep(0.9)
        self.assertEqual(pg.evaluate("window.__hud.state()"), "listening")
        self.assertTrue(pg.evaluate("__recs[__recs.length-1].on"))
        # a follow-up answer right after Groot spoke counts even if it is one word
        self.say(pg, "yes")
        self.assertEqual(self.sent(pg)[-1]["text"], "yes")

    def test_same_reply_not_spoken_twice(self):
        pg = self.page()
        self.render(pg, reply(5)); time.sleep(0.6)
        self.render(pg, reply(5, fresh=False, audio=None))
        self.render(pg, reply(5))
        self.assertEqual(pg.evaluate("__audios.length"), 1)

    def test_undo_button_sends_undo(self):
        pg = self.page()
        self.render(pg, reply(7)); time.sleep(0.6)
        box = pg.evaluate("(() => { const r = document.querySelector('#acts button').getBoundingClientRect(); const e = document.elementFromPoint(r.x + r.width/2, r.y + r.height/2); return [r.x, r.y, r.width, e && e.outerHTML.slice(0,80), window.__hud.state()]; })()")
        pg.click("#acts button"); time.sleep(0.05)
        self.assertTrue(self.sent(pg), box)
        u = self.sent(pg)[-1]
        self.assertEqual((u["type"], u["reply"], u["i"]), ("undo", 7, 0))

    def test_background_talk_reply_changes_nothing(self):
        pg = self.page()
        self.render(pg, reply(1)); time.sleep(0.7)
        self.say(pg, "did you see the match yesterday")
        self.render(pg, {"id": 2, "user": None, "text": "", "nav": None, "lang": "en-IN", "fresh": True,
                         "silent": True, "deepen": False, "audio": None, "actions": []})
        self.assertIn("Done. Two glasses", pg.inner_text("#say"))       # still the last real answer
        self.assertEqual(pg.evaluate("__audios.length"), 1)
        self.assertEqual(pg.evaluate("window.__hud.state()"), "listening")
        self.assertTrue(pg.evaluate("__recs[__recs.length-1].on"))

    def test_asleep_after_sign_in_until_wake_word(self):
        pg = self.page(awake=False)
        self.assertEqual(pg.inner_text("#mic").strip(), "Asleep")
        self.assertEqual(pg.evaluate("document.getElementById('hud').dataset.state"), "asleep")
        self.assertTrue(pg.evaluate("__recs[0].on"))                 # the mic is on, but only for the wake word
        self.say(pg, "I drank two glasses of water")
        self.say(pg, "undo")
        self.assertEqual(self.sent(pg), [])                          # ignored while asleep
        self.assertEqual(pg.evaluate("__audios.length"), 0)
        self.say(pg, "Hey Groot")
        w = self.sent(pg)
        self.assertEqual([(x["type"], x["text"]) for x in w], [("wake", "")])
        self.assertTrue(pg.evaluate("window.__hud.awake()"))
        # the app answers with the greeting and confirms Groot is awake
        self.render(pg, reply(3, user=None, actions=[], text="Good evening, Demo. Today you've put in..."), awake=True)
        self.assertEqual(pg.evaluate("__audios.length"), 1)
        time.sleep(0.9)
        self.assertEqual(pg.inner_text("#mic").strip(), "Listening")
        self.say(pg, "I drank two glasses of water")                 # now no wake word is needed
        self.assertEqual(self.sent(pg)[-1]["type"], "say")

    def test_wake_word_with_command_in_one_breath(self):
        pg = self.page(awake=False)
        self.say(pg, "Hey Groot I drank two glasses of water")
        w = self.sent(pg)[-1]
        self.assertEqual((w["type"], w["text"]), ("wake", "I drank two glasses of water"))

    def test_go_to_sleep_by_voice_and_when_idle(self):
        pg = self.page()
        self.say(pg, "go to sleep")
        s = self.sent(pg)[-1]
        self.assertEqual((s["type"], s["auto"]), ("sleep", False))
        self.assertFalse(pg.evaluate("window.__hud.awake()"))
        self.render(pg, reply(11, user=None, actions=[], text="Fine. Wake me when you're serious."), awake=False)
        time.sleep(0.9)
        self.assertEqual(pg.inner_text("#mic").strip(), "Asleep")
        self.say(pg, "I drank water today")
        self.assertEqual(self.sent(pg)[-1]["type"], "sleep")       # nothing new sent
        # idle: dozes off on its own
        pg2 = self.page()
        pg2.evaluate("window.__hud.setIdle(300)"); time.sleep(1.6)
        s = self.sent(pg2)[-1]
        self.assertEqual((s["type"], s["auto"]), ("sleep", True))
        self.assertEqual(pg2.inner_text("#mic").strip(), "Asleep")

    def test_greets_on_open(self):
        pg = self.page(awake=False)
        self.assertEqual(self.sent(pg), [])                          # no greeting until woken
        self.say(pg, "ok groot")
        self.assertEqual(self.sent(pg)[-1]["type"], "wake")

    def test_opens_page_after_speaking(self):
        pg = self.page()
        self.render(pg, reply(4, nav="🎥 Form Check", text="Opening Form Check.", actions=[]))
        self.assertEqual([x["type"] for x in self.sent(pg)], [])
        time.sleep(0.6)
        n = self.sent(pg)[-1]
        self.assertEqual((n["type"], n["page"]), ("nav", "🎥 Form Check"))

    def test_autoplay_blocked_click_orb_to_hear(self):
        pg = self.page()
        pg.evaluate("window.__blockPlay = true")
        self.render(pg, reply(8))
        self.assertEqual(pg.evaluate("window.__hud.state()"), "tap")
        self.assertIn("Click the orb", pg.inner_text("#note"))
        pg.evaluate("window.__blockPlay = false")
        pg.click("#core"); time.sleep(0.05)
        self.assertEqual(pg.evaluate("window.__hud.state()"), "speaking")

    def test_fallback_voice_is_deepened(self):
        pg = self.page()
        self.render(pg, reply(9, deepen=True))
        a = pg.evaluate("({r: __audios[0].playbackRate, p: __audios[0].preservesPitch})")
        self.assertEqual(a, {"r": 0.82, "p": False})

    def test_mic_off_and_back_on(self):
        pg = self.page()
        pg.click("#mic"); time.sleep(0.05)
        self.assertEqual(pg.inner_text("#mic").strip(), "Mic off")
        self.assertFalse(pg.evaluate("__recs[__recs.length-1].on"))
        self.assertEqual(pg.evaluate("localStorage.getItem('groot_listen')"), "0")
        self.say(pg, "I drank water today")
        self.assertEqual(self.sent(pg), [])
        pg.click("#core"); time.sleep(0.1)                         # clicking the orb turns it back on
        self.assertEqual(pg.inner_text("#mic").strip(), "Listening")
        self.assertTrue(pg.evaluate("__recs[__recs.length-1].on"))

    def test_microphone_blocked_message(self):
        pg = self.page(deny=True); time.sleep(0.3)
        self.assertIn("Microphone is blocked", pg.inner_text("#note"))
        n = pg.evaluate("__recs[0].starts"); time.sleep(0.5)
        self.assertEqual(pg.evaluate("__recs[0].starts"), n)       # no retry loop

    def test_typing_works_too(self):
        pg = self.page()
        pg.fill("#q", "how is my week"); pg.press("#q", "Enter"); time.sleep(0.05)
        s = self.sent(pg)[-1]
        self.assertEqual((s["text"], s["via"]), ("how is my week", "type"))

    def test_language_choice(self):
        pg = self.page()
        pg.select_option("#lang", "kn-IN"); time.sleep(0.1)
        self.assertEqual(pg.evaluate("__recs[__recs.length-1].lang"), "kn-IN")
        self.say(pg, "ಎರಡು ಲೋಟ ನೀರು ಕುಡಿದೆ")
        self.assertEqual(self.sent(pg)[-1]["lang"], "kn-IN")

    def test_wake_word_heard_in_english_then_chosen_language(self):
        pg = self.page(awake=False)
        pg.select_option("#lang", "kn-IN"); time.sleep(0.1)
        self.assertEqual(pg.evaluate("__recs[__recs.length-1].lang"), "en-IN")   # asleep: English for "Hey Groot"
        self.say(pg, "hey groot")
        self.assertEqual(self.sent(pg)[-1]["lang"], "kn-IN")
        self.render(pg, reply(21, user=None, actions=[], text="ಶುಭ ಮಧ್ಯಾಹ್ನ"), awake=True); time.sleep(0.9)
        self.assertEqual(pg.evaluate("__recs[__recs.length-1].lang"), "kn-IN")   # awake: Kannada
        self.assertTrue(pg.evaluate("__recs[__recs.length-1].on"))
        self.say(pg, "ಹೋಗಿ ಮಲಗು ಅಲ್ಲ, ಎರಡು ಲೋಟ ನೀರು ಕುಡಿದೆ")
        self.assertEqual(self.sent(pg)[-1]["type"], "say")

    def test_switch_language_by_voice(self):
        pg = self.page()
        self.say(pg, "speak Kannada")
        s = self.sent(pg)[-1]
        self.assertEqual((s["type"], s["lang"]), ("say", "kn-IN"))
        self.assertEqual(s["text"], "From now on talk to me in Kannada.")
        self.assertEqual(pg.evaluate("window.__hud.lang()"), "kn-IN")
        self.assertEqual(pg.input_value("#lang"), "kn-IN")
        self.assertEqual(pg.evaluate("localStorage.getItem('groot_lang')"), "kn-IN")

    def test_kannada_wake_word_spelling(self):
        pg = self.page()
        self.assertEqual(pg.evaluate("t => window.__hud.findWake(t).after", "ಹೇ ಗ್ರೂಟ್ ನೀರು"), "ನೀರು")
        self.assertEqual(pg.evaluate("t => window.__hud.findWake(t).after", "హే గ్రూట్ నీళ్ళు"), "నీళ్ళు")

    def test_mis_heard_wake_words(self):
        pg = self.page()
        fw = lambda t: pg.evaluate("t => { const w = window.__hud.findWake(t); return w ? w.after : null; }", t)
        for said, after in [("hey grutt log water", "log water"), ("hey grow I slept 7 hours", "I slept 7 hours"),
                            ("hey good", ""), ("ok groot", ""), ("Hey, Groot!", ""), ("hey groat how am I doing", "how am I doing"),
                            ("grooot", ""), ("hey Groot's", "")]:
            self.assertEqual(fw(said), after, said)
        for said in ["the root of the problem", "a good workout", "great job today", "I grew up here", "our group",
                     "hey there", "grout the tiles"]:
            self.assertIsNone(fw(said), said)

    def test_shows_what_it_hears_and_explains_problems(self):
        pg = self.page(awake=False)
        self.say(pg, "hello there")
        self.assertIn("hello there", pg.inner_text("#heard"))      # proof the mic works, even while asleep
        self.assertEqual(self.sent(pg), [])
        pg.evaluate("__recs[__recs.length-1].onerror({error: 'network'})"); time.sleep(0.05)
        self.assertIn("speech service", pg.inner_text("#note"))

    def test_mic_that_never_starts_asks_for_a_click(self):
        ctx = self.browser.new_context(); pg = ctx.new_page()
        pg.add_init_script(FAKES + "FakeSR.prototype.start = function(){ this.starts = (this.starts||0) + 1; };")  # silent: never starts
        pg.goto("file://" + HTML)
        pg.evaluate("a => window.__render(a)", {"today": 0.4, "reply": None, "awake": False}); time.sleep(5.4)
        self.assertIn("Click Groot's eyes", pg.inner_text("#note"))
        pg.evaluate("window.SpeechRecognition.prototype.start = function(){ this.starts = (this.starts||0) + 1; this.on = true; setTimeout(() => this.onstart && this.onstart(), 5); }")
        pg.click("#core"); time.sleep(0.2)
        self.assertEqual(self.sent(pg)[-1]["type"], "wake")         # the click woke Groot
        self.assertNotIn("Click Groot's eyes", pg.inner_text("#note"))


class Helpers(unittest.TestCase):
    def test_new_event(self):
        ne = groot_hud.new_event
        self.assertEqual(ne({"type": "say", "text": " hi there ", "ts": 1, "via": "always"}, None)["text"], "hi there")
        self.assertIsNone(ne({"type": "say", "text": "x", "ts": 1}, 1))
        for bad in [None, {}, {"type": "rm -rf", "ts": 2}, {"type": "say", "text": " ", "ts": 2},
                    {"type": "undo", "ts": 2, "reply": 1, "i": "x"}, {"type": "nav", "ts": 2}]:
            self.assertIsNone(ne(bad, 1), bad)
        self.assertEqual(ne({"type": "undo", "ts": 3, "reply": 9, "i": "1"}, 1)["i"], 1)

    def test_voice_undo_phrases(self):
        self.assertIsNotNone(groot_hud.new_event({"type": "wake", "ts": 5}, 1))
        self.assertEqual(groot_hud.new_event({"type": "sleep", "ts": 6, "auto": 1}, 1)["auto"], True)
        for t in ["undo", "Undo that.", "cancel that", "remove the last one", "delete my last entry", "please undo it"]:
            self.assertTrue(groot_hud.is_voice_undo(t), t)
        for t in ["undo my whole week of workouts and start a new plan", "I want to cancel my gym membership", "remove sugar from my diet"]:
            self.assertFalse(groot_hud.is_voice_undo(t), t)

    def test_reply_never_leaks_undo_handles_and_audio_once(self):
        r = groot_hud.make_reply("hi", "Done.", [{"ok": True, "summary": "Water", "undo": {"table": "water", "id": 3}}],
                                 synthesize=lambda t: (b"ID3" * 100, "edge-tts", []))
        p = groot_hud.public_reply(r)
        self.assertNotIn("handle", p["actions"][0]); self.assertTrue(p["audio"]); self.assertFalse(p["deepen"])
        r["fresh"] = False
        self.assertIsNone(groot_hud.public_reply(r)["audio"])

    def test_undo_helpers(self):
        r = groot_hud.make_reply("x", "ok", [{"ok": True, "summary": "A", "undo": {"id": 1}},
                                             {"ok": True, "summary": "B", "undo": {"id": 2}}])
        done = []
        said, acts = groot_hud.undo_last(r, lambda h: done.append(h["id"]) or True)
        self.assertEqual(done, [2]); self.assertIn("B", said); self.assertTrue(acts[0]["undone"])
        said, _ = groot_hud.undo_action(r, 1, lambda h: True)
        self.assertIn("nothing to undo there", said)
        said, _ = groot_hud.undo_action(r, 0, lambda h: False)
        self.assertIn("Couldn't undo", said)
        self.assertTrue(groot_hud.undo_last(None, lambda h: True)[0].startswith("Nothing to undo right now"))

    def test_stats_today_share(self):
        s = groot_hud.hud_stats({"water_glasses_today": 4, "water_goal_glasses": 8, "last_sleep_hours": 8,
                                 "sleep_goal_hours": 8, "trained_today": True}, streak=3)
        self.assertAlmostEqual(s["today"], (0.5 + 1 + 1) / 3, places=3)

    def test_ignore_marker(self):
        self.assertTrue(groot.is_ignored("[ignore]")); self.assertTrue(groot.is_ignored(" [IGNORE]"))
        self.assertFalse(groot.is_ignored("[ignore]", [{"ok": True}])); self.assertFalse(groot.is_ignored("Done."))


class Languages(unittest.TestCase):
    def test_language_note(self):
        self.assertEqual(groot.language_note("en-IN"), "")
        self.assertIn("Kannada (ಕನ್ನಡ)", groot.language_note("kn-IN"))
        self.assertIn("own script", groot.language_note("te-IN"))
        self.assertEqual(groot.language_note("xx"), "")

    def test_localize(self):
        seen = {}
        def post(payload, key):
            seen["p"] = payload
            return {"candidates": [{"content": {"parts": [{"text": "ಎದ್ದಿದ್ದೀನಿ. ಮಾತಾಡು."}]}}]}
        self.assertEqual(groot.localize("I'm up. Talk.", "kn-IN", "k", post=post), "ಎದ್ದಿದ್ದೀನಿ. ಮಾತಾಡು.")
        self.assertIn("Kannada", seen["p"]["systemInstruction"]["parts"][0]["text"])
        self.assertEqual(groot.localize("I'm up.", "en-IN", "k", post=post), "I'm up.")
        def broken(payload, key):
            raise OSError("offline")
        self.assertEqual(groot.localize("I'm up.", "hi-IN", "k", post=broken), "I'm up.")   # falls back to English

    def test_fast_answers_with_fallback(self):
        import io, json, urllib.error
        sent, mode = [], {"reject": False}
        class R:
            def __init__(s, b): s.b = b
            def read(s): return s.b
            def __enter__(s): return s
            def __exit__(s, *a): pass
        def fake(req, timeout=60):
            body = json.loads(req.data); sent.append("generationConfig" in body)
            if mode["reject"] and "generationConfig" in body:
                raise urllib.error.HTTPError(req.full_url, 400, "bad", {}, io.BytesIO(b"{}"))
            return R(b'{"ok": 1}')
        real, groot.urllib.request.urlopen = groot.urllib.request.urlopen, fake
        try:
            groot._fast_ok = True
            groot._http_post({"contents": []}, "k")
            self.assertEqual(sent, [True])                     # thinking switched off for speed
            sent.clear(); mode["reject"] = True
            self.assertEqual(groot._http_post({"contents": []}, "k"), {"ok": 1})
            self.assertEqual(sent, [True, False])              # model refused it: retried without
            sent.clear(); groot._http_post({"contents": []}, "k")
            self.assertEqual(sent, [False])                    # and not tried again
        finally:
            groot.urllib.request.urlopen = real; groot._fast_ok = True

    def test_undo_tool_declared(self):
        names = [t["name"] for t in groot.TOOLS]
        self.assertIn("undo_last", names)
        self.assertIn("call undo_last", groot.SYSTEM_TEMPLATE)


class Briefing(unittest.TestCase):
    F = {"date": "2026-10-06", "trained_today": True, "workouts_today": ["Bench Press", "Squats"],
         "water_glasses_today": 4, "water_goal_glasses": 8, "calories_today": 1240, "last_sleep_date": "2026-10-05",
         "last_sleep_hours": 6.5, "physiq_score": 65, "physiq_change_7d": -5, "weekly_workout_goal": 4,
         "workouts_this_week": 2}

    def test_personality_has_limits(self):
        p = groot.SYSTEM_TEMPLATE
        self.assertIn("close friend", p)
        self.assertIn("Small talk is welcome", p)
        self.assertIn("never insult their body", p)
        self.assertIn("answer like a friend", groot.ALWAYS_ON_NOTE)      # small talk to Groot is answered, not ignored
        self.assertGreaterEqual(groot.HISTORY_TURNS, 16)                  # remembers the conversation

    def test_done_and_todo(self):
        b = groot.daily_briefing("Sanjan Suresh", self.F)
        self.assertIn("Sanjan!", b)
        self.assertIn("So far today you've done your workout (Bench Press and Squats), 4 of 8 glasses of water and 1,240 calories of food. Nice.", b)
        self.assertIn("Still left: 4 more glasses of water and log last night's sleep.", b)
        self.assertIn("Physiq Score's at 65, down 5 this week", b)
        self.assertTrue(b.rstrip().endswith("?"))                      # ends by asking something, like a friend

    def test_nothing_logged(self):
        b = groot.daily_briefing("Demo", {"date": "2026-10-06", "weekly_workout_goal": 4, "workouts_this_week": 1},
                                 {"title": "Train Shoulders today", "category": "Training"})
        self.assertIn("Nothing logged yet today, no worries, there's still time.", b)
        self.assertIn("Still left: train shoulders, 8 more glasses of water, log last night's sleep and log your meals.", b)

    def test_all_done(self):
        f = dict(self.F, water_glasses_today=8, last_sleep_date="2026-10-06", last_sleep_hours=7.5)
        self.assertIn("And that's everything for today. Proud of you, honestly.", groot.daily_briefing("Demo", f))


if __name__ == "__main__":
    unittest.main(verbosity=2)
