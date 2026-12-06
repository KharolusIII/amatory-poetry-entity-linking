# Anexo estadístico. Comparaciones históricas de enlace de entidades en Catulo

El [archivo de los 192 contrastes](contrastes.csv) presenta las diferencias de exactitud de enlace entre las configuraciones de SADIO y los dos sistemas históricos de JAIIO. Cada comparación usa las predicciones archivadas de ambos sistemas sobre las mismas menciones. La unidad de permutación es el poema.

## Resultado principal

En las 304 menciones enlazables alineadas de 86 poemas, la recuperación R1 con ranking combinado y Luna en *reranking*@10 obtuvo 196 aciertos. El sistema modular de JAIIO obtuvo 128 y GPT-4.1 obtuvo 164.

| Comparación de Luna con *reranking*@10 | Ganancias | Pérdidas | Diferencia de exactitud (pp) | IC95 % (pp) | *p* bilateral exacto | *p* ajustado por Holm |
| --- | ---: | ---: | ---: | --- | ---: | ---: |
| Frente al modular de JAIIO | 80 | 12 | +22,37 | +15,02 a +28,14 | 4,2954 × 10⁻⁸ | 7,9464 × 10⁻⁶ |
| Frente a GPT-4.1 de JAIIO | 51 | 19 | +10,53 | −3,64 a +25,82 | 0,500 | 1,000 |

La ventaja frente al modular alcanza significación al nivel de 0,05 tras el ajuste. Frente a GPT-4.1, 31 de los 32 aciertos netos adicionales corresponden al *carmen* 64 y la ventaja es descriptiva.

## Diseño y alcance

Se evaluaron 32 configuraciones frente a dos sistemas históricos en tres cruces de cohorte y referencia. En los dos primeros cruces se puntuaron las mismas 286 menciones con QID en ambos inventarios, primero con la referencia JAIIO y después con la auditada. En el tercero se puntuaron las 304 menciones pareadas enlazables según la referencia auditada. Las etiquetas «GT JAIIO 723» y «GT SADIO 690» del CSV identifican los inventarios de procedencia. El denominador de cada prueba figura en la columna `menciones`.

Para cada poema se calculó la diferencia entre los aciertos del sistema SADIO y los del sistema JAIIO. Bajo la hipótesis de intercambiabilidad se permutaron los dos sistemas en bloque dentro de cada poema, con signos independientes entre poemas. Se calculó por programación dinámica la distribución exacta de la suma de esas diferencias. El valor *p* bilateral es la proporción de asignaciones cuya suma absoluta iguala o supera la observada. Se aplicó Holm una sola vez a la familia completa de 192 valores *p*. Los intervalos puntuales del 95 % proceden del *bootstrap* histórico de 2.000 réplicas por poema, con semilla 20261117 y sin ajuste por multiplicidad.

Este reanálisis sustituye los valores *p* micro históricos estimados con 2.000 permutaciones aleatorias. Con esa resolución, el menor *p* ajustado posible era 192/2.001. Se conservaron las predicciones, los intervalos archivados y la composición de la familia.

## Lectura del CSV

- `ganancias` cuenta las menciones que el sistema SADIO acertó y el histórico falló. `perdidas` cuenta los cambios en sentido inverso.
- `delta_pp` es 100 × (ganancias − pérdidas) / menciones. Los límites del intervalo también están expresados en puntos porcentuales.
- `p_exacto` y `p_holm_192` contienen los valores usados para la inferencia. El CSV emplea punto decimal.
- `diferencias_por_poema` conserva la distribución de las diferencias de aciertos necesaria para reconstruir el contraste exacto. Por ejemplo, `-2:1;0:46;1:25` denota un poema con diferencia −2, 46 con diferencia cero y 25 con diferencia +1. Para reconstruir la distribución se parte de una suma cero con frecuencia uno y, por cada poema de diferencia *d*, se añade la frecuencia de cada suma *s* a las sumas *s + d* y *s − d*. Las diferencias cero pueden omitirse porque multiplican por igual el numerador y el denominador.
