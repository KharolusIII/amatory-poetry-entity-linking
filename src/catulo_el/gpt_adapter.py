"""Budgeted GPT candidate choice via Responses API; keys stay in runtime memory."""
import json
from hashlib import sha256
from pathlib import Path
from .contracts import DecisionStatus
from .decisions import DecisionResult, choice_question, parse_choice


class BudgetExceeded(RuntimeError):
    pass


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
    def __init__(self, client, ledger_path, *, model='gpt-6.1-sol', max_usd=5.0):
        if model != 'gpt-6.1-sol' or not 0 < max_usd <= 5:
            raise ValueError('This experiment authorizes gpt-6.1-sol, at most US$5')
        self.client, self.model, self.max_usd = client, model, max_usd
        self.path = Path(ledger_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.ledger = json.loads(self.path.read_text(encoding='utf-8')) if self.path.exists() else []

    def health(self):
        return {'provider': 'openai', 'model': self.model, 'max_usd': self.max_usd,
                'charged_or_reserved_usd': sum(r['usd'] for r in self.ledger)}

    def _save(self):
        temporary = self.path.with_suffix('.tmp')
        temporary.write_text(json.dumps(self.ledger, indent=2), encoding='utf-8')
        temporary.replace(self.path)

    def decide(self, mention, candidates):
        if not candidates:
            return DecisionResult(mention.id, DecisionStatus.NO_CANDIDATE, None, 'openai', self.model)
        state, questions = choice_question(mention, tuple(candidates))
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
        reserve = ((len(prompt.encode('utf-8')) + 8192)*5 + max_output*20) / 1_000_000
        if sum(r['usd'] for r in self.ledger) + reserve > self.max_usd:
            raise BudgetExceeded('GPT budget exhausted; no request sent')
        entry = {'key': key, 'mention_id': mention.id, 'usd': reserve, 'status': 'reserved'}
        self.ledger.append(entry)
        self._save()  # Keep reservation if timeout/crash makes billing uncertain.
        response = self.client.responses.create(
            model=self.model, input=prompt, reasoning={'effort': 'low'},
            max_output_tokens=max_output, store=False, service_tier='default',
            text={'format': {'type': 'json_schema', 'name': 'entity_link_choice', 'strict': True,
                            'schema': {'type': 'object', 'properties': {
                                'choice': {'type': 'string', 'enum': choices}},
                                       'required': ['choice'], 'additionalProperties': False}}})
        raw = response.model_dump(mode='json')
        usage = raw.get('usage') or {}
        # Conservative accounting: no cached-input discount, includes reasoning output.
        cost = (usage.get('input_tokens', 0)*5 + usage.get('output_tokens', 0)*20)/1_000_000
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
                              {'answers': {'entity_link': {'choice': choice}}})
        return DecisionResult(parsed.mention_id, parsed.status, parsed.qid, 'openai',
                              self.model, raw, {'accounted_usd': cost, 'probabilities': None})
