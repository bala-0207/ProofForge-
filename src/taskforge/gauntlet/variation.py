"""G9 metrics: file Jaccard, TF-IDF cosine, test-identifier overlap (pure Python)."""
from __future__ import annotations

import ast
import math
import re
from collections import Counter
from itertools import combinations

COMMON_IDENTS = {"click", "CliRunner", "runner", "result", "invoke", "output", "exit_code", "pytest",
                 "tmp_path", "cli", "main", "self", "str", "int", "len", "True", "False", "None",
                 "command", "option", "argument", "echo", "raises", "exception", "ctx", "value"}


def jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a | b else 0.0


def tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z][a-z0-9_]{2,}", text.lower())


def tfidf_vectors(docs: list[str]) -> list[dict[str, float]]:
    toks = [Counter(tokenize(d)) for d in docs]
    n = len(docs)
    df = Counter(t for c in toks for t in c)
    vecs = []
    for c in toks:
        total = sum(c.values()) or 1
        vecs.append({t: (f / total) * (math.log((1 + n) / (1 + df[t])) + 1) for t, f in c.items()})
    return vecs


def cosine(a: dict[str, float], b: dict[str, float]) -> float:
    dot = sum(v * b.get(k, 0.0) for k, v in a.items())
    na = math.sqrt(sum(v * v for v in a.values()))
    nb = math.sqrt(sum(v * v for v in b.values()))
    return dot / (na * nb) if na and nb else 0.0


def test_identifiers(source: str) -> set[str]:
    idents = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Name):
            idents.add(node.id)
        elif isinstance(node, ast.Attribute):
            idents.add(node.attr)
        elif isinstance(node, ast.alias):
            idents.add(node.asname or node.name.split(".")[-1])
    return idents - COMMON_IDENTS


test_identifiers.__test__ = False  # not a pytest test


def pair_metrics(items: list[dict]) -> dict[tuple[str, str], dict]:
    """items: {id, files:set, instruction:str, tests:str}. Cosine uses IDF over the given set."""
    vecs = dict(zip([i["id"] for i in items], tfidf_vectors([i["instruction"] for i in items])))
    idents = {i["id"]: test_identifiers(i["tests"]) for i in items}
    out = {}
    for a, b in combinations(items, 2):
        out[(a["id"], b["id"])] = {
            "file_jaccard": round(jaccard(set(a["files"]), set(b["files"])), 3),
            "text_cosine": round(cosine(vecs[a["id"]], vecs[b["id"]]), 3),
            "test_overlap": round(jaccard(idents[a["id"]], idents[b["id"]]), 3),
        }
    return out


def pair_ok(m: dict, v) -> bool:
    return (m["file_jaccard"] <= v.max_file_jaccard and m["text_cosine"] <= v.max_text_cosine
            and m["test_overlap"] <= v.max_test_overlap)


def distance(m: dict) -> float:
    return ((1 - m["file_jaccard"]) + (1 - m["text_cosine"]) + (1 - m["test_overlap"])) / 3
