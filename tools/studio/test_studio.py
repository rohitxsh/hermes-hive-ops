"""Self-tests for the studioctl CLI. Run: python3 -m unittest test_studio -v (ffmpeg tests skip without ffmpeg)."""
import fcntl
import importlib.machinery
import importlib.util
import json
import os
import shutil
import subprocess
import tempfile
import threading
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
LOADER = importlib.machinery.SourceFileLoader("studio_cli", str(HERE / "studioctl"))
SPEC = importlib.util.spec_from_loader(LOADER.name, LOADER)
studio = importlib.util.module_from_spec(SPEC)
LOADER.exec_module(studio)
FFMPEG = shutil.which("ffmpeg") and shutil.which("ffprobe")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        os.environ["STUDIO_ROOT"] = str(self.root)
        self.run_cli("init")

    def run_cli(self, *args):
        return studio.main(list(args))

    def fails(self, *args):
        with self.assertRaises(SystemExit) as e:
            self.run_cli(*args)
        self.assertTrue(str(e.exception.code).startswith("studioctl:"), e.exception.code)
        return str(e.exception.code)


class LibraryTests(Base):
    def test_new_and_bump(self):
        self.run_cli("library", "new", "characters/maya")
        v1 = self.root / "library/characters/maya/v1"
        self.assertTrue((v1 / "card.md").exists() and (v1 / "refs").is_dir())
        self.run_cli("library", "bump", "characters/maya", "darker coat")
        self.assertTrue((self.root / "library/characters/maya/v2/card.md").exists())
        self.assertTrue((v1 / "card.md").exists())
        self.assertIn("characters/maya v2: darker coat", (self.root / "library/CHANGES.md").read_text())
        self.assertEqual(studio.latest("characters", "maya"), 2)

    def test_bump_missing_item_errors(self):
        self.assertIn("no such", self.fails("library", "bump", "characters/nobody", "x"))
        self.assertFalse((self.root / "library/characters/nobody").exists())

    def test_bad_slug_rejected(self):
        for bad in ("characters/Bad Slug", "characters/../x", "characters/a/b", "props/maya"):
            self.fails("library", "new", bad)
        self.fails("idea", "new", "../escape")


class IdeaTests(Base):
    def setUp(self):
        super().setUp()
        self.run_cli("library", "new", "characters/maya")
        card = self.root / "library/characters/maya/v1/card.md"
        card.write_text(card.read_text().replace("<one paragraph>", "a woman in a red coat"))
        self.run_cli("library", "bump", "characters/maya", "blue coat")
        card2 = self.root / "library/characters/maya/v2/card.md"
        card2.write_text(card2.read_text().replace("red coat", "blue coat"))

    def test_pin_and_users(self):
        self.run_cli("idea", "new", "night-shift")
        self.run_cli("idea", "new", "chai-stories")
        self.run_cli("idea", "pin", "night-shift", "characters/maya", "1")
        self.run_cli("idea", "pin", "chai-stories", "characters/maya", "2")
        self.assertEqual(studio.pins("night-shift"), {"characters/maya": 1})
        self.assertEqual(studio.users("characters", "maya"), {"chai-stories": 2, "night-shift": 1})

    def test_pin_missing_version_refused(self):
        self.run_cli("idea", "new", "night-shift")
        self.fails("idea", "pin", "night-shift", "characters/maya", "9")
        self.fails("idea", "pin", "no-such-idea", "characters/maya", "1")

    def test_prompt_uses_pinned_version(self):
        self.run_cli("idea", "new", "night-shift")
        self.run_cli("idea", "pin", "night-shift", "characters/maya", "1")
        out = studio.prompt("night-shift", "characters", "maya")
        self.assertIn("red coat", out)
        self.assertNotIn("blue coat", out)
        self.assertIn("/v1/refs", out)
        self.fails("prompt", "night-shift", "characters/nobody")


