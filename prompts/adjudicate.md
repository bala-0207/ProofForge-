A reference implementation and a test were written independently from the same requirement document. The test fails. Decide who is wrong.

Requirement document:
{instruction}

Failing test:
{test_source}

Failure output:
{traceback}

Implementation patch:
{patch}

Answer:
- impl_wrong: the implementation contradicts a specific requirement. Cite it.
- test_wrong: the test asserts something the document does not state, or states differently. Cite the requirement it misreads.
- spec_ambiguous: the document allows both readings.
Give fix_instructions that tell the responsible author exactly what to change.
Several tests may fail for different reasons. If your verdict is impl_wrong but some failing tests also assert behaviour the document does not state, name those tests and what to change in test_fix_instructions; otherwise leave it empty.


Return ONLY a JSON object matching this schema: {schema}
