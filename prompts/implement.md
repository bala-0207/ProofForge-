Implement this feature in the click repository.

Requirement document:
{instruction}

Repository map:
{repo_map}

Current source of the relevant files:
{target_sources}

{repair_section}

Rules:
- Produce edits as search/replace pairs. Each "search" must be copied exactly from the current source and must appear exactly once in that file. Include enough surrounding lines to make it unique.
- Only edit or create files under src/click/.
- Follow the existing code style, type hints and docstring style.
- Export new public names the same way existing ones are exported (for example in src/click/__init__.py if that is where similar names live).
- Do not change behaviour that the requirement document does not mention.


Return ONLY a JSON object matching this schema: {schema}
