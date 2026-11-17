"""Independent scientific audit of frozen FULL690 originals; no inference or APIs."""
import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
from pathlib import Path
import re

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

KEY_MODELS=('labse','kev-9b_direct','kev-9b_rerank','gpt-6-luna_direct','gpt-6-luna_rerank')
BEST='gpt-6-luna_rerank'
POEMS=('Catulo_Carmen_061','Catulo_Carmen_062')
PENDING='PENDIENTE DE VALIDACIÓN HUMANA'
EXPECTED={POEMS[0]:[44,46,17,19,19],POEMS[1]:[2,17,17,2,18]}


def qids(value):
    return list(dict.fromkeys(re.findall(r'\bQ\d+\b',str(value or ''))))


def targets(row,fallback=True):
    return set(row['accepted_qids'] if fallback else row['exact_qids'])


def scorable(row,fallback=True):
    return row['nil_by_user_policy'] or bool(targets(row,fallback))


def correct(row,pred,fallback=True):
    if not scorable(row,fallback):return None
    return pred['status']=='NIL' if row['nil_by_user_policy'] else pred.get('qid') in targets(row,fallback)


def classify(row,item,primary,pred,fallback=True,mode='rerank'):
    """Mutually exclusive stage, with output state as a separate dimension."""
    if not scorable(row,fallback):return 'NO_EVALUABLE_EXACTO'
    if correct(row,pred,fallback):return 'ACIERTO_NIL' if row['nil_by_user_policy'] else 'ACIERTO_QID'
    status=pred['status']
    if row['nil_by_user_policy']:
        return 'ERROR_NIL_'+status
    expected=targets(row,fallback)
    if not expected & {c['qid'] for c in item['candidates']}:return 'ERROR_RECUPERACION'
    if mode=='rerank' and not expected & {c['qid'] for c in primary['ranked'][:5]}:return 'ERROR_TOP5'
    if mode=='primary':return 'ERROR_PRIMARIO_UMBRAL' if status=='ABSTAIN' else 'ERROR_PRIMARIO_RANKING'
    return 'ERROR_DECISOR'


def first_position(sequence,expected):
    return next((i for i,c in enumerate(sequence,1) if c['qid'] in expected),None)


def occurrences(text,surface):
    if not surface:return []
    # Literal first, then explicit whitespace normalization only if necessary.
    pattern=(r'(?<!\w)' if surface[0].isalnum() else '')+re.escape(surface)+(r'(?!\w)' if surface[-1].isalnum() else '')
    return [(m.start(),m.end()) for m in re.finditer(pattern,text)]


def positions(text,start,end):
    lines=text.splitlines(keepends=True);result=[];offset=0;verse=0
    for physical,line in enumerate(lines,1):
        if line.strip():verse+=1
        if offset<end and offset+len(line)>start:
            result.append({'linea_fisica':physical,'verso_local_no_vacio':verse,'texto':line.rstrip('\r\n')})
        offset+=len(line)
    return result


def location(row,item,text):
    m=item['mention'];a,b=m['start'],m['end'];literal=occurrences(text,row['mention'])
    trimmed=occurrences(text,row['mention'].strip()) if not literal else []
    valid=a is not None and b is not None and text[a:b]==row['mention']
    if valid:anchor=(a,b);state='SPAN_PERSISTIDO_VERIFICADO'
    elif len(literal)==1:anchor=literal[0];state='ALINEACION_LITERAL_UNICA_POSTHOC_NO_USADA_POR_PIPELINE'
    else:anchor=None;state='OCURRENCIA_AMBIGUA' if literal else 'SIN_COINCIDENCIA_LITERAL'
    return {'anchor':anchor,'state':state,'literal':literal,'trimmed':trimmed,
            'lines':positions(text,*anchor) if anchor else [],
            'possible_lines':sorted({p['verso_local_no_vacio'] for a,b in literal for p in positions(text,a,b)}),
            'context_full':m['context']==text,
            'context_verified':m['context']==(text[max(0,a-150):min(len(text),b+150)] if valid else text),
            'stored_span_valid':valid}


def safe(value):
    if isinstance(value,(dict,list,tuple,set)):
        value=json.dumps(sorted(value) if isinstance(value,set) else value,ensure_ascii=False)
    if value is None:return ''
    return value


def csvwrite(path,rows):
    rows=list(rows)
    if not rows:return
    fields=list(dict.fromkeys(k for r in rows for k in r))
    with Path(path).open('w',encoding='utf-8-sig',newline='') as stream:
        w=csv.DictWriter(stream,fields);w.writeheader()
        for r in rows:w.writerow({k:safe(v) for k,v in r.items()})


