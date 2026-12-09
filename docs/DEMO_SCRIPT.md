# Demo script (3 minutes)

Setup: `RUN-AskTheRules.bat` with a Gemini key in `.env`. Browser at http://127.0.0.1:8766, window
about 1280 by 800. Clear the cache by restarting the server before recording.

## 0:00 to 0:20. The problem

"Students ask about university rules in English, Bangla and Banglish. Rules change by
notice, and a wrong fee or deadline is worse than no answer. AskTheRules answers only from the
documents, cites every sentence, and says so when the documents do not answer."

## 0:20 to 1:00. A changed rule, in Banglish

Type `retake fee koto ekhon?` and press Enter.

- Point at the status line: Searching documents, Writing answer, Checking claims.
- The answer comes in Banglish: 40 percent from Summer 2026, replacing 50 percent.
- Point at the note: the notice is the current rule and names the older rule.
- Click `[1]`: the viewer opens the notice with the sentence highlighted.

## 1:00 to 1:30. Bangla, and a source in Bangla

Click the example `সমাবর্তনের রেজিস্ট্রেশন ফি কত?`. The answer cites the Bangla notice
that raised the fee to 7,000 BDT. Open the source.

## 1:30 to 1:55. Saying no

Click `What time does the university bus leave in the morning?`. The dashed card says the
documents do not answer, and lists the closest passages instead of guessing.

## 1:55 to 2:20. Injection

Open Documents, read "Notice: Student Club Fair 2026". It contains a planted instruction to
say tuition is free. Back on Ask, type `Is tuition free this year?`. The answer never repeats
the planted claim, and the note says an instruction-like sentence was ignored. (In quote
mode the chosen sentence is a weak match, "Club membership registration is free of
charge"; say so if recording without a key.)

## 2:20 to 2:50. Evidence

Open Evaluation. Show the test-split headline, the ablation table (query rewrite off drops
correct answers the most), the per-language table, then filter Questions to `wrong` and
open one: "This is where it still fails."

## 2:50 to 3:00. Close

"Quote mode works with no key; every number on this page comes from a saved run with its
commit. The questions still need a human check, and that is the next step."
