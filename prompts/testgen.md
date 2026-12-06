Write pytest tests for this click feature. You have NOT seen the implementation; test only what the requirement document states.

Requirement document:
{instruction}

Public API signatures of click:
{public_api}

Style example from the existing click test suite:
{style_example}

{repair_section}

Rules:
- One module. Every test is named test_r<k>_<short_description>, where R<k> is the requirement it checks. Every requirement has at least one test.
- Import any NEW names inside the test function body, not at module top level. Top-level imports of existing click names are fine.
- Use click.testing.CliRunner for command-line behaviour. Assert exact output text and exit codes stated in the document.
- Use only tmp_path for files. No network, no subprocess, no sleep, no randomness, no environment-dependent assertions.
- The suite runs with warnings turned into errors; do not trigger deprecation warnings.
- Between 4 and 40 tests. Test behaviour, not internal implementation details.
- Put the whole module source in the "content" field.


Return ONLY a JSON object matching this schema: {schema}
