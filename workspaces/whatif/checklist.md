# The Unknown Variable: implementation checklist

The owner's list, checked against the project on 2026-12-22. An item is ticked only when it has worked for real.

`[x]` done, `[~]` built or partly done, `[ ]` not started

## Week 1: infrastructure
- [x] Clean up Mac storage (marked done by the owner)
- [x] Create GitHub repository
- [x] Install Python and FFmpeg (3.12.8 and 8.0.1)
- [x] Install ComfyUI and FLUX. The owner chose FLUX on 2026-12-22; it runs through mflux.
- [x] Benchmark local image generation. FLUX about 38 seconds a picture, SDXL about 77. The owner stopped SDXL after 10 of 20 and picked FLUX.

## Week 2: content engine
- [x] Build YouTube competitor research engine (`backend/research/radar.py`)
- [x] Build outlier detection algorithm (views against each channel's own normal, `backend/research/scan.py`)
- [~] Build script generation pipeline. Built; no What If script written yet.
- [~] Build fact-checking and retention prompts. Built; not yet run on a What If script. There is no separate retention editor.
- [~] Automate storyboard generation. Built; no What If storyboard made yet.

## Week 3: video production
- [x] Connect ComfyUI API. The studio drew 10 SDXL pictures through it. Kept as a fallback (`STUDIO_PICTURE_MODEL=sdxl`).
- [x] Integrate ElevenLabs (voice: Matilda, model v4)
- [~] Build FFmpeg video assembly engine. Has made finished videos on the other channels; no What If video yet.
- [~] Automate captions and thumbnails. Captions timed all 141 words of a Matilda recording correctly; thumbnails are built but not made for a real video yet.
- [~] Automate Shorts generation. Has worked on the Archive; no What If Shorts yet.

## Week 4: automation and launch
- [~] Deploy self-hosted n8n. Running at localhost:5678; no workflows built yet.
- [~] Deploy self-hosted Postiz. Running at localhost:4007; no social account connected yet. On hold 2026-12-22: Google blocked the sign-in because the channel's Google account isn't a test user on the whatif-studio app (Google Cloud, Audience, Test users). The owner uploads by hand meanwhile.
- [ ] Connect social media accounts
- [~] Integrate complete production workflow. Idea to finished file runs in the hub; publishing doesn't.
- [ ] Produce three pilot videos
- [ ] Launch channel and track analytics

Settled by the visual generation handoff (2026-12-22): FLUX.1 schnell first, SDXL as the fallback; 20 test pictures per model; about 40 pictures, 8 spares and 3 thumbnails per video.

## Needed but not on the original list
- [x] Download the Whisper caption model
- [x] Remove gibberish writing from pictures (`backend/studio/media/writing.py`)
- [ ] ElevenLabs Starter plan, before any monetized video
- [~] Final channel name, art and bio. Made: `assets/unknown-variable/`. Channel created 2026-12-22: @TheUnknownVariableYT. Its name was typed "The Unkown Variable" and needs fixing.
- [ ] Music and sound effects with clear licenses
- [ ] Save this work to GitHub, and a backup for the databases
