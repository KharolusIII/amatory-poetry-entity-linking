"""Public entry point for the SADIO campaign. Colab calls the same functions."""

from argparse import ArgumentParser
from contextlib import ExitStack
import csv
from dataclasses import replace
from hashlib import sha256
import re
import os
from pathlib import Path
import subprocess
import sys

from ..colab_runtime import LATINCY_WHEEL, start_kev, stop_kev
from ..contracts import Mention
from ..gpt_adapter import validate_openai_access
from ..kev_adapter import CANDIDATE_ONLY, CHECKPOINTS
from . import candidate_campaign as campaign, final_campaign as final, master_comparison as comparison
from .budget import PaidDecider
from .context import window
from .legacy_projection import projected_archive
from .ner import evaluate_ner
from .references import QID, ReferenceRow, validate
from .storage import digest, read_json, read_poems, utc_now, write_json


PUBLIC_VERSION = 'CATULO_GT_REVISION_20261205_PUBLIC'
GT = Path('data/sadio/gt_final.tsv')
FIELDS = ('id', 'poema', 'entidad', 'tipo', 'inicio', 'fin', 'decision', 'qid_aceptados')
POLICY = {'require_human': False, 'fields': ['accepted']}
# These two decisions were closed after the principal archive was frozen.
# Score their current accepted decisions through the supplemental join.
SUPPLEMENT_CLOSURE_IDS = frozenset({'GT-0035-7be065a72af7369d', 'GT-0240-839d7997a7157b00'})
# The first Ortale has only a retrospective alignment in the historical inventory.
UNPAIRED_ARCHIVAL_IDS = frozenset({'GT-0500-a08ac856fd34a4b6'})
LEGACY_WHEELS = {
    'la_core_web_lg-3.8.0-py3-none-any.whl': '9a32349785ab8b70428a9037baac62523dab93c7a69f412f7aaa54200d132b08',
    'spacy_lookups_data-1.0.5-py2.py3-none-any.whl': '28049460b9cbbadb77f263f3f3e79852252361a416365f4453780d0024a7b356',
}


def public_data(repo):
    path = repo / GT
    meta = read_json(path.with_name('manifest.json'))
    if meta['version'] != PUBLIC_VERSION or sha256(path.read_bytes()).hexdigest() != meta['gt_sha256']:
        raise ValueError('Public ground truth does not match its versioned manifest')
    with path.open(encoding='utf-8', newline='') as file:
        table = csv.DictReader(file, delimiter='\t')
        if tuple(table.fieldnames or ()) != FIELDS:
            raise ValueError('Unexpected public reference columns')
        published = tuple(table)
    poems = read_poems(repo / 'input/Catulo', meta['poems_sha256'])
    if {p: sha256(t.encode()).hexdigest() for p, t in poems.items()} != meta['poems_sha256']:
        raise ValueError('Corpus text differs from the public reference')
    rows = []
    for row in published:
        qids = tuple(filter(None, row['qid_aceptados'].split(';')))
        decision = row['decision']
        expected = 'NIL' if not qids else 'LINKED' if len(qids) == 1 else 'ANY-OF'
        if decision != expected or len(set(qids)) != len(qids) or any(not QID.fullmatch(qid) for qid in qids):
            raise ValueError(f"Invalid reference decision for {row['id']}")
        m = Mention(row['id'], row['poema'], row['entidad'], row['tipo'], PUBLIC_VERSION,
                    int(row['inicio']), int(row['fin']), author='Catulo')
        context, _, _ = window(poems[m.poem_id], m, 150, mark=True)
        rows.append(ReferenceRow(replace(m, context=context), 'LINKED' if qids else 'NIL', 'OPERATIONAL',
                                 accepted=qids, occurrence_reviewed=True))
    checks = validate(rows, texts=poems)
    if (checks['duplicate_spans'] or len(rows) != meta['rows']
            or sum(r.status == 'LINKED' for r in rows) != meta['linked']):
        raise ValueError('Incorrect public reference coverage')
    return tuple(rows), poems, meta


