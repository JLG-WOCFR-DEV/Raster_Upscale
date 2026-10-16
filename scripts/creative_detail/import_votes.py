"""Import local human ballots immutably; corrections retain the previous ballot."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from datetime import UTC, datetime
from pathlib import Path

PREFERENCES = ("overall", "eyelashes", "skin")
CHANGES = ("identity_expression_change_left", "identity_expression_change_right")
NOTES = ("coherence_left", "coherence_right", "artifacts_left", "artifacts_right", "comment")


def timestamp(value: object) -> datetime:
    if not isinstance(value, str):
        raise ValueError("ISO timestamp required")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("timestamp must include timezone")
    return parsed


def validate_votes(votes: dict, study: dict) -> None:
    if (
        votes.get("schema") != "creative-detail-votes-v1"
        or votes.get("evaluation_id") != study["evaluation_id"]
        or votes.get("reader_slot") != study["reader_slot"]
        or set(votes)
        != {"schema", "evaluation_id", "reader_slot", "reader_id", "locked_at", "answers"}
    ):
        raise ValueError("wrong ballot schema, evaluation or reader slot")
    reader = votes.get("reader_id")
    if not isinstance(reader, str) or not reader.strip() or len(reader) > 200:
        raise ValueError("named human reader required")
    locked_at = timestamp(votes["locked_at"])
    expected = {item["pair_id"]: item["case_id"] for item in study["items"]}
    answers = votes.get("answers")
    if not isinstance(answers, list) or len(answers) != len(expected):
        raise ValueError("one answer per pair required")
    seen = set()
    for row in answers:
        if not isinstance(row, dict) or set(row) != set(PREFERENCES + CHANGES + NOTES) | {
            "pair_id",
            "case_id",
            "recorded_at",
        }:
            raise ValueError("invalid answer fields")
        pair = row["pair_id"]
        if not isinstance(pair, str) or pair in seen or expected.get(pair) != row["case_id"]:
            raise ValueError("unknown, duplicate or mismatched pair")
        seen.add(pair)
        if any(row[name] not in ("left", "right", "tie", "unjudgeable") for name in PREFERENCES):
            raise ValueError("missing or invalid preference")
        if any(row[name] not in ("none", "minor", "major", "unjudgeable") for name in CHANGES):
            raise ValueError("missing or invalid identity/expression assessment")
        if any(not isinstance(row[name], str) or len(row[name]) > 10000 for name in NOTES):
            raise ValueError("notes must be bounded strings")
        if timestamp(row["recorded_at"]) > locked_at:
            raise ValueError("answer recorded after lock")


def import_votes(
    source: Path,
    study_path: Path,
    ledger: Path,
    supersedes: str | None = None,
    reason: str | None = None,
) -> Path:
    # Covers all 32 ballots with the UI's bounded Unicode notes.
    if source.stat().st_size > 8_000_000:
        raise ValueError("ballot exceeds limit")
    raw = source.read_bytes()
    if len(raw) > 8_000_000:
        raise ValueError("ballot exceeds limit")
    votes = json.loads(raw)
    study = json.loads(study_path.read_text())
    validate_votes(votes, study)
    if bool(supersedes) != bool(reason and reason.strip()):
        raise ValueError("correction requires prior receipt hash and reason")
    if supersedes is not None and (
        len(supersedes) != 64 or any(c not in "0123456789abcdef" for c in supersedes)
    ):
        raise ValueError("invalid prior receipt hash")
    ledger.mkdir(parents=True, exist_ok=True)
    lock = ledger / ".import-lock"
    fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    try:
        events = {}
        for path in ledger.glob("*.json"):
            content = path.read_bytes()
            if hashlib.sha256(content).hexdigest() != path.stem:
                raise ValueError("ledger receipt changed")
            events[path.stem] = json.loads(content)
        matching = {
            digest: event
            for digest, event in events.items()
            if (event["votes"]["evaluation_id"], event["votes"]["reader_slot"])
            == (votes["evaluation_id"], votes["reader_slot"])
        }
        # Slots must belong to distinct named readers, including after corrections.
        for event in events.values():
            old = event["votes"]
            if (
                old["evaluation_id"] == votes["evaluation_id"]
                and old["reader_slot"] != votes["reader_slot"]
                and old["reader_id"].strip().casefold() == votes["reader_id"].strip().casefold()
            ):
                raise ValueError("independent reader identities required")
        heads = set(matching) - {event["supersedes"] for event in matching.values()}
        if matching and (
            heads != {supersedes}
            or matching[supersedes]["votes"]["reader_id"] != votes["reader_id"]
        ):
            raise ValueError("existing reader ballot: use an explicit correction of latest receipt")
        if not matching and supersedes:
            raise ValueError("prior receipt does not exist for this reader")
        source_hash = hashlib.sha256(raw).hexdigest()
        if any(event["source_sha256"] == source_hash for event in events.values()):
            raise ValueError("ballot already imported")
        event = {
            "schema": "creative-detail-vote-import-v1",
            "source_sha256": source_hash,
            "study_sha256": hashlib.sha256(study_path.read_bytes()).hexdigest(),
            "imported_at": datetime.now(UTC).isoformat(),
            "supersedes": supersedes,
            "correction_reason": reason,
            "votes": votes,
        }
        content = (json.dumps(event, indent=2, ensure_ascii=False) + "\n").encode()
        target = ledger / f"{hashlib.sha256(content).hexdigest()}.json"
        # Exclusive creation: prior receipts are never overwritten or removed.
        with target.open("xb") as handle:
            handle.write(content)
        return target
    finally:
        os.close(fd)
        lock.unlink()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--votes", type=Path, required=True)
    parser.add_argument("--study", type=Path, required=True)
    parser.add_argument("--ledger", type=Path, required=True)
    parser.add_argument("--supersedes")
    parser.add_argument("--reason")
    args = parser.parse_args()
    print(import_votes(args.votes, args.study, args.ledger, args.supersedes, args.reason))


if __name__ == "__main__":
    main()
