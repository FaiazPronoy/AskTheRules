---
version: 1
slug: "web-src-app-tsx"
primary_target: "web/src/App.tsx"
related_targets: ["web/src/pages/Ask.tsx"]
---

Scope: whole web app (Ask, Documents, Evaluation, Admin). Mode: operate.
Audience: students asking a rule question on a phone, and reviewers checking the engineering. Task: ask, read the cited answer, open the exact passage.

## Direction contract

THESIS: Proof sits one tap from every sentence, as a typed index card pulled from the drawer. Refuses the answer-engine default of a white page with blue citation chips and a sources list.

OWN-WORLD: Card-white ground (#F3F4F0 light, #15120F dark), oak rail (#5A3A22 light, #241A12 dark) holding the wordmark and nav, brass (#B8913A) only on the rail's label holders and the focused citation, one red rule (#C8323C) across the top of every source card, typewriter-style mono for call codes, dates and numbers, a sturdy grotesque for UI. Citation markers are small oak squares with mono numerals.

STORY: The student sees their question answered in two lines, taps a number, and reads the same sentence highlighted on the card with its effective date. A replaced rule shows as a "See also" card, readable, never struck through. The reviewer sees checks, timings and evaluation numbers in tabular columns.

FIRST VIEWPORT: Desktop: 232px oak rail left (AskTheRules, Ask, Documents, Evaluation, Admin, theme link at the foot); centre column max 680px: page title, question field with Ask button, quote mode switch, examples; right 440px: source card slot, empty state names what will appear. Phone: rail becomes a top bar, the card opens as a full-height sheet with a 44px close.

FORM: Library card catalogue, position 5 of 7 on the grounded list; seed:7cc2fa95a44661d3. Raises: tabular mono for every number (Data field); relevance on one fixed five-step ramp (Star atlas); current and replaced rule on one baseline (Botanical folio); every citation carries a call code that links to its place in Documents (Event catalogue); dates right-aligned on the card edge (j-card).

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
