"""Minimal offline CLI; accepts only the checked-in synthetic configuration."""
import argparse
import json
from pathlib import Path
from .contracts import RunMetadata
from .offline import FIXTURE, DisabledHybridPolicy, FakeLoader, FakeNER, FakeRetrieval, IdentityEnrichment, LexicalRanker
from .pipeline import freeze_candidates, run_rankers


def _config(path: str) -> dict[str, str]:
    # The fixture YAML deliberately uses a JSON-compatible YAML subset.
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if data != {"name": "offline_smoke", "dataset": "synthetic", "network": False,
                "hybrid": False, "ranker": "lexical_fake"}:
        raise ValueError("Only the synthetic offline_smoke configuration is supported")
    return data


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="catulo_el")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("validate-data")
    run = sub.add_parser("run")
    run.add_argument("--config", required=True)
    args = parser.parse_args(argv)
    if args.command == "validate-data":
        print(json.dumps({"dataset": "synthetic", "valid": True, "mentions": len(FIXTURE)}, sort_keys=True))
        return 0
    config = _config(args.config)
    mentions = tuple(mention for poem_id, text in FakeLoader().load()
                     for mention in FakeNER().detect(poem_id, text))
    frozen = freeze_candidates(mentions, FakeRetrieval(), IdentityEnrichment())
    metadata = RunMetadata("offline-smoke-001", config["name"], config["dataset"], config["ranker"])
    decisions = run_rankers(frozen, (LexicalRanker(),), DisabledHybridPolicy(), metadata)
    print(json.dumps({"run_id": metadata.run_id, "decisions": [
        {"mention_id": d.mention_id, "status": d.status.value, "qid": d.qid}
        for d in decisions["lexical_fake"]]}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
