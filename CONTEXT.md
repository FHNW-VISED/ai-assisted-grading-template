# AI-assisted grading

A workspace where a coding agent proposes grades for student work from a rubric the professor keeps as
plain-markdown pages. The professor owns every grade; the agent proposes, the workbook computes.

## Course structure

**Course**:
The whole thing being graded, described by one `config.json`.

**Assignment**:
A graded unit inside the Course with its own workbook and its own final grade (a project, an exam,
a lab, an essay).

**Task**:
One piece of work a student hands in inside an Assignment (a notebook, an exam question).
_Avoid_: Exercise

**Criterion**:
One thing every Task is scored on, identified by a short code (e.g. COR, CODE).
_Avoid_: Skill, Dimension

**Section**:
The part of a Submission that belongs to one Criterion: from a heading that names the Criterion (or
one of its heading aliases) to the next heading that names any Criterion. Optional; without such
headings the whole file is the evidence for every Criterion.

**Cell**:
One Student × Task × Criterion: the unit the agent scores.

**Scale**:
The range of whole-number scores a Cell may receive, from the lowest to the highest labelled level.

## Grading

**Submission**:
A student's file or files for one Task.

**Criterion Routing**:
How the file for one Criterion is found inside a Submission: an explicit manifest, a file named
with the Criterion code, or the Section of one combined file.
_Avoid_: Mapping

**Criterion-Relevant Text**:
All student-written text in the routed Submission that could support or contradict a judgment on the
selected Criterion. It may be cleaned of images but never shortened.

**Record**:
The stored judgment for one Cell in one Batch: score, feedback, and what produced it.
Records are never overwritten; a re-grade adds a new one.
_Avoid_: Grade (the final grade is the workbook's)

**Batch**:
One grading run; every Record written in it carries the same Batch stamp.

**Backend**:
What produces the judgment: the coding agent itself, or the Swiss AI platform.

**Contested Cell**:
A Cell graded on the Swiss AI Backend whose three judgments disagreed; marked for the professor's
attention.

**Final Grade**:
The grade the workbook's formulas compute from the Records. The tool never computes it.

## Rubric

**Wiki**:
The folder of markdown pages the agent reads to grade; it is the rubric.

**Criterion Page**:
What one Criterion looks at, a description of each level of the Scale, and signs of strong and weak
work; shared by every Task.

**Calibration Page**:
The professor's notes for one Task × Criterion, added through approved Proposals; empty at first.

**Task Page**:
The task description students received.

**Philosophy**:
The page that sets how feedback is written (voice, length, shape) and how strictly the agent scores.

**Proposal**:
A one-line rubric change the agent suggests, queued until the professor approves or rejects it.
Approval creates a git branch the professor merges.
_Avoid_: Edit, Update

## The template

**Template**:
The public repository professors copy to start; it holds the Engine and a made-up demo Course.

**Course Workspace**:
A professor's private copy of the Template, holding their own Course.
_Avoid_: Fork

**Engine**:
The files shared by every Course Workspace and refreshed from the Template on update: the helper
code, the skills, the playbook and the docs.

**Course Setup**:
The guided interview (`setup-course`) that turns a professor's documents and answers into
`config.json`, the Wiki and a workbook.

**Course Files**:
The files a professor owns and an Engine update never touches: `config.json`, the Wiki, the
workbooks, and student data.
