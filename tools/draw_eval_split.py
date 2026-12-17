# Kod: Engelska
# Kommentarer: Svenska
#
# Körs EN gång från root: uv run python tools/draw_eval_split.py
# Skriver eval/test.jsonl och skriver över eval/dev.jsonl

import json
import random
from collections import Counter, defaultdict
from pathlib import Path

from kms.evaluation.harness import EvaluationPair, load_pairs
from kms.ingestion.ingest import build_file_record

EVAL_DIR = Path("eval")
DEV_FILE = EVAL_DIR / "dev.jsonl"
HOLDOUT_FILE = EVAL_DIR / "holdout.jsonl"
NEW_FILE = EVAL_DIR / "new_questions.jsonl"
TEST_FILE = EVAL_DIR / "test.jsonl"

# Samma root som ingestion läser från. build_file_record läser bara sökvägen
REPOS_ROOT = Path("repos_for_data")

# Fast seed, samma filer ger samma dragning varje gång
SEED = 69
# Antal frågor till testet per grupp
TEST_PER_COURSE = 3
TEST_WITHOUT_ANSWER = 5
# Gruppen för frågor utan svar, vid sidan av kurserna
WITHOUT_ANSWER = "without_answer"


# ========== 1: Gruppen för en fråga ==========
def group_of(pair: EvaluationPair) -> str:
    """
    Course of the first expected source, the same course_tag ingestion gives the file.
    """
    if not pair.expected_sources:
        return WITHOUT_ANSWER
    first = REPOS_ROOT / pair.expected_sources[0]
    return build_file_record(first, REPOS_ROOT).course_tag


# ========== 2: Skrivaren ==========
def write_pairs(path: Path, pairs: list[EvaluationPair]) -> None:
    """
    One pair per line in UTF-8 with LF, the form load_pairs reads.
    """
    lines = [json.dumps(pair.model_dump(), ensure_ascii=False) for pair in pairs]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


# ========== 3: Dragningen ==========
def main() -> None:
    if TEST_FILE.exists():
        raise SystemExit(f"{TEST_FILE} already exists. The split is drawn once.")

    dev = load_pairs(DEV_FILE)
    pool = load_pairs(HOLDOUT_FILE) + load_pairs(NEW_FILE)

    # Samma id i två filer ska stoppa körningen
    ids = [pair.id for pair in dev + pool]
    duplicates = sorted({i for i in ids if ids.count(i) > 1})
    if duplicates:
        raise SystemExit(f"Duplicate IDs across files: {duplicates}")

    groups: dict[str, list[EvaluationPair]] = defaultdict(list)
    for pair in pool:
        groups[group_of(pair)].append(pair)

    rng = random.Random(SEED)
    test: list[EvaluationPair] = []
    for group in sorted(groups):
        candidates = sorted(groups[group], key=lambda pair: pair.id)
        k = TEST_WITHOUT_ANSWER if group == WITHOUT_ANSWER else TEST_PER_COURSE
        if len(candidates) < k:
            raise SystemExit(f"{group}: {len(candidates)} in the pool, {k} needed")
        test.extend(rng.sample(candidates, k))

    # Resten av poolen går till dev frågorna
    test_ids = {pair.id for pair in test}
    rest = sorted((p for p in pool if p.id not in test_ids), key=lambda p: p.id)
    new_dev = dev + rest
    test.sort(key=lambda pair: pair.id)

    write_pairs(TEST_FILE, test)
    write_pairs(DEV_FILE, new_dev)

    # Kvittot: antal per grupp i varje fil
    dev_count = Counter(group_of(pair) for pair in new_dev)
    test_count = Counter(group_of(pair) for pair in test)
    for group in sorted(dev_count | test_count):
        print(f"{group:<28} dev {dev_count[group]:>2}  test {test_count[group]:>2}")
    print(f"\n{DEV_FILE}: {len(new_dev)} questions")
    print(f"{TEST_FILE}: {len(test)} questions")


if __name__ == "__main__":
    main()
