"""Shared, non-scoring issue routing and immutable evaluator evidence access.

Every issue has a disposition, including unknown future error categories. An
inspection is not a proof or permission to repair an experiment in flight.
"""
import copy
import json
import re
from pathlib import Path
from .files import digest, sha

VERSION = 'evaluation-inspection-v2'


class InspectionIntegrityError(RuntimeError):
    """Evidence/source bindings changed; no further model calls are permitted."""


def issue(stage, family, evidence, *, job=None, method=None, recovery=None,
          suppression=None):
    result = dict(stage=stage, family=family, job=job, method=method,
                  evidence_sha256=digest(evidence), evidence=copy.deepcopy(evidence),
                  recovery=copy.deepcopy(recovery), suppression=suppression)
    result['id'] = digest({k: v for k, v in result.items() if k != 'evidence'})
    return result


def inventory(raw, recoveries=()):
    """No closed list of methods/categories can prevent issue registration.

    Already decided design failures and harmless exhaustive subcheck gaps do
    not warrant paid opinion calls. Missing criterion records still do.
    """
    if raw.get('status') == 'REJECTED_INPUT':
        return [issue('admission', 'SUBMISSION_REJECTED', raw,
                      suppression='DETERMINISTIC_SUBMISSION_REJECTION')]
    criteria = raw.get('benchmark_report', {}).get('criteria', [])
    unresolved = [r for r in criteria if r.get('status') != 'DECIDED']
    decisions_complete = bool(criteria) and not unresolved
    found = []
    for row in raw.get('results', []):
        if row.get('status') == 'DECIDED':
            continue
        evidence = row.get('evidence')
        category = evidence.get('category') if isinstance(evidence, dict) else None
        category = category or ('EXECUTION_ERROR' if row.get('error') else 'UNCLASSIFIED')
        suppression = ('NONBLOCKING_DETAIL_ALREADY_DECIDED' if decisions_complete
                       and category == 'PIPELINE_GAP' and not row.get('error') else None)
        # Timing and other volatile metadata cannot reset the per-issue budget.
        stable = {k: v for k, v in row.items() if k != 'elapsed_seconds'}
        options = [g for g in recoveries if g['job'] == row.get('id')]
        for recovery in options or [None]:
            found.append(issue('obligation', category, stable, job=row.get('id'),
                               method=row.get('method'), recovery=recovery, suppression=suppression))
    if not found and not decisions_complete and (unresolved or raw.get('status') not in ('COMPLETE', 'READY')):
        found.append(issue('report', 'UNRESOLVED_REPORT',
                           dict(status=raw.get('status'), criteria=unresolved,
                                issues=raw.get('issues'), capability_errors=raw.get('capability_errors'))))
    return found


def exception_issue(stage, exc):
    """Do not send provider exception messages, request bodies, or keys to a model.

    The credential-free worker artifacts are separately allowlisted. Faults in
    transport, integrity, resource limits, or cancellation must not recursively
    call the same unavailable mechanism or restart a failed worker.
    """
    name = type(exc).__name__
    if isinstance(exc, InspectionIntegrityError) or stage in ('freeze', 'integrity', 'input_binding'):
        family, suppression = 'INTEGRITY_ERROR', 'INTEGRITY_HALT'
    elif isinstance(exc, (KeyboardInterrupt, SystemExit)):
        family, suppression = 'CANCELLED', 'CANCELLED'
    elif name in ('SpendLimit', 'AccountingFault'):
        family, suppression = 'BUDGET_ERROR', 'BUDGET_HALT'
    elif isinstance(exc, TimeoutError) or name == 'TimeoutExpired':
        family, suppression = 'TIMEOUT', 'DEADLINE_HALT'
    elif stage in ('source_acquisition', 'information_transport', 'transport_setup'):
        family, suppression = 'EXTERNAL_ERROR', 'TRANSPORT_HALT'
    elif stage in ('admission', 'configuration'):
        family, suppression = 'INPUT_ERROR', 'DETERMINISTIC_INPUT_ERROR'
    else:
        family, suppression = 'EXECUTION_ERROR', None
    return issue(stage, family, dict(error_type=name, message_withheld=True), suppression=suppression)