def workbook(path,sheets):
    book=Workbook();book.remove(book.active)
    for name,rows in sheets.items():
        rows=list(rows);sheet=book.create_sheet(name[:31])
        if not rows:sheet.append(['SIN DATOS']);continue
        fields=list(dict.fromkeys(k for r in rows for k in r))
        sheet.append(fields)
        for row in rows:
            sheet.append([safe(row.get(k)) for k in fields])
        sheet.freeze_panes='D2';sheet.auto_filter.ref=sheet.dimensions
        for c in sheet[1]:c.font=Font(color='FFFFFF',bold=True);c.fill=PatternFill('solid',fgColor='17364D');c.alignment=Alignment(wrap_text=True,vertical='top')
        sheet.row_dimensions[1].height=45
        for i,key in enumerate(fields,1):
            wide=any(s in key for s in ('contexto','evidencia','propuesta','justificacion','versos','fenomeno','motivos'))
            sheet.column_dimensions[get_column_letter(i)].width=65 if wide else 25
        for cells in sheet.iter_rows(min_row=2):
            sheet.row_dimensions[cells[0].row].height=60 if any('contexto' in k or 'evidencia' in k for k in fields) else 30
            for cell in cells:
                cell.alignment=Alignment(vertical='top',wrap_text=True)
                # Literal strings, never workbook formulas originating in the evidence.
                if isinstance(cell.value,str) and cell.value.startswith(('=','+','@')):cell.data_type='s'
        sheet.sheet_view.zoomScale=75
    book.save(path)


def stats(rows,items,predictions,fallback=True):
    eligible=[r for r in rows if scorable(r,fallback)]
    nonnil=[r for r in eligible if not r['nil_by_user_policy']]
    n=len(eligible);nlink=len(nonnil)
    out={'requested':len(rows),'scorable':n,'fallback':fallback,
         'correct':sum(bool(correct(r,predictions[r['record_id']],fallback)) for r in eligible),
         'nil_count':sum(r['nil_by_user_policy'] for r in eligible),'non_nil_count':nlink}
    def rate(n,d):return n/d if d else None
    out['accuracy']=rate(out['correct'],n)
    for source,k in [('snapshot',1),('snapshot',5),('snapshot',10),('snapshot',15),('labse',5),('labse',10),('shortlist',5)]:
        hit=[r for r in nonnil if targets(r,fallback)&{c['qid'] for c in (items[r['record_id']]['candidates'] if source=='snapshot' else items[r['record_id']]['primary']['ranked'])[:k]}]
        name=f'{source}_recall_at_{k}'
        out[name+'_numerator']=len(hit);out[name+'_denominator']=nlink;out[name]=rate(len(hit),nlink)
        if source in ('shortlist',) or source=='snapshot' and k==15:
            s='top5' if source=='shortlist' else 'snapshot'
            successes=sum(bool(correct(r,predictions[r['record_id']],fallback)) for r in hit)
            out[f'accuracy_non_nil_given_{s}_correct']=successes
            out[f'accuracy_non_nil_given_{s}_n']=len(hit)
            out[f'accuracy_non_nil_given_{s}']=rate(successes,len(hit))
    tp=sum(r['nil_by_user_policy'] and predictions[r['record_id']]['status']=='NIL' for r in eligible)
    pn=sum(predictions[r['record_id']]['status']=='NIL' for r in eligible)
    nr=sum(r['nil_by_user_policy'] for r in eligible)
    out['nil_tp']=tp;out['nil_predicted']=pn;out['nil_precision']=rate(tp,pn);out['nil_recall']=rate(tp,nr)
    p,rec=out['nil_precision'],out['nil_recall']
    out['nil_f1']=2*p*rec/(p+rec) if p is not None and rec is not None and p+rec else (0 if p is not None and rec is not None else None)
    out['linked']=sum(predictions[r['record_id']]['status']=='LINKED' for r in eligible)
    out['abstained']=sum(predictions[r['record_id']]['status'] in ('ABSTAIN','NO_CANDIDATE') for r in eligible)
    return out


CURATED={
    'Heliconii':('Discontinuidad nominal posible; genitivo y cabeza en versos distintos','Collis o Heliconii\ncultor','cultor'),
    'Uraniae':('Referencia mitológica y lema potencialmente homónimo masculino','cultor, Uraniae genus','genus'),
    'Phrygium':('Adjetivo separado del sustantivo por Venus y por salto de verso; interpretación sintáctica pendiente','ad Phrygium Venus\niudicem','iudicem'),
    'Asia':('Lectura adjetival posible frente a etiqueta LOC; revisión de referente','myrtus Asia ramulis','myrtus'),
    'Aonios':('Modificación geográfica de specus frente a referente de región','rupis Aonios specus','specus'),
    'Thespiae':('Relación con rupis en el verso siguiente; no es prueba automática de hipérbaton','perge linquere Thespiae\nrupis','rupis'),
    'Aganippe':('Ninfa/fuente y construcción con nympha en verso anterior; polisemia referencial','nympha quos super irrigat\nfrigerans Aganippe','nympha'),
    'Tyrio':('Adjetivo y sustantivo separados por preposición; referencia geográfica relacional','vir tuus Tyrio in toro','toro'),
    'Africi':('Adjetivo genitivo de pulveris, posible enlace relacional a región','ille pulveris Africi','pulveris'),
    'Penelopeo':('Adjetivo patronímico/geográfico frente a entidad PERSON; relación con Telemacho a cotejar','matre Telemacho manet\nfama Penelopeo','Telemacho'),
    'Telemacho':('Epíteto Penelopeo en verso siguiente; discontinuidad nominal posible','matre Telemacho manet\nfama Penelopeo','Penelopeo'),
    'Oetaeos':('Adjetivo de ignes frente a referencia tribal Oetaei; revisión de NORP/fallback','Oetaeos ostendit Noctifer ignes','ignes'),
    'Olympo':('Complemento y acción continuados en verso siguiente; encabalgamiento posible','vesper Olympo\nexspectata diu vix tandem lumina tollit','lumina'),
    'Hespere':('Vocativo e identificación estelar/personificada; voces corales y contraste valorativo','Hespere','ignis'),
    'Hesperus':('Personificación estelar y cambio de nombre; relación discursiva a cotejar','Hesperus','nomine'),
}


