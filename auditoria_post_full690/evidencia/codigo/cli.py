"""Minimal offline CLI; accepts only the checked-in synthetic configuration."""
import argparse
import json
from pathlib import Path
from .contracts import RunMetadata
from .dummy_data import DEFAULT_DIR, load_dummy, summarize
from .jaiio_v1 import WikidataCandidateGenerator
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
    validate = sub.add_parser("validate-data")
    validate.add_argument("--dataset", choices=("dummy", "synthetic"), default="dummy")
    validate.add_argument("--data-dir", type=Path, default=DEFAULT_DIR)
    validate.add_argument("--poems-dir", type=Path)
    run = sub.add_parser("run")
    run.add_argument("--config", required=True)
    live = sub.add_parser("wikidata-smoke")
    live.add_argument("--live", action="store_true", required=True)
    live.add_argument("--user-agent", required=True)
    live.add_argument("--query", default="Catullus")
    args = parser.parse_args(argv)
    if args.command == "validate-data":
        if args.dataset == "synthetic":
            result = {"dataset": "synthetic", "valid": True, "mentions": len(FIXTURE)}
        else:
            rows, manifest, poem_texts = load_dummy(args.data_dir, args.poems_dir)
            result = {**summarize(rows, manifest, poem_texts), "valid": True}
        print(json.dumps(result, sort_keys=True))
        return 0
    if args.command == "wikidata-smoke":
        generator = WikidataCandidateGenerator(args.user_agent, allow_network=True)
        print(json.dumps({"query": args.query, "qids": sorted(generator.search(args.query))}, sort_keys=True))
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
