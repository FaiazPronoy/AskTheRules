# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users
Two audiences, weighted equally (owner's answer, 9 Dec 2026):
- University students in Bangladesh who need a rule answered now (retake fee, probation credits, prerequisites, convocation fee), usually on a phone, typing English, Bangla, Banglish or a mix.
- Reviewers and interviewers judging the engineering in a few minutes: they need to see that every sentence is cited, that newer notices override older rules, and that the system says when the documents do not answer.

## Product Purpose
Answer questions about university rules from the rule documents only. Every sentence links to the passage it comes from. When a newer notice changes a rule, give the current rule and name the older one. When the documents do not answer, say so and show the closest passages. Success: a student trusts the answer because they can open the exact sentence in one tap.

## Positioning
A rule desk that can show its proof: per-sentence citations to the exact passage, notice-over-rule supersession, and abstention instead of guessing. Quote mode answers with exact sentences and no model at all.

## Operating Context
Pages: Ask (question, streamed answer, source viewer), Documents (the corpus and versions), Evaluation (retrieval and answer metrics), Admin (sign-in, ingest jobs, spend cap, traces). The demo corpus is "Demo University", fictional (DECISIONS.md D1). Runs locally on port 8766; works without an API key in quote mode.

## Capabilities and Constraints
- FastAPI with SSE streaming; React + Vite web app in `web/`; lucide-react icons; no other UI dependency.
- Frontend-only redesign: API shapes, routes and behaviour stay. Every feature and fact stays.
- Light and dark themes both required (owner, 9 Dec 2026).
- Bangla text needs looser line height than Latin.

## Brand Commitments
- Name "AskTheRules".
- Voice: short and plain. "Not in the documents" instead of apologies. Never say "AI" in the interface.
- No em or en dashes anywhere. No emoji.
- Colour combination must not overlap the owner's other projects (list in the owner's memory: cream/clay, manila/cobalt, plum/lime, green/mango, mint on black, cool grey with yellow or red, navy/cyan, Linear lavender, crimson on black).

## Evidence on Hand
Demo corpus in `corpus/demo`, real answers in README, evaluation numbers from `asktherules eval`. No user counts, testimonials or real university endorsement: never invent them.

## Product Principles
- Proof sits next to the claim, one tap away.
- Saying "not in the documents" is a correct answer, shown as clearly as an answer.
- The current rule leads; the replaced rule stays readable and named.
- Numbers, versions and timings are exact and visible to a reviewer.

## Accessibility & Inclusion
WCAG AA contrast, keyboard access, visible focus, 44px touch targets on phones, zoom never blocked, reduced motion respected, Bangla script legible at body size.
