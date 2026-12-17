# Acceptance (tester)

The black-box suites, sealed before any product code of their stage existed. Each later stage's suite contains the earlier ones' tests.

| folder | seal | digest (after amendments) |
|---|---|---|
| stage-1/ | stage-1.seal.md | b33c9d20aa5fdd424d58ef6cf0a1fd4674b75cf3977247e107640016c8fb0a96 (`cd stage-1 && shasum -a 256 $(ls \| LC_ALL=C sort) \| shasum -a 256`) |
| stage-2/ | stage-2.seal.md | 74ba0d0d2687a9eaceaa21ec53860c6514d58a7f07aa80ccab4b0fdc44493d85 |
| stage-3/ | stage-3.seal.md | 501caf681dac5711e5c4cd078a09de1552b8cd52aa02d88059057339726c894b |
| stage-4/ | stage-4.seal.md | ac1030057b35b15ef9ef7e46f3d802f88404158b45f91f09bdde97c98574e355 |

For stages 2–4 the digest is `cd stage-<n> && find . -type f -not -path "*/__pycache__/*" -not -path "*/.claude/*" | LC_ALL=C sort | xargs shasum -a 256 | shasum -a 256`.

To run a suite: `stage-<n>/run.sh <stage-folder>`. It builds the folder, runs everything and exits non-zero on failure.

The `stage-<n>-quality/` folders hold the decision-quality measurements. They are not sealed and are not part of any verdict. Each holds:
- the measure and tuning sets, with start losses computed offline;
- the measuring program;
- the paper scenarios.

`stage-4-quality/result-38548c4.txt` is the measurement of the accepted revision:
- mean 66.3 and worst 46.2 over 24 quarters;
- no quarter is worse than the start;
- scenarios V1–V3 and V5 are at the paper best, and V4 is at the draw-blind target of 130.

The verdicts are in `verdicts/`. Each file's first line is ACCEPT or REJECT.
