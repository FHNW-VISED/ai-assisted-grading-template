import json

import pytest

from grading.cli import main
from grading.preprocess import extract_section, notebook_text, strip_base64_images, truncate_outputs

PNG_PAYLOAD = "A" * 300
JPEG_JSON_PAYLOAD = "B" * 300
LONG_OUTPUT = "C" * 5000

FIXTURE = f"""## Part 1 – Correctness

Some intro text for the COR criterion.

<img src="data:image/png;base64,{PNG_PAYLOAD}">

Output blob:
{{
  "image/png": "{JPEG_JSON_PAYLOAD}"
}}

Long stdout dump:
{LONG_OUTPUT}

## Part 2 — Code Quality

Some content for the CODE criterion.
"""


def test_strip_base64_images_removes_html_data_uri_payload():
    result = strip_base64_images(FIXTURE)
    assert PNG_PAYLOAD not in result
    assert len(result) < len(FIXTURE)


def test_strip_base64_images_removes_json_blob_payload():
    result = strip_base64_images(FIXTURE)
    assert JPEG_JSON_PAYLOAD not in result
    assert '"image/png"' in result  # key stays; only the payload value is stripped


def test_strip_base64_images_leaves_a_marker_per_image():
    result = strip_base64_images(FIXTURE)
    assert result.count("image stripped") == 2


def test_strip_base64_images_is_idempotent():
    once = strip_base64_images(FIXTURE)
    twice = strip_base64_images(once)
    assert once == twice


def test_strip_base64_images_leaves_non_image_text_untouched():
    result = strip_base64_images(FIXTURE)
    assert "Some intro text for the COR criterion." in result
    assert "Some content for the CODE criterion." in result


def test_strip_base64_images_bounds_adjacent_newline_separated_uris():
    # Two bare data-URIs separated only by "\n": neither payload may bleed into the
    # other, and each marker must report the correct byte count (300, not 305/301).
    text = (
        "data:image/png;base64," + "A" * 300 + "\n"
        "data:image/png;base64," + "B" * 300 + "\n"
    )
    result = strip_base64_images(text)
    assert "A" * 300 not in result
    assert "B" * 300 not in result
    assert result.count("[image stripped: 300 bytes]") == 2


def test_truncate_outputs_leaves_short_text_untouched():
    short = "short output, nothing to see here"
    assert truncate_outputs(short, max_chars=2000) == short


def test_truncate_outputs_caps_length_and_marks_dropped():
    result = truncate_outputs(LONG_OUTPUT, max_chars=200)
    assert len(result) <= 200
    assert "chars truncated" in result
    assert result.startswith("C")
    assert result.endswith("C")


def test_truncate_outputs_keeps_head_and_tail_content():
    text = "HEAD" + ("x" * 5000) + "TAIL"
    result = truncate_outputs(text, max_chars=100)
    assert result.startswith("HEAD")
    assert result.endswith("TAIL")


def test_truncate_outputs_never_splits_a_multibyte_character():
    text = "🙂" * 3000
    result = truncate_outputs(text, max_chars=101)
    # would raise if a surrogate/codepoint got split during slicing
    result.encode("utf-8")
    assert "🙂" in result


def test_truncate_outputs_is_idempotent_once_capped():
    once = truncate_outputs(LONG_OUTPUT, max_chars=200)
    twice = truncate_outputs(once, max_chars=200)
    assert once == twice


@pytest.mark.parametrize("max_chars", [0, 10, 29, 30])
def test_truncate_outputs_never_exceeds_max_chars_below_marker_width(max_chars):
    # Below the ~30-char marker width the reserved marker used to overflow the cap;
    # the result must still never exceed max_chars.
    result = truncate_outputs(LONG_OUTPUT, max_chars=max_chars)
    assert len(result) <= max_chars


NAMES = ("Correctness", "Reasoning", "Code Quality", "Presentation")


def test_extract_section_returns_only_the_matching_criterion():
    section = extract_section(FIXTURE, "Correctness", section_names=NAMES)
    assert section is not None
    assert "Part 1" in section
    assert "COR criterion" in section
    assert "CODE criterion" not in section


def test_extract_section_matches_the_other_criterion():
    section = extract_section(FIXTURE, "Code Quality", section_names=NAMES)
    assert section is not None
    assert "CODE criterion" in section
    assert "COR criterion" not in section


def test_extract_section_is_case_insensitive():
    section = extract_section(FIXTURE, "correctness", section_names=NAMES)
    assert section is not None
    assert "COR criterion" in section


def test_extract_section_returns_none_when_criterion_absent():
    assert extract_section(FIXTURE, "Presentation", section_names=NAMES) is None


