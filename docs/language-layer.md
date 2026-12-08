# Language layer

Students ask in English, in Bangla script, in Banglish (Bangla in Latin letters) and in a
mix. Rules are mostly written in English; some notices are in Bangla.

## Normalization

- Bangla digits become ASCII digits (২০২৬ becomes 2026).
- Khanda ta, zero-width joiners and non-joiners, soft hyphens and other invisible
  characters are cleaned. Long dashes become hyphens.
- Course codes take one form: `cse 220`, `CSE-220` and `cse220` all become `CSE220`.

## Folding for matching

Matching, not display, folds spelling variants that people mix up: long and short vowels,
ণ and ন, ষ, শ and স. English words go through a small stemmer (drops plural and verb endings
and a final e) with a map for irregular forms.

## Detection

`detect_language` returns `bn` when Bangla script dominates, `banglish` when Latin text
contains enough Banglish marker words (koto, ki, ache, lagbe, ekhon, ...), `mixed` when
both scripts appear, otherwise `en`. The answer is written in the question's language; for
Banglish the model is told to answer in Banglish.

## Rewrite

A glossary of 48 terms maps English, Bangla and Banglish forms (retake: রিটেক, ritek;
fee: ফি, টাকা, taka, khoroch; convocation: সমাবর্তন, somaborton; ...). The rewrite adds the other
forms of every term it finds, so keyword search can match across languages. Rewrite on or
off is an ablation in ProBench: turning it off lowers correct answers on the test split from 0.581 to 0.394 (run 3).

## Limits

- The glossary is hand-written for the demo corpus. A new domain needs new terms.
- Banglish spelling varies a lot (khoroch, khorch, khroch). Short forms outside the glossary fall
  back to vector search only.
- No transliteration model is used; a Banglish word that is not in the glossary does not
  match a Bangla word in a notice by keyword.
