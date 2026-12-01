#!/usr/bin/env python3
"""Run an explicit local check plan and retain private, version-bound evidence."""

from __future__ import annotations

import argparse
import copy
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import time

ID = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_.-]{0,79}$')


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(path, *args):
    result = subprocess.run(['git', '-C', str(path), *args], capture_output=True, text=True,
                            env={**os.environ, 'GIT_OPTIONAL_LOCKS': '0'})
    if result.returncode:
        raise ValueError(f'Git evidence unavailable at {path}')
    return result.stdout.strip()


def snapshot(source):
    root = Path(source['path'])
    # Git status deliberately trusts these index hints and can hide edits. Read
    # them recursively without clearing flags or changing the shared index.
    entries = git(root, 'ls-files', '-v', '-z', '--recurse-submodules').split('\0')
    hidden = [{'flag': entry[0], 'path': entry[2:]} for entry in entries
              if entry and (entry[0].islower() or entry[0] == 'S')]
    unavailable = [line for line in git(root, 'submodule', 'status', '--recursive').splitlines()
                   if line.startswith('-')]
    locks = {}
    for name in source['locks']:
        target = (root / name).resolve()
        if not target.is_relative_to(root) or not target.is_file():
            raise ValueError(f'Lock unavailable or outside source: {name}')
        locks[name] = digest(target)
    return {'id': source['id'], 'path': str(root),
            'revision': git(root, 'rev-parse', 'HEAD'),
            'status': git(root, 'status', '--porcelain=v1', '--untracked-files=all', '--ignore-submodules=none'),
            'hidden_index_entries': hidden,
            'unavailable_submodules': unavailable,
            'locks': locks}


def checked_keys(item, allowed, description):
    if not isinstance(item, dict) or set(item) - set(allowed):
        raise ValueError(f'Invalid or unknown {description} fields')


def absolute_path(value, description):
    if not isinstance(value, str) or not Path(value).is_absolute():
        raise ValueError(f'{description} must be an absolute path')
    return Path(value).resolve()


def prepare(raw):
    # Resolve execution paths on a copy: Windows short names and symlink aliases
    # must not rewrite the submitted plan retained for reproduction.
    raw = copy.deepcopy(raw)
    checked_keys(raw, ['schema', 'sources', 'checks', 'evidence_kind'], 'plan')
    if raw.get('schema') != 'validation-plan.v1':
        raise ValueError('Expected validation-plan.v1')
    if raw.get('evidence_kind', 'local-validation') not in ('local-validation', 'synthetic-rehearsal'):
        raise ValueError('Unsupported evidence_kind; deployment needs separate operator evidence')
    sources, checks = raw.get('sources'), raw.get('checks')
    if not isinstance(sources, list) or not sources or not isinstance(checks, list) or not checks:
        raise ValueError('At least one source and check are required')
    identifiers = set()
    for source in sources:
        checked_keys(source, ['id', 'path', 'locks'], 'source')
        identifier = source.get('id')
        if not isinstance(identifier, str) or not ID.fullmatch(identifier) or identifier.casefold() in identifiers:
            raise ValueError('Source ids must be unique safe names')
        identifiers.add(identifier.casefold())
        root = absolute_path(source.get('path'), 'Source path')
        if Path(git(root, 'rev-parse', '--show-toplevel')).resolve() != root:
            raise ValueError('Source path must identify a Git checkout root')
        locks = source.get('locks')
        if not isinstance(locks, list) or len(set(map(str, locks))) != len(locks):
            raise ValueError('Source locks must be a list of unique relative paths')
        for name in locks:
            if not isinstance(name, str) or not name or Path(name).is_absolute() or '..' in Path(name).parts:
                raise ValueError('Lock paths must stay inside their source')
        source['path'] = str(root)
    identifiers = set()
    for check in checks:
        checked_keys(check, ['id', 'cwd', 'argv', 'required', 'skip_reason', 'timeout_seconds'], 'check')
        identifier = check.get('id')
        if not isinstance(identifier, str) or not ID.fullmatch(identifier) or identifier.casefold() in identifiers:
            raise ValueError('Check ids must be unique safe names')
        identifiers.add(identifier.casefold())
        cwd = absolute_path(check.get('cwd'), 'Check cwd')
        if not cwd.is_dir():
            raise ValueError('Check cwd must exist')
        check['cwd'] = str(cwd)
        argv = check.get('argv')
        if not isinstance(argv, list) or not argv or any(not isinstance(a, str) or '\0' in a for a in argv):
            raise ValueError('Check argv must be a nonempty string array')
        executable = shutil.which(argv[0]) or argv[0]
        if sys.platform == 'win32' and Path(executable).suffix.lower() in ('.bat', '.cmd'):
            raise ValueError('Windows batch entry points are not supported; select an interpreter explicitly')
        if type(check.get('required')) is not bool:
            raise ValueError('Each check must explicitly declare required')
        if 'skip_reason' in check and (not isinstance(check['skip_reason'], str) or not check['skip_reason'].strip()):
            raise ValueError('A skipped check needs a nonempty reason')
        timeout = check.get('timeout_seconds', 1800)
        if type(timeout) not in (int, float) or not 0 < timeout <= 86400:
            raise ValueError('Check timeout_seconds must be in (0, 86400]')
    if not any(c['required'] for c in checks):
        raise ValueError('At least one required check is necessary')
    return raw


