"""Sequential open-model campaign; heavyweight execution is Colab-only and opt-in."""
import gc
import json
import os
from pathlib import Path
import signal
import time

from .full_experiment import run_full_decider

KEV_MODELS=('kev-0.8b','kev-4b','kev-9b','kev-27b')
LAYA_MODELS=('laya_english','laya_multilingual','laya_typed','laya_vega4b')


def require_campaign_gpu(checkpoints=(),models=()):
    unknown=(set(checkpoints)-set(KEV_MODELS)) | (set(models)-set(LAYA_MODELS))
    if unknown:
        raise ValueError(f'Unknown model selection: {sorted(unknown)}')
    import torch
    if not Path('/content').is_dir() or not torch.cuda.is_available():
        raise RuntimeError('Use Colab with a GPU for the open-model campaign')
    p=torch.cuda.get_device_properties(0)
    minimum=75 if 'kev-27b' in checkpoints else 35
    if p.total_memory < minimum*1024**3:
        raise RuntimeError(f'Selected models require a {80 if minimum==75 else 40} GB GPU; actual: {p.name}, {p.total_memory/1024**3:.1f} GiB')
    return {'name':p.name,'total_gib':p.total_memory/1024**3}


def require_80gb_gpu():
    return require_campaign_gpu(checkpoints=('kev-27b',))


def _model_complete(repo,run_dir,name):
    from .full_experiment import _items
    _,items=_items(repo,run_dir)
    return bool(items) and all(
        (Path(run_dir)/'outputs'/f'{name}_{mode}'/order/f"{item['mention']['id']}.json").is_file()
        for item in items for mode in ('direct','rerank','cascade')
        for order in ('original','reverse','shuffle'))


def _stop_owned_server(setup):
    data=json.loads((Path(setup)/'kev_launch.json').read_text(encoding='utf-8'))
    pid=data['pid']
    try:
        if os.getpgid(pid)!=pid:
            raise RuntimeError('Unexpected process group; refusing to stop unrelated process')
        os.killpg(pid,signal.SIGTERM)
    except ProcessLookupError:
        pass
    from .kev_adapter import KevDecisionRanker
    probe=KevDecisionRanker(enabled=True,timeout=1)
    for _ in range(60):
        try:probe.health()
        except ConnectionError:return
        time.sleep(1)
    raise RuntimeError('Kev server did not stop; restart Colab before next checkpoint')


def run_full_kev(repo,run_dir,checkpoints=KEV_MODELS):
    from .colab_runtime import start_kev
    import torch
    require_campaign_gpu(checkpoints=checkpoints)
    gc.collect();torch.cuda.empty_cache()
    for checkpoint in checkpoints:
        if _model_complete(repo,run_dir,checkpoint):
            print(checkpoint,'already complete; skipping model load',flush=True)
            continue
        setup=Path(run_dir)/'setup'/checkpoint
        decider=start_kev(setup,checkpoint,timeout=1800)
        decider.include_nil=True
        decider.timeout=120
        try:
            run_full_decider(repo,run_dir,checkpoint,decider)
        finally:
            _stop_owned_server(setup)
        gc.collect()


def load_laya_decider(name):
    """Load one historical Laya/Vega variant for either campaign."""
    require_campaign_gpu(models=(name,))
    import laya
    from .laya_adapter import LayaMultilingualDecisionRanker

    if name == "laya_vega4b":
        agent = laya.load(vegaml="4b", device="cuda")
    else:
        subfolder = {"laya_english": None, "laya_multilingual": "multilingual",
                     "laya_typed": "typed-decisions"}[name]
        agent = laya.Agent("convaiinnovations/laya", subfolder=subfolder, device="cuda")

    class BoundAgent:
        def predict(self, state, questions):
            result = (agent.predict(state, questions) if name == "laya_vega4b"
                      else agent.predict(state, questions, max_len=8192))
            if result.get("truncated") or (result.get("usage") or {}).get("truncated"):
                raise ValueError("Laya truncated the input; inspect the decision payload")
            return result

    return LayaMultilingualDecisionRanker(BoundAgent(), checkpoint=name, include_nil=True)


def run_full_laya(repo,run_dir,models=LAYA_MODELS):
    import torch
    require_campaign_gpu(models=models)
    for name in models:
        if _model_complete(repo,run_dir,name):
            print(name,'already complete; skipping model load',flush=True)
            continue
        adapter=load_laya_decider(name)
        try:
            run_full_decider(repo,run_dir,name,adapter)
        finally:
            del adapter
            gc.collect();torch.cuda.empty_cache()
