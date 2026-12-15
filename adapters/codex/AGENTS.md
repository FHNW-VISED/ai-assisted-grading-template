# Codex adapter

`grade_cell.py` grades **one cell** with Codex, end to end: it asks the helper for the cell
(`grading.cli enumerate`), puts the cell's rubric pages, `wiki/Philosophy.md`, the submission and
`PLAYBOOK.md` into one prompt, runs `codex exec` read-only, validates the JSON
reply, and writes the record through `grading.cli write-record --agent codex`.

When grading, **follow [`../../PLAYBOOK.md`](../../PLAYBOOK.md)**; it is the single source of the
procedure and the `{score, feedback}` contract.

```bash
python adapters/codex/grade_cell.py --student demo-a --task cleaning --criterion COR
# optional: --model <codex-model>   (default: your Codex account's default model)
```

The reply validation is unit-tested in `grading/tests/test_codex_adapter.py`.