def test_extract_section_returns_none_when_no_heading_names_a_criterion():
    text = "# My report\n\nAll the work in one piece.\n\n## Results\n\nMore.\n"
    assert extract_section(text, "Correctness", section_names=NAMES) is None


def test_a_mention_in_prose_is_not_a_heading():
    text = (
        "## Correctness\n\n"
        "I checked Reasoning - see below.\n\n"
        "More COR content that must not be lost.\n\n"
        "## Reasoning\n\n"
        "REA content.\n"
    )
    section = extract_section(text, "Correctness", section_names=NAMES)
    assert "More COR content that must not be lost." in section
    assert "REA content." not in section


def test_a_heading_that_names_no_criterion_stays_inside_the_section():
    text = (
        "## Correctness\n\nCOR intro.\n\n### Checks I ran\n\nCOR detail.\n\n"
        "## Presentation\n\nPRES body.\n"
    )
    section = extract_section(text, "Correctness", section_names=NAMES)
    assert "COR detail." in section
    assert "PRES body." not in section


def test_markdown_and_html_headings_both_count():
    text = (
        "## 1. Correctness\n\nCOR body.\n\n"
        '<h2 id="x">Code Quality<a class="anchor-link">¶</a></h2>\n\nCODE body.\n'
    )
    section = extract_section(text, "Correctness", section_names=NAMES)
    assert "COR body." in section
    assert "CODE body." not in section
    assert "CODE body." in extract_section(text, "Code Quality", section_names=NAMES)


def test_html_ampersand_entity_matches():
    text = "<h2>Charts &amp; Tables</h2>\n\nCT body.\n<h2>Reasoning</h2>\n\nREA body.\n"
    section = extract_section(text, "Charts & Tables", section_names=NAMES + ("Charts & Tables",))
    assert "CT body." in section
    assert "REA body." not in section


def test_comment_lines_inside_code_fences_are_not_headings():
    text = (
        "## Correctness\n\n```python\n# Reasoning for the threshold\nx = 1\n```\n\n"
        "COR after code.\n\n## Reasoning\n\nREA body.\n"
    )
    section = extract_section(text, "Correctness", section_names=NAMES)
    assert "COR after code." in section
    assert "REA body." not in section


def test_a_criterion_named_twice_collects_both_sections():
    text = (
        "## Correctness\n\nfirst.\n\n## Reasoning\n\nREA.\n\n"
        "## Correctness, again\n\nsecond.\n"
    )
    section = extract_section(text, "Correctness", section_names=NAMES)
    assert "first." in section and "second." in section
    assert "REA." not in section


def test_notebook_text_keeps_markdown_and_fences_code():
    nb = {
        "cells": [
            {"cell_type": "markdown", "source": ["## Correctness\n", "Text."]},
            {
                "cell_type": "code",
                "source": ["# Reasoning comment\n", "x = 1"],
                "outputs": [
                    {"output_type": "stream", "text": ["hello\n"]},
                    {"output_type": "display_data", "data": {"image/png": "QUJD", "text/plain": ["<Figure>"]}},
                ],
            },
            {"cell_type": "markdown", "source": "## Reasoning\nWhy."},
        ]
    }
    text = notebook_text(json.dumps(nb))
    assert "## Correctness" in text
    assert "```python\n# Reasoning comment\nx = 1\n```" in text
    assert "hello" in text and "<Figure>" in text
    assert "QUJD" not in text
    section = extract_section(text, "Correctness", section_names=NAMES)
    assert "hello" in section
    assert "Why." not in section


def test_notebook_text_passes_non_json_through():
    assert notebook_text("not a notebook") == "not a notebook"


def _minimal_config(tmp_path):
    config = {
        "course": "DEMO",
        "scale": {"0": "Fail"},
        "criteria": [{"code": "COR", "name": "Correctness"}, {"code": "CODE", "name": "Code Quality"}],
        "assignments": [
            {
                "id": "assignment-x",
                "label": "X",
                "title": "Assignment-X",
                "workbook": "wb",
                "tasks": [{"id": "t1", "name": "T1", "sheet": "s1", "criteria": ["COR", "CODE"]}],
            }
        ],
        "paths": {},
    }
    path = tmp_path / "config.json"
    path.write_text(json.dumps(config))
    return path


def test_cli_preprocess_prints_pipelined_output_and_does_not_write_source(tmp_path, capsys):
    config_path = _minimal_config(tmp_path)
    submission = tmp_path / "submission.txt"
    original = FIXTURE
    submission.write_text(original)

    main(
        [
            "--config", str(config_path),
            "preprocess", "--file", str(submission),
            "--criterion-name", "Correctness",
            "--max-chars", "500",
        ]
    )
    out = capsys.readouterr().out
    assert "Part 1" in out
    assert "CODE criterion" not in out
    assert PNG_PAYLOAD not in out
    assert submission.read_text() == original