def linguistic(row,item,text,pred_by_model,variants,loc):
    m=item['mention'];surface=row['mention'].strip();anchor=loc['anchor']
    phenomenon=[];evidence=[];hypothesis=[];distances=[]
    if loc['lines']:
        evidence.append('Verso(s) local(es) de la ocurrencia justificable: '+' / '.join(x['texto'] for x in loc['lines']))
    if len(loc['literal'])>1:
        phenomenon.append('FORMA_REPETIDA_VERIFICADA');evidence.append(f'{len(loc["literal"])} coincidencias literales; versos locales posibles {loc["possible_lines"]}')
        if anchor is None:hypothesis.append('No adjudicar una ocurrencia ni un encabalgamiento concreto a esta fila sin cotejar offsets.')
    if surface.lower() in ('hymen','hymenaee'):
        phenomenon.append('FORMULA_NUPCIAL_E_INVOCACION_TEXTUAL')
        evidence.append('El texto local contiene o/O Hymenaee/Hymen y repeticiones formularias; el referente operativo es Q506770.')
        hypothesis.append('El snapshot distingue Q506770 (dios griego) y Q63532530 (deidad romana de matrimonio), además de homónimos/canto. Cotejar identidad o relación admisible; la elección guardada no demuestra motivo interno ni equivalencia.')
    if surface in CURATED:
        description,quote,cue=CURATED[surface]
        if quote in text:
            evidence.append('Pasaje local literal: '+quote);hypothesis.append(description)
        else:hypothesis.append(description+'; pasaje de apoyo requiere cotejo literal.')
        cue_positions=occurrences(text,cue)
        if anchor and cue_positions:
            ca,cb=min(cue_positions,key=lambda x:abs(x[0]-anchor[0]))
            gap=max(0,ca-anchor[1],anchor[0]-cb)
            token_gap=len(re.findall(r'\w+',text[min(anchor[1],cb):max(anchor[0],ca)])) if gap else 0
            inside=(ca>=max(0,m['start']-150) and cb<=min(len(text),m['end']+150)) if loc['stored_span_valid'] else m['context']==text
            distances.append({'pista':cue,'inicio_pista':ca,'distancia_bordes_caracteres':gap,'tokens_entre_bordes_aprox':token_gap,'dentro_contexto_efectivo':inside,'certeza':'PISTA_PROPUESTA_NO_VALIDADA'})
    if loc['context_full']:
        influence='El modelo recibió el poema completo. Ampliar ±150 no incorpora texto de este poema que no estuviera ya en el payload. No se audita atención ni truncamiento interno.'
    else:
        influence='Contexto persistido de ±150 caracteres (o limitado por borde de poema). Las pistas propuestas se cotejan literalmente; no se afirma que agoten la información necesaria.'
    outside=[x for x in distances if not x['dentro_contexto_efectivo']]
    suggestion='Cotejo humano; no se justifica ampliar por una pista externa verificada.'
    if outside:suggestion='Candidato exploratorio a ampliar contexto: pista propuesta fuera de la ventana; validar su función desambiguadora antes de experimentar.'
    best_correct=correct(row,pred_by_model[BEST][row['record_id']])
    if outside and best_correct:
        suggestion+=' El mejor sistema ya acierta este caso; no se ha demostrado un error recuperable ampliando contexto.'
    if anchor is None:suggestion+=' Ocurrencia exacta no adjudicable con la evidencia persistida.'
    if not hypothesis:
        hypothesis.append('Sin hipótesis sintáctica o poética específica con esta evidencia; requiere lectura filológica. No implica ausencia de discontinuidad o encabalgamiento.')
    base={'id':row['record_id'],'poema':row['poem_id'],'mencion':row['mention'],'lema_guardado':m['lemma'],
          'tipo':row['entity_type'],'referencia_operativa':row['accepted_qids'],'nil':row['nil_by_user_policy'],
          'contexto_recibido_efectivo':m['context'],'contexto_es_poema_completo':loc['context_full'],
          'estado_localizacion':loc['state'],'versos_ancla_locales':loc['lines'],'versos_posibles_no_adjudicados':loc['possible_lines'],
          'numeracion':'líneas del TXT local; no equivalen automáticamente a versos de una edición crítica',
          'metro_documentado':'estrofas de cuatro gliconios y un ferecracio' if row['poem_id']==POEMS[0] else 'hexámetro dactílico',
          'escansion_ejecutada':False,'observaciones_verificadas':phenomenon,
          'fenomeno_potencial_no_validado':hypothesis,'evidencia_textual':evidence,
          'distancias_a_pistas_propuestas':distances,'posible_influencia_ventana':influence,
          'pistas_propuestas_fuera_ventana':outside,'propuesta_contexto_sin_inferencia':suggestion,
          'mejor_sistema_acierta':best_correct,
          'errores_cinco_configuraciones':[v for v in KEY_MODELS if not correct(row,pred_by_model[v][row['record_id']])],
          'errores_31_variantes':[v for v in variants if not correct(row,pred_by_model[v][row['record_id']])],
          'analisis_morfosintactico_disponible':'lema guardado y tipo anotado; no hay árbol de dependencias/POS persistido para esta campaña',
          'factores_alternativos':['recuperación','exclusión del top 5','referencia no validada','repetición de payload','tipo proporcionado','formato/integración del decisor'],
          'estado_revision_filologica':PENDING,'decision_humana':'','justificacion_filologica':''}
    for v in variants:
        pred=pred_by_model[v][row['record_id']]
        base[v]=f"{pred['status']} | {pred.get('qid')} | acierto={correct(row,pred)}"
    return base


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--out',type=Path,required=True);args=parser.parse_args()
    out=args.out;root=out/'evidencia'
    def load(name):return json.loads((root/name).read_text(encoding='utf8'))
    raw=(root/'referencia/dummy_full.jsonl').read_bytes()
    rows=[json.loads(s) for s in raw.decode('utf8').splitlines()]
    manifest=load('referencia/manifest.json')
    assert hashlib.sha256(raw).hexdigest()==manifest['derived_sha256']
    assert len(rows)==690 and len({r['record_id'] for r in rows})==690
    items={x['mention']['id']:x for x in load('prepared.json')}
    evaluation=load('evaluation.json');plan=load('campaign_plan.json')
    variants=plan['primary']+[f'{m}_{mode}' for family in ('kev','laya','gpt') for m in plan[family] for mode in plan['decision_modes']]
    predictions=defaultdict(dict);hashes=[]
    for line in (root/'predicciones_original.jsonl').read_text(encoding='utf8').splitlines():
        record=json.loads(line);v,mid=record['variant'],record['mention_id']
        assert mid not in predictions[v],(v,mid)
        predictions[v][mid]=record['prediction'];hashes.append({k:record[k] for k in ('variant','mention_id','source','sha256','bytes')})
    for v in KEY_MODELS:assert len(predictions[v])==690,(v,len(predictions[v]))
    for mid,item in items.items():item['primary']=predictions['labse'][mid]
    texts={r['poem_id']:(root/'poemas'/f"{r['poem_id']}.txt").read_text(encoding='utf8') for r in rows}
    refs=list(csv.DictReader((root/'referencia/ground_truth_with_spans.csv').open(encoding='utf-8-sig')))
    by_ref=defaultdict(list)
    for ref in refs:by_ref[(ref['poem_id'],ref['mention'],str(ref['start_token']),str(ref['end_token']))].append(ref)
    repeated=Counter((r['poem_id'],r['mention']) for r in rows)
    exact_dups=Counter((r['poem_id'],r['mention'],str(r['start_token_original']),str(r['end_token_original'])) for r in rows)
    payload_groups=defaultdict(list)
    for row in rows:
        item=items[row['record_id']];m=item['mention']
        signature={'poem_id':m['poem_id'],'mention':m['surface'],'entity_type':m['entity_type'],'context':m['context'],
                   'criteria':[(c['qid'],c['labels'][0],c['descriptions'][0] if c['descriptions'] else '') for c in item['candidates']]}
        key=hashlib.sha256(json.dumps(signature,ensure_ascii=False).encode('utf8')).hexdigest()
        payload_groups[key].append(row['record_id']);item['direct_signature']=key
    referents_by_payload=defaultdict(set)
    for row in rows:
        referents_by_payload[items[row['record_id']]['direct_signature']].add((row['nil_by_user_policy'],tuple(row['accepted_qids'])))
    decomposition=[];reference=[];suspects=[];focused=[];ling=[];long=[];candidate_long=[];qc=[]
    def check(name,actual,expected):qc.append({'check':name,'actual':actual,'expected':expected,'passed':actual==expected})
    check('registros',len(rows),690)
    for row in rows:
        mid=row['record_id'];item=items[mid];m=item['mention'];text=texts[row['poem_id']];primary=item['primary'];pred=predictions[BEST][mid]
        assert item['reference_sha256']==manifest['derived_sha256']
        assert [r['qid'] for r in primary['ranked']]==list(dict.fromkeys(r['qid'] for r in primary['ranked']))
        for v in KEY_MODELS:
            p=predictions[v][mid]
            assert (p.get('qid') is not None)==(p['status']=='LINKED'),(v,mid)
            assert p.get('qid') is None or p['qid'] in {c['qid'] for c in item['candidates']}
            if v.endswith('_rerank'):assert p.get('qid') is None or p['qid'] in {c['qid'] for c in primary['ranked'][:5]}
        loc=location(row,item,text);target=targets(row);pos=first_position(item['candidates'],target);rank=first_position(primary['ranked'],target)
        stage=classify(row,item,primary,pred)
        base={'id':mid,'poema':row['poem_id'],'mencion':row['mention'],'tipo':row['entity_type'],
              'lema':m['lemma'],'nil':row['nil_by_user_policy'],'qid_aceptados_on':row['accepted_qids'],'qid_aceptados_off':row['exact_qids'],
              'gentilicio':row['is_gentilicio'],'adjetivo_geografico':row['is_geographic_adjective'],'multi_original':row['had_multiple_original_qids'],
              'snapshot_n':len(item['candidates']),'posicion_objetivo_snapshot':pos,'posicion_objetivo_labse_guardado':rank,
              'limite_ranking_labse_guardado':len(primary['ranked']),
              'estado_posicion_labse':'EN_RANKING_GUARDADO' if rank else ('FUERA_TOP10_GUARDADO_POSICION_TOTAL_NO_DISPONIBLE' if pos else 'OBJETIVO_NO_RECUPERADO') if not row['nil_by_user_policy'] else 'NO_APLICA_NIL',
              'objetivo_en_top5':rank is not None and rank<=5,'objetivo_en_snapshot':pos is not None,
              'prediccion_qid':pred.get('qid'),'prediccion_estado':pred['status'],
              'acierto_on':correct(row,pred),'acierto_off':correct(row,pred,False),
              'categoria_exclusiva_on':stage,'categoria_exclusiva_off':classify(row,item,primary,pred,False),
              'salida_erronea':None if correct(row,pred) else ('QID_EQUIVOCADO' if pred['status']=='LINKED' else pred['status']),
              'evidencia_etapa':f"objetivos={sorted(target)}; snapshot={pos}; ranking_guardado={rank}; top5={[x['qid'] for x in primary['ranked'][:5]]}; salida={pred['status']}:{pred.get('qid')}",
              'referencia_no_validada_independientemente':True,'estado_contexto':loc['state'],
              'contexto_poema_completo':loc['context_full'],'grupo_payload_directo':item['direct_signature'],
              'n_filas_mismo_payload_directo':len(payload_groups[item['direct_signature']])}
        decomposition.append(base)
        flags=[];aud=row['audit_original'];orig=qids(aud.get('qid_original'));proposed=qids(aud.get('qid_candidato_IA_NO_VALIDADO'))
        if row['nil_by_user_policy']:flags.append('QID_ORIGINAL_AUSENTE_NIL_POR_POLITICA_NO_PRUEBA_INEXISTENCIA')
        if row['had_multiple_original_qids']:flags.append('QID_ORIGINALES_MULTIPLES')
        if row['target_rule']=='ANY_OF_ALTERNATIVES_NOT_IDENTITY_EQUIVALENCE':flags.append('ALTERNATIVAS_ANY_OF_NO_EQUIVALENTES')
        if row['fallback_allowed']:flags.append('FALLBACK_RELACIONAL_REQUIERE_COTEJO')
        if proposed and set(proposed)!=set(orig):flags.append('PROPUESTA_IA_DIFIERE_DE_QID_ORIGINAL')
        if row['entity_type']=='UNKNOWN':flags.append('TIPO_UNKNOWN')
        if aud.get('type_original') and aud['type_original']!=row['entity_type']:
            flags.append('TIPO_NORMALIZADO_DIFIERE_DEL_ORIGINAL')
        accepted_descriptions=' '.join(' '.join(c.get('descriptions',[])) for c in item['candidates'] if c['qid'] in target)
        if re.search(r'mytholog|\bgod\b|goddess|deity|nymph|mythical|ancient',accepted_descriptions,re.I):
            flags.append('REFERENTE_MITOLOGICO_O_ANTIGUO_REQUIERE_COTEJO_NO_ERROR_DEMOSTRADO')
        if row['mention']!=row['mention'].strip():flags.append('ESPACIOS_EN_MENCION')
        if not loc['literal']:flags.append('MENCION_SIN_COINCIDENCIA_LITERAL')
        if not loc['stored_span_valid']:flags.append('SIN_SPAN_PERSISTIDO_VERIFICABLE')
        if len(loc['literal'])>1 and loc['anchor'] is None:flags.append('OCURRENCIA_REPETIDA_NO_ADJUDICABLE')
        if not loc['context_verified']:flags.append('CONTEXTO_NO_REPRODUCE_REGLA_PUBLICADA')
        key=(row['poem_id'],row['mention'],str(row['start_token_original']),str(row['end_token_original']))
        refmatches=by_ref[key];offset_checks=[]
        for ref in refmatches:
            try:a,b=int(ref['char_start']),int(ref['char_end']);valid=text[a:b]==row['mention']
            except (ValueError,TypeError):a=b=None;valid=False
            offset_checks.append({'a':a,'b':b,'coincide_texto':valid})
        if any(not r['coincide_texto'] for r in offset_checks):flags.append('OFFSET_REFERENCIA_HISTORICA_NO_COINCIDE_TEXTO')
        if exact_dups[key]>1:flags.append('DUPLICADO_DE_CLAVE_POEMA_MENCION_TOKENS')
        if row['mention'].strip() in ('Uraniae','Manilo'):flags.append('LEMA_POTENCIALMENTE_PROBLEMATICO_REVISION_NO_CORRECCION')
        if row['poem_id'] in POEMS and row['mention'].strip() in ('Oetaeos','Asia','Penelopeo','Tyrio','Africi'):
            flags.append('LECTURA_ADJETIVAL_VS_TIPO_REFERENTE_HIPOTESIS_FILOLÓGICA')
        if 'Q506770' in target and 'Q63532530' in {c['qid'] for c in item['candidates']}:
            flags.append('HIMENEO_GRIEGO_ROMANO_DISTINCION_IDENTITARIA_PENDIENTE')
        if len(referents_by_payload[item['direct_signature']])>1:
            flags.append('REFERENCIAS_DIFERENTES_CON_MISMO_PAYLOAD_NO_DISCRIMINABLE')
        votes={v:(predictions[v][mid]['status'],predictions[v][mid].get('qid')) for v in KEY_MODELS}
        accepted_labels={label.casefold().strip() for c in item['candidates'] if c['qid'] in target for label in c.get('labels',[])}
        if any(p.get('qid') not in target and any(label.casefold().strip() in accepted_labels for label in c.get('labels',[]))
               for v in KEY_MODELS for p in [predictions[v][mid]] for c in item['candidates'] if c['qid']==p.get('qid')):
            flags.append('ETIQUETA_COMPARTIDA_QID_DISTINTOS_HOMONIMIA_NO_EQUIVALENCIA')
        if len(set(votes.values()))>1:flags.append('DISCREPANCIA_ENTRE_SISTEMAS_NO_PRUEBA_ERROR_GOLD')
        if row['nil_by_user_policy'] and sum(x[0]=='LINKED' for x in votes.values())>=3:flags.append('NIL_CON_TRES_O_MAS_SISTEMAS_ENLAZANDO_HIPOTESIS')
        if row['poem_id'] in POEMS:flags.append('CASO_FOCAL_61_62')
        if aud.get('Comments'):flags.append('COMENTARIO_EDITORIAL_A_COTEJAR')
        priority='ALTA' if row['poem_id'] in POEMS or any('PROPUESTA_IA_DIFIERE' in f or 'NIL_CON_TRES' in f or 'DUPLICADO_DE_CLAVE' in f or 'CONTEXTO_NO' in f or 'HIMENEO_GRIEGO' in f or 'MISMO_PAYLOAD' in f for f in flags) else 'MEDIA' if flags else 'BAJA'
        proposal='Cotejar texto, identidad y tipo con edición crítica; mantener la referencia operativa hasta decisión humana.'
        if row['nil_by_user_policy']:proposal='Revisar si ausencia de anotación significa NIL; no convertir automáticamente a un QID sugerido por sistemas.'
        rr={'id':mid,'poema':row['poem_id'],'mencion':row['mention'],'tipo':row['entity_type'],'lema_guardado':m['lemma'],
            'tipo_original':aud.get('type_original'),'tipo_normalizado':aud.get('tipo_normalizado'),
            'fuente':row['source'],'fila_excel_original':aud.get('fila_original'),
            'qid_originales':orig,'propuesta_ia_original':proposed,'referencia_operativa':row['accepted_qids'],
            'predicciones_cinco_sistemas':votes,
            'candidatos_aceptados_en_snapshot':[{'qid':c['qid'],'etiqueta':c['labels'],'descripcion':c['descriptions']} for c in item['candidates'] if c['qid'] in target],
            'comentario_original':aud.get('Comments'),'observacion_IA_original':aud.get('observacion_curaduria'),
            'prioridad_IA_original':aud.get('prioridad_revision'),'validacion_humana_original':aud.get('validacion_humana'),
            'referencia_exacta':row['exact_qids'],'qid_relacionados':row['related_geographic_qids'],
            'regla_referencia':row['target_rule'],'nil':row['nil_by_user_policy'],'multi_original':row['had_multiple_original_qids'],
            'gentilicio':row['is_gentilicio'],'adjetivo_geografico':row['is_geographic_adjective'],
            'flags_calidad':flags,'motivos_sospecha_o_cotejo':flags,'evidencia_disponible':base['evidencia_etapa'],
            'tipo_lectura_evidencia':'Indicadores estructurales y discrepancias no prueban falsedad de la referencia',
            'estado_localizacion':loc['state'],'ocurrencias_literales':len(loc['literal']),
            'offsets_históricos_comprobados':offset_checks,'n_claves_históricas_coincidentes':len(refmatches),
            'start_token_original':row['start_token_original'],'end_token_original':row['end_token_original'],
            'start_pipeline':m['start'],'end_pipeline':m['end'],'contexto_efectivo':m['context'],
            'prioridad':priority,'propuesta_no_vinculante':proposal,'estado':PENDING,
            'decision_humana':'','justificacion_filologica':'','qid_validado_humano':'','validador':'','fecha_validacion':''}
        reference.append(rr)
        if flags:suspects.append(rr)
        base['flags_referencia_adicionales']=flags
        if row['poem_id'] in POEMS:
            fr={**base,'contexto_efectivo':m['context'],'candidatos_snapshot':item['candidates'],
                'ranking_labse_guardado':primary['ranked'],'versos_localizados':loc['lines'],
                'versos_posibles':loc['possible_lines'],'revision_humana':PENDING,
                'decision_humana':'','justificacion_filologica':''}
            for v in KEY_MODELS:
                pv=predictions[v][mid];mode='direct' if v.endswith('_direct') else 'primary' if v=='labse' else 'rerank'
                fr[v+'_estado']=pv['status'];fr[v+'_qid']=pv.get('qid');fr[v+'_acierto']=correct(row,pv)
                fr[v+'_error']=classify(row,item,primary,pv,mode=mode)
            focused.append(fr)
            ling.append(linguistic(row,item,text,predictions,variants,loc))
            for v in variants:
                pv=predictions[v][mid]
                mode='primary' if v in plan['primary'] or pv.get('route')=='primary_only' else 'direct' if v.endswith('_direct') else 'rerank'
                long.append({'id':mid,'poema':row['poem_id'],'mencion':row['mention'],'modelo':v,'estado':pv['status'],
                             'qid':pv.get('qid'),'acierto_on':correct(row,pv),'acierto_off':correct(row,pv,False),
                             'tipo_error':classify(row,item,primary,pv,mode=mode),'ruta':pv.get('route'),
                             'metadata_original':pv.get('metadata'),'revision':PENDING})
            for i,candidate in enumerate(item['candidates'],1):
                candidate_long.append({'id':mid,'poema':row['poem_id'],'mencion':row['mention'],'pos_snapshot':i,
                    'qid':candidate['qid'],'etiqueta':candidate['labels'],'descripcion':candidate['descriptions'],
                    'alias':candidate['aliases'],'p31':candidate['p31'],'aceptado_on':candidate['qid'] in targets(row),
                    'aceptado_off':candidate['qid'] in targets(row,False),
                    'pos_labse_guardado':first_position(primary['ranked'],{candidate['qid']}),
                    'en_top5':candidate['qid'] in {x['qid'] for x in primary['ranked'][:5]}})
    groups={'global':rows,**{'tipo_'+t:[r for r in rows if r['entity_type']==t] for t in sorted({r['entity_type'] for r in rows})},
            'gentilicios':[r for r in rows if r['is_gentilicio']], 'adjetivos_geograficos':[r for r in rows if r['is_geographic_adjective']],
            'multiples':[r for r in rows if r['had_multiple_original_qids']],
            **{poem:[r for r in rows if r['poem_id']==poem] for poem in sorted(texts)}}
    statrows=[];stage_stats=[]
    for fallback in (True,False):
        for group,subset in groups.items():
            for v in KEY_MODELS:
                s=stats(subset,items,predictions[v],fallback);statrows.append({'grupo':group,'modelo':v,**s})
            counts=Counter(classify(r,items[r['record_id']],items[r['record_id']]['primary'],predictions[BEST][r['record_id']],fallback) for r in subset)
            stage_stats.extend({'grupo':group,'fallback':fallback,'categoria_exclusiva':k,'n':n,'denominador_grupo_solicitado':len(subset)} for k,n in sorted(counts.items()))
    for poem,expected in EXPECTED.items():
        subset=[r for r in rows if r['poem_id']==poem];check(poem+'_n',len(subset),59 if poem==POEMS[0] else 22)
        for v,n in zip(KEY_MODELS,expected):check(poem+'_'+v,sum(bool(correct(r,predictions[v][r['record_id']])) for r in subset),n)
    counts=Counter(r['categoria_exclusiva_on'] for r in decomposition)
    check('suma_categorias_exclusivas',sum(counts.values()),690)
    check('aciertos_mejor',counts['ACIERTO_QID']+counts['ACIERTO_NIL'],310)
    check('errores_recuperacion',counts['ERROR_RECUPERACION'],238)
    check('errores_no_nil_disponible',counts['ERROR_TOP5']+counts['ERROR_DECISOR'],72)
    check('errores_nil',sum(n for k,n in counts.items() if k.startswith('ERROR_NIL_')),70)
    check('ids_unicos_referencia',len({r['id'] for r in reference}),690)
    check('ids_unicos_prioritarios',len({r['id'] for r in suspects}),len(suspects))
    for v in KEY_MODELS:
        for fallback in (True,False):
            actual=stats(rows,items,predictions[v],fallback)
            existing=evaluation['metrics'][v+'/original'][f'all/fallback_{fallback}/exclude_multi_False']
            check(f'accuracy_recalculada_{v}_{fallback}',actual['accuracy'],existing['accuracy'])
    suspect_order={'ALTA':0,'MEDIA':1,'BAJA':2};suspects.sort(key=lambda r:(suspect_order[r['prioridad']],r['poema'],r['id']))
    instructions=[{'campo':'Condición','definicion':'orden original; fallback ON para aciertos principales; OFF explícito en columnas separadas'},
                  {'campo':'Posición LaBSE','definicion':'Solo se guarda top 10; ausencia de una entidad recuperada no permite inventar su posición 11–15.'},
                  {'campo':'Flags','definicion':'Señales de cotejo, no correcciones verificadas del gold.'},
                  {'campo':'Numeración versal','definicion':'TXT local: línea física y ordinal no vacío; no numeración crítica canónica.'},
                  {'campo':'Parser','definicion':'No hay dependencias/POS persistidos; no se ejecutó parser ni modelos nuevos.'},
                  {'campo':'Integridad','definicion':'Todas las propuestas están pendientes. No se cambió ninguna referencia, predicción ni snapshot.'}]
    workbook(out/'auditoria_carmen_61_62.xlsx',{'LEEME':instructions,'menciones_81':focused,'decisiones_31_modelos':long,'candidatos_y_rankings':candidate_long,'control_resultados':qc})
    workbook(out/'auditoria_referencia.xlsx',{'LEEME':instructions,'referencia_690':reference,'prioritarios':suspects,'control_integridad':qc})
    poemstats=[s for s in statrows if s['grupo'] in POEMS]
    workbook(out/'analisis_linguistico_carmen_61_62.xlsx',{'LEEME':instructions,'analisis_81_menciones':ling,'decisiones_31_modelos':long,'factores_confusion':poemstats,'control_resultados':qc})
    csvwrite(out/'descomposicion_errores.csv',decomposition);csvwrite(out/'casos_prioritarios_revision.csv',suspects)
    csvwrite(out/'estadisticas_desempeno.csv',statrows);csvwrite(out/'recuentos_etapas.csv',stage_stats)
    csvwrite(out/'control_integridad.csv',qc);csvwrite(out/'manifiesto_predicciones.csv',hashes)
    csvwrite(out/'repeticion_payloads.csv',[{'firma':k,'n_filas':len(v),'ids':v} for k,v in payload_groups.items() if len(v)>1])
    repetition_stats=[]
    for poem in POEMS:
        subset=[r for r in rows if r['poem_id']==poem]
        for v in KEY_MODELS:
            for grouping in ('payload_directo','conjunto_qid_aceptado'):
                grouped=defaultdict(list)
                for r in subset:
                    key=items[r['record_id']]['direct_signature'] if grouping=='payload_directo' else (r['nil_by_user_policy'],tuple(sorted(r['accepted_qids'])))
                    grouped[key].append(bool(correct(r,predictions[v][r['record_id']])))
                repetition_stats.append({'poema':poem,'modelo':v,'agrupacion':grouping,'grupos':len(grouped),
                    'menciones':len(subset),'accuracy_micro':sum(sum(x) for x in grouped.values())/len(subset),
                    'accuracy_macro_grupo':sum(sum(x)/len(x) for x in grouped.values())/len(grouped),
                    'advertencia':'Agrupación descriptiva; conjuntos any-of no implican equivalencia de entidades; no nueva prueba de significación.'})
    csvwrite(out/'rendimiento_repeticion.csv',repetition_stats)
    summary={'registros':len(rows),'categorias_on':dict(counts),'qc':qc,'flags_referencia':dict(Counter(f for r in reference for f in r['flags_calidad'])),
             'prioridades':dict(Counter(r['prioridad'] for r in suspects)),'estadisticas':statrows,
             'filas_focales':len(focused),'filas_linguisticas':len(ling),'decisiones_focales':len(long),
             'repeticion_estadisticas':repetition_stats,
             'fuentes_linguisticas':[
                 {'url':'https://content.ucpress.edu/chapters/10257.intro.pdf','uso':'Introducción, sección métrica: 61 cuatro gliconios + ferecracio; consulta 17/11/2026'},
                 {'url':'https://texts.alpheios.net/text/urn:cts:latinLit:phi0472.phi001.alpheios-text-lat1/passage/62','uso':'Merrill/Alpheios: 62 hexámetro dactílico; consulta 17/11/2026'},
                 {'url':'https://dcc.dickinson.edu/catullus/61','uso':'Edición de contraste, diferencias con TXT local; no se sustituye el texto experimental'},
                 {'url':'https://dcc.dickinson.edu/catullus/62','uso':'Organización de voces y texto de contraste; no se sustituyen snapshots'}],
             'restricciones':{'inferencia_nueva':False,'api_paga':False,'consultas_wikidata_nuevas':False,'referencia_modificada':False,'parser_nuevo':False,'commit_autorizado':False}}
    (out/'resumen_auditoria.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf8')
    from informe import build_report
    build_report(out,rows,items,predictions,reference,focused,ling,summary,texts,variants)
    print(json.dumps({'categorias':dict(counts),'qc_failed':[x for x in qc if not x['passed']],
                      'menciones_focales':len(focused),'prioritarios':len(suspects)},ensure_ascii=False,indent=2),flush=True)


if __name__=='__main__':main()
