# Hub design rules

Read before changing the hub. Each one came from a real correction; add to it with every change.

- Agents always orbit the core. Anything that opens from an agent follows that agent. (Owner, 2026-12-23)
- Pop-ups are small: about 230 px wide, one short line of status, two buttons. (Owner, 2026-12-23: "make the pop ups smaller")
- A pop-up opens on the side away from the core, so it never hides the channel name unless there is no room.
- Things that move must stop under the pointer, so they are easy to click.
- Movement eases in and out, never jumps. Move things with `transform` inside the one drawing loop in `Space.jsx`, never by re-rendering React.
- After any change to moving parts, measure the frame rate while the studio is drawing pictures: 60 frames a second or better.
- Check every change at three widths: wide, about 650 px, and phone. (The first pop-up was stuck off the top at 650 px.)
- Big text, few words. Clicking an open bottom tab again closes it.
