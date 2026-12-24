# Camera and text rules

The owner's corrections, 2026-12-23: "improve how pan/zooming works" and "the text on the screen can be improved, maybe better fitting our theme". The code in `backend/studio/media/cinema.py` follows these on every video, and the tests check the ones marked ✓. Add to this list with every fix.

## Camera
- ✓ One picture gets one unbroken move for as long as it's up. Never jump to a tighter crop of the same picture. (Why: it looked like a glitch, not a cut.)
- ✓ Moves ease in and out, and never start or stop with a jolt.
- ✓ Head for what a viewer looks at: a face first, then whatever stands out. Don't push into an empty corner.
- ✓ Lines that land a point get a stronger move. Quiet lines barely move.
- ✓ One direction per picture: the camera never pans one way and then doubles back. (Why: nine long shots did, 2026-12-23.)
- ✓ Never closer than 1.36 times. (Why: past that the pictures go soft at full size.)
- ✓ Scenes melt together in half a second. Cut hard only when the story turns ("But", "Then", "So", "Now").

## Text
- ✓ Channel colors and lettering: Futura, cream, with orange on what matters. No heavy news-style capitals.
- ✓ Three kinds only: a time marker with a line running in, a figure that counts up, and a short line whose last word is orange.
- ✓ Text arrives as the voice says it, stays at least 2.2 seconds, and fades out before the picture changes.
- ✓ A figure sits on the side it's about. (Why: "3.2 hours of leisure" landed on the wrong family in the first test.)
- Always a soft dark backing, so words read on a bright picture. (Why: orange disappeared over orange in the first test.)

## Thumbnails and approval
- ✓ The whole key phrase is orange ("4 AM", "3 AM"), not just the last word. (Why: only "AM?" lit up on the first set.)
- When a redo has been asked for, the old video isn't up for approval. Approving titles and thumbnails is not approving the video: show the new one and ask. (Why: the owner approved the titles, and the hub marked the old video approved too, 2026-12-23.)