def profile_python(environment):
    return environment / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')


def setup_ner(profile, environment, legacy_wheels):
    spacy, _ = campaign.PROFILES[profile]
    python = profile_python(environment)
    if profile == 'latincy380':
        if legacy_wheels is None:
            raise ValueError('Supply the two historical LatinCy 3.8.0 wheels using --legacy-wheels')
        for name, expected in LEGACY_WHEELS.items():
            if sha256((legacy_wheels / name).read_bytes()).hexdigest() != expected:
                raise ValueError(f'Unexpected historical wheel {name}')
    subprocess.run([sys.executable, '-m', 'venv', '--without-pip', str(environment)], check=True)
    pip = [sys.executable, '-m', 'pip', '--python', str(python), 'install']
    if profile == 'latincy380':
        subprocess.run([*pip, f'spacy=={spacy}', 'thinc==8.3.9', 'numpy==2.3.5', 'click==8.3.1'], check=True)
        subprocess.run([*pip, '--no-deps', '--force-reinstall', *(str(legacy_wheels / p) for p in LEGACY_WHEELS)], check=True)
    else:
        subprocess.run([*pip, f'spacy=={spacy}', 'thinc==8.3.14', 'numpy==2.4.6', 'latincy-preprocess==0.5.1',
                        'la-latincy-lookups==1.0.0', LATINCY_WHEEL], check=True)
    return python


def historical(repo, poems, current):
    old = comparison.old_reference((repo / 'ground_truth_with_spans.csv').read_text(encoding='utf-8-sig'), poems)
    archives = {label: projected_archive(repo, poems, family)
                for label, family in zip(comparison.BASELINES, ('bert', 'gpt'), strict=True)}
    by_position = [{comparison.position(m) for m in found} for found, _, _ in archives.values()]
    core = tuple(r for r in current if r.mention.id.startswith('GT-'))
    principal = tuple(r for r in core if r.mention.id not in SUPPLEMENT_CLOSURE_IDS)
    shared = tuple(r.mention.id for r in principal if r.status == 'LINKED'
                   and r.mention.id not in UNPAIRED_ARCHIVAL_IDS and
                   all(comparison.position(r.mention) in index for index in by_position))
    maps, supplement = comparison.key_maps(old, core, current, principal)
    legacy = {}
    for name, (found, outcomes, _) in archives.items():
        by_span = {comparison.position(m): outcomes[m.id] for m in found}
        legacy[name] = {r.mention.id: by_span[comparison.position(r.mention)] for r in core if r.mention.id in shared}
    return old, core, archives, shared, maps, supplement, legacy


def archive_ner(repo, output, metadata, poems, profiles):
    for profile, interpreter in profiles.items():
        environment = {**os.environ, 'PYTHONPATH': str(repo / 'src')}
        target = output / 'NER' / f'{profile}.json'
        if not target.exists():
            subprocess.run([str(interpreter), '-m', 'catulo_el.ejs2027.release', 'ner-worker', '--repo', str(repo), '--profile', profile,
                            '--output', str(target)], env=environment, check=True)
        found, _ = campaign.read_ner(target, metadata, poems, profile)
        yield profile, found


def run_ner_worker(args):
    from dataclasses import asdict
    from .ner import LatinCy

    rows, poems, metadata = public_data(args.repo)
    spacy, model = campaign.PROFILES[args.profile]
    detector = LatinCy(expected_spacy=spacy, expected_model=model)
    found, _ = detector.predict(poems, context=150, mark=True)
    data = [asdict(m) for m in found]
    write_json(args.output, {'runtime': detector.metadata, 'predicted': data, 'predicted_sha256': digest(data),
                             'reference_sha256': metadata['gt_sha256'], 'poems_sha256': digest(poems),
                             'created_utc': utc_now(), 'metrics': evaluate_ner(rows, found)})


