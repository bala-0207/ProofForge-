# Pluralize helper

## Background

CLI authors often print counts such as "3 files". click should offer a small helper for this.

## Requirements

- **R1.** `click.utils.pluralize(count: int, word: str) -> str` returns `f"{count} {word}"` when `count` is 1 and `f"{count} {word}s"` otherwise.

## Public API

- `click.utils.pluralize(count: int, word: str) -> str`

## Examples

### One item

```
from click.utils import pluralize
print(pluralize(1, "file"))
```

Expected output:

```
1 file
```

### Many items

```
print(pluralize(3, "file"))
```

Expected output:

```
3 files
```

## Constraints

- All existing behaviour not mentioned here must keep working.
- The repository is at /app.
