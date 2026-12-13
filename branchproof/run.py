"""Run a complete sweep, or resume the same sweep from disk."""
import argparse
import json
from pathlib import Path
from .engine import ARMS, evaluate
from .generate import suite
from .model import Journal, digest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--model', required=True)
    parser.add_argument('--base-url', default='http://127.0.0.1:8080/v1')
    parser.add_argument('--seed', type=int, default=20261213)
    parser.add_argument('--per-family', type=int, default=12)
    parser.add_argument('--no-grammar', action='store_true', help='for APIs without llama.cpp grammar')
    args = parser.parse_args()
    tasks = list(suite(args.seed, args.per_family))
    spec = dict(model=args.model, grammar=not args.no_grammar, seed=args.seed,
                per_family=args.per_family, tasks_sha256=digest([t.to_dict() for t in tasks]))
    args.directory.mkdir(parents=True, exist_ok=True)
    config = args.directory / 'config.json'
    if config.exists() and json.loads(config.read_text()) != spec:
        parser.error('config mismatch: use a new directory')
    config.write_text(json.dumps(spec, indent=2) + '\n')
    log = Journal(args.directory / 'calls.jsonl', args.model, spec['grammar'], args.base_url)
    for k, t in enumerate(tasks):
        counts = [evaluate(t, log.policy(arm))['count']['certified'] for arm in ARMS]
        print(k + 1, t.uid, 'certified:', *counts, 'unique calls:', len(log.calls), flush=True)
    log.check()


if __name__ == '__main__':
    main()
