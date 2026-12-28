"""Per-instance browser operation receipts. No request or response bodies are retained."""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field


MAX_RECEIPTS = 16_384
_OPERATION_ID = re.compile(r'[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}')


class OperationError(ValueError):
    def __init__(self, code):
        self.code = code
        self.status = 400 if code == 'invalid_operation_id' else 409
        super().__init__({
            'invalid_operation_id': '操作 ID は小文字の UUID v4 を1件だけ指定してください。',
            'operation_conflict': '同じ操作 ID で異なる対象または内容が指定されました。',
            'operation_pending': 'この操作は処理中です。受付状況を確認してください。',
            'operation_uncertain': '操作の結果を確認できません。再送せず、作業の状態を確認してください。',
            'operation_capacity': 'この起動中の受付記録が上限に達しました。作業を終えてから再起動してください。',
        }[code])


def checked_id(value):
    if not _OPERATION_ID.fullmatch(value):
        raise OperationError('invalid_operation_id')
    return value


@dataclass(slots=True)
class Receipt:
    kind: str
    digest: bytes = field(repr=False)
    status: str = 'pending'
    run_id: str = ''
    agent_id: str = ''

    def accept(self, run_id, agent_id):
        if not isinstance(run_id, str) or not run_id:
            raise OperationError('operation_uncertain')
        self.run_id, self.agent_id = run_id, agent_id
        self.status = 'accepted'

    def acknowledgement(self):
        return {'ok': True, 'run_id': self.run_id} if self.kind == 'start' else {'ok': True}


class OperationReceipts:
    """Claim before yielding to the engine. All accesses run on one aiohttp loop."""
    def __init__(self):
        self._records = {}

    def claim(self, ident, kind, agent_id, payload):
        checked_id(ident)
        # Object key order and JSON formatting are immaterial. Preserve all
        # string whitespace and all fields, including the exact question ID.
        try:
            raw = json.dumps([kind, agent_id, payload], sort_keys=True, separators=(',', ':'), allow_nan=False)
        except (ValueError, RecursionError):
            raise ValueError('操作内容が不正です。') from None
        digest = hashlib.sha256(raw.encode('ascii')).digest()
        existing = self._records.get(ident)
        if existing is not None:
            if existing.digest != digest:
                raise OperationError('operation_conflict')
            if existing.status != 'accepted':
                raise OperationError('operation_' + existing.status)
            return existing
        if len(self._records) >= MAX_RECEIPTS:
            # An eviction could silently turn an old replay into another submission.
            raise OperationError('operation_capacity')
        record = Receipt(kind, digest)
        self._records[ident] = record
        return record

    def reject(self, ident):
        """Release a known pre-admission rejection only."""
        self._records.pop(ident).status = 'rejected'

    def lookup(self, ident):
        result = {'ok': True, 'operation_id': checked_id(ident), 'status': 'unknown'}
        entry = self._records.get(ident)
        if entry is not None:
            result.update(kind=entry.kind, status=entry.status)
            if entry.status == 'accepted':
                result['run_id'] = entry.run_id
                if entry.kind == 'message':
                    result['agent_id'] = entry.agent_id
        return result
