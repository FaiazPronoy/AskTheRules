# AskTheRules design system

Idea: a card catalogue. Each document is a card in a drawer, each answer cites its card by call code, and opening a citation pulls the card out. An oak rail holds the sections, a typewriter face sets the call codes, a red rule marks the top of a card. Nothing glows and nothing floats in gradients.

Mode: Operate. The page is a tool people use to check a rule, so scanability comes first and the catalogue shows in the details.

## Colour

Light is the default; dark follows the system or the switch in the rail, saved as `asktherules-theme`.

| Token | Light | Dark | Use |
|---|---|---|---|
| ground | #F3F4F0 | #15120F | page background, card-white |
| sheet | #FFFFFE | #1F1A16 | answer card, source card |
| sunk | #E9EAE4 | #2A231D | tags, quiet fills |
| ink | #1E1F24 | #EEE8E0 | body text |
| ink-2 | #4A4C52 | #C2B9AD | secondary text |
| ink-3 | #64666B | #A39A8E | meta, captions |
| rule | #D9DAD3 | #362E27 | dividers |
| rule-strong | #B6B8AF | #4C4238 | input borders |
| rail | #5A3A22 | #241A12 | the oak rail |
| rail-ink | #F3EDE4 | #EEE3D3 | rail text |
| brass | #B8913A | #C9A24E | active section outline |
| accent | #5A3A22 (oak) | #C9A24E (brass) | primary button, citation squares, links |
| accent-ink | #FFFFFF | #1B140E | text on accent |
| card-rule | #C8323C | #D9575E | the red rule on top of a card and of the current rule |
| hit | #F4ECD8 | #33291B | cited passage background |
| mark | #EFD98C | #6A5418 | the exact cited sentence |
| abstain | #7A4A12 | #E0A861 | "Not in the documents" |
| abstain-tint | #F6EDDD | #2B2116 | its background |
| superseded | #6D655B | #A89C8C | the replaced rule |
| danger | #A3262A | #F08A85 | errors |
| ok | #2F6B3A | #7CC48A | done jobs |

The palette is kept apart from the owner's other projects (no navy, plum, clay, mint, mango, manila, cobalt, pencil yellow or crimson on black).

## Type

- Interface and answers: Libre Franklin 400, 500, 600, with Noto Sans Bengali.
- Source passages on the card: Source Serif 4 with Noto Serif Bengali, so the document reads as a printed page.
- Call codes, versions, dates, numbers: Courier Prime 400 and 700, tabular; 14px for meta, 13px only inside tags and citation squares.
- Scale (px): 13 tags, 14 meta, 16 body, 18 answer (line height 1.7, 1.8 for Bangla), 20 section, 30 page title (24 on phones).

## Space, radius, shadow

- 4px grid: 4, 8, 12, 16, 20, 24, 32, 48.
- Radius: 4 for tags and inputs, 8 for the answer card. The source card has square corners and a 3px red top rule.
- One shadow, `--lift`, for the source card only. The flat ground-coloured spread around text blocks (see Decoration) is a mask, not a shadow.

## Components

- Rail: 232px oak column, sticky. Wordmark "AskTheRules". Active section: ground fill with a 2px brass inset outline. The theme switch is a text link at the foot of the rail; below 1024px, where the rail becomes a top bar, it moves to a footer under the page.
- Citation: an accent square, Courier 700 number, 24px square with a 24px hit target on desktop; 28px on phones with an invisible 44px touch area around it. The quote mode checkbox is 24px.
- Meta line: spans separated by space, not dots.
- Current and replaced rule: two boxes on one baseline, the current one with the red rule, the replaced one with a grey rule and superseded text. Never strikethrough.
- Sources: a numbered list, title and call code left, effective date right aligned.
- Source card: call code and date on the first line, title below, cited passages in `hit` with the sentence in `mark`. It replays a short pull animation each time a new source opens.
- Abstention: dashed abstain border on abstain-tint, heading "Not in the documents", closest passages as buttons.
- Documents: catalogue rows with the call code line above the title and a Read button.
- Evaluation: a ruled two-column list of figures, label left, value right, thin bar under each.
- Buttons: 44px tall, spinner inside while pending.

## Layout

- Desktop: rail, then the answer column (up to 680px) and the source card (360 to 440px, sticky).
- Below 1024px the rail becomes a top bar and the source card opens as a full-height sheet with a 44px close button.

## Decoration

- Cabinet: the page background is a faint line drawing of catalogue drawers, each with a brass label holder and a pull (`--cabinet`, an SVG tile, one per theme). Text never sits on it: every block of the page, and each column of the Ask grid, has a ground fill with a 24px ground spread, so the drawers show only in the space around and below the content.
- Rail: a faint wood grain over the oak (`--grain`). The wordmark sits on a brass name plate with two screw heads.
- Answer card: brass corner pieces on its two top corners.
- Abstention: a "Not on file" rubber stamp in the abstain colour, tilted 8 degrees, top right; on phones it sits above the heading.
- Empty source card: a drawing of an open drawer with a card standing in it.
- Still banned: glow, gradients, floating blobs, scroll-triggered fades.

## Motion

Short and quiet, on `cubic-bezier(0.22, 1, 0.36, 1)`:

- Page change: slides in 10px from the left like a drawer, 260ms.
- Answer sentences ink in (fade and 5px rise), 260ms; while the answer streams, a blinking block caret follows the last sentence.
- Citation squares are stamped in (scale 1.5 to 1 with a small settle), 300ms.
- The "Not on file" stamp lands with the same settle, 320ms.
- The empty-state drawer opens and its card rises once, under a second.
- Source card pull 220ms, hovers 140ms.

Reduced motion turns every animation off.

## Voice

Short and plain. "Not in the documents", "No card pulled yet". No exclamation marks, no "AI powered", no em or en dashes.
