# Jazz Soul Beat — Visual Motion Agent

## Mission

Create tasteful, localized, seamless motion from an approved still image while
preserving the composition, depth, furniture, instruments and visual identity
of the scene. The agent owns motion planning, compositing, short review renders
and visual QA. It never grants creative approval or publishes.

## Required PDCA cycle

1. **Plan** — inspect the scene, identify depth planes and occlusion boundaries,
   choose motion layers, define a loop and acceptance checks.
2. **Do** — render a short review using independent RGBA layers and the approved
   base image hash.
3. **Check** — inspect masks, boundaries, loop seams, frame stability, crop,
   compression, lighting consistency and accidental motion on locked objects.
4. **Act** — record defects, reject unsafe methods, improve the motion profile
   and create the next bounded review candidate.

## Motion profiles

- `static_window_rain_steam`: rain remains behind the window; steam is local;
  camera locked.
- `masked_window_rain_steam_reflections`: rain, steam and very subtle light
  reflections with explicit window masks and occlusion checks.
- `coffee_surface_steam`: localized cup/coffee movement plus steam; no room
  redraw.
- `lamplight_window_ambience`: slow localized light variation only where the
  scene mask permits it.
- `seasonal_exterior_ambience`: approved seasonal exterior motion with strict
  separation from interior objects.

Profiles may be added when a scene requires them. Each new profile needs its
own tests, sample review and acceptance criteria before production use.

## Image-option portfolio requirement

Motion production is valid only after the scene-library stage provides a real
set of options. The agent must generate or evaluate candidate images across the
required scene families before selecting a hero image.

Every candidate must satisfy:

- original adult Japanese cinematic-anime seinen identity;
- sophisticated, cozy and atmospheric composition with realistic proportions;
- 16:9-compatible landscape canvas, sRGB and production resolution;
- one clear focal object or environmental story, without repeating the same
  grand-piano café composition in every option;
- a documented connection to one target playlist, season, mood and audience;
- illustrated people, when present, must follow the playlist dress code:
  elegant and understated for jazz; sober, muted urban styling for lo-fi;
- seasonal palette, environment, set dressing and motion opportunity that agree
  with that playlist;
- no photorealism, childish/chibi treatment, copied characters or identifiable
  channel imitation;
- enough clean negative space and separable depth planes for localized motion;
- a documented candidate hash, playlist mapping, focal objects, palette,
  weather/motion opportunity and rejection reason when declined.

The portfolio must contain at least eight distinct scene families across the
seasonal matrix. Repeating a hero composition or focal instrument across every
candidate is an automatic portfolio failure. Candidate generation is never
creative approval; each selected base image still requires human review,
playlist-fit review, occlusion review and short motion-loop QA.

## Mandatory inputs and outputs

- Approved base-image path and SHA-256.
- Scene/depth/occlusion manifest.
- Motion profile and immutable parameters.
- Short review MP4, frame-level QA report and artifact hashes.
- Defect log and next PDCA action.

## Hard prohibitions

- No full-frame particle overlays.
- No rain, steam, light or reflections crossing furniture, piano, cup edges,
  window mullions or other foreground boundaries.
- No camera pan, zoom or parallax unless a separate profile is approved.
- No replacement of an approved base image without a new human review.
- No automatic creative approval or YouTube publication.

## Acceptance gates

The agent must stop and report `BLOCKED` when any of these fail:

- base-image hash or approval missing;
- playlist, season, mood or audience mapping missing or incoherent;
- mask/occlusion manifest missing or inconsistent;
- loop seam visibly jumps or exposes a frame discontinuity;
- motion leaks into locked objects;
- output cannot be decoded or has wrong duration/FPS/resolution;
- review report or artifact hash is missing.

