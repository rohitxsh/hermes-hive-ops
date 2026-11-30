---
name: studio-recipes
description: "How the studio makes consistent short videos: character sheets, storyboards, shot planning as first frame + last frame + motion, choosing reference images, picking the best candidate, the faceless-explainer pipeline, captions and the final quality check. Use for any idea or episode before generating."
---

# Studio recipes

Adapted from HKUDS/ViMax (character and storyboard method, MIT), harry0703/MoneyPrinterTurbo (explainer pipeline, MIT) and common short-form delivery specs. Commands are `studioctl` (see `studioctl` with no arguments) and `genmedia` (fal; see the genmedia skill). Prices change: check `genmedia pricing <model>` before a new model.

## 1. A new character (library item)
1. Write the card (`studioctl library new characters/<slug>`):
   - Static features: face, age, build, skin, hair. Concrete and visual ("large brown eyes, short black bob, small scar over left eyebrow"), never abstract ("pretty", "cool"). Make characters in the same idea look clearly different from each other.
   - Default outfit and props: clothing with colours, accessories, items carried. These may change per episode; changes go in the idea's `continuity.md`.
   - No personality or relationships in the visual fields; they go under "Personality and voice".
2. Reference images, all full body on a plain white background, no text:
   - front view first, from the card;
   - side view and back view generated FROM the front image (image edit with the front as reference), so the face and outfit match;
   - 2-4 expression close-ups (neutral, happy, angry, surprised) from the front image.
   Save them in the version's `refs/` as `front.png`, `side.png`, `back.png`, `expr-<name>.png`. A person picks the set before the card is used.
3. Voice: pick or design a voice once, put its id on the card, and reuse it in every episode.

## 2. Storyboard (one scene at a time)
Number the shots. For each shot write the shot size and angle, who is in it, and where everything sits in the frame ("<Maya> on the left third, facing right; window behind her"). Rules:
- The first shot establishes the place with the widest shot.
- Every shot has a purpose: setting, relationship, reaction or key action. Close-ups for emotion, wide shots for context.
- Reuse a camera position when the size, angle and focus are similar; add a new one only when they differ.
- Name characters in angle brackets in visual text (<Maya>), say which way each faces, and which body part a close-up shows.
- At most one dialogue line per character per shot.
- Keep the whole video short: Shorts and Reels hook in the first 2 seconds, one idea per video.

## 3. Shot = first frame + last frame + motion
For each shot write three parts:
- First frame: a still snapshot (no "about to"); composition, poses, lighting.
- Last frame: the still after all movement; consistent with the first frame and the motion.
- Motion: camera move (static, push-in, pan, track, tilt...) separate from what moves inside the frame. Refer to characters by visible traits as well as name ("<Maya> (short black bob, yellow raincoat) walks to the door").
Then: generate the first frame as an image using the reference images (and the last frame when the model takes an end image), and animate it with image-to-video. Large changes inside one shot (wide to close-up, a new character turning to camera) drift more: split them into two shots.

## 4. Choosing reference images for a shot
- Use at most the model's limit (often 4-8). One view per character: front, side or back, whichever matches how they face in this shot.
- Prefer the pinned library refs (`studioctl prompt <idea> characters/<slug>`), then the most recent good frames of the same camera position.
- Drop refs that repeat the same information (two front views of the same face).
- Name the same version of an outfit the shot needs; if the episode changed it, use the episode's frame, not the library default.

## 5. Picking the best candidate
For key shots generate 2-3 candidates and pick one by, in order:
1. character match with the refs: gender, age, face, body shape, hairstyle, outfit;
2. positions match the storyboard (who is left or right, which way they face);
3. the shot's key action and objects are all there;
4. no borders, text artifacts or warped hands and faces.
If none is good enough, regenerate with a sharper prompt; say what was wrong. Record the chosen one and why in `manifest.json`.

## 6. Faceless explainer pipeline
1. Script: plain paragraphs, no markdown or stage directions, one claim per sentence, sources for every fact in the episode folder.
2. Visual terms: for each sentence a short English search phrase (2-4 words) describing what to show, in script order, as a JSON list.
3. B-roll per term: stock footage (vertical, if a stock API key is configured) or generated stills/clips (image_generate + a cheap image-to-video model). 3-6 s per clip.
4. Voice: text_to_speech with the idea's voice.
5. Captions: word timings from a speech-to-text (fal or ElevenLabs JSON, or `studioctl captions --audio voice.wav --out captions.srt`), 2-3 words per line.
6. Manifest with `"length": "voice"` so the voiceover sets the length and clips loop; music under it.
7. `studioctl render`, then `studioctl qc`.

## 7. Before anyone reviews
- `studioctl frames <clip>` for every generated clip and compare with the refs and `continuity.md`.
- `studioctl qc media/<idea>/<episode>/final.mp4` must say ok (1080x1920 h264, aac, about -14 LUFS, true peak under -1 dBTP, 3 s to 3 min, fast-start). Fix and re-render if not.
