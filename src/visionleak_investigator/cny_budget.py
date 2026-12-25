"""Native CNY accounting. No currency conversion and no authority to call a model."""
from __future__ import annotations

from pathlib import Path
from .budget import BudgetExceeded
from .common import read_json, write_json, now
from .model_budget import amount, token_count


class CnyModelLedger:
    currency = 'CNY'

    def __init__(self, path: Path, *, binding: str, limits: dict,
                 execution_label: str = 'authorized_model'):
        if not binding or execution_label != 'authorized_model':
            raise ValueError('CNY ledger requires bound authorized-model provenance')
        self.path = path
        fixed = {'max_requests': token_count(limits['max_llm_requests']),
                 'max_output_tokens': token_count(limits['max_llm_output_tokens']),
                 'budget_cny': str(amount(limits['remote_budget_cny']))}
        if not fixed['max_output_tokens']:
            raise ValueError('Positive output token cap required')
        if path.exists():
            self.data = read_json(path)
            if (self.data['binding'], self.data['limits'], self.data['currency'],
                self.data['execution_label']) != (binding, fixed, 'CNY', execution_label):
                raise ValueError('CNY ledger binding, currency or limits changed')
        else:
            self.data = {'schema_version': 1, 'currency': 'CNY', 'binding': binding,
                         'limits': fixed, 'execution_label': execution_label,
                         'entries': [], 'halted': False}
            write_json(path, self.data)

    def summary(self) -> dict:
        entries = self.data['entries']
        return {'execution_label': 'authorized_model', 'currency': 'CNY',
                'requests_reserved': len(entries),
                'charged_cost_cny': str(sum((amount(e.get('charged_cost_cny', '0')) for e in entries), amount(0))),
                'unknown_requests': sum(e['status'] == 'unknown' for e in entries),
                'pending_requests': sum(e['status'] == 'pending' for e in entries),
                'halted': self.data['halted'],
                'cost_basis': 'usage priced at frozen peak rates; upper bound, not provider bill'}

    def reserve(self, *, cost_cap_cny: str) -> str:
        if self.data['halted'] or self.summary()['pending_requests']:
            raise BudgetExceeded('CNY ledger halted or pending; explicit recovery required')
        if len(self.data['entries']) >= self.data['limits']['max_requests']:
            raise BudgetExceeded('Model request budget exhausted')
        cap = amount(cost_cap_cny)
        if cap + amount(self.summary()['charged_cost_cny']) > amount(self.data['limits']['budget_cny']):
            raise BudgetExceeded('CNY reservation exceeds remaining budget')
        ref = f'model-{len(self.data["entries"])+1:04d}'
        self.data['entries'].append({'request_id': ref, 'status': 'pending', 'reserved_at': now(),
                                     'cost_cap_cny': str(cap),
                                     'output_token_cap': self.data['limits']['max_output_tokens']})
        write_json(self.path, self.data)
        return ref

    def settle(self, ref: str, *, cost_cny: str | None = None, input_tokens: int | None = None,
               output_tokens: int | None = None, failure_code: str | None = None) -> None:
        entry = next((e for e in self.data['entries'] if e['request_id'] == ref), None)
        if not entry or entry['status'] != 'pending':
            raise ValueError('Unknown or settled CNY reservation')
        cap = amount(entry['cost_cap_cny']); cost = None; invalid = False
        try:
            cost = amount(cost_cny) if cost_cny is not None else None
            for n in (input_tokens, output_tokens):
                if n is not None: token_count(n)
        except ValueError:
            invalid = True
        known = not invalid and cost is not None and input_tokens is not None and output_tokens is not None
        charge = cost if known else max(cap, cost or amount(0))
        overrun = charge > cap or (not invalid and output_tokens is not None and output_tokens > entry['output_token_cap'])
        entry.update(status='settled' if known else 'unknown', settled_at=now(),
                     charged_cost_cny=str(charge), usage_priced_cost_cny=str(cost) if cost is not None else None,
                     input_tokens=input_tokens if not invalid else None,
                     output_tokens=output_tokens if not invalid else None,
                     accounting_basis='usage_peak_price_upper_bound' if known else 'conservative_reservation',
                     failure_code='invalid_usage' if invalid else failure_code, overrun=overrun)
        self.data['halted'] = self.data['halted'] or invalid or overrun
        write_json(self.path, self.data)
        if invalid: raise ValueError('Invalid model usage; reservation retained')

    def recover_pending(self) -> None:
        for e in self.data['entries']:
            if e['status'] == 'pending':
                self.settle(e['request_id'], failure_code='interrupted_no_automatic_replay')