def scored_capture(repo, out, rows, settings, config, checkpoint, wait):
    mentions = tuple(r.mention for r in rows)
    snap = final.capture(out, mentions, settings, max_wait=wait, checkpoint=lambda: None)
    if snap is None:
        raise TimeoutError(f'Wikidata paused. Resume with the same directory: {out}')
    mapped, arms, predictions = campaign.prepare_el(repo, out, snap, rows, POLICY, config, checkpoint,
                                               historical_ablation=False)
    return mapped, arms, predictions


def run_routes(directory, groups, model, provider, config, reference):
    for prefix, data, predictions in groups:
        label = '_'.join(filter(None, (prefix, provider)))
        primary = '_'.join(filter(None, (prefix, 'LaBSE')))
        for name, result in campaign.route_results(directory, label, data, model, config['models'][
                'api' if provider == 'Luna' else 'local_primary'], config, provenance=reference):
            predictions[name] = result
            for width in (5, 10):
                if name.endswith(f'_rerank{width}'):
                    predictions[f'{label}_cascada{width}'] = campaign.simulated(data, predictions[primary], result)


def compare_archived(args):
    rows, poems, _ = public_data(args.repo)
    old, core, archives, shared, maps, _, legacy = historical(args.repo, poems, rows)
    c61 = tuple(r for r in rows if r.mention.poem_id == 'Catulo_Carmen_061')
    available = {name: (found, outcomes) for name, (found, outcomes, _) in archives.items()}
    common = set(poems).difference(*(excluded for _, _, excluded in archives.values()))
    tables = {
        'Delta_EL': comparison.compare_el(maps, shared, legacy)[0],
        'Delta_NER': comparison.compare_ner(old, core, rows, c61,
                                           {name: found for name, (found, _) in available.items()}, common),
        'Delta_end_to_end_C61': comparison.compare_e2e(old, c61, {}, available),
    }
    comparison.write_tables(args.output / 'informe', tables)
    print(f"JAIIO: {len(shared)} paired spans. Reports: {args.output / 'informe'}")


