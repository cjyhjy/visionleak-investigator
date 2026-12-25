"""Request/token accounting with no monetary estimation, explicitly owner-selected."""
from pathlib import Path
from .common import read_json, write_json, now
from .model_budget import token_count
from .budget import BudgetExceeded


class UsageModelLedger:
    currency = 'CNY'  # Transport compatibility only; monetary fields remain null.

    def __init__(self,path: Path,*,binding: str,limits: dict,execution_label='authorized_model'):
        self.path=path
        if execution_label!='authorized_model' or not binding:raise ValueError('Explicit model binding required')
        fixed={'max_requests':token_count(limits['max_llm_requests']),
               'max_output_tokens':token_count(limits['max_llm_output_tokens']),
               'billing_policy':'provider_balance_only'}
        if path.exists():
            self.data=read_json(path)
            if (self.data['binding'],self.data['limits'],self.data['execution_label'])!=(binding,fixed,execution_label):
                raise ValueError('Usage ledger binding/limits changed')
        else:
            self.data={'schema_version':1,'binding':binding,'limits':fixed,'execution_label':execution_label,
                       'billing_policy':'provider_balance_only','entries':[],'halted':False}
            write_json(path,self.data)

    def summary(self):
        e=self.data['entries']
        return {'execution_label':'authorized_model','billing_policy':'provider_balance_only',
                'requests_reserved':len(e),'charged_cost_cny':None,'cost_basis':'not_calculated_at_owner_request',
                'input_tokens':sum(x.get('input_tokens') or 0 for x in e),
                'output_tokens':sum(x.get('output_tokens') or 0 for x in e),
                'unknown_requests':sum(x['status']=='unknown' for x in e),
                'pending_requests':sum(x['status']=='pending' for x in e),'halted':self.data['halted']}

    def reserve(self,*,cost_cap_cny=None):
        if self.data['halted'] or self.summary()['pending_requests']:raise BudgetExceeded('Usage ledger halted/pending; no automatic replay')
        if len(self.data['entries'])>=self.data['limits']['max_requests']:raise BudgetExceeded('Request count limit exhausted')
        ref=f'model-{len(self.data["entries"])+1:04d}'
        self.data['entries'].append({'request_id':ref,'status':'pending','reserved_at':now(),
                                    'output_token_cap':self.data['limits']['max_output_tokens']})
        write_json(self.path,self.data);return ref

    def settle(self,ref,*,cost_cny=None,input_tokens=None,output_tokens=None,failure_code=None):
        e=next((x for x in self.data['entries'] if x['request_id']==ref),None)
        if not e or e['status']!='pending':raise ValueError('Unknown/settled usage request')
        invalid=False
        try:
            for x in (input_tokens,output_tokens):
                if x is not None:token_count(x)
        except ValueError:invalid=True
        known=not invalid and input_tokens is not None and output_tokens is not None
        overrun=known and output_tokens>e['output_token_cap']
        e.update(status='settled' if known else 'unknown',settled_at=now(),
                 input_tokens=input_tokens if not invalid else None,output_tokens=output_tokens if not invalid else None,
                 failure_code='invalid_usage' if invalid else failure_code,overrun=overrun)
        self.data['halted']=self.data['halted'] or invalid or overrun
        write_json(self.path,self.data)
        if invalid:raise ValueError('Invalid provider usage')

    def recover_pending(self):
        for e in self.data['entries']:
            if e['status']=='pending':self.settle(e['request_id'],failure_code='interrupted_no_automatic_replay')
