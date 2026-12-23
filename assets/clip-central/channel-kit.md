# GTA 6 Clip Central: channel kit

Everything you need to set up the YouTube channel and the TikTok account. Made 2026-11-17. To redraw the art, run `cd backend && ../.venv/bin/python clip_central_art.py`.

**The look:** a neon sunset night, with a striped sun, palm silhouettes and a pink grid. The mark is a camera viewfinder with a red REC dot, because the channel clips live streams. "CLIP" is in the same yellow as the clips' captions, so the channel art and the videos match. All of it is drawn in code. There's no Rockstar logo and no GTA lettering, so nobody mistakes it for an official channel.

## Handle and name

- **Name:** GTA 6 Clip Central
- **Handle:** @GTA6ClipCentral on both platforms (15 characters, under TikTok's 24). Check it's free on each before you settle on it. If it's taken, try @GTA6ClipCentralHQ or @ClipCentralGTA.

## YouTube

| File | Where it goes in YouTube Studio | Notes |
|---|---|---|
| `profile.png` (800 x 800) | Customization > Branding > Picture | "CC" in the viewfinder over the sunset. It still reads at comment size (32 px). |
| `banner.png` (2560 x 1440) | Customization > Branding > Banner image | The name and tagline sit inside YouTube's safe area, so phones, TVs and computers all show every word. |
| `watermark.png` (150 x 150) | Customization > Branding > Video watermark | Choose "Entire video" so it's on every Short. It sits in the corner, away from the captions and the streamer credit. |

**Channel description (About):** paste it from `bio.txt` (685 characters; the limit is 1,000). It credits the streamers, offers takedowns, and says the channel is a fan channel, not Rockstar's.

**Banner tagline:** The wildest GTA 6 moments from the biggest streams

**Channel keywords** (Settings > Channel > Basic info): GTA 6, GTA VI, GTA 6 clips, GTA 6 funny moments, GTA 6 streamers, GTA 6 highlights, Kai Cenat GTA 6, Jynxzi GTA 6, xQc GTA 6, Lacy GTA 6, Stable Ronaldo GTA 6, Adin Ross GTA 6, Twitch clips, gaming shorts

**Upload defaults** (Settings > Upload defaults). Claude writes each clip's title, caption and hashtags, so leave the default description empty and set these once:
- **Category:** Gaming. This also lets YouTube link the game to each video.
- **Audience:** No, it's not made for kids.
- **License:** Standard YouTube License.
- **Comments:** On, with potentially inappropriate comments held for review.
- **Default tags:** gta 6, gta 6 clips, gta 6 funny moments, gta 6 clip central

## TikTok

TikTok has no banner, so you only need the profile picture and the bio.

| Item | What to use |
|---|---|
| Profile photo | `profile.png`. TikTok crops it to a circle, and it's already round. |
| Name | GTA 6 Clip Central |
| Username | @GTA6ClipCentral |
| Bio (80 max) | Daily GTA 6 moments from the biggest streams 🎮 Fan clips, streamers credited (76) |
| Bio, the other option | The wildest GTA 6 stream moments, every day. Fan channel, streamers credited. (77) |
| Account type | A Creator account (Settings > Account). It gives you analytics, and you can add a link once you reach 1,000 followers. |

## Before you post

All six creators are still "permission unknown" in Clip Central. Asking even one or two of them for an OK before launch makes the channel much safer from takedowns. It also helps if you later apply for the YouTube and TikTok posting APIs.
