# Any other agent

To grade with an agent that has no adapter here, give it this instruction and the repo:

> Grade cells following `PLAYBOOK.md` exactly. Use `uv run python -m grading.cli enumerate` to find
> the pages and submission for each cell, and `uv run python -m grading.cli write-record` to store
> each judgment. Never edit `wiki/`.
