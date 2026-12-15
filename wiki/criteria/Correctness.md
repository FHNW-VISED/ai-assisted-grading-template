---
demo: true
tags: [criterion]
---
# Correctness

Code: COR. See [[Philosophy]] for the grading philosophy.

**What it looks at.** The results are right, and the notebook shows how the student knows they are.

## Levels (1–4)
- **1 – Beginning.** Results are wrong or cannot be trusted, and nothing was checked.
- **2 – Developing.** Mostly right, but at least one result rests on an unchecked step, or a check exists without being read.
- **3 – Proficient.** Results are right and the main steps are checked (counts before and after, a test on held-out data).
- **4 – Exemplary.** Results are right, every step that could silently go wrong is checked, and the checks are designed to catch a real mistake.

## Signs of strong work
- Row and value counts reported before and after each step
- Metrics computed on data the model never saw
- A check that could have failed, e.g. hiding known values and recovering them
- Leakage ruled out explicitly (time order, target-derived features)

## Signs of weak work
- "The data is clean now" with no evidence
- Train and test drawn at random from time-ordered data
- A metric printed but not compared with anything
- Numbers in the text that do not match the outputs

## Calibration notes (newest first)
_None yet. Approved proposals are added here, newest first._
