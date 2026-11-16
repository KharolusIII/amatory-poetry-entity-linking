from types import SimpleNamespace
import pytest
from catulo_el.gpt_adapter import validate_openai_access


def test_authentication_failure_does_not_repeat_key_fragments():
    class Unauthorized(Exception):
        status_code = 401
    def fail(model):
        raise Unauthorized('Incorrect key: secret-fragment')
    client = SimpleNamespace(models=SimpleNamespace(retrieve=fail))
    with pytest.raises(RuntimeError, match='OPENAI_API_KEY') as error:
        validate_openai_access(client, 'gpt-6.1-sol')
    assert 'secret-fragment' not in str(error.value)
    assert error.value.__suppress_context__
