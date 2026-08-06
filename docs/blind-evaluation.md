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
  --votes votes/alice.json \
  --votes votes/bob.json \
  --output evaluations/model-a-vs-model-b-summary
```

Outputs:

- `evaluation-summary.json`;
- `evaluation-summary.csv`;
- `evaluation-summary.html`.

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
