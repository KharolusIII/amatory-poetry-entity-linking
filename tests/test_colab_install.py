from types import SimpleNamespace
import pytest
from catulo_el.colab_runtime import LATINCY_WHEEL, install_dependencies


def test_latincy_uses_versioned_wheel_and_pip_diagnostics(monkeypatch, capsys):
    assert 'la_core_web_lg-3.9.8-py3-none-any.whl' in LATINCY_WHEEL
    assert '-any-py3' not in LATINCY_WHEEL
    assert '#sha256=' in LATINCY_WHEEL
    monkeypatch.setattr('catulo_el.colab_runtime.subprocess.run',
                        lambda *a, **kw: SimpleNamespace(returncode=1, stdout='pip diagnostic'))
    with pytest.raises(RuntimeError, match='pip output'):
        install_dependencies([LATINCY_WHEEL])
    assert 'pip diagnostic' in capsys.readouterr().out
