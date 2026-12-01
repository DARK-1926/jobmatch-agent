# JobMatch landing film

## 1. Concept
- **Transformation:** a storm of ~1,000 paper job postings settles into **one page with a highlighted quote**.
  This is the product's actual promise: out of a lot of noise you get a few matches, each with evidence
  quoted word for word from the posting.
- **Hero asset:** paper postings plus a yellow highlighter stroke. The highlight stands for a grounded quote.
- **Visitor role:** causing. Scrolling calms the storm and sorts the paper.
- **Saturation check:** what everyone else will do is a dark dashboard with neon gradients, floating glass
  cards, a glowing AI orb and particles. We avoid all of it on purpose: warm daylight, real paper, ink, one
  highlighter colour.

## 2. Look (5 columns, all different from the earlier kit demos, which were dark + accent)
| Render style | Light | Palette | Type | Camera |
|---|---|---|---|---|
| miniature / tilt-shift photoreal paper | soft overcast window daylight | paper cream `#efe9dc` + ink navy `#1d2a44` + highlighter yellow `#f4e04d` | editorial serif display (Fraunces / Instrument Serif) + mono for scores | slow push-in, then top-down to eye level |

**Style line** (paste it unchanged into every prompt):
`tilt-shift miniature photography, real paper and ink, soft overcast window daylight, cream paper, navy ink, a single fluorescent yellow highlighter accent, shallow depth of field, fine film grain, calm and precise`

## 3. Shot list (3 chained 8 s clips, about 9 generations including retries)
| Shot | Length | Camera | From | To | Caption |
|---|---|---|---|---|---|
| 1 Storm | 8 s | slow dolly in | hundreds of paper postings swirling in a tall archive hall | papers start slowing, mid-air | 10%: "992 live postings. Most aren't for you." |
| 2 Sort | 8 s | crane down, top-down | papers falling into neat rows on a long wooden table | three pages slide forward from the rows | 45%: "Hybrid search + your preferences." |
| 3 Highlight | 8 s | push to macro on one page | one page on the desk | a yellow highlighter stroke draws across one line | 85%: "Every reason is quoted from the posting." |

Shot 2's first image = last frame of shot 1, and shot 3's first image = last frame of shot 2.

## 4. Prompts

### Stills (Gemini app → image, or Whisk). Generate these first, 16:9, then a 9:16 version of each.
**S1**
`<style line>. A tall quiet archive hall with wooden shelves, hundreds of blank paper job postings swirling in the air like a slow paper storm, seen from the floor looking slightly up, 24mm wide lens, large empty area of soft light in the upper left for a headline, no readable text, no logos, no people, 16:9`

**S3 (the end frame, used if you want to start shot 3 from a clean image)**
`<style line>. Macro close-up of a single cream paper page lying on a warm oak desk, the page in the left half of the frame, lines of soft grey placeholder text, one line freshly marked with a fluorescent yellow highlighter stroke, the highlighter pen resting beside the page, the wooden desk and a softly blurred window continue naturally to the right edge and every other edge, 100mm macro lens, no panels, no borders, no blank areas, no readable words, no logos, no hands, 16:9`

(Changed 26 Nov 2026: the first version asked for "empty space on the right for a headline", and the model painted a literal blank cream panel. Headlines are placed in code instead.)

For phone versions add: `9:16 vertical, subject in the lower third, empty sky/space at the top`.

### Videos (Gemini app → video, or Flow image-to-video, start from the still or the previous last frame)
**V1 Storm** (start image S1)
`Slow steady dolly forward through the hall. The swirling paper postings gradually slow down and hang almost still in the air. No cuts, no new objects, no people, no text, consistent style, 8 seconds. <style line>`

**V2 Sort** (start image = last frame of V1)
`Camera cranes down and tilts to look straight down at a long wooden table. The floating papers drift down and land in neat, perfectly aligned rows. At the end, three pages slide forward out of the rows. No cuts, no new objects, no text, 8 seconds. <style line>`

**V3 Highlight** (start image = last frame of V2)
`Slow push in toward the middle of the three pages until it fills the frame in macro. A fluorescent yellow highlighter draws one clean stroke across a single line of text. Nothing else moves. No cuts, no hands, no readable words, 8 seconds. <style line>`

### Tips
- Get the last frame: pause the clip at its end and screenshot it, or run
  `ffmpeg -sseof -0.1 -i v1.mp4 -frames:v 1 v1_last.png`.
- If paper turns into birds or text becomes gibberish, retry once and add `papers are blank rectangles`.
- Retry budget: 1 per shot. If V2 fails twice, use the stills with a slow zoom (the fallback).
- Save the files as `film/v1.mp4`, `film/v2.mp4` and `film/v3.mp4`, then tell Claude. They are processed with
  `hackkit film film/v1.mp4 --name storm --out static/film` (the same for sort and highlight).

## 5. Page plan (built after the clips arrive)
- `/` = the film landing page. Three scrubbed shots back to back, a serif headline that sits behind the
  floating papers (subject sandwich on the S1 still), and a "Try it" pill that goes to the existing chat.
- The chat UI keeps the same paper and ink theme, and matched evidence quotes are shown with a real yellow
  highlight. This links the film to the product. Nothing cinematic happens inside the chat, so it stays fast.
- Reduced motion: S1, the V2 last frame and S3 shown as stills.
