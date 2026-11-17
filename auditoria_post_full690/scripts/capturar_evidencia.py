"""Read-only collection of original campaign evidence; resumable local copies.

No original file is written. Network/API/model inference are never invoked.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
from pathlib import Path
import shutil

KEY_MODELS=('labse','kev-9b_direct','kev-9b_rerank','gpt-6-luna_direct','gpt-6-luna_rerank')
POEMS=('Catulo_Carmen_061','Catulo_Carmen_062')


def main():
    p=argparse.ArgumentParser();p.add_argument('--project',type=Path,required=True)
    p.add_argument('--repo',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    a=p.parse_args();run=a.project/'runs/full690_246b9b34c6';dest=a.out/'evidencia'
    dest.mkdir(parents=True,exist_ok=True)
    manifest_path=dest/'fuentes.json'
    provenance=json.loads(manifest_path.read_text(encoding='utf8')) if manifest_path.exists() else {}
    def copy(source,relative):
        target=dest/relative;target.parent.mkdir(parents=True,exist_ok=True)
        raw=source.read_bytes();digest=hashlib.sha256(raw).hexdigest()
        if target.exists() and hashlib.sha256(target.read_bytes()).hexdigest()!=digest:
            raise ValueError(f'Source/copy changed; do not silently overwrite: {relative}')
        if not target.exists():target.write_bytes(raw)
        provenance[relative]={'path':str(source),'sha256':digest,'bytes':len(raw)}
    for name in ('prepared.json','evaluation.json','overview.csv','input_manifest.json','runtime_preparation.json','campaign_plan.json','ner.json'):
        copy(run/name,name)
    for name in ('dummy_full.jsonl','manifest.json','Auditoria_GT_Catulo_SADIO_IA_trazable_2026-11-05.xlsx'):
        copy(a.repo/'data/full'/name,'referencia/'+name)
    copy(a.project/'data/reference/ground_truth_with_spans.csv','referencia/ground_truth_with_spans.csv')
    copy(a.project/'data/reference/latin_reference.json','referencia/latin_reference.json')
    for source in (a.repo/'src/catulo_el').glob('*.py'):copy(source,'codigo/'+source.name)
    rows=[json.loads(line) for line in (dest/'referencia/dummy_full.jsonl').read_text(encoding='utf8').splitlines()]
    for poem in sorted({r['poem_id'] for r in rows}):copy(a.project/'data/poems/Catulo'/f'{poem}.txt',f'poemas/{poem}.txt')
    plan=json.loads((dest/'campaign_plan.json').read_text(encoding='utf8'))
    variants=plan['primary']+[f'{m}_{mode}' for family in ('kev','laya','gpt') for m in plan[family] for mode in plan['decision_modes']]
    path=dest/'predicciones_original.jsonl'
    done=set()
    if path.exists():
        for line in path.read_text(encoding='utf8').splitlines():
            record=json.loads(line);done.add((record['variant'],record['mention_id']))
    jobs=[(v,r['record_id']) for r in rows for v in variants
          if (v in KEY_MODELS or r['poem_id'] in POEMS) and (v,r['record_id']) not in done]
    def fetch(job):
        variant,mid=job;source=run/'outputs'/variant/'original'/f'{mid}.json'
        raw=source.read_bytes();data=json.loads(raw)
        if data['mention_id']!=mid:raise ValueError(f'ID mismatch: {source}')
        return {'variant':variant,'mention_id':mid,'source':str(source),
                'sha256':hashlib.sha256(raw).hexdigest(),'bytes':len(raw),'prediction':data}
    print(f'Collecting {len(jobs)} remaining prediction files; cached {len(done)}.',flush=True)
    with path.open('a',encoding='utf8') as stream,ThreadPoolExecutor(max_workers=8) as pool:
        futures=[pool.submit(fetch,j) for j in jobs]
        for i,future in enumerate(as_completed(futures),1):
            stream.write(json.dumps(future.result(),ensure_ascii=False)+'\n')
            if i%100==0:stream.flush();print(f'Collected {i}/{len(jobs)}',flush=True)
    manifest_path.write_text(json.dumps(provenance,indent=2,ensure_ascii=False),encoding='utf8')
    print(f'Evidence complete: {len(done)+len(jobs)} prediction files.',flush=True)


if __name__=='__main__':main()