class CaptionTests(Base):
    WORDS = [(0.0, 0.4, "Night"), (0.4, 0.8, "shift,"), (0.8, 1.2, "episode"), (1.3, 1.6, "one."),
             (3.0, 3.3, "Maya"), (3.3, 3.6, "wakes"), (3.6, 3.9, "up")]

    def test_srt_groups_short_lines(self):
        srt = studio.srt_from_words(self.WORDS, max_words=3)
        blocks = [b.split("\n") for b in srt.strip().split("\n\n")]
        self.assertEqual([b[2] for b in blocks], ["Night shift,", "episode one.", "Maya wakes up"])
        self.assertEqual(blocks[0][1], "00:00:00,000 --> 00:00:00,800")   # breaks after a comma
        self.assertEqual(blocks[2][1], "00:00:03,000 --> 00:00:03,900")   # a long pause starts a new line

    def test_captions_from_words_json(self):
        wj = self.root / "words.json"
        wj.write_text(json.dumps([{"start": s, "end": e, "word": w} for s, e, w in self.WORDS]))
        out = self.root / "out.srt"
        self.run_cli("captions", "--words-json", str(wj), "--out", str(out), "--max-words", "3")
        self.assertIn("Maya wakes up", out.read_text())
        self.fails("captions", "--words-json", str(self.root / "missing.json"), "--out", str(out))