def test_cli_preprocess_honors_explicit_zero_max_chars(tmp_path, capsys):
    # --max-chars 0 must be honored, not treated as "unset" and replaced by the default.
    config_path = _minimal_config(tmp_path)
    submission = tmp_path / "submission.txt"
    submission.write_text("C" * 5000)
    main(
        [
            "--config", str(config_path),
            "preprocess", "--file", str(submission),
            "--max-chars", "0",
        ]
    )
    out = capsys.readouterr().out
    assert out == "\n"  # empty result plus print's trailing newline


def test_cli_preprocess_missing_file_errors(tmp_path, capsys):
    config_path = _minimal_config(tmp_path)
    try:
        main(["--config", str(config_path), "preprocess", "--file", str(tmp_path / "missing.txt")])
        assert False, "expected SystemExit"
    except SystemExit as exc:
        assert exc.code == 1


RENAMED = "## Charts\n\nE body.\n\n## Write-up\n\nPRES body.\n"


def test_extract_section_matches_a_heading_alias():
    section = extract_section(
        RENAMED, "Presentation", aliases=("Write-up",), section_names=NAMES + ("Charts",)
    )
    assert section is not None
    assert "PRES body." in section
    assert "E body." not in section


def test_cli_preprocess_resolves_heading_aliases_from_config(tmp_path, capsys):
    config_path = _minimal_config(tmp_path)
    config = json.loads(config_path.read_text())
    config["criteria"] = [
        {"code": "CH", "name": "Charts"},
        {"code": "PRES", "name": "Presentation", "heading_aliases": ["Write-up"]},
    ]
    config["assignments"][0]["tasks"][0]["criteria"] = ["CH", "PRES"]
    config_path.write_text(json.dumps(config))
    submission = tmp_path / "submission.txt"
    submission.write_text(RENAMED)

    main(["--config", str(config_path), "preprocess", "--file", str(submission),
          "--criterion-name", "Presentation"])
    out = capsys.readouterr().out
    assert "PRES body." in out
    assert "E body." not in out


def test_cli_preprocess_reads_a_notebook_as_text(tmp_path, capsys):
    config_path = _minimal_config(tmp_path)
    nb = {"cells": [
        {"cell_type": "markdown", "source": ["## Correctness\n", "COR text."]},
        {"cell_type": "code", "source": ["# Code Quality note\n", "y = 2"], "outputs": []},
        {"cell_type": "markdown", "source": ["## Code Quality\n", "CODE text."]},
    ]}
    submission = tmp_path / "work.ipynb"
    submission.write_text(json.dumps(nb))
    main(["--config", str(config_path), "preprocess", "--file", str(submission),
          "--criterion-name", "Correctness"])
    out = capsys.readouterr().out
    assert "COR text." in out
    assert "y = 2" in out
    assert "CODE text." not in out


def test_cli_preprocess_does_not_cut_text_unless_asked(tmp_path, capsys):
    config_path = _minimal_config(tmp_path)
    submission = tmp_path / "long.txt"
    submission.write_text("start " + "x" * 5000 + " MIDDLE-EVIDENCE " + "y" * 5000 + " end")
    main(["--config", str(config_path), "preprocess", "--file", str(submission)])
    assert "MIDDLE-EVIDENCE" in capsys.readouterr().out


def test_a_longer_outer_fence_hides_an_inner_fence_and_its_headings():
    text = (
        "## Correctness\nReal COR text.\n\n````markdown\n```\n## Reasoning\nexample text\n```\n````\n\n"
        "## Reasoning\nReal REA text.\n"
    )
    cor = extract_section(text, "Correctness", section_names=NAMES)
    assert "example text" in cor and "Real REA text." not in cor
    assert extract_section(text, "Reasoning", section_names=NAMES).count("## Reasoning") == 1


def test_a_tilde_line_inside_a_backtick_fence_does_not_close_it():
    text = "## Correctness\n```\n~~~\n## Reasoning\n```\nafter\n## Reasoning\nREA.\n"
    cor = extract_section(text, "Correctness", section_names=NAMES)
    assert "after" in cor and "REA." not in cor


def test_a_name_inside_a_longer_name_does_not_claim_its_heading():
    names = ("Code", "Code Quality", "Reasoning")
    text = "## Code Quality\nX\n## Code\nC\n## Reasoning\nY\n"
    assert extract_section(text, "Code", section_names=names) == "## Code\nC\n"
    assert extract_section(text, "Code Quality", section_names=names) == "## Code Quality\nX\n"


def test_notebook_text_tolerates_null_metadata_and_cells():
    assert "# T" in notebook_text('{"cells": [{"cell_type": "markdown", "source": "# T"}], "metadata": null}')
    assert notebook_text('{"cells": null}') == '{"cells": null}'
