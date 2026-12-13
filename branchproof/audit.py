"""Replay without a server. Rebuild frozen report and interactive data deterministically."""
import argparse
import hashlib
import json
from pathlib import Path
from .check import check_worlds, exhaustive, require
from .core import fixed_ceiling
from .cues import measure as cue_report
from .engine import ARMS, baseline, evaluate
from .generate import suite
from .model import Journal, digest
from .report import describe, paired, random_ceiling
from .rotate import measure

RELEASE = ('qwen-1.5b', 'qwen-7b')


def file_hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def replay(directory, tasks):
    spec = json.loads((directory / 'config.json').read_text())
    require(spec['tasks_sha256'] == digest([t.to_dict() for t in tasks]), 'suite hash mismatch')
    journal = Journal(directory / 'calls.jsonl', spec['model'], spec['grammar'])
    trees = {arm: [] for arm in ARMS}
    for t in tasks:
        for arm in ARMS:
            result = evaluate(t, journal.policy(arm))
            check_worlds(t, result)
            trees[arm].append(result)
    journal.check()
    return trees, len(journal.calls)


def suite_for(directory):
    spec = json.loads((directory / 'config.json').read_text())
    return list(suite(spec['seed'], spec['per_family']))


def build(directories, release=False):
    tasks = suite_for(directories[0])
    trees = {}
    for name in ('oracle', 'greedy'):
        trees[name] = [baseline(t, name) for t in tasks]
        for t, r in zip(tasks, trees[name]):
            check_worlds(t, r)
            if name == 'oracle':
                require(exhaustive(t) == (r['count']['certified'], r['count']['paid']),
                        'independent enumeration mismatch at ' + t.uid)
    report = dict(tables=len(tasks)//2, layouts=len(tasks), worlds=len(tasks)*8,
                  tasks_sha256=digest([t.to_dict() for t in tasks]),
                  fixed=sum(fixed_ceiling(t) for t in tasks),
                  random_expected=float(sum(random_ceiling(t) for t in tasks)),
                  calls={}, comparisons={}, followed_up={}, files={})
    rotations = {}
    for directory in directories:
        results, count = replay(directory, tasks)
        model = directory.name
        report['calls'][model] = dict(main=count)
        report['comparisons'][model] = {a + '_to_' + b: paired(tasks, results[a], results[b])
                                         for a, b in zip(ARMS, ARMS[1:])}
        for arm in ARMS:
            trees[model + '/' + arm] = results[arm]
        if release:
            spec = json.loads((directory / 'config.json').read_text())
            require(model == spec['model'] and spec['grammar'], 'release config mismatch')
            log = Journal(directory / 'rotations.jsonl', model)
            followup = measure(log)
            rotations[model] = followup.pop('groups')
            cues = Journal(directory/'cues.jsonl', model)
            summary, details = cue_report(cues, rotations[model])
            for i, table in enumerate(rotations[model]):
                table.update({cue: seq[i] for cue, seq in details.items()})
            followup['cues'] = summary
            report['calls'][model]['cue'] = len(cues.calls)
            report['followed_up'][model] = followup
            report['calls'][model]['rotation'] = len(log.calls)
            for file in ('config.json', 'calls.jsonl', 'rotations.jsonl', 'cues.jsonl'):
                report['files'][str(directory/file)] = file_hash(directory/file)
    report['strategies'] = {key: describe(tasks, rs) for key, rs in trees.items()}
    for name, stats in report['strategies'].items():
        c = stats['total']
        print(f"{name:21} hit {c['hit']:3}  certified {c['certified']:3}/{c['n']}  "
              f"defer {c['deferred']:3}  probe loss {c['lost_probe']:3}")
    return tasks, trees, report, rotations


def pack(tasks, trees, report, rotations):
    """Path -> action; UI recomputes evidence, values and counterexamples locally."""
    return dict(report=report, tasks=[t.to_dict() for t in tasks], rotations=rotations,
                traces={key: [{n['path']: n['action'] for n in r['nodes']} for r in results]
                        for key, results in trees.items()})


def main():
    p = argparse.ArgumentParser(description=__doc__)
    group = p.add_mutually_exclusive_group()
    group.add_argument('--write', action='store_true', help='regenerate the release artifacts')
    group.add_argument('--run', type=Path, help='replay one custom directory')
    p.add_argument('--dump', type=Path, help='also save full per-row and per-node results')
    args = p.parse_args()
    directories = [args.run] if args.run else [Path('runs')/x for x in RELEASE]
    tasks, trees, report, rotations = build(directories, release=not args.run)
    if args.dump:
        args.dump.write_text(json.dumps(dict(report=report, trees=trees), indent=2) + '\n')
    if args.run:
        return
    data = pack(tasks, trees, report, rotations)
    artifacts = {
        Path('runs/summary.json'): json.dumps(report, indent=2, sort_keys=True) + '\n',
        Path('runs/tasks.jsonl'): ''.join(json.dumps(t.to_dict(), sort_keys=True) + '\n' for t in tasks),
        Path('docs/data.js'): 'window.BRANCHPROOF=' + json.dumps(
            data, sort_keys=True, separators=(',', ':')) + ';\n',
    }
    for path, expected in artifacts.items():
        if args.write:
            path.write_bytes(expected.encode())
        else:
            require(path.read_bytes() == expected.encode(), f'release drift: {path}')
    print('PASS: all request keys, tree partitions, counterexamples, oracle optima and release files.')


if __name__ == '__main__':
    main()