def live(args, stack):
    from huggingface_hub import snapshot_download

    repo, out = args.repo, args.output
    current, texts, meta = public_data(repo)
    original, core, archives, shared, maps, supplemental, outputs = historical(repo, texts, current)
    inputs = dict(args.ner_python)
    for profile in args.install_ner:
        inputs[profile] = setup_ner(profile, out / 'venvs' / profile, args.legacy_wheels)
    detected = dict(archive_ner(repo, out, {'sha256': meta['gt_sha256']}, texts, inputs))
    # Derive lemmata without transferring reference QIDs into requests.
    lemmas = {comparison.position(m): m.lemma for group in detected.values() for m in group}

    def enriched(rows):
        return tuple(replace(r, mention=replace(r.mention, lemma=lemmas.get(comparison.position(r.mention)))) for r in rows)

    config = {**read_json(repo / 'configs/ejs2027/campaign.json'), 'device': args.device,
              'compound_ranking_type': 'literal', 'reference_version': PUBLIC_VERSION,
              'reference_policy': final.POLICY, 'evaluation_scope': 'public_replication'}
    settings = {**read_json(repo / 'configs/ejs2027/wikidata_b_evidence.json'), 'retain_best_position_top15': True}
    checkpoint = args.labse or snapshot_download(config['ranker']['model'], revision=final.LABSE_REVISION,
        ignore_patterns=['*.h5', '*.onnx', '*.tflite', 'pytorch_model.bin', 'openvino/*', 'onnx/*'])
    if Path(checkpoint).name != final.LABSE_REVISION:
        raise ValueError('LaBSE directory must be the pinned Hugging Face snapshot')
    principal = tuple(r for r in core if r.mention.id not in SUPPLEMENT_CLOSURE_IDS)
    mapped, arms, results = scored_capture(repo, out, enriched(principal), settings, config, checkpoint, args.wait)
    _, more, more_results = scored_capture(repo, out / 'Suplemento', enriched(supplemental), settings, config, checkpoint, args.wait)
    poem = 'Catulo_Carmen_061'
    c61_rows = tuple(r for r in current if r.mention.poem_id == poem)
    if len(c61_rows) != 85:
        raise ValueError('C61 exhaustive reference differs from the released manifest')
    c61 = {}
    for profile, found in detected.items():
        mentions = tuple(m for m in found if m.poem_id == poem)
        c61_out = out / 'C61' / profile
        c61_settings = {'languages': ['la', 'en'], 'per_query': 15, 'max_queries': 12, 'morphology': True,
                        'orthography': ['uv_initial', 'ij_initial', 'ae_e'], 'orthography_contextual': True,
                        'fusion': 'rrf_forms', 'trace_search': True}
        snap = final.capture(c61_out, mentions, c61_settings, max_wait=args.wait, checkpoint=lambda: None)
        if snap is None:
            raise TimeoutError(f'Wikidata paused. Resume with {out}')
        data = campaign.prepare_c61(mentions, snap, c61_out, config, checkpoint, checkpoint_save=lambda: None)
        data = (*data[:3], {**data[3], 'source': 'captura_publica_C61'}, data[4])
        c61[profile] = data, {'LaBSE': campaign.labse_c61(data, config)}
    all_data = [*arms.values(), *more.values(), *(v[0] for v in c61.values())]
    paid = {**config['paid'], 'choice_prompt': CANDIDATE_ONLY, 'PAID_EXECUTION_AUTHORIZED': args.luna_budget is not None,
            'BUDGET_USD': args.luna_budget, 'usd_per_million_input': args.luna_rates[0],
            'usd_per_million_output': args.luna_rates[1], 'rates_basis': 'user-supplied or archived rates'}
    write_json(out / 'plan_luna.json', campaign.quote_luna(all_data, config['models']['api'], paid), immutable=False)
    providers = {}
    if args.start_kev:
        server = start_kev(out / 'kev-server', config['models']['local_primary'], server_revision=final.KEV_REVISION,
                           managed=True, checkout_root=out / 'kev-server')
        stack.callback(stop_kev, server)
    if args.kev or args.start_kev:
        kev = final.CampaignKev(config['models']['local_primary'], out / 'kev-cache', prompt=CANDIDATE_ONLY)
        health = kev.health()
        model = next(x for x in health['models'] if x['name'] == 'kev-latest')
        if model.get('run') != CHECKPOINTS[config['models']['local_primary']] or model.get('truncate_states') is not False:
            raise ValueError('Start the pinned Kev-9B server using the instructions in docs/SADIO_FINAL.md')
        providers['Kev'] = kev
    if args.luna_budget is not None:
        from openai import OpenAI

        key = os.environ.get('OPENAI_API_KEY')
        if not key or not key.strip():
            raise ValueError('Set OPENAI_API_KEY in the environment before authorizing Luna')
        client = OpenAI(api_key=key, base_url='https://api.openai.com/v1', max_retries=0, timeout=120)
        validate_openai_access(client, config['models']['api'])
        providers['Luna'] = PaidDecider(client, out / 'luna.sqlite', config['models']['api'], paid)
    provenance = {'version': PUBLIC_VERSION, 'gt_sha256': meta['gt_sha256']}
    for name, provider in providers.items():
        run_routes(out, [(key, data, results) for key, data in arms.items()], provider, name, config, provenance)
        run_routes(out / 'Suplemento', [(key, data, more_results) for key, data in more.items()], provider, name, config, provenance)
        for profile, (data, decisions) in c61.items():
            run_routes(out / 'C61' / profile, [('', data, decisions)], provider, name, config, provenance)
    outputs.update({f'SADIO réplica / {name}': {**pred, **more_results.get(name, {})} for name, pred in results.items()})
    el, paired = comparison.compare_el(maps, shared, outputs, statistics=True)
    available = {name: (found, out) for name, (found, out, _) in archives.items()}
    detected.update({name: found for name, (found, _, _) in archives.items()})
    common_poems = set(texts).difference(*(excluded for _, _, excluded in archives.values()))
    campaign.run_report(out, mapped, {'sha256': meta['gt_sha256'], 'version': PUBLIC_VERSION,
                                    'REFERENCE_STATUS': 'ADJUDICATION_CLOSED'}, POLICY, config, results, arms, {},
                        c61_rows, c61, provenance, nil_diagnostic=False)
    comparison.write_tables(out / 'informe', {'Delta_EL': el,
        'Delta_NER': comparison.compare_ner(original, core, current, c61_rows, detected, common_poems),
        'Delta_end_to_end_C61': comparison.compare_e2e(original, c61_rows, c61, available)})
    write_json(out / 'informe/EL_pareado_por_poema.json', paired, immutable=False)
    revision = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=repo, text=True).strip()
    write_json(out / 'estado.json', {**provenance, 'revision_git': revision, 'config_sha256': digest(config),
                                    'created_utc': utc_now(), 'providers': list(providers),
                                    'NER': list(inputs), 'wikidata': {**{k: v[3]['sha256'] for k, v in arms.items()},
                                     'supplement': more['R1'][3]['sha256']}, 'Luna': campaign.ledger_summary(out / 'luna.sqlite')},
               immutable=False)