def private_file(path, mode='w'):
    return os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), mode)


def save(output, receipt):
    target = output / 'receipt.json'
    # This file is created only inside a fresh task-owned directory.
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
    with os.fdopen(os.open(target, flags, 0o600), 'w') as stream:
        json.dump(receipt, stream, indent=2)
        stream.write('\n')


def run_check(check, output):
    record = {**check, 'started_at': timestamp(), 'exit_code': None,
              'status': 'skipped' if 'skip_reason' in check else 'not_run'}
    if 'skip_reason' in check:
        record['finished_at'] = timestamp()
        return record
    start = time.monotonic()
    record['stdout'] = f'{check["id"]}.stdout.log'
    record['stderr'] = f'{check["id"]}.stderr.log'
    with private_file(output / record['stdout'], 'wb') as stdout, private_file(output / record['stderr'], 'wb') as stderr:
        try:
            result = subprocess.run(check['argv'], cwd=check['cwd'], stdout=stdout, stderr=stderr,
                                    timeout=check.get('timeout_seconds', 1800))
            record.update(exit_code=result.returncode, status='passed' if result.returncode == 0 else 'failed')
        except subprocess.TimeoutExpired:
            record['status'] = 'timeout'
        except OSError as exc:
            record.update(status='unavailable', error=str(exc))
        except KeyboardInterrupt:
            record['status'] = 'interrupted'
    record.update(finished_at=timestamp(), duration_seconds=round(time.monotonic() - start, 3))
    return record


def run(plan, output, manifest_sha, submitted_plan):
    before = [snapshot(source) for source in plan['sources']]
    if output.exists():
        raise ValueError('Output already exists; use a new task directory')
    # Refuse generated evidence inside any checkout, including the tool checkout.
    ancestor = output.parent
    while not ancestor.exists():
        ancestor = ancestor.parent
    probe = subprocess.run(['git', '-C', str(ancestor), 'rev-parse', '--is-inside-work-tree'],
                           capture_output=True, text=True)
    if probe.returncode == 0 and probe.stdout.strip() == 'true':
        raise ValueError('Output must be outside source repositories')
    if any(output.is_relative_to(Path(source['path'])) for source in plan['sources']):
        raise ValueError('Output must be outside source repositories')
    output.mkdir(parents=True, mode=0o700, exist_ok=False)
    receipt = {'schema': 'validation-receipt.v1', 'stage': 'candidate',
               'evidence_kind': plan.get('evidence_kind', 'local-validation'),
               'started_at': timestamp(), 'plan_sha256': manifest_sha,
               'plan': submitted_plan,
               'tool_sha256': digest(Path(__file__)),
               'runtime': {'python': sys.version, 'platform': platform.platform()},
               'sources_before': before, 'checks': [], 'blockers': [],
               'limitations': ['Only declared commands and source/lock identities are observed.',
                               'Installed dependencies, test skips and assertion quality require review.',
                               'This receipt does not establish deployment or live recovery.']}
    save(output, receipt)
    try:
        for check in plan['checks']:
            receipt['checks'].append(run_check(check, output))
            save(output, receipt)
            if receipt['checks'][-1]['status'] == 'interrupted':
                break
    finally:
        try:
            after = [snapshot(source) for source in plan['sources']]
            receipt['sources_after'] = after
            if after != before:
                receipt['blockers'].append('source_identity_changed')
            if any(source['status'] for source in [*before, *after]):
                receipt['blockers'].append('source_not_clean')
            if any(source['hidden_index_entries'] for source in [*before, *after]):
                receipt['blockers'].append('source_index_flags_hide_content')
            if any(source['unavailable_submodules'] for source in [*before, *after]):
                receipt['blockers'].append('source_submodules_unavailable')
        except (OSError, ValueError) as exc:
            receipt['sources_after'] = None
            receipt['blockers'].append('source_evidence_unavailable')
            receipt['source_error'] = str(exc)
        results = {check['id']: check for check in receipt['checks']}
        if len(results) != len(plan['checks']) or any(c['status'] == 'interrupted' for c in receipt['checks']):
            receipt['blockers'].append('execution_incomplete')
        if any(c['required'] and results.get(c['id'], {}).get('status') != 'passed' for c in plan['checks']):
            receipt['blockers'].append('required_checks_incomplete')
        if not receipt['blockers']:
            receipt['stage'] = 'validated'
        receipt['finished_at'] = timestamp()
        save(output, receipt)
    return 0 if receipt['stage'] == 'validated' else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    try:
        content = args.manifest.read_bytes()
        submitted_plan = json.loads(content)
        plan = prepare(submitted_plan)
        return run(plan, args.output.expanduser().resolve(), hashlib.sha256(content).hexdigest(), submitted_plan)
    except (OSError, ValueError, TypeError) as exc:
        print(f'Validation evidence unavailable: {exc}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
