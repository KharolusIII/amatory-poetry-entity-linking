"""Narrative and PDF generated from verified audit tables; no pipeline changes."""
from collections import Counter, defaultdict
from pathlib import Path
from xml.sax.saxutils import escape
import json


def pct(x):return '—' if x is None else f'{x*100:.2f}%'.replace('.',',')


def build_report(out,rows,items,predictions,reference,focused,ling,summary,texts,variants):
    from auditar import KEY_MODELS,BEST,POEMS,correct,classify,targets,stats
    parts=[]
    def h(text,level=2):parts.append('#'*level+' '+text+'\n')
    def p(text):parts.append(text+'\n')
    def table(headers,data):
        parts.append('| '+' | '.join(headers)+' |\n| '+' | '.join('---' for _ in headers)+' |\n'+
                     '\n'.join('| '+' | '.join(str(v).replace('|',' / ').replace('\n',' ⏎ ') for v in r)+' |' for r in data)+'\n')
    def get(group,model=BEST,fallback=True):
        return next(s for s in summary['estadisticas'] if s['grupo']==group and s['modelo']==model and s['fallback']==fallback)
    h('Auditoría científica posterior de FULL690',1)
    p('Campaña full690_246b9b34c6 · 17 de noviembre de 2026 · orden original · análisis independiente de predicciones persistidas.')
    p('Esta auditoría no modifica referencia, candidatos, predicciones, pesos ni umbrales. No ejecuta inferencia, parser, entrenamiento ni API paga. La referencia es una auditoría IA aceptada operativamente, todavía sin validación filológica independiente. Los indicadores de sospecha son etiquetas adicionales: no alteran los recuentos de error.')
    h('1. Qué se auditó y qué no se puede reconstruir')
    p('Se leen los 690 registros originales derivados, el Excel fuente, los 690 snapshots de prepared.json, el CSV histórico con offsets, los textos de 108 poemas y 5.556 archivos originales de predicción: cinco configuraciones para las 690 filas y las 31 variantes para las 81 filas focales. Se conserva una copia analítica con hashes y rutas originales. No se sustituyen las predicciones individuales por el CSV agregado.')
    p('Cinco configuraciones globales: LaBSE, Kev-9B directo, Kev-9B reranking, Luna directo y Luna reranking. Para las otras 26 variantes se auditan individualmente las 81 filas de 61/62; no se afirma un nuevo desglose global por tipo de esas variantes. El resultado por tipo de las cinco configuraciones se entrega en estadisticas_desempeno.csv.')
    p('LaBSE solo persistió sus 10 primeros candidatos. Se puede reconstruir recall@5/@10 y la shortlist top 5; no una posición exacta 11–15 de un QID que quedó fuera del ranking guardado. No hay árboles de dependencias, POS ni análisis de escansión guardados para FULL690. Se usan lema y tipo disponibles; no se ejecutó un parser nuevo por la restricción de no inferencia.')
    p('El tipo del EL se proporciona desde la referencia normalizada, no desde predicciones nuevas de NER. El scorer histórico es una adaptación con candidatos/contextos actuales; no una reproducción end-to-end del artículo. Dependencias históricas declaradas: LatinCy la_core_web_lg 3.9.0 y spaCy 3.8.14; preparación FULL690: 3.9.8 y 3.8.18. No se demuestra retrospectivamente qué pesos estuvieron cargados durante la ejecución del artículo.')
    h('2. Definiciones operativas antes de las cifras')
    table(['Término','Definición'],[
        ['Original','Orden congelado del snapshot de recuperación; toda esta auditoría usa ese orden.'],
        ['Directo','El segundo decisor elige entre todos los candidatos congelados, hasta 15.'],
        ['Reranking','LaBSE ordena; el segundo decisor recibe solo sus cinco primeros candidatos, más NIL y NO_CANDIDATE.'],
        ['Cascada','Conserva LaBSE salvo ausencia de ranking, score <0,30 o margen <0,05; si deriva, usa top 5.'],
        ['Shuffle / reverse','Permutación con semilla fija / inversión del conjunto. No se ejecutan nuevamente aquí. En reranking LaBSE puede neutralizar la permutación inicial.'],
        ['NIL','QID original vacío, por política del usuario; no una demostración de inexistencia en Wikidata.'],
        ['NO_CANDIDATE','La lista no contiene una opción adecuada; se distingue de NIL.'],
        ['Fallback ON/OFF','ON acepta objetivos operativos incluidos los relacionados; OFF usa exact_qids y excluye filas sin objetivo exacto.'],
        ['Hipérbaton / encabalgamiento / metro','Orden/discontinuidad sintáctica / continuidad sintáctica entre versos / patrón de cantidades. Son fenómenos distintos y no se deducen unos de otros.'],
    ])
    h('3. Verificaciones y reconstrucción de los resultados')
    failed=[q for q in summary['qc'] if not q['passed']]
    p(f'Se ejecutaron {len(summary["qc"])} controles de consistencia: {len(summary["qc"])-len(failed)} correctos, {len(failed)} discrepancias. Se verifican IDs, hash de referencia, pertenencia de QID predichos a candidatos y a la shortlist efectiva, estados/QID y coincidencia de exactitudes recalculadas con evaluation.json.')
    table(['Poema','N','LaBSE','Kev-9B directo','Kev-9B rerank','Luna directo','Luna rerank'],[
        [poem,len([r for r in rows if r['poem_id']==poem])]+[get(poem,v)['correct'] for v in KEY_MODELS] for poem in POEMS])
    if failed:table(['Comprobación','Calculado','Esperado'],[[q['check'],q['actual'],q['expected']] for q in failed])
    else:p('Se reconstruyen las diez cifras publicadas de los dos poemas sin corregir datos para forzar coincidencias.')
    h('4. Descomposición mutuamente excluyente del mejor sistema')
    counts=summary['categorias_on'];total=sum(counts.values())
    table(['Categoría exclusiva','N','% sobre 690'],[[k,n,pct(n/690)] for k,n in sorted(counts.items())]+[['TOTAL',total,pct(total/690)]])
    p('Reglas: primero se determina acierto; en los errores no NIL se atribuye la primera etapa que imposibilita acertar: recuperación, exclusión del top 5, decisión final. El estado de salida erróneo es una dimensión separada. En NIL se separan LINKED, NO_CANDIDATE y otros estados. Las etiquetas de sospecha de referencia nunca se suman como categorías de error.')
    decomp=list(__import__('csv').DictReader((out/'descomposicion_errores.csv').open(encoding='utf-8-sig')))
    breakdown=Counter((r['categoria_exclusiva_on'],r['salida_erronea']) for r in decomp if r['acierto_on']=='False')
    table(['Etapa','Salida incorrecta','N'],[[a,b,n] for (a,b),n in sorted(breakdown.items())])
    roman_cases=[r for r in rows if 'Q506770' in targets(r) and predictions[BEST][r['record_id']].get('qid')=='Q63532530'
                 and classify(r,items[r['record_id']],items[r['record_id']]['primary'],predictions[BEST][r['record_id']])=='ERROR_DECISOR']
    p(f'Dentro de los {counts.get("ERROR_DECISOR",0)} errores de decisión con objetivo en top 5, {len(roman_cases)} eligen Q63532530 frente al Q506770 aceptado. La concentración y la distinción griego/romano se auditan en las secciones 7 y 8; no se recodifican como aciertos.')
    h('5. Recuperación, shortlist y exactitud condicional')
    for fallback in (True,False):
        s=get('global',fallback=fallback)
        h('Fallback '+('ON' if fallback else 'OFF'),3)
        table(['Indicador','Numerador','Denominador','Valor'],[
            ['Accuracy global',s['correct'],s['scorable'],pct(s['accuracy'])],
            *[[f'Recall snapshot @{k}',s[f'snapshot_recall_at_{k}_numerator'],s['non_nil_count'],pct(s[f'snapshot_recall_at_{k}'])] for k in (1,5,10,15)],
            *[[f'Recall ranking LaBSE @{k}',s[f'labse_recall_at_{k}_numerator'],s['non_nil_count'],pct(s[f'labse_recall_at_{k}'])] for k in (5,10)],
            ['Recall shortlist efectiva',s['shortlist_recall_at_5_numerator'],s['non_nil_count'],pct(s['shortlist_recall_at_5'])],
            ['Accuracy no NIL | QID en snapshot',s['accuracy_non_nil_given_snapshot_correct'],s['accuracy_non_nil_given_snapshot_n'],pct(s['accuracy_non_nil_given_snapshot'])],
            ['Accuracy no NIL | QID en top 5',s['accuracy_non_nil_given_top5_correct'],s['accuracy_non_nil_given_top5_n'],pct(s['accuracy_non_nil_given_top5'])],
        ])
    p('Los recalls no NIL usan todos los casos evaluables del grupo, incluidos los que carecen de QID recuperado. La exactitud condicional usa solo los no NIL cuyo objetivo está en la lista especificada. No se añaden los NIL al denominador condicional. El recall del snapshot @5 y el recall del ranking LaBSE @5 son operaciones distintas. La shortlist efectiva de Luna reranking es precisamente ese top 5 de LaBSE, no los primeros cinco resultados de búsqueda.')
    h('6. Desempeño por tipo de entidad y otros subgrupos')
    table(['Tipo / condición','N','NIL','LaBSE','Kev-9B directo','Kev-9B rerank','Luna directo','Luna rerank'],[
        [t,get(t)['scorable'],get(t)['nil_count']]+[pct(get(t,v)['accuracy']) for v in KEY_MODELS]
        for t in ('tipo_PERSON','tipo_LOC','tipo_NORP','tipo_UNKNOWN','gentilicios','adjetivos_geograficos','multiples')])
    p('Los tipos son categorías operativas de anotación y no deben confundirse con ontologías validadas de referentes. Gentilicios, adjetivos geográficos y múltiples se solapan con los tipos; no se suman. UNKNOWN contiene solo dos filas. Son comparaciones descriptivas: no se realiza selección de modelos por subgrupo ni se presentan nuevas pruebas confirmatorias.')
    table(['Grupo','Recuperación ausente','Excluido top 5','Decisor incorrecto','NIL incorrecto'],[
        [g,*[sum(1 for r in decomp if r['tipo']==g.replace('tipo_','') and r['categoria_exclusiva_on']==stage) for stage in ('ERROR_RECUPERACION','ERROR_TOP5','ERROR_DECISOR')],
         sum(1 for r in decomp if r['tipo']==g.replace('tipo_','') and r['categoria_exclusiva_on'].startswith('ERROR_NIL_'))]
        for g in ('tipo_PERSON','tipo_LOC','tipo_NORP','tipo_UNKNOWN')])
    h('7. Carmen 61 y 62: factores de confusión')
    poem_groups={poem:[r for r in rows if r['poem_id']==poem] for poem in POEMS}
    table(['Factor','Carmen 61','Carmen 62'],[
        ['Menciones',*[len(poem_groups[p]) for p in POEMS]],
        ['Tipos',*[dict(Counter(r['entity_type'] for r in poem_groups[p])) for p in POEMS]],
        ['NIL',*[sum(r['nil_by_user_policy'] for r in poem_groups[p]) for p in POEMS]],
        ['Contextos que son el poema completo',*[sum(items[r['record_id']]['mention']['context']==texts[p] for r in poem_groups[p]) for p in POEMS]],
        ['Objetivos en snapshot',*[f"{get(p)['snapshot_recall_at_15_numerator']}/{get(p)['non_nil_count']}" for p in POEMS]],
        ['Objetivos en top 5 LaBSE',*[f"{get(p)['labse_recall_at_5_numerator']}/{get(p)['non_nil_count']}" for p in POEMS]],
        ['Formas distintas',*[len({r['mention'] for r in poem_groups[p]}) for p in POEMS]],
        ['Hymenaee/Hymen',*[sum(r['mention'].strip().lower() in ('hymenaee','hymen') for r in poem_groups[p]) for p in POEMS]],
    ])
    for poem,subset in poem_groups.items():
        h(poem,3)
        # Group by actual payload content, not only surface or target.
        repeated_groups=defaultdict(list)
        for row in subset:repeated_groups[items[row['record_id']]['direct_signature']].append(row)
        table(['Forma','Filas de payload idéntico','Referencia','Top snapshot','Top LaBSE','LaBSE','Kev directo','Kev rerank','Luna directo','Luna rerank'],[
            [rs[0]['mention'],len(rs),rs[0]['accepted_qids'],
             next((i for i,c in enumerate(items[rs[0]['record_id']]['candidates'],1) if c['qid'] in targets(rs[0])),None),
             next((i for i,c in enumerate(items[rs[0]['record_id']]['primary']['ranked'],1) if c['qid'] in targets(rs[0])),None),
             *[f"{sum(bool(correct(r,predictions[v][r['record_id']])) for r in rs)}/{len(rs)}" for v in KEY_MODELS]]
            for rs in sorted(repeated_groups.values(),key=len,reverse=True)[:6]])
        # Show an ID-backed account of disagreements, without claiming a cognitive cause.
        contrast=defaultdict(list)
        for r in subset:
            mid=r['record_id'];key=(r['mention'],tuple(r['accepted_qids']),
                tuple((predictions[v][mid]['status'],predictions[v][mid].get('qid')) for v in KEY_MODELS))
            contrast[key].append(mid)
        for (surface,accepted,choices),ids in sorted(contrast.items(),key=lambda t:len(t[1]),reverse=True)[:6]:
            p(f'Evidencia: {surface!r}, {len(ids)} filas, ID de ejemplo {ids[0]}; referencia {list(accepted)}. '+
              '; '.join(v+'='+str(choice) for v,choice in zip(KEY_MODELS,choices))+'.')
    p('Una concentración en invocaciones repetidas cambia fuertemente la ponderación micro por mención. Filas con igual contexto, forma, tipo y candidatos no son ensayos independientes de comprensión de un nuevo contexto. El agrupamiento por poema del informe anterior evita tratarlas como 690 poemas, pero no transforma la comparación de dos poemas en evidencia causal sobre métrica o sintaxis.')
    p('Forma y lema importan antes del decisor: los siete Hymen del 61 y los 29 Hymenaee tienen el mismo QID operativo, pero listas de candidatos diferentes. Q63532530 aparece en la lista de Hymenaee y no en la de Hymen; no se puede atribuir toda diferencia de elección solo al vocativo o al contexto. En el 62, Hespere y Hesperus comparten lema Hesperus: el QID aceptado falta en los tres Hespere y está en el único Hesperus. El código puede detenerse al llenar 15 candidatos antes de explorar otras formas; los snapshots no prueban por sí solos la secuencia exacta de consultas que produjo cada lista.')
    p('Por tanto, para 61/62 no hay pérdida adicional del QID por el recorte top 5: entran 49/59 y 19/22 tanto al snapshot como al top 5. Las grandes caídas de reranking en el 61 proceden de elecciones finales sobre una opción correcta disponible. En el 62, el cambio de Luna directo a reranking se concentra en las 16 invocaciones repetidas: pasa del QID romano no aceptado al griego aceptado. Esto verifica dónde cambió la salida, no una causa mental ni un efecto del metro.')
    table(['Poema','Modelo','Grupos de payload','Accuracy micro','Accuracy macro payload'],[
        [r['poema'],r['modelo'],r['grupos'],pct(r['accuracy_micro']),pct(r['accuracy_macro_grupo'])]
        for r in summary['repeticion_estadisticas'] if r['agrupacion']=='payload_directo'])
    p('El promedio macro anterior da el mismo peso a cada grupo de payload directo; es una sensibilidad descriptiva, no un gold nuevo ni un contraste de significación. También se entrega rendimiento_repeticion.csv con agrupación por conjunto de QID aceptado; los conjuntos any-of no se tratan como equivalencias ontológicas.')
    h('8. Auditoría preliminar de referencia y prioridades')
    table(['Indicador adicional; categorías solapadas','Filas'],sorted(summary['flags_referencia'].items(),key=lambda t:-t[1]))
    p('La hoja referencia_690 conserva la referencia original, la propuesta IA y la operativa, además de las coincidencias literales y comprobaciones de offsets. Todas las decisiones humanas y justificaciones quedan vacías y con estado PENDIENTE DE VALIDACIÓN HUMANA. La lista prioritaria no duplica ID aunque acumule varios indicadores.')
    p('No se confunde falta de QID en el recuperador con error de referencia: puede reflejar limitaciones de búsqueda. Tampoco se usa el acuerdo de varios modelos como prueba de que un NIL está mal; comparten candidatos, tipos y sesgos. La categoría CASO_FOCAL_61_62 exige revisión por diseño, no porque esas 81 anotaciones se hayan demostrado incorrectas.')
    p('Caso central: los snapshots describen Q506770 como Hymen, Greek god of marriage ceremonies, y Q63532530 como Hymen, Roman deity presiding over matrimony. Elegir el segundo cuando solo se acepta el primero sigue siendo un error computacional de la campaña. La cercanía cultural/semántica exige revisar identidad, relación y política de anotación; las descripciones disponibles no prueban que los QID sean equivalentes. No se añade el segundo al gold ni se presentan aciertos corregidos. Q1640630, descrito como obispo de Jerusalén, es otro homónimo competidor del mismo snapshot.')
    for r in reference:
        if 'REFERENCIAS_DIFERENTES_CON_MISMO_PAYLOAD_NO_DISCRIMINABLE' in r['flags_calidad']:
            p(f'Insumo no discriminante: {r["id"]}, {r["poema"]}, {r["mencion"]!r}, referencia {r["referencia_operativa"]}, NIL={r["nil"]}. Comparte payload con otra fila de referencia diferente. Puede haber una distinción válida entre ocurrencias, pero el payload no marca cuál; no se concluye automáticamente que el gold esté mal.')
    p('Dos filas Suffenus de Carmen 22 comparten la clave poema/forma/tokens con tokens ausentes. Es una colisión de identificadores de ubicación, no prueba suficiente de anotación duplicada: se conservan los dos ID y se exige adjudicar ocurrencias antes de eliminar nada.')
    for r in reference:
        if r['poema'] in POEMS and r['mencion'].strip() in ('Oetaeos','Asia','Penelopeo','Uraniae','Manilo'):
            p(f'Caso a cotejar: {r["id"]}, {r["mencion"]!r}, tipo {r["tipo"]}, lema {r["lema_guardado"]!r}, original {r["qid_originales"]}, operativo {r["referencia_operativa"]}. Las lecturas adjetivales, epítetos y homonimias se registran como hipótesis; no se reemplaza el QID.')
    h('9. Características lingüísticas y poéticas potencialmente asociadas con los errores de Entity Linking')
    h('9.1 Métrica y organización discursiva',3)
    p('El Carmen 61 se describe métricamente como estrofas de cuatro gliconios y un ferecracio; el 62 está en hexámetros dactílicos. Esta caracterización procede de fuentes editoriales, no de una escansión ejecutada en la auditoría. La edición de contraste de 62 distingue voces de jóvenes y doncellas, mientras el TXT experimental no contiene esas etiquetas de hablante. La organización coral/discursiva es un factor distinto del metro y de la sintaxis.')
    p('Fuentes: [introducción de UC Press, sección métrica, pp. 34–35 del PDF](https://content.ucpress.edu/chapters/10257.intro.pdf); [Merrill/Alpheios, Carmen 62](https://texts.alpheios.net/text/urn:cts:latinLit:phi0472.phi001.alpheios-text-lat1/passage/62); [Dickinson, 61](https://dcc.dickinson.edu/catullus/61) y [Dickinson, 62](https://dcc.dickinson.edu/catullus/62). Consultadas el 17/11/2026. No se consultó Wikidata externo ni se añadieron candidatos.')
    p('Se preserva la numeración del TXT local (línea física y ordinal no vacío). No se iguala automáticamente con los versos de una edición crítica: hay variantes, lagunas y particiones diferentes. Por ejemplo, el local 61 tiene Vinia Manilo donde Dickinson presenta Iunia Manlio; esto exige cotejo editorial y no una corrección automática del texto experimental.')
    h('9.2 Observaciones textuales y propuestas filológicas',3)
    table(['Mención / poema','Evidencia local','Hipótesis pendiente; no explicación causal verificada'],[
        ['Heliconii, 61','Collis o Heliconii / cultor','Relación genitiva y cabeza nominal entre versos; comprobar papel sintáctico.'],
        ['Phrygium, 61','ad Phrygium Venus / iudicem','Adjetivo y nombre separados por Venus y salto de verso; posible discontinuidad y referencia a París frente a región.'],
        ['Telemacho / Penelopeo, 61','matre Telemacho manet / fama Penelopeo','Relación de epíteto con el personaje; el QID de Penélope puede ser relacional, no una mención directa.'],
        ['Oetaeos, 62','Oetaeos ostendit Noctifer ignes','Lectura adjetival de ignes frente a colectivo Oetaei de la referencia; revisar tipo y relación.'],
        ['Hymenaee / Hymen, ambos','Fórmulas con o/O e invocaciones repetidas','La alternativa canto nupcial frente a dios puede depender del contexto; la predicción permite verificar elección, no motivo interno.'],
        ['Hespere / Hesperus, 62','Hespere ... ignis; mutato ... nomine','Personificación, estrella y cambio de nombre dentro del discurso; no atribuir un error a vocativo sin controlar recuperación.'],
    ])
    p('Los ejemplos no son anotaciones sintácticas humanas definitivas. No hay parse de dependencias persistido que permita medir automáticamente longitud de arcos o cantidad de hipérbatos. Las distancias que sí se entregan son distancias literales a pistas propuestas, no distancias sintácticas. Las etiquetas potenciales se mantienen separadas de observaciones verificadas de repetición, texto, saltos de línea y ventanas.')
    h('9.3 Contexto efectivamente recibido',3)
    table(['Condición','Carmen 61','Carmen 62'],[
        ['Poema completo',*[sum(x['contexto_es_poema_completo'] for x in ling if x['poema']==p) for p in POEMS]],
        ['Span persistido y verificado',*[sum(x['estado_localizacion']=='SPAN_PERSISTIDO_VERIFICADO' for x in ling if x['poema']==p) for p in POEMS]],
        ['Ocurrencia no adjudicada',*[sum(x['estado_localizacion']=='OCURRENCIA_AMBIGUA' for x in ling if x['poema']==p) for p in POEMS]],
        ['Con pista propuesta fuera de ventana',*[sum(bool(x['pistas_propuestas_fuera_ventana']) for x in ling if x['poema']==p) for p in POEMS]],
    ])
    p('El Excel conserva el contexto efectivo completo, el verso anclado solo si puede justificarse, todas las líneas posibles si hay ambigüedad, la pista propuesta, distancia entre bordes de caracteres/tokens aproximados y si esa pista queda dentro del payload. No se inventa el verso individual de una fila repetida sin offset. Un contexto de poema completo no puede ampliarse dentro del mismo poema; sí puede requerir marcadores de mención/verso en otra campaña, cuya utilidad no está probada aquí.')
    outside=[x for x in ling if x['pistas_propuestas_fuera_ventana']]
    if outside:
        for x in outside:
            p(f'Pista fuera de ventana, sujeta a validación: {x["id"]}, {x["mencion"]!r}: {json.dumps(x["pistas_propuestas_fuera_ventana"],ensure_ascii=False)}. Mejor sistema acierta={x["mejor_sistema_acierta"]}; errores en las cinco configuraciones={x["errores_cinco_configuraciones"]}.')
            if x['mejor_sistema_acierta']:
                p('El mejor sistema ya resuelve este caso. La pista externa permite proponer un control exploratorio de ventana, pero no demuestra una mejora recuperable ni que la limitación de ±150 haya causado el error de otro modelo.')
    else:p('Ninguna de las pistas propuestas y medibles quedó fuera de las ventanas efectivas de estas 81 filas. Esto no demuestra suficiencia semántica del contexto ni descarta otra pista todavía no anotada. No hay un caso verificado que justifique afirmar que ampliar la ventana habría corregido una predicción.')
    h('9.4 Hipótesis verificables para una campaña futura',3)
    p('H1: parte del contraste 61/62 está concentrado en payloads formularios repetidos; verificar con tasas por grupo de payload y por referente antes de una inferencia nueva. H2: diferencias directo/reranking se asocian al recorte de alternativas o a cambios de orden/contexto, no necesariamente al metro; los estados y candidatos permiten distinguir exclusión y elección errónea. H3: los lemas problemáticos y las formas adjetivales afectan recuperación; revisar propuestas sin cambiar el gold de esta campaña. H4: marcadores de ocurrencia y versos podrían resolver ambigüedad de una mención repetida en poema completo; requiere diseño de prueba separado y referencia humana validada.')
    p('No se concluye que un metro cause más errores por comparar dos poemas. Tipos, NIL, tamaños, repetición, candidatos, top 5, referencia y formato del prompt son confusores explícitos. Las relaciones de sintaxis y discurso deben cotejarse filológicamente antes de codificarlas como variables explicativas.')
    h('10. Limitaciones y próximos pasos concretos')
    p('Prioridad 1: validar manualmente las filas 61/62, NIL, múltiples y lecturas adjetivales, preservando la referencia operativa. Prioridad 2: adjudicar offsets de formas repetidas con una edición fijada. Prioridad 3: estudiar rendimiento por referentes únicos y grupos de payload además de micro por mención. Prioridad 4: diseñar recuperación ampliada y un experimento de permutación de shortlist, sin mezclarlos con este archivo congelado. Prioridad 5: calibrar cascada en datos separados y registrar las versiones exactas de modelos, parser y pesos.')
    p('Los análisis se limitan a evidencia persistida. No se atribuyen intenciones internas al decisor; una selección de QID demuestra la salida, no una cadena de razonamiento. Las métricas por tipo son descriptivas y no se presentan como prueba causal. Los indicadores de referencia cubren calidad estructural y candidatos disponibles, no una validación de todas las identidades Wikidata.')
    h('11. Entregables, trazabilidad y reproducción')
    table(['Archivo','Contenido'],[
        ['auditoria_carmen_61_62.xlsx','81 menciones; 2.511 decisiones de las 31 variantes; candidatos y rankings; controles.'],
        ['descomposicion_errores.csv','690 filas con categorías exclusivas ON/OFF y salida errónea separada.'],
        ['auditoria_referencia.xlsx','690 anotaciones originales/operativas, indicadores y campos vacíos de validación humana.'],
        ['casos_prioritarios_revision.csv','IDs únicos y prioridades; señales superpuestas sin duplicar filas.'],
        ['analisis_linguistico_carmen_61_62.xlsx','81 filas lingüísticas, versos, contexto, pistas, distancias y todas las decisiones; confusores.'],
        ['estadisticas_desempeno.csv','Cinco sistemas: global, tipo, subgrupos y poema, ON/OFF; recalls ordenados y exactitudes condicionales.'],
        ['recuentos_etapas.csv','Categorías disjuntas por tipo, poema y subgrupos, ON/OFF.'],
        ['control_integridad.csv / manifiesto_predicciones.csv','Verificaciones y rutas/hashes de las 5.556 predicciones originales.'],
        ['evidencia/','Copias de lectura y código consultado; fuentes.json documenta archivos y hashes.'],
        ['scripts/ y tests/','Captura, análisis y pruebas reproducibles; sin commit ni push.'],
    ])
    p('Reproducir sin acceso a modelos: python scripts/auditar.py --out RUTA_AUDITORIA. Para reconstruir las copias de lectura: capturar_evidencia.py --project RAIZ_DRIVE --repo REPOSITORIO --out RUTA_AUDITORIA. La captura solo lee las fuentes y verifica igualdad si una copia ya existe; se debe usar una carpeta nueva si las fuentes cambiaron.')
    text='\n'.join(parts);(out/'informe_auditoria.md').write_text(text,encoding='utf8')
    pdf(out/'informe_auditoria.pdf',parts)


