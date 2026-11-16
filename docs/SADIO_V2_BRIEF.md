# SADIO 2027 — brief persistente

## Propósito
Preparar SADIO 2027 a partir de la experiencia del pipeline JAIIO 2026, con trazabilidad de datos, spans y decisiones de linking. Esta rama documenta y preserva el software histórico; no modifica su comportamiento.

## Reglas de trabajo
- Conservar intactos notebooks, CSV y resultados versionados de JAIIO 2026. Las mejoras van en módulos nuevos y revisables.
- Python local y Google Colab deben ejecutar los mismos módulos; los notebooks serán interfaces finas, no copias divergentes de la lógica.
- El dummy estratificado de 96 registros es un artefacto de smoke testing, no ground truth validado. Sus QID requieren validación humana antes de usarse para métricas.
- El enfoque Kev/LaBSE permanece abierto a evaluación; LaBSE no es una decisión final.
- El enfoque híbrido LaBSE → GPT queda preparado conceptualmente, pero apagado por defecto. No ejecutar llamadas GPT sin activación explícita.
- Evitar gastos de API. Usar fixtures locales o mocks; cualquier API paga requiere instrucción expresa.
- No descargar modelos grandes ni ejecutar inferencia GPU sin instrucción expresa.
- Mantener separados el CSV histórico JAIIO de 723 menciones y la auditoría posterior de 690 registros que originó el dummy. Reportar por separado núcleo aleatorio (72) y desafío dirigido (24).
- Separar ausencia de QID, NIL confirmado y QID múltiple; ninguno implica automáticamente otro.
- ASAID-15 es referencia metodológica, no especificación superior al código. Registrar discrepancias observables.

## Estado
Etapas 1–8 realizadas. Kev, Laya e híbridos permanecen opcionales y apagados; el dummy sigue sin validación humana. Consultar SADIO_V2_PROGRESS.md para el avance preciso.

## Autorización posterior para corrida real en Colab

El usuario autorizó descargar modelos y usar GPU exclusivamente en Colab, recuperar candidatos reales y probar los híbridos. Confirmó gold histórico coincidente como referencia humana y autorizó GPT con máximo US$5 para esta campaña. La clave solo se lee de Secretos Colab; no se pega en archivos ni conversación. La notebook actual prepara la ejecución real con esos controles. Estas autorizaciones reemplazan los defaults apagados para esta corrida concreta; no modifican ni validan las etiquetas originales del dummy.

## Campaña completa posterior

El usuario autorizó crear un derivado de la auditoría de 690 filas aceptando sus recomendaciones para esta prueba, NIL para ausencia de QID y GPU Colab de 80 GB. La referencia lleva USER_ACCEPTED_AI_AUDIT_V1, no HUMAN_VALIDATED. No se modifica la fuente ni los conjuntos 723/96. Para GPT completo el usuario eligió solo precálculo: la etapa paga queda desactivada y el presupuesto nuevo sin definir. Consultar FULL_CAMPAIGN.md para matriz, tratamiento de alternativas y límites.

