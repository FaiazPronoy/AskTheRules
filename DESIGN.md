# AskTheRules design system

Idea: an evidence desk. Answers read like a clerk's note pinned to the source page. Paper, ink and one stamp colour. Nothing glows, nothing floats in gradients.

## Colour

| Token | Hex | Use |
|---|---|---|
| paper | #F5F2EA | page background |
| sheet | #FFFDF8 | cards, source viewer |
| ink | #1D1C1A | body text |
| ink-2 | #4A4741 | secondary text |
| ink-3 | #77726A | metadata, captions (AA on sheet for 14px+ bold only; use ink-2 for small text) |
| rule | #DDD6C8 | borders, dividers |
| rule-strong | #C7BEAD | input borders |
| stamp | #0E5A4A | primary action, citation markers, links |
| stamp-ink | #FFFFFF | text on stamp |
| stamp-tint | #E3EFEA | highlighted passage background |
| mark | #F3E3A6 | the exact sentence highlight inside a passage |
| abstain | #8A4B0F | abstention text and border |
| abstain-tint | #F8EDDF | abstention background |
| superseded | #7A6F62 | text of a superseded rule (with strike-free label, not strikethrough) |
| danger | #A3262A | errors, failed jobs |
| danger-tint | #F7E4E2 | error background |
| ok | #1F6B3A | done jobs, passing checks |

Contrast: ink on paper 15.9:1, stamp on sheet 7.6:1, abstain on abstain-tint 6.1:1.

Dark mode is out of scope for v1.

## Type

- UI and labels: IBM Plex Sans (Latin), Noto Sans Bengali (Bangla). Stack: `"IBM Plex Sans", "Noto Sans Bengali", system-ui, sans-serif`.
- Answer text and source passages: Source Serif 4 (Latin), Noto Serif Bengali (Bangla). Stack: `"Source Serif 4", "Noto Serif Bengali", Georgia, serif`.
- Metadata, versions, timings: IBM Plex Mono.
- Bangla needs more line height: body line-height 1.65, answer 1.7.

Scale (px): 12 meta, 14 small, 16 body, 18 answer, 22 section title, 30 page title. Weights: 400, 500, 600.

## Space, radius, shadow

- Spacing scale (px): 4, 8, 12, 16, 24, 32, 48, 64.
- Radius: 4 for inputs and markers, 8 for cards. No pill shapes except the language chip.
- Shadow: one level only, `0 1px 0 #DDD6C8, 0 2px 8px rgba(29,28,26,0.06)` for the source viewer sheet. Cards use borders, not shadows.

## Components

- Citation marker: square 22px min (hit target 24px with padding), stamp background, white mono number. Focus ring 2px stamp offset 2px.
- Answer card: sheet background, 1px rule border. Each sentence followed by its markers. A flagged sentence gets a dotted danger underline and a short note.
- Abstention card: abstain-tint background, 1px dashed abstain border, heading "Not in the documents" in the user's language, then the closest passages as plain list items. It must look different from an answer at a glance.
- Superseded passage: label "Replaced by Notice ..." in superseded colour above the text, never strikethrough (the old rule must stay readable).
- Status line while streaming: "Searching documents" then "Writing answer" then "Checking claims", with a small spinner. Text, not only an icon.
- Buttons: 40px tall desktop, 44px on touch. Primary is stamp. Secondary is sheet with rule-strong border.
- Icons: lucide-react line icons at 16 or 20px. No emoji anywhere.

## Layout

- Desktop (1024px+): two columns, question and answer left (max 680px), source viewer right (sticky, 420px).
- Phone (<768px): one column; the source viewer opens as a full-height sheet with a 44px close button.
- Top bar: wordmark "AskTheRules", nav: Ask, Documents, Evaluation, Admin.

## Motion

Minimal: 120ms fade for streamed sentences, 160ms slide for the viewer sheet. Respect prefers-reduced-motion.

## Voice

Short, plain. "Not in the documents" instead of apologies. Never say "AI". Numbers in metadata use mono.