def named_path(value):
    name, separator, file = value.partition('=')
    if separator != '=' or name not in campaign.PROFILES or not file:
        raise ValueError('Use PROFILE=/path/to/python')
    return name, Path(file).resolve()


def main(argv=None):
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('validate', 'compare-jaiio', 'run', 'ner-worker', 'setup-ner'))
    parser.add_argument('--repo', type=Path, default=Path.cwd())
    parser.add_argument('--output', type=Path, default=Path('runs/sadio-final'))
    parser.add_argument('--device', choices=('cpu', 'cuda'), default='cpu')
    parser.add_argument('--labse', type=Path)
    parser.add_argument('--wait', type=int, default=1800)
    parser.add_argument('--profile', choices=campaign.PROFILES)
    parser.add_argument('--ner-python', action='append', type=named_path, default=[])
    parser.add_argument('--install-ner', action='append', choices=campaign.PROFILES, default=[])
    parser.add_argument('--legacy-wheels', type=Path)
    kev = parser.add_mutually_exclusive_group()
    kev.add_argument('--kev', action='store_true', help='Use an existing pinned Kev server')
    kev.add_argument('--start-kev', action='store_true', help='Start the pinned Kev server on a Linux CUDA host')
    parser.add_argument('--luna-budget', type=float)
    parser.add_argument('--luna-rates', type=float, nargs=2, metavar=('INPUT', 'OUTPUT'))
    args = parser.parse_args(argv)
    args.repo, args.output = args.repo.resolve(), args.output.resolve()
    if args.action == 'validate':
        rows, poems, meta = public_data(args.repo)
        print(f"{meta['version']} · {len(rows)} spans · {meta['linked']} con QID · {len(poems)} poemas")
    elif args.action == 'compare-jaiio':
        compare_archived(args)
    elif args.action in ('ner-worker', 'setup-ner') and not args.profile:
        parser.error('Choose --profile')
    elif args.action == 'setup-ner':
        print(setup_ner(args.profile, args.output, args.legacy_wheels))
    elif args.action == 'ner-worker':
        run_ner_worker(args)
    else:
        from math import isfinite

        if args.luna_budget is not None and (
                not args.luna_rates or any(not isfinite(x) or x <= 0 for x in (args.luna_budget, *args.luna_rates))):
            parser.error('Luna requires a positive finite budget and both verified positive rates')
        if args.luna_budget is not None and not os.environ.get('OPENAI_API_KEY', '').strip():
            parser.error('Set OPENAI_API_KEY before authorizing Luna')
        if args.start_kev and os.name != 'posix':
            parser.error('Automatic Kev startup requires Linux CUDA. Use --kev with a local compatible server.')
        if args.wait < 1:
            parser.error('--wait must be positive')
        args.luna_rates = args.luna_rates or (0.125, 0.50)
        with ExitStack() as stack:
            live(args, stack)


if __name__ == '__main__':
    main()
