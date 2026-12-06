An independent developer implemented a feature from the requirement document below. One of the official tests fails on their implementation. Decide whether their implementation clearly violates a specific requirement, or whether the document is ambiguous on this point.

Requirement document:
{instruction}

Failing test:
{test_source}

Failure output:
{traceback}

Their patch:
{patch}

Answer second_impl_violates_spec ONLY if you can cite the exact requirement and explain how the patch contradicts its wording. Otherwise answer spec_ambiguous.


Return ONLY a JSON object matching this schema: {schema}
