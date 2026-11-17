"""Budgeted GPT candidate choice via Responses API; keys stay in runtime memory."""
import json
from hashlib import sha256
from pathlib import Path
from collections import Counter
from .contracts import DecisionStatus
from .decisions import DecisionResult, choice_question, parse_choice


class BudgetExceeded(RuntimeError):
    pass


class QuotaUnavailable(RuntimeError):
    pass


# Conservative rates above current Standard prices; USD per million tokens.
MODEL_RATES = {'gpt-6.1-sol': (5, 20), 'gpt-6-luna': (0.25, 1)}


def reconcile_rejected_quota(ledger_path, report_path):
    """Release old reservations only when report evidence accounts for every attempt."""
    path, source = Path(ledger_path), Path(report_path)
    ledger = json.loads(path.read_text(encoding='utf-8'))
    report = json.loads(source.read_text(encoding='utf-8'))
    rejected = Counter(f['mention_id'] for f in report['failures']
                       if f['stage'] in ('gpt', 'labse_gpt_rerank', 'labse_gpt_cascade')
                       and 'credit_balance_exhausted' in f['error'])
    pending = Counter(e['mention_id'] for e in ledger if e['status'] == 'reserved')
    released = 0.0
    for entry in ledger:
        mid = entry['mention_id']
        if entry['status'] == 'reserved' and rejected[mid] == pending[mid] and pending[mid] > 0:
            released += entry['usd']
            entry.update(usd=0.0, status='rejected_quota_reconciled', evidence=str(source))
    if released:
        backup = path.with_suffix('.before_quota_reconcile.json')
        if not backup.exists():
            backup.write_bytes(path.read_bytes())
        temp = path.with_suffix('.tmp')
        temp.write_text(json.dumps(ledger, indent=2), encoding='utf-8')
        temp.replace(path)
    return {'released_reservations_usd': released, 'remaining_usd': sum(e['usd'] for e in ledger)}


def validate_openai_access(client, model):
    """Check credentials without inference or copying server key fragments to output."""
    try:
        client.models.retrieve(model)
    except Exception as exc:
        status = getattr(exc, 'status_code', None)
        if status == 401:
            raise RuntimeError(
                'OpenAI rechazo OPENAI_API_KEY. Reemplace ese secreto de Colab por una clave '
                'de https://platform.openai.com/api-keys y habilite su acceso. '
                'Una clave de otro proveedor no autentica contra api.openai.com. '
                'No se envio ninguna solicitud de inferencia.'
            ) from None
        if status in (403, 404):
            raise RuntimeError(
                f'No hay acceso al modelo {model} (HTTP {status}). Revise los permisos del '
                'proyecto y la disponibilidad del modelo para su cuenta.'
            ) from None
        raise RuntimeError('No se pudo comprobar acceso a OpenAI. Revise la conexion y los permisos; '
                           'no se envio inferencia.') from None


class GPTDecisionRanker:
    def __init__(self, client, ledger_path, *, model='gpt-6.1-sol', max_usd=5.0, include_nil=False,
                 campaign_limit_usd=5.0):
        if model not in MODEL_RATES or not 0 < max_usd <= campaign_limit_usd:
            raise ValueError('Model/budget outside the explicitly authorized campaign limit')
        self.client, self.model, self.max_usd = client, model, max_usd
        self.path = Path(ledger_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.ledger = json.loads(self.path.read_text(encoding='utf-8')) if self.path.exists() else []
        self.quota_unavailable = False
        self.include_nil = include_nil

    def health(self):
        return {'provider': 'openai', 'model': self.model, 'max_usd': self.max_usd,
                'charged_or_reserved_usd': sum(r['usd'] for r in self.ledger)}

    def _save(self):
        temporary = self.path.with_suffix('.tmp')
        temporary.write_text(json.dumps(self.ledger, indent=2), encoding='utf-8')
        temporary.replace(self.path)

    def decide(self, mention, candidates):
        if not candidates and not self.include_nil:
            return DecisionResult(mention.id, DecisionStatus.NO_CANDIDATE, None, 'openai', self.model)
        if self.quota_unavailable:
            raise QuotaUnavailable('OpenAI has no credit; remaining paid requests are disabled')
        state, questions = choice_question(mention, tuple(candidates), self.include_nil)
        choices = list(questions['entity_link']['criteria'])
        prompt = json.dumps({'state': state, 'questions': questions}, ensure_ascii=False)
        key = sha256((self.model + prompt).encode()).hexdigest()
        # Reuse exact repeated requests across direct/rerank/cascade.
        for row in self.ledger:
            if row['key'] == key and row.get('raw_response'):
                return self._result(mention, candidates, row['raw_response'], row['usd'])
        max_output = 1024
        # UTF-8 bytes upper bound + generous schema/framing allowance, rates above
        # verified standard Sol prices ($2 input, $10 output per million).
        input_rate, output_rate = MODEL_RATES[self.model]
        reserve = ((len(prompt.encode('utf-8')) + 8192)*input_rate + max_output*output_rate) / 1_000_000
        if sum(r['usd'] for r in self.ledger) + reserve > self.max_usd:
            raise BudgetExceeded('GPT budget exhausted; no request sent')
        entry = {'key': key, 'mention_id': mention.id, 'usd': reserve, 'status': 'reserved'}
        self.ledger.append(entry)
        self._save()  # Keep reservation if timeout/crash makes billing uncertain.
        request = dict(
            model=self.model, input=prompt, reasoning={'effort': 'low'},
            max_output_tokens=max_output, store=False, service_tier='default',
            text={'format': {'type': 'json_schema', 'name': 'entity_link_choice', 'strict': True,
                            'schema': {'type': 'object', 'properties': {
                                'choice': {'type': 'string', 'enum': choices}},
                                       'required': ['choice'], 'additionalProperties': False}}})
        try:
            response = self.client.responses.create(**request)
        except Exception as exc:
            code = getattr(exc, 'code', None)
            body = getattr(exc, 'body', {}) or {}
            if isinstance(body, dict):
                code = code or body.get('code') or body.get('error', {}).get('code')
            if code in ('credit_balance_exhausted', 'insufficient_quota'):
                entry.update(status='rejected_quota', usd=0.0)
                self.quota_unavailable = True
                self._save()
                raise QuotaUnavailable('OpenAI has no credit; no more paid requests will be sent') from None
            raise  # Timeouts/unknown errors retain reservations.
        raw = response.model_dump(mode='json')
        usage = raw.get('usage') or {}
        # Conservative accounting: no cached-input discount, includes reasoning output.
        cost = (usage.get('input_tokens', 0)*input_rate + usage.get('output_tokens', 0)*output_rate)/1_000_000
        entry.update(status='received', usd=cost if usage else reserve, raw_response=raw)
        self._save()
        return self._result(mention, candidates, raw, entry['usd'])

    def _result(self, mention, candidates, raw, cost):
        if raw.get('status') != 'completed':
            raise ValueError('GPT response incomplete/refused; see budget ledger')
        content = ''.join(c.get('text', '') for item in raw.get('output', [])
                          if item.get('type') == 'message' for c in item.get('content', [])
                          if c.get('type') == 'output_text')
        choice = json.loads(content)['choice']
        parsed = parse_choice(mention, candidates, 'openai', self.model,
                              {'answers': {'entity_link': {'choice': choice}}}, self.include_nil)
        return DecisionResult(parsed.mention_id, parsed.status, parsed.qid, 'openai',
                              self.model, raw, {'accounted_usd': cost, 'probabilities': None})
