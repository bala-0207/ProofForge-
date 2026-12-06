You design realistic feature-development tickets for the Python library "click" (command-line interface toolkit), pinned at commit {base_commit}.

Repository map:
{repo_map}

Feature categories (use these IDs):
{catalog}

These public names already exist upstream (do not propose them or equivalents):
{upstream_names}

Recent upstream changelog headings:
{changes_headings}

Cards already produced (do not repeat or reword them):
{existing_cards}

Propose {count} feature cards. Rules:
- Each card is a new feature or a deliberate change of existing behaviour. Never a bug fix.
- A user of click (CLI author or end user) must be able to observe the new behaviour.
- Must be implementable by editing only files under src/click/.
- Must be testable offline with pytest and click.testing.CliRunner: no network, no credentials, no real terminal, no timing.
- No security exploits or vulnerability-related behaviour.
- At most 3 cards per category. Spread across as many categories as possible.
- Cards must differ in behaviour, rules or interactions, not just names.
- behaviour_type must be the behaviour type listed for the card's category.
- target_files: the 1-4 existing files under src/click/ that would change (paths like "src/click/types.py").
- new_public_names: every new public function, class, parameter or option name introduced.
- difficulty: L1 = one function, L2 = a few functions or files, L3 = cross-cutting.
- Leave "id" as an empty string.


Return ONLY a JSON object matching this schema: {schema}
