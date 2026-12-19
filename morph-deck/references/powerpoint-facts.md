# What PowerPoint's Morph really does (measured)

Measured by exporting lab decks from PowerPoint for Mac (16.x, Microsoft 365) to 1080p video and
tracking objects frame by frame. morphkit's preview and linter are built on these numbers.

## Timing and easing
- Easing of every paired property: cubic-bezier(0.23, 0.09, 0.345, 1.0) (RMS error 0.5 %).
  Progress: 10 % time → 3 %, 30 % → 25 %, 50 % → 74 %, 70 % → 93 %.
- Duration = the transition's `p14:dur`. `advTm="0"` (advance after 0 s) is ignored by video
  export; use ≥ 10 ms (morphkit writes 10 ms for `auto=0`).
- Unpaired objects: old ones fade out over 0-25 % of the duration, new ones fade in over 43-100 %.
  Paired opacity changes follow the easing.

## Pairing
- Objects pair by name when both names start with `!!` (`!!hero`). morphkit names every element
  `!!<id>` and adds a stable `a16:creationId`.
- Without `!!`, PowerPoint guesses (same text, same picture, same shape type); guesses fail on
  recoloured, re-cropped or reshaped objects.
- Z-order is interpolated per slide order; keep the same relative order on both slides or objects
  pop through each other at 50 %.

## What morphs cleanly
- Position, size, rotation; 3D rotation of flat shapes (scene3d camera), with perspective.
- 3D models (glTF/GLB): position, size and real 3D rotation along the shortest path per axis.
- Fill colours, gradient colours and angle, transparency, line colour/width, glow radius and colour,
  rounded-rectangle radius.
- Pictures: position, size and the crop window (Ken Burns with no blur).
- Custom geometry with the same number and kind of path commands (blobs, line charts, masks).
- Groups (as a unit). Camera-style scaling of whole compositions including text.
- Text size and position (a text box scaling as a whole is clean).

## Things to know
- PowerPoint adds motion blur to fast moves and scales: something growing out of a point shows
  radial streaks in the first frames, a photo shrinking into a dot leaves a soft trail. It reads as
  cinematic; avoid it only for text (text that scales from a point also fades).
- Changing a rounded rectangle's corner radius together with its aspect ratio (circle photo →
  16:9 full bleed) twists the outline mid-way (measured). Size changes at constant shape are clean.
- Switching preset geometry (rect ↔ roundRect ↔ ellipse) morphs the outline as a path and can warp
  mid-way. morphkit writes rectangles and pictures as roundRect (square corners = adj 0), so
  circle ↔ full-bleed photo and card radius changes stay clean.

## What looks broken
- Changing words in a paired text (letters cross-fade in place).
- Text re-wrapping inside a box that changes width (lines cross-fade).
- `byWord` / `byChar` modes unless the same words just move without crossing.
- Pie/arc/blockArc adjustment handles (artifacts mid-morph).
- Paths whose point count changes (falls back to a cross-fade).
- A stroked path shrinking to a point (becomes a thick blob).
- 3D model rotations over ~150° per step (may turn the short way).
- Chart objects (never morph).

## Text metrics (for placing type exactly)
- Line height = 1.2 × size × line-spacing factor; first baseline = line height × ascender /
  (ascender + descender) (hhea metrics); line pitch matches. Accurate to 1-5 px for the bundled fonts.
- Embedded fonts (EOT in `ppt/fonts/*.fntdata`) render on PowerPoint for Mac and Windows.

## Where it plays
- Create and play: PowerPoint for Microsoft 365, 2019, 2021, 2024 (Windows, Mac), PowerPoint for the
  web (files in OneDrive for work/school or SharePoint), iPad, iPhone, Android.
- PowerPoint 2016 plays Morph (recent builds); PowerPoint 2013 shows a fade instead.
- PowerPoint for the web does not render 3D models (shows the fallback picture) - present
  3D decks from the desktop app or export a video.
- Keynote and Google Slides: no Morph (import turns it into a dissolve).
- Video export (File → Export → MP4) reproduces Morph and 3D faithfully: the safest way to share.
