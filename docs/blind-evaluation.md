# Blind A/B evaluation

Upscale Lab 0.5 can turn two or more completed benchmark sessions into a static, portable human-evaluation package.

The evaluator sees only:

- the low-resolution source;
- the optional high-resolution reference;
- candidate A and candidate B;
- separate questions for fidelity, perceived detail, artifacts and overall preference.

The model and session mapping is stored separately in `answer-key.json`. The generated `index.html` does not contain model ids or session ids.

## Create an evaluation

```bash
raster-upscale evaluation create \
  --session benchmarks/model-a/SESSION_ID \
  --session benchmarks/model-b/SESSION_ID \
  --output evaluations/model-a-vs-model-b
```

Sessions must:

- be completed benchmark sessions;
- have the same corpus-manifest SHA-256;
- share at least one successful case;
- use the same normalized source and target geometry for each compared case.

Optional filters:

```bash
raster-upscale evaluation create \
  --session SESSION_A \
  --session SESSION_B \
  --family portrait \
  --family text-ui \
  --case portrait-01 \
  --no-full \
  --rois \
  --question fidelity \
  --question artifacts \
  --seed 20260803 \
  --output evaluations/focused
```

For three or more sessions, every pair is scheduled by default. `--max-pairs-per-case` limits the number of candidate pairs per case.

## Evaluation directory

```text
evaluation/
├── evaluation.json       # public schedule, questions and blinded candidate ids
├── answer-key.json       # model/session mapping; keep private
├── coverage.json         # organizer-only accounting for every selected source-session case
├── evaluator-package.zip # distributable package without the answer key
├── index.html            # local copy of the static evaluator UI
├── README.txt
└── assets/
    └── ITEM_ID/
        ├── source.png
        ├── reference.png  # when available
        ├── left.png
        └── right.png
```

Every image path, SHA-256 and dimension is recorded in `evaluation.json`. Validate before distribution:

```bash
raster-upscale evaluation validate evaluations/model-a-vs-model-b
```

## Evaluator workflow

For a new exploratory commercial comparison, register the local protocol **before** collecting
votes and before distributing the blinded package:

```bash
raster-upscale evaluation preregister \
  --evaluation evaluations/model-a-vs-model-b \
  --output evaluations/model-a-vs-model-b-protocol.json \
  --evaluator reviewer-01 --evaluator reviewer-02 --evaluator reviewer-03 \
  --primary-question fidelity \
  --recruitment "Describe recruitment, independence and attention instructions here." \
  --display "Describe the shared display, zoom and viewing conditions here."
```

Replace these examples with the actual agreed protocol and pseudonyms; do not count invented
reviewers. The command binds SHA-256 hashes of the schedule, private answer key, evaluator ZIP and
case-coverage report. It requires at least three distinct pseudonyms, never overwrites a protocol
file, and does not modify the evaluation. Keep the original file alongside the evidence. Supply the
recorded display/recruitment instructions and exact pseudonym to each evaluator separately.

This is **local exploratory registration**, not an externally timestamped preregistration or proof
of independent humans. It does not supersede the deferred document study in
[`preregistrations/2026-08-document-x2x4.md`](preregistrations/2026-08-document-x2x4.md), change its
exclusions, reopen recruitment or qualify S4/G4/S11. The present collection rule keeps every declared
evaluator and every scheduled case; incomplete responses remain visible rather than being discarded.

`coverage.json` records the union of cases selected by the source sessions, their per-candidate
success/failure/missing status, filters and missing common views. It is not proof that the source
sessions cover the entire original corpus. It is excluded from the evaluator ZIP, like the answer
key. A legacy evaluation without coverage must be recreated for protocol registration; its
ordinary descriptive summary remains supported.

1. Give the evaluator `evaluator-package.zip`, which deliberately excludes `answer-key.json`.
2. Extract it and open `index.html` directly in a recent browser.
3. Complete the questions. Progress is kept in browser local storage.
4. Export the JSON votes from the interface.
5. Collect one JSON file per evaluator.

The UI stores four distinct judgements because “more detailed” is not equivalent to “more faithful”. A generative result can win perceived detail while losing source fidelity.

## Reveal and summarize

```bash
raster-upscale evaluation summarize \
  --evaluation evaluations/model-a-vs-model-b \
  --protocol evaluations/model-a-vs-model-b-protocol.json \
  --votes votes/reviewer-01.json \
  --votes votes/reviewer-02.json \
  --votes votes/reviewer-03.json \
  --output evaluations/model-a-vs-model-b-summary
```

Outputs:

- `evaluation-summary.json`;
- `evaluation-summary.csv`;
- `evaluation-summary.html`.
- `evaluation-protocol.json`, when a protocol was supplied.

With `--protocol`, a modified artifact, undeclared evaluator, duplicate evaluator (including a
case-only spelling change), or export date outside the registration-to-now interval is refused
before report creation. Export times are self-declared and do **not** prove when a judgement was
made. Even without a protocol, one evaluator cannot count twice: choose their final export explicitly
rather than supplying successive saves of the same ballot.

The protocol section reports missing evaluators, missing responses, abstentions and excluded cases.
`collection-complete` means every declared evaluator supplied every scheduled response, including
explicit skips. It does not mean three independent humans were verified, that enough non-skipped
judgements exist, or that a quality/statistical gate passed. No confidence intervals or significance
test are added by this command. Ordinary unregistered summaries omit the protocol section.

The score is descriptive:

```text
score = wins + 0.5 × ties
score_rate = score / non-skipped comparisons
```

It is not a statistical significance test. Results should remain separated by question and content family. Do not collapse fidelity, detail and artifacts into a single claim.

## Reproducibility and blindness

- Candidate sides are randomized deterministically from the recorded seed.
- Source sessions are fingerprinted by `session.json` SHA-256.
- When the same model is compared with two parameter sets, summary labels include the session suffix so the variants remain distinct.
- The HTML contains blinded ids only. `answer-key.json` is required only when summarizing submissions.
