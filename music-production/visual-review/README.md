# Visual review workspace

This directory contains private, non-publishable visual experiments and their manifests.

Naming policy:

- `*-vN.png`: source image candidate.
- `*-review-qhd.mp4`: short audiovisual review, never a final master.
- `*.review.json`: technical manifest with source/video hashes and approval flags.

The rain-integrated candidate `cafe-rain-integrated-v1.png` is the current source-image experiment. It keeps rain visually behind a large, unobstructed window instead of adding unrestricted particles over the room. It remains pending human creative review.

Rejected experiments remain evidence of iteration and must not be used as production inputs unless explicitly re-approved against their exact hash.

The active compositor for new work is the `visual_motion_agent` with the
`static_rain_steam_only` profile. It locks the approved plate and permits only
coffee steam to animate. Exterior rain is a static texture behind detected
window mullions; the room, piano, cup, tables and camera remain unchanged.
Other motion profiles are not valid for new production without an explicit
architecture decision and new visual QA.

The Amado WebGL demo was evaluated as a research reference, but is not part of
the production path. Its repository is MIT while its shader is described as
derived from the Shadertoy “Heartfelt” shader, so that separate provenance must
be resolved before any commercial use.
