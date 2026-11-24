"""Check the frozen local baseline without starting runners or simulations."""
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[2]
BUNDLE = Path(__file__).resolve().parent


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_text())


def verify():
    baseline = load(BUNDLE / 'baseline.json')
    for group, directory in (('evidence_sha256', BUNDLE), ('evaluator_source_sha256', ROOT)):
        for name, expected in baseline[group].items():
            if sha(directory / name) != expected:
                raise ValueError(f'Frozen file changed: {directory / name}')
    for profile in baseline['profiles'].values():
        if sha(ROOT / profile['path']) != profile['sha256']:
            raise ValueError(f"Scoring profile changed: {profile['path']}")
    vague = load(ROOT / 'evaluator/references/fodo-vague.json')
    if vague['shared_optics_sha256'] != baseline['profiles']['fodo-precise']['sha256']:
        raise ValueError('Vague FODO shared optics hash changed')
    # The reviewed release changes provenance, not scoring values.
    for name in baseline['profiles']:
        original = load(BUNDLE / 'pilot-profiles' / (name + '.json'))
        current = load(ROOT / 'evaluator/references' / (name + '.json'))
        for key, value in original.items():
            if key not in ('status', 'shared_optics_sha256') and current.get(key) != value:
                raise ValueError(f'Scoring value changed: {name}.{key}')
    agent = ROOT.parent / 'accelerator-agent'
    def git(*args):
        return subprocess.check_output(['git', '-C', str(agent), *args])
    if git('rev-parse', 'HEAD').decode().strip() != baseline['agent_revision']:
        raise ValueError('Agent checkout moved from the official revision')
    active = ROOT / 'benchmark-runs/official-20261124'
    roster = load(active / 'cohort.json')
    for item in load(BUNDLE / 'registered-first-round.json')['attempts']:
        matches = [x for x in roster['attempts'] if x['id'] == item['id']]
        if len(matches) != 1 or any(matches[0].get(k) != v for k, v in item.items()):
            raise ValueError(f"Official registration changed: {item['id']}")
        prompt = f"benchmarks/{item['benchmark']}/input-prompt.md"
        committed = hashlib.sha256(git('show', baseline['agent_revision'] + ':' + prompt)).hexdigest()
        if sha(agent / prompt) != item['prompt_sha256'] or committed != item['prompt_sha256']:
            raise ValueError(f'Prompt changed: {prompt}')
        for name, expected in item.get('prompt_attachments_sha256', {}).items():
            if sha(agent / 'benchmarks/dba-lattice' / name) != expected:
                raise ValueError(f'Prompt attachment changed: {name}')
    for runner, spec in baseline['runners'].items():
        for directory in (active, BUNDLE):
            if sha(directory / (runner + '.json')) != spec['config_sha256']:
                raise ValueError(f'Runner configuration changed: {runner}')
        config = load(active / (runner + '.json'))
        runtime = Path.home() / '.local/share/evaluator/runtimes' / config['runtime']
        if load(runtime / 'prepared.json') != spec['runtime_manifest']:
            raise ValueError(f'Prepared runtime changed: {runner}')
    print('Official baseline verified: eight registrations, prompts, attachments, runtimes, scorer and references.')


if __name__ == '__main__':
    try:
        verify()
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
        raise SystemExit(f'Baseline verification failed: {exc}')
