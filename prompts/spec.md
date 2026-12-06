Write the requirement document for this click feature. A coding agent will receive ONLY this document and a checkout of click at /app, and must implement the feature from it.

Feature card:
{card}

Repository map:
{repo_map}

Current source of the files to change:
{target_sources}

{revision_section}

Rules:
- 3 to 8 requirements, IDs R1..Rn. Each is one sentence that a test can check objectively.
- State exact names, signatures, parameter names, defaults, error message text and exit codes.
- Do not use vague words: appropriate, gracefully, etc., as needed, and so on, reasonable, properly.
- public_api: exact Python signatures of every new or changed public element.
- At least 2 examples with exact code and exact expected output.
- Constraints must include: "All existing behaviour not mentioned here must keep working." and "The repository is at /app."
- Never mention tests, hidden files, reference solutions, graders or this pipeline.


Return ONLY a JSON object matching this schema: {schema}