def pdf(path,parts):
    """Render the same report in a navigable PDF; spreadsheet detail stays separate."""
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle,PageBreak
    font=Path('C:/Windows/Fonts')
    for name,file in [('Audit','arial.ttf'),('Audit-Bold','arialbd.ttf')]:pdfmetrics.registerFont(TTFont(name,str(font/file)))
    pdfmetrics.registerFontFamily('Audit',normal='Audit',bold='Audit-Bold',italic='Audit',boldItalic='Audit-Bold')
    styles=getSampleStyleSheet()
    for name in ('BodyText','Normal','Heading1','Heading2','Heading3'):
        styles[name].fontName='Audit-Bold' if 'Heading' in name else 'Audit'
    styles['BodyText'].fontSize=9;styles['BodyText'].leading=12;styles['BodyText'].spaceAfter=8
    styles['Normal'].fontSize=7;styles['Normal'].leading=9
    styles['Heading1'].fontSize=17;styles['Heading1'].leading=21
    styles['Heading2'].fontSize=13;styles['Heading2'].leading=17
    story=[]
    for block in parts:
        if block.startswith('#'):
            hashes=len(block)-len(block.lstrip('#'));text=block[hashes:].strip()
            if hashes==2 and story:story.append(PageBreak())
            story.append(Paragraph(escape(text),styles['Heading'+str(min(hashes,3))]))
        elif block.startswith('| '):
            lines=block.strip().splitlines();rows=[line.strip('| ').split(' | ') for line in [lines[0]]+lines[2:]]
            n=len(rows[0]);widths=[17.4*cm/n]*n
            if n==2:widths=[6*cm,11.4*cm]
            if n>=8:widths=[3.5*cm]+[(17.4-3.5)*cm/(n-1)]*(n-1)
            data=[[Paragraph(escape(c),styles['Normal']) for c in row] for row in rows]
            t=Table(data,colWidths=widths,repeatRows=1,hAlign='LEFT')
            t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#DFEAF0')),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#F4F6F8')]),('VALIGN',(0,0),(-1,-1),'TOP'),('TOPPADDING',(0,0),(-1,-1),4),('BOTTOMPADDING',(0,0),(-1,-1),4)]))
            story.extend([t,Spacer(1,9)])
        else:story.append(Paragraph(escape(block).replace('\n','<br/>'),styles['BodyText']))
    class Document(SimpleDocTemplate):
        def afterFlowable(self,f):
            if isinstance(f,Paragraph) and f.style.name=='Heading2':
                title=f.getPlainText();self.canv.bookmarkPage(title);self.canv.addOutlineEntry(title,title,0)
    def footer(canvas,doc):
        canvas.saveState();canvas.setFont('Audit',8);canvas.drawString(1.8*cm,1*cm,'Auditoría FULL690 · referencia operativa sin validación humana independiente')
        canvas.drawRightString(19.2*cm,1*cm,str(doc.page));canvas.restoreState()
    Document(str(path),pagesize=(21*cm,29.7*cm),leftMargin=1.8*cm,rightMargin=1.8*cm,topMargin=1.7*cm,bottomMargin=1.8*cm,
             title='Auditoría científica FULL690 y análisis de Carmen 61 y 62').build(story,onFirstPage=footer,onLaterPages=footer)
