"""Build an offline, source-linked Spanish PDF from an existing FULL690 evaluation.

Requires reportlab and matplotlib; never loads models or calls a network/API.
Usage: python scripts/build_full690_report.py --run PATH --out PATH
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import subprocess
from xml.sax.saxutils import escape

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak,
    Image,
)
from reportlab.platypus.tableofcontents import TableOfContents


class ReportDoc(SimpleDocTemplate):
    def afterFlowable(self,flowable):
        if isinstance(flowable,Paragraph) and flowable.style.name=='Heading1':
            text=flowable.getPlainText()
            if text.startswith('Catulo') or text=='Índice de secciones':return
            key='section-'+hashlib.sha256(text.encode('utf-8')).hexdigest()[:16]
            self.canv.bookmarkPage(key)
            self.canv.addOutlineEntry(text,key,level=0,closed=False)
            self.notify('TOCEntry',(0,text,self.page,key))


def pct(x):
    return '—' if x is None else f'{100*x:.1f}%'.replace('.', ',')


def num(x):
    return '—' if x is None else f'{x:.3f}'.replace('.', ',')


def pv(x):
    return '—' if x is None else f'{x:.2g}'


def holm(values):
    """Holm adjusted p-values for the explicitly stated exploratory family."""
    result={};last=0
    for i,(key,p) in enumerate(sorted(values.items(),key=lambda x:x[1])):
        last=max(last,min(1.,(len(values)-i)*p));result[key]=last
    return result


def label(name):
    names={'jaiio_legacy':'Histórico adaptado','labse':'LaBSE completo',
           'labse_without_embedding':'LaBSE sin embedding','labse_without_type':'LaBSE sin tipo',
           'labse_without_string':'LaBSE sin léxico','labse_without_latin':'LaBSE sin bonus latino',
           'labse_without_history':'LaBSE sin historia'}
    if name in names:return names[name]
    return (name.replace('gpt-6-luna','Luna').replace('kev-','Kev-')
            .replace('laya_vega4b','Laya/Vega 4B').replace('laya_multilingual','Laya multilingüe')
            .replace('laya_english','Laya inglés').replace('laya_typed','Laya Typed')
            .replace('_direct',' · directo').replace('_rerank',' · reranking').replace('_cascade',' · cascada'))


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--run',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True);args=parser.parse_args()
    run=args.run;out=args.out;out.mkdir(parents=True,exist_ok=True)
    def read(name):return json.loads((run/name).read_text(encoding='utf-8'))
    evaluation=read('evaluation.json');plan=read('campaign_plan.json');manifest=read('input_manifest.json')
    ner=read('ner.json');versions=read('runtime_preparation.json');ledger=read('gpt_full_budget.json')
    precalculation=read('gpt_precalculation.json')
    metrics=evaluation['metrics'];basekey='all/fallback_True/exclude_multi_False'
    original={k.rsplit('/',1)[0]:v[basekey] for k,v in metrics.items() if k.endswith('/original')}
    variants=sorted(original,key=lambda n:original[n]['accuracy'],reverse=True)
    paired=evaluation['paired_vs_labse'];adjusted=holm({k:v['mcnemar_exact_two_sided_p'] for k,v in paired.items()})
    baseline=original['labse'];best=original['gpt-6-luna_rerank']
    def metric(name,group='all',fallback=True,exclude=False,order='original'):
        return metrics[f'{name}/{order}'][f'{group}/fallback_{fallback}/exclude_multi_{exclude}']
    # Export all reported numeric cells, not only the subset printed in the PDF.
    flat=[];poems=[]
    for key,groups in metrics.items():
        for group,m in groups.items():
            if group=='by_poem':
                poems.extend({'variant_order':key,'poem_id':poem,**m} for poem,m in m.items())
            else:flat.append({'variant_order':key,'subset':group,**m})
    def csvwrite(name,rows):
        with (out/name).open('w',encoding='utf-8-sig',newline='') as stream:
            writer=csv.DictWriter(stream,list(rows[0]));writer.writeheader();writer.writerows(rows)
    csvwrite('metricas_completas.csv',flat);csvwrite('metricas_por_poema.csv',poems)
    csvwrite('estadisticas_pareadas.csv',[{'variant':k,**v,'holm_30_exploratory':adjusted[k]} for k,v in paired.items()])
    fonts=Path('C:/Windows/Fonts')
    if (fonts/'arial.ttf').is_file():
        for name,file in [('Body','arial.ttf'),('Body-Bold','arialbd.ttf'),('Body-Italic','ariali.ttf')]:
            pdfmetrics.registerFont(TTFont(name,str(fonts/file)))
        pdfmetrics.registerFontFamily('Body',normal='Body',bold='Body-Bold',italic='Body-Italic',boldItalic='Body-Bold')
    else:
        raise RuntimeError('Configure a Unicode TrueType font before rendering the Spanish PDF.')
    styles=getSampleStyleSheet()
    for key in ('Normal','BodyText','Heading1','Heading2','Heading3','Title'):
        styles[key].fontName='Body-Bold' if key.startswith('Heading') or key=='Title' else 'Body'
    styles['BodyText'].fontSize=10;styles['BodyText'].leading=14;styles['BodyText'].spaceAfter=8
    styles['Heading1'].fontSize=18;styles['Heading1'].leading=22;styles['Heading1'].spaceAfter=14
    styles['Heading1'].textColor=colors.HexColor('#16334B')
    styles['Heading2'].fontSize=12;styles['Heading2'].leading=16
    styles.add(ParagraphStyle(name='SmallText',fontName='Body',fontSize=8,leading=10,spaceAfter=5))
    styles.add(ParagraphStyle(name='Cell',fontName='Body',fontSize=8,leading=10))
    styles.add(ParagraphStyle(name='CoverSub',fontName='Body',fontSize=14,leading=20,alignment=TA_CENTER))
    story=[];markdown=[]
    def p(text,style='BodyText'):
        story.append(Paragraph(escape(text).replace('\n','<br/>'),styles[style]))
        markdown.append(text+'\n')
    def heading(text,level=1):
        story.append(Paragraph(escape(text).replace('\n','<br/>'),styles[f'Heading{level}']));markdown.append('#'*(level+1)+' '+text+'\n')
    def page(title):
        if story:story.append(PageBreak())
        heading(title)
    def table(headers,rows,widths=None):
        def cell(value):return Paragraph(escape(str(value)),styles['Cell'])
        data=[[cell(x) for x in headers]]+[[cell(x) for x in row] for row in rows]
        t=Table(data,colWidths=widths,repeatRows=1,hAlign='LEFT')
        t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#16334B')),
                              ('TEXTCOLOR',(0,0),(-1,0),colors.white),
                              ('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#F0F4F7')]),
                              ('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),6),
                              ('RIGHTPADDING',(0,0),(-1,-1),6),('TOPPADDING',(0,0),(-1,-1),3),
                              ('BOTTOMPADDING',(0,0),(-1,-1),3),
                              ('LINEBELOW',(0,0),(-1,0),.6,colors.HexColor('#16334B'))]))
        # Paragraphs have their own colors; explicitly set header markup.
        for i,h in enumerate(headers):data[0][i]=Paragraph('<font color="white"><b>'+escape(h)+'</b></font>',styles['Cell'])
        t._cellvalues[0]=data[0]
        story.append(t);story.append(Spacer(1,9))
        markdown.append('| '+' | '.join(headers)+' |\n| '+' | '.join(['---']*len(headers))+' |\n'+
                        '\n'.join('| '+' | '.join(str(x) for x in row)+' |' for row in rows)+'\n')
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'axes.spines.top':False,'axes.spines.right':False})
    def figure(name,fig,caption,height=9):
        file=out/(name+'.png');fig.savefig(file,dpi=170,bbox_inches='tight');plt.close(fig)
        # Preserve aspect ratio, fit in the page rather than stretching charts.
        from PIL import Image as PILImage
        w,h=PILImage.open(file).size;targetw=17*cm;targeth=targetw*h/w
        if targeth>height*cm:targetw*=height*cm/targeth;targeth=height*cm
        story.append(Image(str(file),width=targetw,height=targeth));p(caption,'SmallText')
    page('Catulo · Entity Linking\nInforme completo de la campaña FULL 690')
    p('Metodología, modelos heredados, híbridos, ablaciones y evaluación estadística','CoverSub')
    story.append(Spacer(1,cm))
    table(['Campaña','Estado comprobado'],[
        ['Identificador',run.name],['Fecha del informe','17 de noviembre de 2026'],
        ['Referencia','Auditoría IA aceptada por el usuario; no es gold humano independiente'],
        ['Volumen','690 menciones, 108 poemas, 31 variantes y 93 combinaciones variante/orden'],
        ['Predicciones previstas','64.170; informe de completitud: '+str(evaluation['completion']['fully_complete'])],
        ['Modelos ejecutados','LaBSE/histórico; Kev 0.8B/4B/9B; cuatro Laya/Vega; GPT Luna'],
        ['Modelos excluidos','GPT Sol y Kev-27B no forman parte de esta ejecución'],
    ],[4*cm,13*cm])
    p('Orden de lectura: primero se definen datos, términos y combinaciones; después las métricas, los resultados y las pruebas estadísticas. Los anexos contienen las 93 combinaciones, resultados por poema y trazabilidad de fuentes.')
    p('Los resultados describen esta implementación y este conjunto acotado. No son una reproducción integral del artículo anterior ni una validación independiente de las recomendaciones de la auditoría.')

    page('Índice de secciones')
    p('El índice y los marcadores del PDF permiten navegar a las definiciones, tablas y anexos. Las definiciones y el protocolo preceden a la presentación de resultados.')
    toc=TableOfContents()
    toc.levelStyles=[ParagraphStyle(name='Contents',fontName='Body',fontSize=9.5,leading=12,spaceBefore=2)]
    story.append(toc)

    page('1. Glosario previo a las métricas')
    glossary=[
        ('Mención','Ocurrencia textual que se desea enlazar. El experimento recibe las 690 menciones del conjunto; no exige que el modelo de EL las detecte primero.'),
        ('QID','Identificador de una entidad Wikidata. El sistema debe seleccionar un QID de la lista proporcionada o una salida especial.'),
        ('Candidatos congelados / snapshot','Lista recuperada y enriquecida una vez para cada mención. Los modelos comparados usan ese mismo conjunto; la referencia no se inyecta para agregar el QID correcto.'),
        ('Scorer o ranker','Componente que asigna puntajes y ordena candidatos. Un puntaje de LaBSE no es una probabilidad calibrada de acierto.'),
        ('LaBSE','Codificador semántico que representa textos mediante vectores. En este pipeline su similitud se combina con tipo, léxico y heurísticas; no es el único componente del score.'),
        ('Directo','Kev, Laya o Luna elige entre hasta 15 candidatos del snapshot, sin preselección por LaBSE. Sigue dependiendo del recuperador común; no es búsqueda libre en Wikidata.'),
        ('Reranking / reclasificación','LaBSE ordena el conjunto; el segundo modelo decide sobre sus cinco mejores candidatos. No se promedian puntajes: se sustituye la decisión final.'),
        ('Cascada','LaBSE decide primero. Se deriva al segundo modelo si no hay ranking, si el primer score es menor que 0,30 o si la diferencia entre primero y segundo es menor que 0,05. La derivación usa el top 5; los casos restantes mantienen la decisión de LaBSE.'),
        ('Híbrido','Composición de componentes diferentes: aquí, preselección o decisión de LaBSE seguida, cuando corresponde, por Kev, Laya o Luna. No implica entrenamiento conjunto ni ensamble por votación.'),
    ]
    for term,meaning in glossary:heading(term,2);p(meaning)

    page('2. Orden, NIL, fallback y ablación')
    for term,meaning in [
        ('Original','Orden que conserva la recuperación/enriquecimiento del snapshot. No significa orden correcto ni orden de los QID de referencia.'),
        ('Reverse / inverso','Invierte la lista de candidatos del snapshot. Mantiene los mismos candidatos y permite explorar sesgo de posición.'),
        ('Shuffle / mezclado','Permutación reproducible con semilla 20261116. Se crea un generador nuevo por lista; no son múltiples semillas independientes. Cambia el orden, no el conjunto.'),
        ('Límite de esta prueba de orden','En reranking y en la rama delegada de cascada el segundo modelo recibe el top 5 reordenado por LaBSE. Por ello, original/reverse/shuffle pueden terminar generando exactamente el mismo prompt. Cero cambios allí no prueba ausencia de sesgo posicional del segundo modelo.'),
        ('NIL','Según la política del usuario: una fila sin QID original se considera NIL. La salida NIL representa ausencia de referente Wikidata; en este experimento esa ausencia procede de la política de referencia, no de una comprobación exhaustiva de Wikidata.'),
        ('NO_CANDIDATE','Ningún candidato listado corresponde a la mención. Puede existir un QID fuera de la lista. No equivale a NIL y no cuenta como acierto en una fila NIL.'),
        ('ABSTAIN / abstención','LaBSE no enlaza porque su score está por debajo de 0,30. LINKED significa que se produjo un QID, no que ese QID sea correcto.'),
        ('Fallback geográfico','Aceptación de un QID relacionado geográficamente cuando lo permite la referencia derivada. Ejemplo conceptual: un lugar asociado a un gentilicio no es necesariamente el referente exacto de ese gentilicio.'),
        ('Ablación','Desactivar una señal de LaBSE manteniendo las restantes. Aquí no se reentrena el modelo, no se renormalizan pesos y no se recalibra el umbral. La caída puede incluir más abstenciones además de cambios de orden.'),
    ]:heading(term,2);p(meaning)

    page('3. Datos y construcción de la referencia')
    p('Fuente: hoja Curacion del Excel Auditoria_GT_Catulo_SADIO_IA_trazable_2026-11-05.xlsx. Se preserva el archivo fuente y se deriva un registro por fila con ID estable. Los 690 registros corresponden a 108 poemas. El nombre dummy_full designa el conjunto de prueba completo; sus textos y modelos son reales, no inferencia simulada.')
    table(['Característica','Cantidad','Interpretación'],[
        ['Menciones totales','690','Unidad principal de evaluación'],['Casos no NIL','579','Admiten QID de referencia'],
        ['NIL por política','111','QID original vacío'],['QID originales múltiples','35','16 resueltos por propuesta IA; 19 conservan alternativas any-of'],
        ['Gentilicios','29','Subgrupo morfológico'],['Adjetivos geográficos','37','Subgrupo morfológico'],
        ['Fallback admisible','70','No todos son objetivos exclusivamente relacionados'],
        ['Solo objetivo geográfico relacionado','43','Excluidos del denominador exacto sin fallback'],
        ['Propuesta IA explícita aceptada','560','Regla principal en filas no NIL'],
    ],[6*cm,2*cm,9*cm])
    p('Prioridad de reglas: si el QID original está vacío, la fila es NIL incluso si otra columna sugiere candidatos. En las restantes, se acepta la propuesta IA explícita si existe; de lo contrario se retienen los QID originales. Para alternativas múltiples basta coincidir con uno de los QID admitidos (any-of); no se afirma que esos QID sean equivalentes.')
    p('La política se identifica como USER_ACCEPTED_AI_AUDIT_V1 y human_validation_claimed=false. No hay una separación de entrenamiento/desarrollo/test ni ajuste supervisado dentro de esta campaña. La auditoría aceptada tiene posible error y dependencia del juicio de IA; los resultados miden concordancia con ella.')
    p('Los subgrupos pueden solaparse: no deben sumarse para reconstruir 690. El análisis sin múltiples excluye las 35 filas originalmente multivaluadas, aunque algunas hayan quedado resueltas por la propuesta IA.')

    page('4. Pipeline común: textos, candidatos y controles')
    table(['Etapa','Operación','Salida'],[
        ['1. Texto y contexto','Leer el poema de Catulo; verificar offsets frente al texto literal','Ventana ±150 caracteres cuando hay span verificable; si no, poema completo'],
        ['2. Lema y formas','LatinCy sobre la mención; superficie, lema, raíz heurística y variantes u/v, ae/e','Consultas reproducibles a Wikidata'],
        ['3. Recuperación','MediaWiki wbsearchentities en latín e inglés; deduplicación y límite 15','Lista candidata inicial'],
        ['4. Enriquecimiento','SPARQL: etiqueta, descripción, alias, P31, nacimiento y muerte disponibles','Snapshot compartido por todos los modelos'],
        ['5. Puntaje primario','Histórico adaptado / LaBSE y cinco ablaciones','Ranking y umbral de abstención'],
        ['6. Segundo decisor','Directo, reranking o cascada por familia de modelos','QID / NIL / NO_CANDIDATE'],
        ['7. Persistencia','JSON por mención, variante y orden; ledger API y caché de respuestas','Reanudación sin repetir las salidas guardadas'],
        ['8. Evaluación','Referencia de auditoría aplicada solo después de las decisiones','Métricas y pruebas sobre predicciones guardadas'],
    ],[3*cm,7*cm,7*cm])
    p('El tipo de entidad proporcionado al EL procede de tipo_normalizado/type_original del conjunto, y no de una predicción NER fresca. Se evalúa EL con menciones y tipos dados. La evaluación NER separada no se encadena aquí para producir una métrica end-to-end.')
    p('La búsqueda se detiene al acumular al menos 15 QID y conserva los primeros 15; formas posteriores pueden no consultarse. El enriquecimiento conserva solo candidatos con información válida recuperada. Una búsqueda por formas latinas puede fallar en epítetos, gentilicios o variantes no cubiertas. Los snapshots impiden que una consulta posterior a Wikidata cambie la comparación entre modelos.')

    page('5. Modelos heredados y puntuación de LaBSE')
    p('Histórico adaptado: se extraen mediante AST la clase EntityRanker y sus constantes desde la copia del notebook histórico. Se conecta ese scorer a los vectores LaBSE, menciones, contexto y candidatos de esta campaña. No se vuelve a ejecutar todo el notebook anterior ni se usan aquí sus consultas históricas originales. La comparación controla los insumos actuales; no reproduce integralmente los resultados publicados.')
    p('LaBSE completo: implementación modular de las cinco señales del scorer. La fórmula ejecutada es:')
    p('score = 0,45 × similitud semántica + 0,25 × compatibilidad de tipo + 0,15 × similitud léxica + 0,05 × bonus latino + bonus histórico')
    table(['Señal','Definición ejecutada'],[
        ['Semántica','Producto de vectores normalizados de «mención . contexto» y «etiqueta : descripción».'],
        ['Tipo','Coincidencia de P31 con el conjunto esperado para PERSON/LOC/NORP; valores heurísticos para información ausente o incompatible.'],
        ['Léxico','RapidFuzz token_sort_ratio sobre superficie/lema contra etiqueta y alias; los alias pueden recibir factor 1,05.'],
        ['Latino','Fracción de marcadores léxicos latinos en la descripción, saturada al alcanzar tres.'],
        ['Historia','Solapamiento de nacimiento/muerte con la época de Catulo (−84 a −54). Sin fechas completas, 0; sin solapamiento, −0,2; con solapamiento, hasta +0,3.'],
    ],[3*cm,14*cm])
    p('LaBSE guarda como máximo 10 candidatos tras calcular puntajes para el conjunto; el scorer histórico conserva su ranking completo, hasta 15. Ambos enlazan el primero si score ≥0,30, y no producen NIL explícito. Esto limita su comparación con decisores que sí pueden acertar los 111 NIL.')
    p('No hay suma de probabilidades entre LaBSE y el segundo modelo. Los scores de LaBSE se usan para ordenar y decidir la ruta; los decisores reciben etiquetas/descripciones y contexto, sin los scores numéricos ni los QID gold.')

    page('6. Cómo se combinan Kev, Laya/Vega y Luna')
    table(['Familia','Configuración ejecutada','Combinaciones'],[
        ['Kev','jaredpalmer/kev-0.8b, kev-4b, kev-9b @v1.0; servidor local SystemOne','3 tamaños × 3 modos × 3 órdenes = 27'],
        ['Laya inglés','convaiinnovations/laya, subcarpeta por defecto','3 modos × 3 órdenes = 9'],
        ['Laya multilingüe','Mismo repositorio, subcarpeta multilingual','9'],
        ['Laya Typed','Mismo repositorio, subcarpeta typed-decisions','9'],
        ['Laya/Vega 4B',"laya.load(vegaml='4b', device='cuda')",'9'],
        ['GPT Luna','gpt-6-luna; Responses API; reasoning low; salida JSON restringida','9'],
        ['Primarios','Histórico, LaBSE y cinco ablaciones','7 × 3 órdenes = 21'],
    ],[3.5*cm,10*cm,3.5*cm])
    p('Total: 21 + 27 + 36 + 9 = 93 combinaciones. Cada una produce 690 decisiones: 64.170 archivos previstos. Vega 4B es otro backbone usado a través de Laya, no un quinto modelo ni una versión más grande del encoder multilingüe. Sol y Kev-27B fueron excluidos por selección final de coste y hardware.')
    p('Ejemplo de cascada: si LaBSE asigna 0,62 y 0,49 a sus dos mejores candidatos, conserva el primero; si asigna 0,41 y 0,39, deriva al segundo modelo porque el margen 0,02 es menor que 0,05. Si solo hay un candidato, el margen se trata como infinito y la derivación depende del score o de la ausencia de ranking.')
    delegated=precalculation['planned_cascade_delegations'];routed=690*len(plan['orders'])
    p(f'El precálculo registra {delegated} derivaciones sobre {routed} pares mención/orden ({pct(delegated/routed)}) para la cascada de cada segundo modelo. Los otros {routed-delegated} conservan LaBSE. Son rutas lógicas, no llamadas únicas: payloads idénticos pueden reutilizar caché.')
    p('El payload común contiene poema, mención, tipo y contexto, más las alternativas con QID, etiqueta y descripción. Se agregan NIL y NO_CANDIDATE como opciones diferentes. La instrucción general textual menciona QID/NO_CANDIDATE y la definición de NIL está en su alternativa; esa formulación debe revisarse en una futura auditoría de prompts.')
    p('Laya encoders usa max_len=8192 y rechaza truncamiento si el backend lo informa. Esto no constituye una auditoría independiente de todas las ventanas internas. Las probabilidades reportadas por estos modelos no se consideran calibradas sobre Catulo.')

    page('7. Métricas y estadística: cómo leer los resultados')
    for title,text in [
        ('Exactitud / accuracy','Aciertos dividido por filas evaluables con salida. En NIL solo acierta la salida NIL; en no NIL debe coincidir con un QID aceptado. Se informan solicitados, evaluables, completados y faltantes para que una cohorte parcial no parezca completa.'),
        ('Fallback ON y OFF','ON usa accepted_qids y evalúa las 690 filas. OFF usa exact_qids: 43 filas con solo objetivo relacionado quedan fuera, por lo que el denominador es 647. Una subida porcentual OFF no demuestra que retirar fallback mejoró el sistema: cambió el conjunto evaluable.'),
        ('Recall de candidatos @1/5/10/15','Fracción de casos no NIL cuyo QID aceptado aparece en los primeros k elementos del snapshot. Este indicador se refiere al orden de recuperación entregado al evaluador, no al top k reclasificado por LaBSE. @15 cubre el conjunto completo; los otros valores cambian al permutarlo.'),
        ('MRR','Media del recíproco de la posición del primer QID aceptado en el ranking guardado; 0 si no está. Solo en no NIL y modelos que guardan ranking. No se imputa MRR a decisores de elección única; «—» significa no calculable, no cero.'),
        ('Cobertura y abstención','Cobertura = proporción LINKED. Abstención = ABSTAIN o NO_CANDIDATE. NIL es una tercera salida: por ello cobertura + abstención puede ser menor que 100%. Cobertura alta no garantiza exactitud.'),
        ('NIL P/R/F1','Precisión: NIL correctos entre todos los NIL predichos. Recall: NIL correctos entre los 111 NIL de referencia. F1: media armónica. Si una tasa no está definida, el evaluador puede guardar null y se presenta «—».'),
        ('Bootstrap por poema','1.000 remuestreos con reemplazo de los 108 poemas, semilla fija 20261116. En cada remuestreo se calcula exactitud micro ponderada por menciones. Se informa intervalo percentil 95%; no es un intervalo de la diferencia entre modelos.'),
        ('McNemar y multiplicidad','Prueba exacta bilateral sobre aciertos discordantes del modelo y LaBSE, orden original y fallback ON. Ganados/perdidos son casos que cambian acierto/error. El informe agrega ajuste Holm para las 30 comparaciones contra LaBSE. Sigue siendo exploratorio: selección posterior, referencia IA y correlación intrapoema; McNemar por mención no modela esa correlación.'),
    ]:heading(title,2);p(text)

    page('8. Resultados globales: orden original, fallback ON')
    p('Todas las filas siguientes tienen 690 resultados y cero faltantes. La tabla mantiene una única condición común; no selecciona a posteriori el mejor orden de cada modelo.')
    table(['Variante','Aciertos','Exactitud','Δ vs LaBSE (pp)','Cobertura','MRR'],[
        [label(n),str(original[n]['correct']),pct(original[n]['accuracy']),f"{100*(original[n]['accuracy']-baseline['accuracy']):+.1f}",pct(original[n]['coverage']),num(original[n]['mrr'])] for n in variants
    ],[6.2*cm,1.7*cm,2*cm,2.2*cm,2.2*cm,1.7*cm])
    p('«Histórico adaptado» y LaBSE completo coinciden en aciertos, pero no necesariamente en todos los puntajes ni rankings; sus MRR son ligeramente diferentes. Las comparaciones entre familias incluyen diferencias de capacidad para emitir NIL y de candidatos disponibles en directo/top 5.')

    page('9. Comparación visual e interpretación principal')
    selected=['labse','labse_without_history','kev-4b_direct','kev-9b_direct','gpt-6-luna_cascade','gpt-6-luna_direct','gpt-6-luna_rerank']
    fig,ax=plt.subplots(figsize=(9,4.7));y=list(range(len(selected)))
    vals=[100*original[n]['accuracy'] for n in selected]
    cis=[evaluation['poem_bootstrap'][n]['policy_accuracy_ci95'] for n in selected]
    ax.barh(y,vals,color=['#54768F']*4+['#DBA039']*2+['#177E89'])
    ax.errorbar(vals,y,xerr=[[v-100*c[0] for v,c in zip(vals,cis)],[100*c[1]-v for v,c in zip(vals,cis)]],fmt='none',ecolor='#25394A',capsize=3)
    ax.set_yticks(y,[label(n) for n in selected]);ax.set_xlabel('Exactitud (%) · orden original · fallback ON');ax.set_xlim(0,65)
    for i,v in enumerate(vals):ax.text(v+.5,i,f'{v:.1f}%',va='center',fontsize=9)
    figure('comparacion_principal',fig,'Barras: exactitud puntual. Segmentos: IC95% bootstrap por poema. La superposición de intervalos no sustituye una prueba pareada.')
    p('LaBSE → Luna en reranking logra 310/690 (44,9%), frente a 202/690 (29,3%) de LaBSE: +108 aciertos y +15,7 puntos porcentuales. Respecto del baseline gana 146 casos y pierde 38. El IC95% del mejor sistema es 39,8–50,0%; el de LaBSE es 20,1–38,5%.')
    p('De los 108 aciertos netos adicionales de Luna reranking, 41 proceden de NIL acertados y 67 de casos no NIL. La mejora, por tanto, no se explica solo por incorporar la opción NIL. En no NIL pasa de 202/579 a 269/579; aun así, el techo del recuperador sigue siendo bajo.')
    p('Luna directo obtiene 291/690 y Kev-9B directo 281/690. La cascada Luna baja a 246/690 porque conserva parte de las decisiones de LaBSE. Esto sugiere que los umbrales actuales dejan sin revisar errores del primario; no demuestra que toda cascada sea inferior. Los umbrales no se optimizaron en un conjunto de desarrollo separado.')

    page('10. Ablaciones de LaBSE y pruebas pareadas')
    ablations=['labse_without_embedding','labse_without_type','labse_without_string','labse_without_latin','labse_without_history']
    table(['Señal retirada','Aciertos','Exactitud','Δ (pp)','MRR','Gana / pierde','p exacta','p Holm (30)'],[
        [label(n).replace('LaBSE sin ',''),str(original[n]['correct']),pct(original[n]['accuracy']),
         f"{100*(original[n]['accuracy']-baseline['accuracy']):+.2f}",num(original[n]['mrr']),
         f"{paired[n]['gained']} / {paired[n]['lost']}",pv(paired[n]['mcnemar_exact_two_sided_p']),pv(adjusted[n])] for n in ablations
    ],[2.7*cm,1.7*cm,1.8*cm,1.5*cm,1.5*cm,2.2*cm,2*cm,2*cm])
    fig,ax=plt.subplots(figsize=(9,3.8));deltas=[100*(original[n]['accuracy']-baseline['accuracy']) for n in ablations]
    ax.barh([label(n).replace('LaBSE sin ','Sin ') for n in ablations],deltas,color=['#B14B44' if x<0 else '#177E89' for x in deltas]);ax.axvline(0,color='black',linewidth=.7)
    ax.set_xlabel('Diferencia de exactitud respecto de LaBSE completo (puntos porcentuales)')
    figure('ablaciones',fig,'Ablación de una señal por vez, pesos restantes y umbral 0,30 fijos.',height=6)
    p('Quitar el tipo provoca la mayor caída: −17,1 pp; quitar embedding: −8,8 pp. La señal léxica aporta una diferencia menor (−2,6 pp al retirarla), cuya p sin corregir no debe confundirse con evidencia tras corrección múltiple. El bonus latino cambia apenas un acierto neto. Quitar historia mejora 9 aciertos (+1,3 pp), pero p=0,188 sin corregir: no hay evidencia suficiente para concluir una mejora consistente.')
    p('Estos resultados no identifican contribuciones causales aisladas de representación: al retirar una señal se reduce o cambia la escala del score y la frecuencia de abstención. Para una comparación de calidad de ranking deben leerse también los MRR; para separar calibración y ranking haría falta recalibrar umbrales en desarrollo y evaluar luego en datos reservados.')

    page('11. Todas las familias: directo frente a híbridos')
    families=plan['kev']+plan['laya']+plan['gpt']
    table(['Segundo modelo','Directo','Reranking','Cascada','Mejor modo original'],[
        [label(f),*[pct(original[f+'_'+mode]['accuracy']) for mode in plan['decision_modes']],
         max(plan['decision_modes'],key=lambda mode:original[f+'_'+mode]['accuracy'])] for f in families
    ],[5*cm,2.4*cm,2.4*cm,2.4*cm,4.8*cm])
    values=[[100*original[f+'_'+mode]['accuracy'] for mode in plan['decision_modes']] for f in families]
    fig,ax=plt.subplots(figsize=(8.5,5.4));im=ax.imshow(values,cmap='YlGnBu',vmin=0,vmax=50,aspect='auto')
    ax.set_yticks(range(len(families)),[label(f) for f in families]);ax.set_xticks(range(3),['Directo','Reranking','Cascada'])
    for i,row in enumerate(values):
        for j,v in enumerate(row):ax.text(j,i,f'{v:.1f}%',ha='center',va='center',color='white' if v>30 else '#16334B')
    fig.colorbar(im,ax=ax,label='Exactitud (%)');figure('familias_modos',fig,'Comparación de los ocho decisores con idéntica referencia y orden original.',height=8)
    p('Kev mejora de tamaño en el modo directo: 0.8B 22,0%, 4B 34,8%, 9B 40,7%. Ese patrón describe esta tarea y no es una ley de escalado. Para Kev-9B, el recorte al top 5 reduce exactitud respecto del conjunto directo; para Luna, la preselección ayuda. La utilidad del híbrido depende de la interacción entre recuperador, ranker y decisor.')
    p('Laya/Vega: ninguna variante original supera LaBSE. El mejor resultado es Typed en cascada (23,8%); parte de ese resultado procede de decisiones conservadas del primario. Los resultados muy bajos de English y la alta sensibilidad del multilingüe requieren auditar compatibilidad de checkpoint, payload, idioma y respuestas antes de atribuir la diferencia solo a la capacidad intrínseca de los modelos.')

    page('12. Sensibilidad al orden de candidatos')
    table(['Variante','Original','Inverso','Shuffle','Cambios inverso','Cambios shuffle'],[
        [label(n),*[pct(metric(n,order=o)['accuracy']) for o in plan['orders']],
         str(evaluation['order_changed_decisions'][n].get('reverse',0)),str(evaluation['order_changed_decisions'][n].get('shuffle',0))] for n in variants
    ],[6*cm,2*cm,2*cm,2*cm,2.5*cm,2.5*cm])
    p('Un cambio compara el par (QID, estado) con original: no cuenta cambios de confianza o explicación si la decisión final permanece igual. Que la exactitud cambie poco no implica estabilidad de las decisiones individuales.')
    p('Kev-9B directo baja de 281 a 240 aciertos al invertir candidatos y cambia 208 decisiones; con shuffle obtiene 278 aciertos y cambia 137. Luna directo obtiene 291/304/301 aciertos (original/inverso/shuffle) y cambia 127/122 decisiones. Laya multilingüe directo cambia 588/558 decisiones, aun con exactitudes bajas en todos los órdenes.')
    p('En reranking y cascada delegada, LaBSE ordena la shortlist. Los ceros no prueban ausencia de sesgo del segundo modelo: hay que permutar el top 5 después de ordenarlo, manteniendo sus miembros.')

    page('13. Subgrupos y comportamiento NIL')
    selected=['labse','gpt-6-luna_rerank','gpt-6-luna_direct','gpt-6-luna_cascade','kev-9b_direct','laya_typed_cascade']
    groups=[('all','Todos'),('non_nil','No NIL'),('nil','NIL'),('gentilicios','Gentilicios'),('geographic_adjectives','Adj. geográficos'),('multiple_original','Múltiples')]
    table(['Variante']+[text for _,text in groups],[
        [label(n)]+[f"{metric(n,g)['correct']}/{metric(n,g)['completed']} ({pct(metric(n,g)['accuracy'])})" for g,_ in groups] for n in selected
    ],[4.4*cm]+[2.1*cm]*6)
    p('Luna reranking solo acierta 3/29 gentilicios y 5/37 adjetivos geográficos. En los casos no NIL de esos subgrupos, la recuperación @15 es aproximadamente 24%: gran parte del problema aparece antes del decisor. No conviene interpretar todos los errores como incapacidad de comprender el contexto latino.')
    table(['Variante','Precisión NIL','Recall NIL','F1 NIL','NIL correctos'],[
        [label(n),pct(original[n]['nil_precision']),pct(original[n]['nil_recall']),pct(original[n]['nil_f1']),str(metric(n,'nil')['correct'])] for n in selected
    ],[6*cm,2.8*cm,2.8*cm,2.8*cm,2.6*cm])
    p('Luna reranking acierta 41 de los 111 NIL: recall 36,9%, precisión 69,5% y F1 48,2%. LaBSE no emite NIL y por ello su recall NIL es cero. Kev-9B directo acierta 2/111 NIL: su fortaleza relativa está en filas enlazables, no en detección de ausencia de referente.')
    p('Las categorías NIL y NO_CANDIDATE son conceptualmente distintas, pero los modelos ven una lista finita y no realizan una búsqueda exhaustiva de Wikidata al decidir. Esa separación es una decisión de evaluación que debe auditarse con ejemplos humanos antes de convertirla en una afirmación sobre inexistencia de entidades.')

    page('14. Fallback y exclusión de QID múltiples')
    table(['Variante','ON, 690 filas','OFF, 647 filas','ON sin múltiples, 655','OFF sin múltiples, 612'],[
        [label(n)]+[f"{metric(n,fallback=f,exclude=x)['correct']}/{metric(n,fallback=f,exclude=x)['completed']} ({pct(metric(n,fallback=f,exclude=x)['accuracy'])})" for f,x in [(True,False),(False,False),(True,True),(False,True)]] for n in variants
    ],[6*cm,2.75*cm,2.75*cm,2.75*cm,2.75*cm])
    p('Luna reranking: 310/690 con fallback, 304/647 en referencia exacta. La tasa sube de 44,9% a 47,0% porque se excluyen 43 filas difíciles y cambian los objetivos admitidos; no se modificaron predicciones. La tabla permite distinguir esta sensibilidad de una mejora real del modelo.')

    page('15. Recuperación, ranking y límites alcanzables')
    retrieval=metric('labse')
    table(['Indicador sobre 579 no NIL','Resultado'],[[f'Recall de candidatos @{k}',pct(retrieval[f'candidate_recall_at_{k}'])] for k in (1,5,10,15)],[11*cm,6*cm])
    p('El conjunto completo incluye un QID aceptado en 341/579 casos no NIL; en 238 no lo incluye. Incluso un selector perfecto sobre esos candidatos, acertando además los 111 NIL, tendría una cota de 452/690 = 65,5%. Esta es una cota ideal bajo esta referencia y estos snapshots, no una predicción de desempeño alcanzable ni una cota del pipeline con mejor recuperación.')
    p('El reranking trabaja con cinco candidatos elegidos por score. El Recall@5 anterior (42,5%) corresponde a los cinco primeros de recuperación, no a esa shortlist; no debe usarse como medición del techo específico del reranking. La evaluación actual no exporta por separado el recall del top 5 reclasificado. Su cálculo adicional requiere examinar los rankings por mención.')
    p('MRR del scorer histórico: 0,444; LaBSE completo: 0,443. Eliminar historia sube a 0,453; eliminar embedding baja a 0,390 y eliminar tipo a 0,314. El histórico y LaBSE no tienen exactamente el mismo máximo de candidatos guardados (15 frente a 10), lo que puede afectar esta métrica.')

    page('16. NER separado y coste de GPT')
    table(['NER LatinCy: spans y tipos exactos','Resultado'],[
        ['Spans de referencia verificables',str(ner['gold_spans'])],['Spans predichos',str(ner['predicted_spans'])],
        ['Precisión',pct(ner['precision'])],['Recall',pct(ner['recall'])],['F1',pct(ner['f1'])],
        ['IDs de referencia no verificables',str(len(ner['unverified_gold_ids']))],
    ],[11*cm,6*cm])
    p('NER compara offsets de caracteres y tipo exactos sobre los poemas. Las filas sin span verificable o tipo conocido no entran como gold; los modelos EL, en cambio, reciben las menciones dadas. Este resultado NER no es directamente comparable al artículo anterior ni constituye el resultado end-to-end del híbrido. La referencia parcial puede penalizar predicciones NER válidas no incluidas en el conjunto auditado.')
    usage={'input_tokens':0,'output_tokens':0};returned_models=set()
    for entry in ledger:
        raw=entry.get('raw_response') or {};u=raw.get('usage') or {}
        for key in usage:usage[key]+=u.get(key,0)
        if raw.get('model'):returned_models.add(raw['model'])
    accounted=sum(x['usd'] for x in ledger)
    table(['GPT Luna','Valor'],[
        ['Solicitudes únicas registradas',str(len(ledger))],['Estados received',str(sum(x['status']=='received' for x in ledger))],
        ['Tokens de entrada registrados',f"{usage['input_tokens']:,}"],['Tokens de salida registrados',f"{usage['output_tokens']:,}"],
        ['Importe contabilizado conservador',f'US${accounted:.6f}'],['Presupuesto compartido autorizado','US$10'],
        ['Modelo devuelto por API',', '.join(sorted(returned_models)) or 'No registrado'],
    ],[9*cm,8*cm])
    p('El importe es el cálculo del ledger con tarifas conservadoras configuradas (Luna: US$0,25/M entrada y US$1/M salida), sin descuento de entrada cacheada. No es una factura verificada del proveedor. No se suman metadata.accounted_usd de cada decisión: una respuesta cacheada puede aparecer en varias variantes y ese procedimiento duplicaría costes.')
    p('Las 6.210 decisiones de variantes Luna (3 modos × 3 órdenes × 690) no equivalen a 6.210 llamadas pagas: hay reutilización de payloads idénticos y la cascada conserva decisiones primarias. No se midieron aquí coste monetario GPU de Colab ni tiempo total fiable por modelo; las latencias guardadas mezclan rutas, caché y arranque de sesión, y no sostienen un benchmark de velocidad comparable.')

    page('17. Estadística completa frente a LaBSE')
    p('Condición: orden original, fallback ON, 690 pares por comparación. Los IC son bootstrap por poema de la exactitud individual. Holm se calcula en este informe sobre las 30 pruebas exportadas contra LaBSE; la familia no incluye pruebas entre todos los pares de modelos. Los valores p son exploratorios, no una confirmación independiente.')
    statrows=[]
    for n in variants:
        ci=evaluation['poem_bootstrap'][n]['policy_accuracy_ci95'];pair=paired.get(n)
        statrows.append([label(n),f'{pct(ci[0])}–{pct(ci[1])}',
                         f"{pair['gained']}/{pair['lost']}" if pair else 'Referencia',
                         pv(pair['mcnemar_exact_two_sided_p']) if pair else '—',pv(adjusted.get(n))])
    table(['Variante','IC95% por poema','Gana / pierde','p McNemar','p Holm (30)'],statrows,[6.1*cm,3.4*cm,2.3*cm,2.6*cm,2.6*cm])
    p('No se calcularon: intervalos bootstrap de diferencias emparejadas, pruebas agrupadas por poema, contrastes independientes entre Luna y Kev, ni ajuste de hiperparámetros con validación externa. El solapamiento de IC individuales no decide por sí solo un contraste. Las múltiples observaciones del mismo poema hacen especialmente importante una futura inferencia agrupada.')

    page('18. Conclusiones y límites de interpretación')
    for title,text in [
        ('Resultado más sólido de esta campaña','Luna reranking obtiene la mayor concordancia en orden original (44,9%) y mejora 108 aciertos netos frente a LaBSE. Su mejora incluye 67 casos no NIL y 41 NIL; el rendimiento sigue lejos de una resolución satisfactoria del conjunto completo.'),
        ('Primero recuperar mejor','238 de 579 objetivos no NIL están fuera del snapshot. Ampliar o diversificar formas, aliases y lenguas, y auditar gentilicios y epítetos tiene una justificación directa en estos datos. Esto requiere una nueva campaña con snapshots nuevos, preservando la actual.'),
        ('Híbridos dependen de la ruta','Reranking beneficia a Luna y perjudica al Kev-9B respecto de su modo directo. Las cascadas actuales heredan errores no derivados; deberían calibrarse en datos de desarrollo distintos antes de evaluar una nueva configuración.'),
        ('Ablaciones con evidencia y cautela','Tipo y embedding son señales centrales en esta implementación; la heurística histórica no muestra una mejora respaldada por el contraste. Mantener fijo el umbral impide atribuir toda variación a la calidad de representación.'),
        ('Auditar Laya antes de descartarlo','Los resultados son bajos y algunos cambian mucho con el orden. Deben inspeccionarse casos, respuestas, carga de variantes y formato del payload; esta ejecución no distingue de manera causal entre desajuste de tarea, idioma, checkpoint e integración.'),
        ('Referencia y comparabilidad','Se aceptaron recomendaciones IA como verdad operativa por instrucción del usuario. Eso no sustituye la auditoría filológica humana. El scorer histórico comparte candidatos actuales; no permite afirmar que supera o reproduce exactamente el pipeline publicado anterior.'),
        ('Reproducibilidad parcial','Se conservan snapshots, decisiones y parámetros, pero no están fijadas ni registradas todas las revisiones de pesos y versiones al momento de cada etapa. Los modelos no se entrenaron sobre este conjunto en esta campaña; no se audita contaminación de sus datos preentrenados.'),
    ]:heading(title,2);p(text)

    page('19. Anexo A: todas las combinaciones evaluadas')
    table(['Variante','Orden','Aciertos / N','Exactitud','NIL F1'],[
        [label(n),order,f"{metric(n,order=order)['correct']}/690",pct(metric(n,order=order)['accuracy']),pct(metric(n,order=order)['nil_f1'])]
        for n in variants for order in plan['orders']
    ],[7.2*cm,2.3*cm,2.5*cm,2.5*cm,2.5*cm])

    page('20. Anexo B: comparación por poema')
    p('Orden original y fallback ON. N es el número de menciones de cada poema. Se muestran LaBSE, el mejor sistema global y Kev-9B directo. Las métricas de todos los modelos, órdenes y poemas se entregan en metricas_por_poema.csv. Poemas con muy pocas menciones generan tasas extremas: no deben interpretarse como estimaciones estables de dificultad.')
    by_base=metrics['labse/original']['by_poem'];by_best=metrics['gpt-6-luna_rerank/original']['by_poem'];by_kev=metrics['kev-9b_direct/original']['by_poem']
    table(['Poema','N','LaBSE','Luna reranking','Kev-9B directo','Δ aciertos Luna'],[
        [poem,str(by_base[poem]['completed']),pct(by_base[poem]['accuracy']),pct(by_best[poem]['accuracy']),pct(by_kev[poem]['accuracy']),
         f"{by_best[poem]['correct']-by_base[poem]['correct']:+d}"] for poem in sorted(by_base)
    ],[4*cm,1.3*cm,2.5*cm,3.5*cm,3.2*cm,2.5*cm])

    page('21. Trazabilidad y archivos de respaldo')
    p('Fuentes primarias: evaluation.json, overview.csv, ner.json, campaign_plan.json, input_manifest.json, runtime_preparation.json y gpt_full_budget.json de la carpeta '+str(run)+'. El informe no ejecutó inferencia, no realizó llamadas API y no cambió la referencia ni los resultados originales.')
    try:revision=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()
    except Exception:revision='No disponible'
    p('Código usado para interpretar la ejecución: src/catulo_el/full_data.py; full_experiment.py; full_eval.py; labse.py; real_run.py; jaiio_v1.py; decisions.py; full_hardware.py; gpt_adapter.py. Revisión local consultada: '+revision+'. Esa revisión del generador no prueba que toda la ejecución anterior haya usado exactamente el mismo commit.')
    table(['Paquete al preparar snapshots','Versión registrada'],[[k,str(v) if v is not None else 'No instalado/registrado en esa etapa'] for k,v in versions.items()],[9*cm,8*cm])
    p('La ausencia de versión Laya en runtime_preparation.json no significa que no se ejecutó: la instalación ocurrió después de la preparación. Las 93 combinaciones constan como completas. No se completa retrospectivamente una versión no registrada con una suposición.')
    hashes={name:hashlib.sha256((run/name).read_bytes()).hexdigest() for name in ['evaluation.json','overview.csv','ner.json','input_manifest.json','campaign_plan.json','gpt_precalculation.json']}
    p('Hash del Excel fuente: '+manifest['source_sha256'],'SmallText')
    p('Hash del JSONL derivado: '+manifest['derived_sha256'],'SmallText')
    for name,h in hashes.items():p(name+' · SHA256 '+h,'SmallText')
    table(['Entrega','Contenido'],[
        ['Informe_Catulo_FULL690.pdf','Este informe, tablas, figuras y anexos'],
        ['Informe_Catulo_FULL690.md','Versión textual editable'],
        ['metricas_completas.csv',f'{len(flat)} filas: 93 combinaciones × 28 condiciones de subgrupo/fallback/múltiples'],
        ['metricas_por_poema.csv',f'{len(poems)} filas: todas las combinaciones y los 108 poemas'],
        ['estadisticas_pareadas.csv','30 contrastes contra LaBSE, p exacta y ajuste Holm exploratorio'],
        ['trazabilidad.json','Hashes de insumos, revisión del código y completitud'],
    ],[6*cm,11*cm])
    def footer(canvas,doc):
        canvas.saveState();canvas.setStrokeColor(colors.HexColor('#CBD5DD'));canvas.line(1.8*cm,1.5*cm,19.2*cm,1.5*cm)
        canvas.setFont('Body',8);canvas.setFillColor(colors.HexColor('#566674'))
        canvas.drawString(1.8*cm,1.05*cm,'Catulo FULL 690 · referencia IA aceptada · 17/11/2026')
        canvas.drawRightString(19.2*cm,1.05*cm,str(doc.page));canvas.restoreState()
    pdf=out/'Informe_Catulo_FULL690.pdf'
    ReportDoc(str(pdf),pagesize=(21*cm,29.7*cm),rightMargin=1.8*cm,leftMargin=1.8*cm,
                      topMargin=1.8*cm,bottomMargin=2*cm,title='Catulo FULL 690: metodología y resultados',
                      author='Proyecto Catulo · informe basado en artefactos de ejecución').multiBuild(story,onFirstPage=footer,onLaterPages=footer)
    (out/'Informe_Catulo_FULL690.md').write_text('\n'.join(markdown),encoding='utf-8')
    (out/'trazabilidad.json').write_text(json.dumps({'run':str(run),'source_hashes':hashes,
        'dataset_sha256':manifest['derived_sha256'],'local_code_revision':revision,
        'completion':evaluation['completion'],'holm_family_size':len(adjusted),
        'report_date':'2026-11-17','no_api_calls_during_report':True},indent=2),encoding='utf-8')
    print(json.dumps({'pdf':str(pdf),'bytes':pdf.stat().st_size,'flat_metrics':len(flat),'per_poem':len(poems)},indent=2))


if __name__=='__main__':main()
