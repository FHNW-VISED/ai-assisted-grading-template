# Try it in ten minutes

The demo course is in the repo, so you can run the whole loop before you touch your own course. Open
`claude` or `codex` in the repo root and type the lines below in order.

```
grade cleaning for demo-a
```

_The agent asks which criteria; answer `all`. It writes four records under `generated/records/`
and a workbook at `generated/out/demo_lab1_demo-a.xlsx`. Open the workbook and look at the
`Cleaning` sheet: one row per criterion, with the score in column C and the feedback in E._

```
grade cleaning for all
```

_Now demo-b and demo-c are graded too, and each student has a workbook of their own._

```
what did demo-b get on cleaning REA, and why not one level higher?
```

_Expect an answer that cites the stored record, the Reasoning criterion page and demo-b's own
notebook, and explains what the next level would have taken. The stored grade does not move._

```
but every step prints how many rows it changed. Isn't that enough?
```

_It holds its ground or concedes honestly, and still changes nothing. You are questioning a grade the
way you would question a TA._

```
I keep seeing this: a rule used "because it is the usual one". I want the rubric to say that stays below a 3.
```

_The agent turns that into a proposal, shows you the before/after diff of the wiki page, and stops.
The rubric is not touched yet._

```
Don't approve it yet. Discard it.
```

_The proposal is rejected and archived. This is the whole point of the gate: you see exactly what
would change, then decide, and a discarded idea leaves no trace in the wiki._

```
compare all students on cleaning
```

_You get a student by criterion table for the task, the latest score in each cell. It is written to
`generated/reports/comparison-cleaning.md`._

```
prepare oral questions for demo-a
```

_For each task you get a main question and one or two follow-ups, built from demo-a's own work and
the criteria they scored lowest on. They land in the `Oral exam` sheet of the workbook; you
ask and score them._

To start your own course, type `set up my course`; [CUSTOMIZE.md](CUSTOMIZE.md) explains what it does.