def pointer(value, path):
    if not isinstance(path, str) or (path and not path.startswith('/')):
        raise ValueError('Invalid JSON pointer')
    for part in path.split('/')[1:] if path else []:
        part = part.replace('~1', '/').replace('~0', '~')
        if isinstance(value, list):
            if not part.isdigit() or (len(part) > 1 and part[0] == '0'):
                raise ValueError('Invalid array index')
            value = value[int(part)]
        else:
            value = value[part]
    if len(json.dumps(value, allow_nan=False)) > 24000:
        raise ValueError('Evidence fragment too large; use a narrower pointer')
    return copy.deepcopy(value)


def issue_prompt(item):
    """Bound the initial context; the complete original issue stays readable."""
    result = {k: v for k, v in item.items() if k not in ('evidence', 'recovery')}
    encoded = json.dumps(item['evidence'], sort_keys=True, allow_nan=False)
    result['evidence_excerpt'] = encoded[:12000]
    result['excerpt_truncated'] = len(encoded) > 12000
    result['registered_validator'] = (item.get('recovery') or {}).get('validator')
    return result


class EvidenceStore:
    """Only explicitly supplied credential-free worker output roots are read.

    Agent arguments are opaque IDs, never paths. No source cache, API receipts,
    environment, arbitrary filesystem, executable submission or process access.
    Every read and final audit rechecks the original file bytes.
    """
    ALLOWED = re.compile(r'^(?:error\.json|fem_readiness\.json|admission\.json|preflight\.json|'
                         r'worker\.log|runner\.log|extract_[0-9]+\.log)$')

    def __init__(self, roots=()):
        self.entries = {}
        self.paths = {}
        self.omitted = []
        for root in map(Path, roots):
            if not root.exists():
                continue
            if root.is_symlink() or not root.is_dir():
                raise InspectionIntegrityError('Evidence root is not an original directory')
            # rglob never follows directory symlinks; check each parent as well.
            for path in sorted(root.rglob('*')):
                if not self.ALLOWED.fullmatch(path.name):
                    continue
                relative = path.relative_to(root)
                if path.is_symlink() or any(p.is_symlink() for p in [root, *path.parents] if p == root or root in p.parents):
                    raise InspectionIntegrityError('Symlink in evaluator evidence')
                if not path.is_file() or path.stat().st_nlink != 1:
                    raise InspectionIntegrityError('Nonregular evaluator evidence')
                if len(self.entries) >= 64 or path.stat().st_size > 2 * 1024 * 1024:
                    self.omitted.append(dict(root=root.name, name=str(relative), reason='ARTIFACT_LIMIT'))
                    continue
                record = dict(root=root.name, name=str(relative), sha256=sha(path), size=path.stat().st_size)
                identity = digest(record)
                self.entries[identity] = record
                self.paths[identity] = path

    def verify(self):
        for key, path in self.paths.items():
            if (path.is_symlink() or not path.is_file() or path.stat().st_nlink != 1
                    or any(p.is_symlink() for p in path.parents) or sha(path) != self.entries[key]['sha256']):
                raise InspectionIntegrityError('Evaluator evidence changed during inspection')

    def read(self, evidence_id, start_line, line_count):
        identity = evidence_id
        if identity not in self.entries:
            raise ValueError('Unknown evaluator evidence ID')
        if type(start_line) is not int or start_line < 1 or type(line_count) is not int or not 1 <= line_count <= 120:
            raise ValueError('Invalid evidence page')
        self.verify()
        lines = self.paths[identity].read_text(errors='replace').splitlines()
        if start_line > max(1, len(lines)):
            raise ValueError('Evidence page outside file')
        text = '\n'.join(lines[start_line - 1:start_line - 1 + line_count])
        if len(text) > 24000:
            raise ValueError('Evidence page too large')
        return dict(evidence_id=identity, binding=self.entries[identity], start_line=start_line,
                    line_count=line_count, total_lines=len(lines), text=text)
