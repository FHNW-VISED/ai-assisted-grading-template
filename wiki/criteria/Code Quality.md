---
demo: true
tags: [criterion]
---
# Code Quality

Code: CODE. See [[Philosophy]] for the grading philosophy.

**What it looks at.** The notebook runs from the raw file to the result, and another person can read and rerun it.

## Levels (1–4)
- **1 – Beginning.** The notebook cannot be rerun as is: missing steps, cells out of order, or manual edits to data.
- **2 – Developing.** It reruns, but the code is hard to follow: copy-paste blocks, magic numbers, unclear names.
- **3 – Proficient.** It reruns from the raw file; code is readable, with named constants and small functions where they help.
- **4 – Exemplary.** As 3, and the code guards itself: assertions on shapes or assumptions, no hidden state, raw data never overwritten.

## Signs of strong work
- One function per cleaning or modelling step
- Constants named once and reused
- Assertions that fail loudly when an assumption breaks
- Raw file read once and never modified

## Signs of weak work
- The same block pasted with small edits
- Variables reused for different things
- Results that depend on a random seed that is not set
- Paths or values typed in by hand halfway through

## Calibration notes (newest first)
_None yet. Approved proposals are added here, newest first._
