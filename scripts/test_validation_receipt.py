"""Synthetic Git repositories exercise evidence, failures and identity drift."""

import json
import importlib.util
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

TOOL = Path(__file__).with_name('validation-receipt.py')


class ReceiptTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.repo = self.root / 'source'
        self.repo.mkdir()
        for args in [('init', '-q'), ('config', 'user.name', 'Fixture'),
                     ('config', 'user.email', 'fixture@example.invalid')]:
            self.git(*args)
        (self.repo / 'uv.lock').write_text('locked\n')
        self.git('add', '.')
        self.git('commit', '-qm', 'fixture')
        self.output = self.root / 'evidence'
        self.plan = {
            'schema': 'validation-plan.v1',
            'sources': [{'id': 'consumer', 'path': str(self.repo), 'locks': ['uv.lock']}],
            'checks': [self.check('pass', 'print("observed output")')],
        }

    def git(self, *args):
        return subprocess.check_output(['git', '-C', str(self.repo), *args], text=True).strip()

    def check(self, name, code, **options):
        return {'id': name, 'cwd': str(self.repo),
                'argv': [sys.executable, '-B', '-c', code], 'required': True, **options}

    def run_tool(self):
        plan = self.root / 'plan.json'
        plan.write_text(json.dumps(self.plan))
        result = subprocess.run([sys.executable, '-B', str(TOOL), '--manifest', str(plan),
                                 '--output', str(self.output)], capture_output=True, text=True)
        self.assertNotIn('Traceback', result.stderr)
        receipt = self.output / 'receipt.json'
        return result, json.loads(receipt.read_text()) if receipt.exists() else None

    def test_success_binds_clean_revisions_locks_and_logs(self):
        result, receipt = self.run_tool()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(receipt['stage'], 'validated')
        self.assertEqual(receipt['sources_before'], receipt['sources_after'])
        self.assertEqual(receipt['sources_before'][0]['revision'], self.git('rev-parse', 'HEAD'))
        self.assertEqual(len(receipt['sources_before'][0]['locks']['uv.lock']), 64)
        check = receipt['checks'][0]
        self.assertEqual(check['argv'], self.plan['checks'][0]['argv'])
        self.assertEqual(check['exit_code'], 0)
        self.assertIn('observed output', (self.output / check['stdout']).read_text())
        self.assertNotIn('environment', receipt)

    def test_failure_retains_output_and_runs_remaining_checks(self):
        self.plan['checks'].insert(0, self.check('fail', 'import sys; print("bad"); sys.exit(7)'))
        result, receipt = self.run_tool()
        self.assertEqual(result.returncode, 1)
        self.assertEqual(receipt['stage'], 'candidate')
        self.assertEqual([c['status'] for c in receipt['checks']], ['failed', 'passed'])
        self.assertEqual(receipt['checks'][0]['exit_code'], 7)

    def test_required_skip_cannot_validate(self):
        self.plan['checks'][0]['skip_reason'] = 'tool unavailable'
        result, receipt = self.run_tool()
        self.assertEqual(result.returncode, 1)
        self.assertEqual(receipt['checks'][0]['status'], 'skipped')
        self.assertIsNone(receipt['checks'][0]['exit_code'])

    def test_optional_failure_is_visible_and_does_not_replace_required_checks(self):
        self.plan['checks'].append(self.check('advisory', 'raise SystemExit(3)', required=False))
        result, receipt = self.run_tool()
        self.assertEqual(result.returncode, 0)
        self.assertEqual(receipt['checks'][1]['status'], 'failed')
        self.assertTrue(receipt['limitations'])

    def test_lock_and_worktree_drift_prevent_validation(self):
        self.plan['checks'][0] = self.check('drift', 'from pathlib import Path; Path("uv.lock").write_text("changed")')
        result, receipt = self.run_tool()
        self.assertEqual(result.returncode, 1)
        self.assertIn('source_identity_changed', receipt['blockers'])

    def test_dirty_initial_source_cannot_validate(self):
        (self.repo / 'untracked').write_text('work in progress')
        result, receipt = self.run_tool()
        self.assertEqual(result.returncode, 1)
        self.assertIn('source_not_clean', receipt['blockers'])

    def test_hidden_index_flags_cannot_validate_modified_or_unchanged_tracked_source(self):
        source = self.repo / 'source.py'
        source.write_text('VALUE = "committed"\n')
        self.git('add', 'source.py')
        self.git('commit', '-qm', 'tracked source')
        for flag in ('--assume-unchanged', '--skip-worktree'):
            for modified in (False, True):
                with self.subTest(flag=flag, modified=modified):
                    self.git('update-index', flag, 'source.py')
                    if modified:
                        source.write_text('VALUE = "hidden modification"\n')
                    try:
                        self.assertEqual(self.git('status', '--porcelain'), '')
                        self.output = self.root / (flag[2:] + str(modified))
                        index_before = (self.repo / '.git/index').read_bytes()
                        result, receipt = self.run_tool()
                        self.assertEqual(result.returncode, 1)
                        self.assertEqual(receipt['stage'], 'candidate')
                        self.assertIn('source_index_flags_hide_content', receipt['blockers'])
                        self.assertEqual(receipt['sources_before'][0]['hidden_index_entries'][0]['path'], 'source.py')
                        self.assertEqual(self.git('ls-files', '-v', 'source.py')[0], 'h' if flag == '--assume-unchanged' else 'S')
                        self.assertEqual((self.repo / '.git/index').read_bytes(), index_before)
                    finally:
                        self.git('update-index', '--no-assume-unchanged', '--no-skip-worktree', 'source.py')
                        source.write_text('VALUE = "committed"\n')

    def test_enabling_hidden_index_flags_during_check_blocks_validation(self):
        self.plan['checks'][0] = self.check('hide-source',
            'import subprocess; subprocess.run(["git", "update-index", "--assume-unchanged", "uv.lock"], check=True)')
        result, receipt = self.run_tool()
        self.assertEqual(result.returncode, 1)
        self.assertIn('source_index_flags_hide_content', receipt['blockers'])
        self.assertIn('source_identity_changed', receipt['blockers'])

    def test_sparse_checkout_cannot_claim_complete_clean_source(self):
        directory = self.repo / 'included'
        directory.mkdir()
        (directory / 'source.py').write_text('included\n')
        omitted = self.repo / 'omitted'
        omitted.mkdir()
        (omitted / 'source.py').write_text('not checked out\n')
        self.git('add', '.')
        self.git('commit', '-qm', 'sparse fixture')
        self.git('sparse-checkout', 'set', '--cone', 'included')
        self.assertEqual(self.git('status', '--porcelain'), '')
        result, receipt = self.run_tool()
        self.assertEqual(result.returncode, 1)
        self.assertIn('source_index_flags_hide_content', receipt['blockers'])
        self.assertTrue(any(e['path'] == 'omitted/source.py' for e in receipt['sources_before'][0]['hidden_index_entries']))

    def test_nested_submodule_hidden_flags_block_validation(self):
        donor = self.root / 'donor'
        middle = self.root / 'middle'
        for repo in (donor, middle):
            repo.mkdir()
            for args in [('init', '-q'), ('config', 'user.name', 'Fixture'),
                         ('config', 'user.email', 'fixture@example.invalid')]:
                subprocess.run(['git', '-C', str(repo), *args], check=True)
            (repo / 'tracked').write_text('committed\n')
            subprocess.run(['git', '-C', str(repo), 'add', '.'], check=True)
            subprocess.run(['git', '-C', str(repo), 'commit', '-qm', 'fixture'], check=True)
        subprocess.run(['git', '-C', str(middle), '-c', 'protocol.file.allow=always',
                        'submodule', 'add', '-q', str(donor), 'child'], check=True)
        subprocess.run(['git', '-C', str(middle), 'commit', '-qam', 'nested fixture'], check=True)
        self.git('-c', 'protocol.file.allow=always', 'submodule', 'add', '-q', str(middle), 'module')
        self.git('-c', 'protocol.file.allow=always', 'submodule', 'update', '--init', '--recursive')
        self.git('commit', '-qam', 'root submodule fixture')
        nested = self.repo / 'module/child'
        subprocess.run(['git', '-C', str(nested), 'update-index', '--assume-unchanged', 'tracked'], check=True)
        (nested / 'tracked').write_text('hidden modification\n')
        self.assertEqual(self.git('status', '--porcelain', '--ignore-submodules=none'), '')
        for active in (True, False):
            with self.subTest(active=active):
                self.git('config', 'submodule.module.active', str(active).lower())
                self.output = self.root / ('submodule-active-' + str(active))
                result, receipt = self.run_tool()
                self.assertEqual(result.returncode, 1)
                if active:
                    self.assertIn('source_index_flags_hide_content', receipt['blockers'])
                    self.assertTrue(any(e['path'] == 'module/child/tracked' for e in receipt['sources_before'][0]['hidden_index_entries']))
                else:
                    self.assertIn('source_submodules_unavailable', receipt['blockers'])

    def test_uninitialized_submodule_is_unavailable_source_evidence(self):
        donor = self.root / 'donor'
        donor.mkdir()
        subprocess.run(['git', 'clone', '-q', str(self.repo), str(donor / 'source')], check=True)
        self.git('-c', 'protocol.file.allow=always', 'submodule', 'add', '-q', str(donor / 'source'), 'module')
        self.git('commit', '-qam', 'submodule fixture')
        # Deinit only this test-owned fixture, never a workspace source.
        self.git('submodule', 'deinit', 'module')
        self.assertEqual(self.git('status', '--porcelain'), '')
        result, receipt = self.run_tool()
        self.assertEqual(result.returncode, 1)
        self.assertIn('source_submodules_unavailable', receipt['blockers'])

    def test_commit_drift_even_when_clean_prevents_validation(self):
        self.plan['checks'][0] = self.check('commit',
            'import subprocess; subprocess.run(["git", "commit", "--allow-empty", "-qm", "new revision"], check=True)')
        result, receipt = self.run_tool()
        self.assertEqual(result.returncode, 1)
        self.assertIn('source_identity_changed', receipt['blockers'])
        self.assertEqual(receipt['sources_after'][0]['status'], '')

    def test_missing_executable_is_recorded_as_unavailable(self):
        self.plan['checks'][0]['argv'] = [str(self.root / 'missing-executable')]
        result, receipt = self.run_tool()
        self.assertEqual(result.returncode, 1)
        self.assertEqual(receipt['checks'][0]['status'], 'unavailable')
        self.assertIsNone(receipt['checks'][0]['exit_code'])

    def test_optional_skip_and_synthetic_scope_are_preserved(self):
        self.plan['evidence_kind'] = 'synthetic-rehearsal'
        self.plan['checks'].append(self.check('optional', 'print("must not run")',
                                             required=False, skip_reason='not in this rehearsal'))
        result, receipt = self.run_tool()
        self.assertEqual(result.returncode, 0)
        self.assertEqual(receipt['evidence_kind'], 'synthetic-rehearsal')
        self.assertEqual(receipt['checks'][1]['status'], 'skipped')
        self.assertEqual(receipt['plan'], self.plan)

    def test_submitted_plan_preserves_path_aliases_but_execution_records_resolved_paths(self):
        self.plan['sources'][0]['path'] += '/.'
        self.plan['checks'][0]['cwd'] += '/.'
        result, receipt = self.run_tool()
        self.assertEqual(result.returncode, 0)
        self.assertEqual(receipt['plan'], self.plan)
        self.assertEqual(receipt['checks'][0]['cwd'], str(self.repo.resolve()))
        self.assertEqual(receipt['sources_before'][0]['path'], str(self.repo.resolve()))

    def test_missing_lock_or_unknown_stage_rejected_before_execution(self):
        self.plan['stage'] = 'deployed'
        result, receipt = self.run_tool()
        self.assertEqual(result.returncode, 2)
        self.assertIsNone(receipt)
        del self.plan['stage']
        self.plan['sources'][0]['locks'] = ['missing.lock']
        result, receipt = self.run_tool()
        self.assertEqual(result.returncode, 2)
        self.assertIsNone(receipt)

    def test_existing_output_is_preserved(self):
        self.output.mkdir()
        (self.output / 'receipt.json').write_text('retain me')
        result, _ = self.run_tool_without_read()
        self.assertEqual(result.returncode, 2)
        self.assertEqual((self.output / 'receipt.json').read_text(), 'retain me')

    def run_tool_without_read(self):
        plan = self.root / 'plan.json'
        plan.write_text(json.dumps(self.plan))
        result = subprocess.run([sys.executable, '-B', str(TOOL), '--manifest', str(plan),
                                 '--output', str(self.output)], capture_output=True, text=True)
        return result, None

    def test_source_output_and_parent_traversal_locks_are_rejected(self):
        self.output = self.repo / 'results'
        result, receipt = self.run_tool()
        self.assertEqual(result.returncode, 2)
        self.assertIsNone(receipt)
        self.output = self.root / 'evidence'
        self.plan['sources'][0]['locks'] = ['../plan.json']
        result, receipt = self.run_tool()
        self.assertEqual(result.returncode, 2)

    def test_other_worktree_git_metadata_and_bare_outputs_are_rejected_before_execution(self):
        other = self.root / 'other'
        bare = self.root / 'bare.git'
        subprocess.run(['git', 'clone', '-q', str(self.repo), str(other)], check=True)
        subprocess.run(['git', 'init', '--bare', '-q', str(bare)], check=True)
        marker = self.root / 'must-not-run'
        self.plan['checks'][0] = self.check('must-not-run',
            f'from pathlib import Path; Path({str(marker)!r}).write_text("executed")')
        for base in (other, other / '.git', bare):
            with self.subTest(destination=str(base)):
                self.output = base / 'new-parent' / 'new-output'
                result, receipt = self.run_tool()
                self.assertEqual(result.returncode, 2)
                self.assertIsNone(receipt)
                self.assertFalse(self.output.parent.exists())
                self.assertFalse(marker.exists())

    def test_no_required_checks_is_invalid(self):
        self.plan['checks'][0]['required'] = False
        result, receipt = self.run_tool()
        self.assertEqual(result.returncode, 2)
        self.assertIsNone(receipt)

    def test_case_colliding_check_ids_are_rejected_on_all_platforms(self):
        self.plan['checks'].append(self.check('PASS', 'print("collision")'))
        result, receipt = self.run_tool()
        self.assertEqual(result.returncode, 2)
        self.assertIsNone(receipt)

    def test_git_submodule_ignore_cannot_hide_source_drift(self):
        donor = self.root / 'donor'
        donor.mkdir()
        for args in [('init', '-q'), ('config', 'user.name', 'Fixture'),
                     ('config', 'user.email', 'fixture@example.invalid')]:
            subprocess.run(['git', '-C', str(donor), *args], check=True)
        (donor / 'tracked').write_text('original')
        subprocess.run(['git', '-C', str(donor), 'add', '.'], check=True)
        subprocess.run(['git', '-C', str(donor), 'commit', '-qm', 'child'], check=True)
        self.git('-c', 'protocol.file.allow=always', 'submodule', 'add', '-q', str(donor), 'child')
        self.git('commit', '-qam', 'submodule fixture')
        self.git('config', 'submodule.child.ignore', 'all')
        self.plan['checks'][0] = self.check('child-drift',
            'from pathlib import Path; Path("child/tracked").write_text("changed")')
        result, receipt = self.run_tool()
        self.assertEqual(result.returncode, 1)
        self.assertIn('source_identity_changed', receipt['blockers'])
        self.assertIn('child', receipt['sources_after'][0]['status'])

    def test_windows_batch_entrypoint_is_rejected_even_when_resolved_from_path(self):
        spec = importlib.util.spec_from_file_location('validation_receipt', TOOL)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.plan['checks'][0]['argv'] = ['fixture', '&', 'echo']
        with patch.object(module.sys, 'platform', 'win32'), patch.object(module.shutil, 'which', return_value='C:/fixture.CMD'):
            with self.assertRaisesRegex(ValueError, 'batch entry points'):
                module.prepare(self.plan)

    def test_timeout_retains_failure_receipt(self):
        self.plan['checks'][0] = self.check('timeout', 'import time; time.sleep(5)', timeout_seconds=0.05)
        result, receipt = self.run_tool()
        self.assertEqual(result.returncode, 1)
        self.assertEqual(receipt['checks'][0]['status'], 'timeout')


if __name__ == '__main__':
    unittest.main()