@unittest.skipUnless(FFMPEG, "ffmpeg not installed")
class RenderTests(Base):
    def clip(self, name, size, secs=2):
        p = self.root / "media" / name
        p.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc=size={size}:rate=25:duration={secs}",
                        "-pix_fmt", "yuv420p", str(p)], check=True)
        return p

    def episode(self, clips, voice=True, captions=True):
        self.run_cli("idea", "new", "night-shift")
        ep = self.root / "ideas/night-shift/episodes/01-pilot"
        ep.mkdir(parents=True, exist_ok=True)
        man = {"clips": [str(c) for c in clips], "voice": None, "music": None, "captions": None}
        if voice:
            v = self.root / "media/voice.wav"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=4", str(v)], check=True)
            man["voice"] = str(v)
        if captions:
            s = ep / "captions.srt"
            s.write_text("1\n00:00:00,000 --> 00:00:02,000\nHello\n\n2\n00:00:02,000 --> 00:00:04,000\nWorld\n")
            man["captions"] = str(s)
        (ep / "manifest.json").write_text(json.dumps(man))

    def probe(self, path, entry):
        return subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", entry, "-of", "csv=p=0",
                               str(path)], capture_output=True, text=True, check=True).stdout.strip()

    def test_render_two_sizes(self):
        self.episode([self.clip("a.mp4", "640x360"), self.clip("b.mp4", "720x1280")])
        out = studio.render("night-shift", "01-pilot")
        self.assertEqual(self.probe(out, "stream=width,height"), "1080,1920")
        dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(out)],
                                   capture_output=True, text=True).stdout)
        self.assertAlmostEqual(dur, 4.0, delta=0.3)

    def test_render_voice_and_music(self):
        self.episode([self.clip("a.mp4", "720x1280", 3)], captions=False)
        man_p = self.root / "ideas/night-shift/episodes/01-pilot/manifest.json"
        man = json.loads(man_p.read_text())
        m = self.root / "media/music.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=220:duration=10", str(m)], check=True)
        man["music"] = str(m)
        man_p.write_text(json.dumps(man))
        out = studio.render("night-shift", "01-pilot")
        streams = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(out)],
                                 capture_output=True, text=True).stdout.split()
        self.assertEqual(sorted(streams), ["audio", "video"])
        dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(out)],
                                   capture_output=True, text=True).stdout)
        self.assertAlmostEqual(dur, 3.0, delta=0.3)          # the video's length, not the 10 s music

    def audio_len(self, path):
        return float(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=duration",
                                     "-of", "csv=p=0", str(path)], capture_output=True, text=True).stdout)

    def test_render_short_voice_keeps_music(self):
        self.episode([self.clip("a.mp4", "720x1280", 3)], voice=False, captions=False)
        man_p = self.root / "ideas/night-shift/episodes/01-pilot/manifest.json"
        man = json.loads(man_p.read_text())
        for key, secs in (("voice", 1), ("music", 10)):
            p = self.root / f"media/{key}.wav"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"sine=frequency=330:duration={secs}", str(p)],
                           check=True)
            man[key] = str(p)
        man_p.write_text(json.dumps(man))
        out = studio.render("night-shift", "01-pilot")
        self.assertAlmostEqual(self.audio_len(out), 3.0, delta=0.3)   # music runs under the whole video, not only the voice

    def test_render_passes_qc(self):                          # loudness-normalised, 1080x1920, aac, faststart
        self.episode([self.clip("a.mp4", "640x360", 4)], captions=False)
        out = studio.render("night-shift", "01-pilot")
        self.assertEqual(studio.qc(str(out)), [])
        self.run_cli("qc", str(out))

    def test_qc_flags_problems(self):
        problems = " | ".join(studio.qc(str(self.clip("small.mp4", "640x360", 2))))
        for want in ("1080x1920", "no audio", "shorter than"):
            self.assertIn(want, problems)
        self.assertIn("1080x1920", self.fails("qc", str(self.root / "media/small.mp4")))

    def test_render_length_follows_voice(self):               # clips loop to cover a longer voiceover
        self.episode([self.clip("a.mp4", "720x1280", 2)], captions=False)
        man_p = self.root / "ideas/night-shift/episodes/01-pilot/manifest.json"
        man = json.loads(man_p.read_text())
        v = self.root / "media/long-voice.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=300:duration=5", str(v)], check=True)
        man.update(voice=str(v), length="voice")
        man_p.write_text(json.dumps(man))
        out = studio.render("night-shift", "01-pilot")
        dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(out)],
                                   capture_output=True, text=True).stdout)
        self.assertAlmostEqual(dur, 5.0, delta=0.3)

    def test_render_failure_leaves_no_final(self):
        self.episode([self.clip("a.mp4", "640x360")], voice=False, captions=False)
        real = studio.ffmpeg

        def broken(args):
            Path(args[-1]).write_text("half a video")
            studio.die("ffmpeg failed: boom")
        studio.ffmpeg = broken
        try:
            self.fails("render", "night-shift", "01-pilot")
        finally:
            studio.ffmpeg = real
        out_dir = self.root / "media/night-shift/01-pilot"
        self.assertEqual([p.name for p in out_dir.iterdir() if p.suffix == ".mp4"], [])

    def test_captions_path_with_apostrophe(self):
        self.episode([self.clip("a.mp4", "640x360")], voice=False, captions=True)
        man_p = self.root / "ideas/night-shift/episodes/01-pilot/manifest.json"
        man = json.loads(man_p.read_text())
        odd = self.root / "media/it's, odd [v1].srt"
        shutil.copy(man["captions"], odd)
        man["captions"] = str(odd)
        man_p.write_text(json.dumps(man))
        self.assertTrue(studio.render("night-shift", "01-pilot").exists())

    def test_render_missing_clip_names_it(self):
        self.episode([self.clip("a.mp4", "640x360"), self.root / "media/missing.mp4"], voice=False, captions=False)
        self.assertIn("missing.mp4", self.fails("render", "night-shift", "01-pilot"))

    def test_frames_sheet(self):
        out = studio.frames(str(self.clip("a.mp4", "640x360")))
        self.assertTrue(Path(out).exists() and Path(out).stat().st_size > 0)

    def test_render_slots(self):
        self.episode([self.clip("a.mp4", "640x360")], voice=False, captions=False)
        held = []
        for i in range(studio.RENDER_SLOTS):
            f = open(self.root / "media" / f".render-slot-{i}.lock", "w")
            fcntl.flock(f, fcntl.LOCK_EX)
            held.append(f)
        started, done, real = threading.Event(), threading.Event(), studio.ffmpeg
        studio.ffmpeg = lambda args: (started.set(), real(args))         # records when encoding starts
        try:
            threading.Thread(target=lambda: (studio.render("night-shift", "01-pilot"), done.set()), daemon=True).start()
            self.assertFalse(started.wait(1.5), "ffmpeg started while every render slot was taken")
            fcntl.flock(held[0], fcntl.LOCK_UN)
            self.assertTrue(started.wait(10) and done.wait(60))
        finally:
            studio.ffmpeg = real
            for f in held:
                f.close()


if __name__ == "__main__":
    unittest.main()
