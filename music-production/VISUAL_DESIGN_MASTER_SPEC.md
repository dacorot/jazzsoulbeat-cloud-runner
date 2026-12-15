# Jazz Soul Beat — Visual Design Master Spec

This specification is mandatory for new visual concepts, image prompts, animation plans, thumbnails, and audiovisual reviews.

## Artistic identity

- Adult, sophisticated Japanese cinematic anime (*seinen*), with film-quality composition.
- Cozy, intimate, nostalgic, elegant, and atmospheric; realistic architectural proportions and detailed environments.
- Warm lighting, natural shadows, atmospheric depth, and a clear visual story.
- Original compositions only. Do not imitate identifiable artists, characters, franchises, or existing channel designs.
- Prohibited by default: childish or chibi styles, generic illustrations,
  photographs and flat undirected scenes. Illustrated people are welcome when
  they strengthen the story. For jazz playlists they must wear elegant,
  refined and understated clothing such as tailored jackets, sophisticated
  shirts, dresses or coats. For lo-fi playlists, muted urban clothing is
  allowed—restrained streetwear, simple layers, jackets, headphones or
  backpacks without dominant branding. People must remain visually subordinate
  to the music and atmosphere.

## Environment library

Use one primary environment and support it with coherent details:

- Elegant cafés with large windows.
- Libraries, studies, and reading rooms.
- Sophisticated living rooms, bedrooms, and apartments with panoramic views.
- Small restaurants and reading corners.
- Cinematic Japanese-inspired urban streets, illuminated cafés, rooftops, and wet streets with reflected light.
- Autumn parks, snowy winter landscapes, terraces, villages, and quiet natural settings.

Useful set dressing includes coffee, tea, chocolate, books, plants, wood furniture, lamps, windows, curtains, fireplaces, blankets, and restrained seasonal details.

People are optional but encouraged when they add narrative or emotional
connection. Architecture, landscape, light and atmosphere may still be the
sole subject.

## Motion direction

Every animation plan must name at least one visible environmental motion appropriate to the scene: rain on glass, falling snow, steam from a cup, moving leaves, curtains, clouds, light/reflection changes, or another subtle atmospheric element. Motion must be fluid, discreet, cinematic, and loopable without an obvious reset.

## Production method and rejection rules

- Never paint a generic weather layer over an unsegmented AI image. Every moving element needs a validated depth/occlusion mask and must remain behind foreground objects.
- Rain remains a first-class visual motif, but the current generic particle-overlay method is rejected. Use it only through a real window layer/mask, a rain-integrated source image, or a physically separated 2.5D/compositor scene. Window panes, frames, interior furniture, and foreground objects must be separated and checked frame by frame.
- The preferred first production for a new scene is a clean background plate with no baked-in steam, rain, snow, or floating particles. Add only independently controlled effects after the plate passes visual inspection.
- For the next production cycle, prioritize reliable motions: localized lamp/candle flicker, table reflections, coffee-surface movement, and correctly positioned steam. A scene with fewer effects but correct depth is preferable to a busy scene with impossible physics.
- A visual review must include checks at the effect origin, foreground occlusion boundaries, and loop transitions. Any effect crossing the piano, table, sofa, cup, window frame, or other solid object is an automatic rejection.

## Review gate

Visual QA must reject childish, generic, photographic, real-person, copied, or visually static results, even when the render is technically valid. A technical render is not creative approval.
