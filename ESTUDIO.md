# Estudio de estrategias y plan de apuestas (diciembre 2026)

**Condiciones de partida**

| | |
|---|---|
| Banca | 10 € |
| Casa donde se apuesta | solo bet365.es |
| Disponibilidad | puedes apostar a cualquier hora |
| Riesgo aceptado | alto: perder media banca |
| Datos | 341 partidos NBA terminados (informe *cuotas* del 15/12/2026) con el historial de cuotas de bet365, Betfair y Pinnacle de OddsPapi, y 2.547 partidos con jugada a jugada de ESPN |

## 1. Qué funciona y qué no

### Pruebas propias

**Ventaja medida con el CLV.** Se mide como $EV = p_{cierre}\cdot cuota - 1$, donde $p_{cierre}$ es la probabilidad sin margen del cierre (de Betfair, Pinnacle o bet365, según la columna).

**Cómo se calculan las cifras de la NBA.** Desde el 14/12/2026 el informe del workflow *cuotas* (`reports/cuotas_otras_casas.md`, que se sube al repositorio con los ids de los partidos usados) quita el margen a Betfair con sus dos lados, como la app, y no aplica la regla cuando falta uno o cuando el margen de Betfair es del 4 % o más. Sus intervalos del 95 % son bootstrap por partido (10.000 remuestreos de partidos enteros, percentiles), no se dan con menos de 10 partidos y marcan con «*» lo que sigue siendo distinto de cero con la corrección de Holm sobre todas las celdas de la tabla. Desde el 15/12/2026 Betfair sin margen es el punto medio de sus dos lados, como en la app (ver «Salir del modo prueba»). **Las tablas de la regla de Betfair y de «qué casa acierta más» son del informe del 15/12/2026**; el resto de cifras de la NBA dice de qué fecha es. Las tablas anteriores (13/12) usaban Betfair = 1/cuota de un solo lado, sin quitarle el margen, e intervalos normales sin corregir por comparaciones múltiples: daban más apuestas, con algo menos de CLV.

| Estrategia | Resultado | Veredicto |
|---|---|---|
| Modelo propio contra bet365 | CLV de −2,5 % a −9,5 % en todos los umbrales | ✗ (quitado de la app el 13/12) |
| Kalshi/Polymarket "confirmados" | Sin histórico para probarlo. La regla elige justo los casos en que su ruido cae a tu favor | ✗ (no validado) |
| Seguir el movimiento de bet365 (*steam*) | El movimiento no continúa hasta el cierre: CLV de −4 % a −13 % | ✗ |
| Incoherencias en la escalera de líneas alternativas de bet365 | Las escaleras son coherentes: CLV de −0,4 % a −8 % | ✗ |
| Señal de Betfair en el ganador, apostando al hándicap del mismo lado | El hándicap de bet365 no va retrasado: CLV de −5 % a −7 % | ✗ |
| **Betfair ve valor en el ganador de bet365, sin modelo** | Ver la tabla siguiente | ✓ (muestra pequeña) |
| **Oferta "+20 puntos" de bet365 en el ganador** | De +0,8 a +1,7 puntos de probabilidad de cobro | ✓ (complemento) |

**Regla de Betfair según la hora de decisión.** Se apuesta en bet365 cuando la probabilidad sin margen de Betfair × la cuota de bet365 − 1 pasa del umbral, con Betfair y bet365 sin margen a menos de 12 puntos y Betfair con un margen menor del 4 %; sin la oferta +20. Informe *cuotas* del 15/12/2026: de sus 341 partidos, los que tienen los dos lados de Betfair a esa hora y al cierre («Medidos», de 130 a 153). El CLV se mide frente al cierre sin margen de Betfair, Pinnacle y bet365. Entre paréntesis, el IC 95 % bootstrap por partido (solo con 10 partidos o más); «*»: distinto de cero también con la corrección de Holm.

**Es una tabla exploratoria, no una prueba.** El umbral y la hora de la regla se eligieron el 10/12/2026 (commit `6bf0d78`) entre 36 celdas como estas (6 horas × 2 umbrales × 3 cierres), mirando los partidos del 8 nov al 8 dic, que también están aquí. Elegir la mejor de 36 celdas con intervalos del 95 % sin corregir da casi seguro alguna que no cruza el cero por azar. Solo confirman la regla los partidos posteriores a esa elección (desde el 10/12/2026, 09:02 UTC): el informe nuevo los da en su propia tabla, «Confirmación», y mide también 3 h antes. Desde el 15/12/2026 la app consulta las cuotas de cada partido entre 30 min y 2 h antes del inicio (normalmente de 45 min a 1¼ h): las filas de 1 h y 0,5 h son las que más se parecen a lo que se apuesta.

| Horas antes | Ventaja | Medidos | Apuestas | CLV cierre Betfair | CLV cierre Pinnacle | CLV cierre bet365 | Rentabilidad real |
|---|---|---|---|---|---|---|---|
| 12 | > 0 % | 130 | 6 | +7,2 % | +9,2 % | +6,6 % | +69 % |
| 12 | ≥ 3 % | 130 | 1 | +30,4 % | +31,0 % | +32,7 % | −100 % |
| 7 | > 0 % | 140 | 7 | +14,6 % | +15,3 % | +13,1 % | +4 % |
| 7 | ≥ 3 % | 140 | 3 | +11,7 % | +12,3 % | +11,3 % | −21 % |
| 4 | > 0 % | 142 | 9 | +10,5 % | +12,0 % | +7,6 % | +102 % |
| 4 | ≥ 3 % | 142 | 2 | +35,4 % | +36,2 % | +35,6 % | +200 % |
| 3 | > 0 % | 141 | 7 | +8,7 % | +10,5 % | +5,4 % | +160 % |
| 3 | ≥ 3 % | 141 | 2 | +23,5 % | +26,5 % | +23,3 % | +200 % |
| 2 | > 0 % | 146 | 7 | +12,3 % | +13,7 % | +9,5 % | +97 % |
| 2 | ≥ 3 % | 146 | 4 | +19,0 % | +20,2 % | +17,7 % | +93 % |
| 1 | > 0 % | 148 | 15 | +9,0 % (+2,8 a +16,8) * | +10,1 % (+4,1 a +17,8) * | +8,7 % (+2,7 a +16,1) * | +111 % (+17 a +210) |
| 1 | ≥ 3 % | 148 | 8 | +16,2 % | +17,2 % | +15,7 % | +130 % |
| 0,5 | > 0 % | 153 | 17 | +10,5 % (+5,0 a +17,1) * | +11,7 % (+6,4 a +18,3) * | +8,1 % (+2,3 a +14,9) * | +78 % (+4 a +158) |
| 0,5 | ≥ 3 % | 153 | 10 | +17,2 % (+10,0 a +26,0) * | +18,2 % (+11,2 a +26,9) * | +14,4 % (+6,2 a +23,8) * | +120 % (+12 a +235) |

- **¿Aguanta con más partidos?** Todavía no se sabe. En la tabla «Confirmación» del informe (partidos desde el 10/12, 09:02 UTC) aún no hay ninguna apuesta: en 27 partidos medidos, la regla sin la oferta no saltó ni una vez. Dentro de la muestra, el método nuevo da menos apuestas que el antiguo y con algo más de CLV. Media hora antes y con ventaja > 0 %, 17 con +10,5 % frente al cierre de Betfair (el 13/12 eran 29 con +8,7 %). Con ≥ 3 %, 10 con +17,2 % (IC +10,0 % a +26,0 %, que aguanta la corrección de Holm). Pero el umbral y la hora se eligieron mirando estos mismos partidos.
- **Cerca del partido hay más apuestas:** de 6–7 entre 12 h y 7 h antes a 15–17 entre 1 h y media hora antes, con un CLV parecido. Con ≥ 3 % y 12 h antes solo hay 1.
- **Peso del modelo:** con un 10 % de modelo en la mezcla, la ventaja casi desaparece: 7 h antes, −1,4 % en 41 apuestas, frente a +13,3 % en 8 sin modelo (con los 314 partidos que podía valorar el modelo). Su log loss era peor que el de bet365 sin margen en el ganador, el hándicap y los puntos (0,638 frente a 0,603 en el ganador). Por eso se quitó de la app el 13/12/2026: la probabilidad es solo la de Betfair sin margen, más la oferta +20.
- **Cómo nace la ventaja:** en las 19 apuestas de la muestra del 10/12 (media hora antes), Betfair se movió +4,7 puntos entre las 2 h y la media hora previas, y bet365 no se movió. Al cierre, bet365 se movió +5,1 puntos. Es la ventaja clásica de una cuota que se ha quedado atrás ([Kaunitz et al. 2017](https://arxiv.org/abs/1710.02824)).

**Advertencias sobre estos datos:**

- **El historial de bet365 tiene huecos.** En la muestra del 10/12, media hora antes del inicio, el último precio guardado del ganador tenía una antigüedad mediana de unas 2 h, y en 7 de las 19 señales pasaba de 3 h. Parte de la ventaja puede ser un artefacto: bet365 ya había movido la cuota, pero OddsPapi no lo guardó. En las 7 señales con datos de menos de 30 minutos, el CLV seguía siendo positivo, de alrededor de +6 %.
- **Consecuencia práctica:** antes de apostar, comprueba en bet365 que la cuota sigue igual o mejor. Si ha bajado, no apuestes.
- **La muestra es pequeña:** de 1 a 17 apuestas por fila, y con menos de 10 partidos el informe no da intervalo. La rentabilidad real todavía es ruido: media hora antes y con ventaja > 0 %, +78 %, con un intervalo de +4 % a +158 % que no aguanta la corrección de Holm. La señal la da el CLV. La ventaja real puede ser bastante menor.
- **Frecuencia con las reglas del plan** (EV ≥ 3 %, cuota de 1,30 a 5):
  - sin la oferta: unas 3–4 apuestas al mes;
  - con la oferta +20: unas 13–20 al mes, con un CLV medio del +6 % al +12 %. Ese CLV incluye el valor supuesto de la oferta.

**Oferta "20 puntos de ventaja - NBA".** Medido con la jugada a jugada de ESPN y la cuota de cierre:

| Cuota | n | P(ir +20 y perder) | EV que añade |
|---|---|---|---|
| 1,0–1,3 | 756 | 0,79 % | +0,9 % |
| 1,3–1,6 | 994 | 0,80 % | +1,2 % |
| 1,6–2,0 | 957 | 1,15 % | +2,0 % |
| 2,0–2,5 | 789 | 1,52 % | +3,4 % |
| 2,5–3,5 | 789 | 1,65 % | +4,8 % |
| 3,5–5,0 | 429 | 1,63 % | +6,7 % |

- El margen de bet365 en el ganador es del 6,2 %. La oferta sola deja el EV entre −5 % y +4 % según la cuota: no basta para apostar a ciegas.
- Sí convierte señales pequeñas de Betfair en apuestas con valor.
- Condiciones ([bet365.es](https://www.bet365.es/promos/es-es/home/nba-early-payout-offer)):
  - solo apuestas sencillas pre-partido al mercado "Ganador";
  - válida hasta el 31/12/2026 incluido;
  - no se aplica si haces *cash out* total;
  - solo para clientes elegibles (te aparece en Ofertas).

### Factores de contexto frente a la línea de cierre

**La pregunta:** ¿mejoran la decisión jugar en casa o fuera, el descanso, los viajes, la forma, las rachas, los enfrentamientos previos o los fichajes?

**Los datos:** 3.783 partidos de `historico/` con línea de cierre:
- 2021-22 y 2022-23, con líneas de consenso;
- 2025-26 y 2026-27, con líneas de DraftKings hasta el 9 de diciembre.

**La medida:** el % de veces que el equipo cubre el hándicap de cierre (sin contar los empates). Para ganar a −110 hace falta un 52,4 %. Un factor solo sirve si pasa de ese umbral en las dos épocas.

| Situación (equipo apostado) | 2021-23 | 2025-27 | Total [IC 95 %] |
|---|---|---|---|
| Local, todos los partidos | 49,7 % | 49,7 % | 49,7 % [48,1–51,3] |
| Visitante no favorito de +10 o más | 54,3 % | 52,3 % | 53,4 % [49,1–57,7] |
| Rival en back-to-back y yo no | 50,9 % | 47,9 % | 49,9 % [46,7–53,1] |
| Local en back-to-back | 47,9 % | 52,0 % | 49,6 % [45,4–53,7] |
| Ventaja de descanso de 2+ días | 57,3 % | 52,3 % | 55,8 % [50,8–60,9] |
| Visitante que viaja más de 2.000 km | 52,0 % | 48,8 % | 50,8 % [46,1–55,5] |
| Local DEN o UTAH (altitud) | 48,4 % | 44,8 % | 47,2 % [41,0–53,4] |
| Viene de 5+ victorias seguidas | 46,6 % | 41,3 % | 44,7 % [39,8–49,5] |
| Viene de 5+ derrotas seguidas | 49,6 % | 55,3 % | 52,1 % [47,6–56,7] |
| Cubrió el hándicap en sus 5 últimos | 52,4 % | 48,6 % | 51,2 % [44,5–57,8] |
| Local con split casa − fuera de +10 o más | 53,5 % | 44,6 % | 51,3 % [44,8–57,8] |
| Ganó al hándicap por 10+ en el enfrentamiento anterior | 48,4 % | 46,8 % | – |
| Continuidad de plantilla < 55 % (muchos fichajes), partidos 1-15 | 53,3 % | 51,7 % | 52,2 % [41,9–62,5] |
| Continuidad < 55 %, partidos 16+ | 56,4 % | 58,6 % | 57,6 % [52,0–63,3] |

| Totales | 2021-23 | 2025-27 | Total [IC 95 %] |
|---|---|---|---|
| «Menos de», todos | 49,2 % | 52,0 % | 50,2 % [48,6–51,8] |
| **«Menos de», partidos 1-10 de la temporada** | 56,6 % | 57,0 % | 56,7 % [52,1–61,3] |
| «Menos de», partidos 11-25 | 49,7 % | 51,0 % | 50,2 % [46,6–53,8] |
| «Menos de», visitante en back-to-back | 46,9 % | 47,9 % | 47,2 % [43,6–50,9] |

**Regresión conjunta.** Se explica el residuo del local frente al hándicap de cierre en 2.795 partidos con todos los datos, con errores agrupados por equipo y temporada. Entran nueve factores:
- back-to-back propio y del rival, ventaja de descanso, kilómetros y husos horarios del viaje;
- forma (residuo frente al hándicap y margen de los últimos 10), split casa − fuera y racha de 5+.

Juntos explican el **0,45 %** de la varianza (R² = 0,0045). Solo la racha de 5+ victorias sale significativa: −2,25 puntos, t = −2,59. Es uno de nueve factores, justo lo que se espera por azar con tantas pruebas.

**Quitar el margen del moneyline de cierre.** El margen medio del cierre es del 4,2 %.

| Probabilidad | n | Multiplicativo | Potencia | Real |
|---|---|---|---|---|
| 0–15 % | 300 | 11,6 % | 8,9 % | 8,7 % |
| 15–25 % | 686 | 20,2 % | 18,3 % | 22,4 % |
| 25–35 % | 1.013 | 30,1 % | 28,8 % | 28,8 % |
| 45–55 % | 1.090 | 50,0 % | 50,0 % | 50,0 % |
| 75–85 % | 686 | 79,8 % | 81,7 % | 77,6 % |
| 85–100 % | 300 | 88,4 % | 91,1 % | 91,3 % |

- El método multiplicativo, el que usa la app, sobrestima a los muy no favoritos (< 15 %), como describen Clarke, Kovalchik e Ingram (2017).
- En conjunto acierta igual que el de potencia. Log-loss: 0,6138 frente a 0,6150 en 2021-23, y 0,5767 frente a 0,5758 en 2025-27.
- El sesgo queda fuera del plan: con `MAX_ODDS=5` no se apuesta por debajo del 20 %.
- Betfair tiene un margen del 1–2 %, así que el método pesa todavía menos.

**Conclusión: el mercado ya incluye estos factores.** Lo que la literatura encontró en otras épocas no se repite ahora, como la fatiga del back-to-back del local (Ashman et al. 2010). Aguantan en las dos épocas:
- **los «Menos de» en los 10 primeros partidos de la temporada**, como en Girdner et al. (2013). Solo sirve en octubre y noviembre, y habría que probarlo con las cuotas de bet365;
- **ir contra los equipos que vienen de 5+ victorias**, como en Camerer (1989). Apostar contra ellos cubre un 55,3 % [50,5–60,2]: el intervalo aún toca el umbral;
- **los equipos con muchos fichajes desde el partido 16**, candidato débil: son pocos equipos y se han hecho muchas pruebas.

Ninguno entra en el plan. La página los enseñaba en la ficha de cada partido como contexto, no como señal; la ficha de la NBA se quitó con el modelo el 13/12/2026.

### Literatura y contexto

- **Apostar contra el consenso del mercado** ([Kaunitz, Zhong y Kreiner 2017](https://arxiv.org/abs/1710.02824)):
  - +3,5 % de retorno en 56.435 apuestas simuladas;
  - +6,2 % en 672 apuestas reales;
  - las casas les **limitaron las cuentas en pocos meses**. Es la misma lógica que la regla de Betfair.
- **Intercambio frente a casas tradicionales** ([Franck, Verbeek y Nüesch 2010](https://ideas.repec.org/a/eee/intfor/v26yi3p448-459.html), *International Journal of Forecasting* 26(3)):
  - 5.478 partidos de fútbol de las cinco grandes ligas europeas;
  - Betfair predice mejor que ocho casas tradicionales;
  - apostar en la casa cuando paga más que Betfair da rentabilidad por encima de la media, y a veces positiva.

  Es la base de la regla. En la NBA solo la respalda nuestro backtest.
- **Fatiga** ([Ashman, Bowman y Lambrinos 2010](https://ideas.repec.org/a/sae/jospec/v11y2010i6p602-613.html), *Journal of Sports Economics*): el mercado no descontaba del todo el back-to-back del local. Con los datos de 2021-27 ya no se ve.
- **Rachas** ([Camerer 1989](https://resolver.caltech.edu/CaltechAUTHORS:20110211-141748791), *American Economic Review*): el mercado sobrevalora a los equipos en racha. Aquí el efecto es débil y no supera la comisión.
- **Totales al inicio de temporada** ([Girdner, Davis, Fodor y Kirch 2013](https://ubplj.org/index.php/jpm/article/view/601), *Journal of Prediction Markets*): los «Menos de» de la primera semana de 2009-2012 dieron un 11,1 % por partido. Aquí cubren el 56,7 % en los 10 primeros partidos.
- **Quitar el margen** ([Clarke, Kovalchik e Ingram 2017](https://www.sciencepublishinggroup.com/article/10.11648/j.ajss.20170506.12)): el método de potencia corrige el sesgo favorito-longshot del multiplicativo.
- **Fracción de Kelly** ([Thorp 2006](https://gwern.net/doc/statistics/decision/2006-thorp.pdf); [Baker y McHale 2013](https://doi.org/10.1287/deca.2013.0271)). Probabilidad de caer a la mitad en algún momento, con probabilidades exactas:
  - Kelly completo: 50 %;
  - medio Kelly: 12,5 %, conservando el 75 % del crecimiento;
  - cuarto de Kelly: 0,8 %.

  Con probabilidades estimadas, el riesgo real es mayor.
- **El CLV como prueba:** separa una ventaja del azar con muchas menos apuestas que el beneficio. Para una ventaja del 2 % bastan unas 76 apuestas medidas por CLV, frente a unas 24.000 por beneficio ([open-familyoffice](http://open-familyoffice.com/research/closing-line-value/index.html); fuente sin revisión por pares).
- **Lesiones:** el 55 % de los cambios en los partes de lesiones de la NBA llegan en las 2 h previas al inicio ([mysports.ai](https://mysports.ai/en/research/nba-injury-report-timing/); fuente comercial). Encaja con que la señal sea más frecuente cerca del inicio.
- **Límites de cuenta:**
  - las condiciones de bet365.es prohíben el *arbitrage* y permiten cerrar la cuenta ([T&C](https://help.bet365.es/s/en-es/terms-and-conditions));
  - en España, la Audiencia Provincial de Cantabria dijo que ganar por encima de la media no basta para restringir una cuenta ([PwC](https://periscopiofiscalylegal.pwc.es/la-audiencia-provincial-de-santander-se-pronuncia-sobre-las-restricciones-de-cuentas-de-juego-y-los-usuarios-ganadores/)), pero los límites de stake siguen ocurriendo.
- **Impuestos:** las ganancias de apuestas online tributan en la base general del IRPF ([AEAT](https://sede.agenciatributaria.gob.es/Sede/ayuda/manuales-videos-folletos/manuales-practicos/irpf-2025/c02-irpf-cuestiones-generales/sujecion-irpf-aspectos-materiales/delimitacion-negativa-hecho-imponible-rentas-sujetas/gravamen-especial-sobre-premios-determinadas-apuestas.html)).

### Revisión de cómo se aplica la regla (11 de diciembre de 2026)

| Problema | Consecuencia | Cambio |
|---|---|---|
| La nota A/B solo exigía que Betfair viera valor, en cualquier mercado | El 10/12 se recomendó un «Menos de 232,5», una línea alternativa de totales donde Betfair casi no mueve dinero y que el backtest nunca probó | A/B («ganadora») solo en el **Ganador del partido**. El resto no pasa de C y la página lo marca «sin validar» |
| El CLV del registro comparaba la cuota con la de cierre tal cual (cuota / cierre − 1) | Inflaba el CLV con todo el margen de bet365 (4–6 puntos) y podía ocultar un CLV negativo, que es la condición de pausa | CLV = probabilidad de cierre sin margen × cuota − 1, con los dos lados del mercado, más la oferta +20 |
| Las ejecuciones programadas en punto no se lanzaron el 10/12 | El 10/12 la página siguió con las cuotas de las 17:30 hasta pasada la medianoche | Cron en el minuto 17. La página avisa si las cuotas tienen más de 3 h y enlaza a la ejecución manual |
| Si el medio Kelly no llegaba a 0,10 €, la apuesta desaparecía, aunque fuera A | Con 10 € de banca se perdían casi todas las señales pequeñas | Se apuesta el mínimo si el Kelly completo lo cubre (sigue siendo crecimiento positivo) |
| Si bet365 sube la cuota después del informe, la ventaja calculada parece mayor | Suele ser una noticia que Betfair ya ha descontado: es justo cuando no hay que apostar | Aviso al guardar una cuota más de un 5 % por encima de la del informe |
| La ventaja de algunas ganadoras solo existe gracias a la oferta +20 | Si la oferta termina o vale menos de lo estimado, desaparece | Se avisa en el análisis, con la ventaja que quedaría sin la oferta |

### Más apuestas sin bajar el listón (11 de diciembre de 2026)

La regla validada da pocas apuestas: 3–4 al mes sin la oferta +20 y 13–20 con ella. Eso deja muy poca información para mejorar. Bajar `MIN_EV` o aceptar cualquier mercado no es la solución: el backtest dice que fuera de la regla el CLV es negativo (el modelo propio, de −2,5 % a −9,5 %, y las incoherencias entre líneas alternativas, de −0,4 % a −8 %). Lo que sí se puede hacer es aplicar la misma lógica en más sitios y medir cada uno por separado:

| Nivel | Qué es | Importe | Cómo se mide |
|---|---|---|---|
| **Ganadoras** | Ganador del partido, Betfair ve ≥ `MIN_EV` (la regla validada) | Medio Kelly | Registro de señales y banca de la app |
| **Para explorar** | Ganador con un 1 % a `MIN_EV`; línea principal o alternativas de hándicap y puntos con ≥ `MIN_EV`; mismos filtros de seguridad | El mínimo (0,10 €), como mucho 4 al día | Registro de señales y, aparte, banca de la app |
| **Registro de señales** | Todas las señales anteriores, se apuesten o no | Nada | CLV al cierre por tipo y tramo de ventaja: resumen «Qué funciona» |

- **Por qué el CLV y no el beneficio:** con cuotas de 2 a 4 y un 5 % de ventaja, el beneficio necesita más de mil apuestas para separar la suerte de la ventaja; el CLV, unas 50. El 10/12 se acertaron 6 de 8 apuestas cuando lo esperado era 3,5: ese día no dice nada del método.
- **Cuándo un tipo pasa a ganadora:** con 50 partidos o más y todo el intervalo del 95 % del CLV por encima de 0. Con 20 o más y todo el intervalo por debajo, se deja. Las líneas de un mismo partido cuentan como una, porque ganan o pierden juntas.
- **Por qué con el mínimo:** el importe de prueba no sigue a Kelly, porque la ventaja no está probada; 0,10 € es el precio de medir. Cuatro pruebas al día son 0,40 € en juego, el 5 % de una banca de 8–10 €. Las pruebas no cuentan en la validación de las ganadoras ni les quitan sitio en el tope de exposición.
- **El 10/12 con estas reglas** (cuotas de las 17:30): ganadora Chicago @3,65 (ganó 106–101). Pruebas: CLE–MIA Menos de 232,5 @2,23 (ganada, 228), MIN–SAC Menos de 206,5 @3,35 (perdida, 215) y Sacramento @4,25 con +1,0 % (ganada, 109–106). Es un solo día: sirve para ver qué propondría, no para medirlo.
- **Fútbol:** es la ampliación con más fundamento. Franck, Verbeek y Nüesch (2010) midieron justo esta regla (Betfair frente a las casas) en fútbol europeo, y allí Betfair mueve mucho más dinero que en la NBA. El backtest está en la sección siguiente.

### Fútbol: la regla y el pago anticipado (11 de diciembre de 2026)

Datos de `python -m nbavalue futbol`, en el workflow *futbol*:

- **Partidos:** 21.680 de ocho ligas (Premier, LaLiga, Serie A, Bundesliga, Ligue 1, Eredivisie, Primeira Liga y Championship), de 2019/20 a 2026/27, de [football-data.co.uk](https://www.football-data.co.uk/data.php).
- **Cuotas 1X2:** de bet365, Betfair Exchange (desde 2024/25) y Pinnacle (hasta mediados de 2025/26), tomadas antes del partido (los viernes por la tarde o los martes) y al cierre.
- **Goles:** el orden sale de ESPN, para 21.628 partidos (99,8 %).

El CLV se mide frente al cierre sin margen de Pinnacle, o de Betfair si falta. Los intervalos son del 95 %.

**1. La regla de la NBA tal cual no sirve en fútbol.**

| Referencia | Ventaja | Apuestas | Por semana en las 5 grandes | CLV al cierre | Con el método de potencia |
|---|---|---|---|---|---|
| Betfair | 1–3 % | 104 | 0,4 | +0,1 % [−1,0; +1,2] | −0,2 % |
| Betfair | ≥ 3 % | 55 | 0,0 | −2,7 % [−4,7; −0,7] | −2,9 % |
| Pinnacle | 1–3 % | 493 | 1,0 | +1,2 % [+0,5; +1,9] | +0,6 % [−0,1; +1,3] |
| Pinnacle | ≥ 3 % | 212 | 0,3 | +1,1 % [−0,1; +2,2] | +0,2 % |

- **El margen:** apostar todas las cuotas 1X2 de bet365 de 1,30 a 5 da un −5,8 % de rentabilidad y un −5,4 % de CLV. Es lo que cuesta su margen.
- **Betfair:** bet365 casi nunca paga más que el precio justo de Betfair. Las pocas veces que lo hace son sobre todo en Portugal y Países Bajos, seguramente con precios de Betfair con poco dinero detrás, y el CLV sale negativo.
- **Pinnacle:** el CLV positivo de la banda de 1–3 % se queda en la mitad con el método de potencia y deja de ser seguro. Buena parte era el sesgo favorito-longshot del método proporcional en cuotas altas.
- **Hoy, en OddsPapi:** 54 partidos de Premier, LaLiga y Serie A tenían cuotas de las dos casas, y ninguno daba una señal de 1 % o más.

**2. Con el «Pago anticipado» de bet365 sí aparecen apuestas.** bet365 paga como ganada la apuesta sencilla al 1 o al 2 si ese equipo se pone dos goles por delante, aunque luego no gane. Ese caso (ponerse 2 arriba y no ganar) se da entre el 1,2 % y el 2,2 % de las veces, casi igual para favoritos y para no favoritos:

| Probabilidad de ganar | 10–20 % | 20–30 % | 30–40 % | 40–50 % | 50–60 % | 60–70 % | 70–80 % |
|---|---|---|---|---|---|---|---|
| Se pone 2 arriba | 8,8 % | 13,5 % | 20,0 % | 27,9 % | 35,4 % | 46,4 % | 56,8 % |
| …y no gana (lo que añade la oferta) | 2,1 % | 1,9 % | 1,8 % | 1,9 % | 1,6 % | 2,1 % | 1,2 % |

A cuota 4 eso suma unos 7 puntos de ventaja; a cuota 2, unos 3,5. La regla con la oferta solo mira el 1 y el 2. La ventaja es (probabilidad de la referencia + lo que añade la oferta) × cuota − 1. Lo que añade la oferta sale de la tabla de las otras temporadas, para no medirla con los mismos partidos. La rentabilidad se liquida con la oferta.

| Referencia, ventaja ≥ 3 % | Apuestas | Por semana en las 5 grandes | Cuota media | CLV al cierre | Rentabilidad |
|---|---|---|---|---|---|
| Betfair (2024/25 a hoy) | 700 | 4,6 | 4,02 | +3,9 % [+3,2; +4,6] | +13,4 % [−0,1; +26,8] |
| Betfair, método de potencia | 616 | 4,2 | 3,96 | +3,4 % [+2,6; +4,2] | +15,2 % [+0,9; +29,4] |
| Pinnacle (2019/20 a 2025/26) | 3.696 | 8,7 | 3,99 | +4,0 % [+3,6; +4,3] | +4,4 % [−1,3; +10,0] |
| Pinnacle, método de potencia | 2.919 | 6,8 | 3,80 | +3,6 % [+3,2; +4,0] | +5,2 % [−0,9; +11,4] |
| bet365 sin referencia (solo la oferta) | 2.928 | 7,4 | 4,57 | +2,9 % [+2,5; +3,3] | −1,7 % [−8,5; +5,1] |

- **Es estable:** con Betfair el CLV es positivo en las ocho ligas (de +1,2 % en Portugal a +5,1 % en la Premier) y en las tres temporadas (+4,9 %, +2,9 % y +3,7 %).
- **La ventaja es de la oferta, no del precio:**

  | Referencia, ventaja ≥ 3 % | Apuestas | Oferta prevista | Cobradas solo por la oferta | CLV sin la oferta | CLV con la oferta | Rentabilidad |
  |---|---|---|---|---|---|---|
  | Betfair, todas las ligas | 700 | 1,94 % | 2,57 % | −4,0 % | +3,9 % | +13,4 % [−0,1; +26,8] |
  | Betfair, 5 grandes | 407 | 1,96 % | 2,95 % | −4,5 % | +3,6 % | +20,9 % [+2,7; +39,0] |
  | Pinnacle, todas las ligas | 3.696 | 1,94 % | 2,35 % | −3,9 % | +4,0 % | +4,4 % [−1,3; +10,0] |
  | Pinnacle, 5 grandes | 2.151 | 1,94 % | 2,51 % | −4,4 % | +3,5 % | +3,6 % [−3,9; +11,0] |

  - **Sin la oferta, el precio pierde:** frente al cierre, la cuota de bet365 sale un 4 % peor.
  - **La oferta suma unos 8 puntos:** es un 1,9 % más de cobro a cuota 4.
  - **La referencia elige dónde cobra menos margen:** la referencia no encuentra cuotas mejores que el precio justo; encuentra los resultados en los que bet365 cobra menos margen.
  - **La tabla de la oferta se queda corta:** en las apuestas elegidas, la oferta pagó algo más de lo previsto (2,4–3,0 % frente al 1,9 %).
- **La rentabilidad confirma el CLV:** en la muestra grande (Pinnacle) se gana lo que el CLV anuncia.
- **Casi todo son no favoritos:** 648 de las 700 apuestas tienen cuota de 3 a 5, visitantes y no favoritos, que es donde la oferta vale más.
- **La oferta sola no basta:** sin referencia la rentabilidad sale negativa, y con el método de potencia quedan 62 apuestas. Hace falta la referencia para elegir y la oferta para pasar de cero. Es lo mismo que pasa en la NBA con la +20.
- **Más apuestas, para explorar:** la banda de 1–3 % con Betfair da otras 9,7 por semana, con CLV +1,5 % [+1,0; +2,0] y rentabilidad −5,7 % [−13,9; +2,5]. Es material de «Para explorar», no de ganadora.

**3. Lo que costaría en OddsPapi.**

- **Ids:** fútbol es el sportId 10. Los torneos son Premier 17, LaLiga 8, Serie A 23, Bundesliga 35, Ligue 1 34 y Champions 7. El 1X2 es el mercado 101, con los resultados 101 (1), 102 (X) y 103 (2).
- **Peticiones:** bet365.es trae las cinco ligas en una petición. Betfair trajo tres ligas en otra (probado); las otras dos irían en una tercera. Son 3 peticiones por pasada.
- **Presupuesto:** una pasada al día los días con partidos (unos 17 al mes) son unas 50 peticiones. Con las ~150 de la NBA, se queda por debajo de 240.

**4. Conclusión.** Sin la oferta, el fútbol no da apuestas: bet365 cobra demasiado margen en el 1X2. Con el «Pago anticipado», la regla de Betfair da unas 4–5 apuestas por semana en las cinco grandes ligas, con un CLV de +3 a +4 %. Ese CLV es estable por liga, por temporada y por método, y la rentabilidad real lo respalda. Es la ampliación que buscábamos, con dos condiciones:

- **Que bet365.es te muestre la oferta:** en esas ligas y en el mercado «Resultado final». También hay que ver con qué condiciones; la +20 de la NBA exige sencilla, antes del partido y sin *cash out*.
- **Que la oferta siga:** toda la ventaja sale de la oferta, porque sin ella la cuota pierde un 4 %. Si bet365 la retira o la cambia, desaparece.

**5. En el informe diario (11 de diciembre de 2026).** El fútbol entra como «Para explorar», con el importe mínimo (`nbavalue/futbol_diario.py`, ver el README):

- **Cuotas:** las de bet365.es y Betfair se piden la primera vez de cada día y solo de las ligas que juegan en las próximas 36 horas; los fines de semana, a las 11:17 (hora de Madrid), antes de los partidos de mediodía, y no la tarde anterior. Antes de pedirlas, se deja para la NBA una reserva de 6 peticiones por cada día que queda del mes. Si las de hoy tienen 6 h o más y una liga juega en las próximas 6 h, se renuevan las de esa liga, solo si además quedan 2 peticiones por cada día que falta para la primera toma del fútbol. (Desde el 14/12/2026 el fútbol sigue la misma regla que la NBA: cuotas de cada partido poco antes del inicio; ver «Plan».)
- **Selección:** la regla del backtest. Betfair sin margen con los tres resultados, más la tabla del pago anticipado, ve al menos un 3 % frente a bet365, con los filtros de las ganadoras. Como mucho 4 al día, una por partido.
- **Medida:** la banda de 1–3 % va al registro de señales. Allí se mide el CLV de todas, con el cierre de bet365 de los tres resultados. Pasaría a ganadora con 50 partidos y todo el intervalo del CLV por encima de 0.
- **Pendiente:** comprobar en bet365.es que los partidos muestran «Pago anticipado» y con qué condiciones. Si no está, `FUTBOL_PAGO_ANTICIPADO=0` o `FUTBOL=0` en el workflow.

### Cómo se decide si una apuesta es buena: NBA y fútbol (12 de diciembre de 2026)

**La escala.** La página da a cada cuota uno de cuatro niveles, el mismo en los dos deportes (`selection.level`). «Ganadora» pasa a llamarse «Recomendada» y «Para explorar», «De prueba»:

| Nivel | Cuándo | Importe |
|---|---|---|
| **Recomendada** | Cumple la regla validada de su deporte (abajo) | Kelly fraccionado, en el plan |
| **De prueba** | La misma lógica donde aún no hay pruebas suficientes | El mínimo, como mucho 4 al día en la NBA y 6 en el fútbol (4 hasta el 16/12/2026) |
| **Aceptable** | Betfair da precio en un mercado con dinero detrás (Ganador, 1X2 del fútbol o línea principal), pasa los filtros de seguridad y pierde como mucho un 2 % por euro (`FAIR_EV`) | Fuera del plan: para quien apuesta por gusto |
| **No apostar** | Pierde más de un 2 %, sin precio de Betfair, mercado sin dinero (props, cuartos, alternativas) o falla un filtro | — |

En los dos deportes la probabilidad es la de Betfair Exchange sin margen y los filtros son los mismos: Betfair y bet365 sin margen a menos de 12 puntos y cuota de 1,30 a `MAX_ODDS`. Lo que cambia es dónde está la ventaja.

**NBA.** La ventaja sale de que bet365 tarda más que Betfair en mover el precio, sobre todo con las noticias de las últimas horas, más la oferta +20 en el Ganador.

- **Recomendada:** solo el Ganador del partido con Betfair ≥ `MIN_EV`. En el backtest del 15/12/2026, media hora antes: sin la oferta, CLV +17,2 % en 10 apuestas; con la oferta +20, como la app, +9,9 % en 25 frente al cierre de Betfair y +11,4 % frente al de Pinnacle (los dos con la oferta). Son cifras dentro de la muestra con la que se eligió la regla: no la prueban. La prueba serán los partidos posteriores al 10/12 (tabla «Confirmación» del informe *cuotas*, aún sin apuestas) y el registro de señales.
- **De prueba** (con `APUESTAS_PRUEBA=1`): el Ganador de un 1 % a `MIN_EV`, que con la oferta +20 gana al cierre en el informe *cuotas* del 15/12 (ver «Más apuestas de prueba, con criterio»); hándicap y puntos totales con ≥ `MIN_EV`, solo con Betfair de OddsPapi (The Odds API no da esos mercados).
- **Contexto:** casa o fuera, descanso, viajes, rachas y fichajes no ganan a la línea de cierre (ver «Factores de contexto frente a la línea de cierre»: 3.783 partidos, el 0,45 % de lo que el resultado se aparta del hándicap).
- **Lesiones:** el mercado de la NBA las descuenta bien (Sauer; las casas valoran a una estrella en 3–6 puntos de hándicap). La regla gana porque Betfair reacciona en minutos y bet365 tarda más. Eso no se puede filtrar desde fuera; el filtro de 12 puntos descarta las diferencias que suelen ser una noticia que bet365 aún no ha recogido o un precio erróneo.
- **Una sola liga:** en la NBA la liga no es un factor.

**Fútbol.** Betfair mueve mucho más dinero que en la NBA y bet365 casi nunca paga más que su precio justo. Toda la ventaja es el «Pago anticipado» de bet365 (dos goles por delante). Por eso la regla solo mira el 1 y el 2 y mide la oferta por liga.

`python -m nbavalue futbol` (ejecución del 12/12, sección «¿Qué decide si una apuesta de fútbol es buena?» del informe). Es la regla con la oferta (ventaja ≥ 3 %) partida por liga y temporada y por contexto. El contexto sale de los partidos de liga anteriores de la temporada (forma = puntos por partido en los 5 últimos; puesto relativo en la tabla; días de descanso).

| Liga | CLV con Betfair (2024-26) | CLV con Pinnacle (2019-26) | Nivel |
|---|---|---|---|
| Premier League | +5,1 % | +3,9 % | Recomendada |
| Ligue 1 | +4,3 % | +3,9 % | Recomendada |
| Bundesliga | +3,9 % | +4,8 % | Recomendada |
| LaLiga | +2,9 % [+0,8; +5,0] | +2,6 % | Recomendada |
| Serie A | +1,6 % [−0,2; +3,3] | +2,5 % (2025-26: −2,0 %) | De prueba |
| Championship | +4,4 % [+2,6; +6,2] | +4,5 % | Recomendada (desde el 14/12/2026, ver «Más alcance») |
| Eredivisie, Primeira | — | +4,8 %, +4,5 % | Fuera: bet365.es no les da el pago anticipado |

- **Por cuota** (Betfair): de 1,30 a 2,50, +0,7 % con solo 20 apuestas; de 2,50 a 3,50, +2,0 %; de 3,50 a 4,25, +4,0 %; de 4,25 a 5, +4,8 %. Por debajo de 2,50 no hay muestra: de prueba (`FOOTBALL_MIN_ODDS`).
- **Casa o fuera:** +3,8 % y +3,9 %. No cambia nada.
- **Forma, puesto en la tabla (del equipo y del rival) y momento de la temporada:** la regla da entre +3 % y +5 % en todos los grupos con muestra.
- **¿El cierre ya incluye el factor?** Se mide gana − probabilidad de cierre sin margen. Sale ≈ 0 en el local de cada liga (±1,6 puntos), en el empate (la Eredivisie, +1,9, en el límite), en la forma, en el puesto y en el momento de la temporada. El mercado ya los descuenta: son contexto, no filtro. Coincide con la literatura: los sesgos de las casas aparecen en temporadas sueltas pero no se repiten por liga (Winkelmann et al., 2024), el factor campo bajó con la COVID y cambia de liga a liga, y el sesgo favorito-longshot del 1X2 desaparece en el hándicap asiático (Hegarty y Whelan).
- **Descanso:** con 3 días o más menos que el rival, +2,9 %. Pero el descanso se cuenta solo con los partidos de liga (faltan copa y Europa): no se usa.
- **Lesiones y alineaciones:** las cuotas responden a las bajas cuando se anuncian (Fischer y Schmal, 2025). No hay una fuente gratuita y fiable de bajas de fútbol, y las alineaciones salen una hora antes. Como las cuotas se piden una vez al día (a veces dos), la página dice de cuándo son y pide comprobar la cuota antes de apostar.

**La regla del fútbol:** recomendada en la Premier League, LaLiga, la Bundesliga y la Ligue 1 con cuota ≥ 2,50; de prueba en la Serie A y por debajo de 2,50; el empate (sin oferta y con 5–6 puntos de margen), casi siempre «No apostar». Todo depende de que bet365.es enseñe «Pago anticipado» en el partido: si no, `FUTBOL_PAGO_ANTICIPADO=0`.

**Volumen esperado:** de 0 a 2 recomendadas de la NBA al día. En el fútbol, el backtest da unas 4 a la semana en las cinco grandes, pero con una sola toma de cuotas por jornada; con la toma de cada día pueden salir más, casi todas en fin de semana. Con las cuotas del 12/12 a las 11:06 UTC salen 6: Bucks @4,20 y cinco de fútbol (Leeds @3,80, Gladbach @3,00, Angers @3,90, Hoffenheim @3,90 y Werder @3,80). Todas las de fútbol son de no favoritos, como en el backtest.

### Otras casas, el dinero y el volumen de apuestas (12 de diciembre de 2026)

Una apuesta es buena si la cuota paga más de lo que vale el resultado: ventaja (EV) = probabilidad × cuota − 1. La cuota se ve; la probabilidad no. Todo lo que sigue sirve para estimarla mejor y para saber cuándo fiarse de ella.

**Qué dice la literatura**

- **Las bolsas y las casas «sharp» aciertan más que las blandas.** Betfair es más eficiente y tiene menos sesgos que las casas tradicionales (Smith, Paton y Vaughan Williams, 2006, *Economica*) y predijo mejor que ocho casas en 5.478 partidos de fútbol (Franck, Verbeek y Nüesch, 2010, *IJF*). El consenso de muchas casas sin margen también bate a las blandas: Kaunitz, Zhong y Kreiner (2017) ganaron dinero apostando cuando una casa pagaba más que la media del mercado, hasta que les limitaron las cuentas.
- **El dinero importa.** Cuantos más apostadores hay detrás de un precio, más acierta (Brown y Yang, 2019, *IJF*, «wisdom of large and small crowds»). En Betfair, cuando se casan pocas apuestas, la diferencia entre comprar y vender se abre (Whelan, sobre los creadores y tomadores de precio en Betfair). La relación entre liquidez y eficiencia no es perfecta: hay ineficiencias en directo incluso en la Premier League (Angelini, De Angelis y Singleton).
- **El porcentaje de apuestas del público no sirve.** Las casas no equilibran sus libros: ajustan el precio a los sesgos de los apostadores (Levitt, 2004, *Economic Journal*). En la NBA el público apuesta de más a favoritos y «más», pero ir contra él no gana más de lo normal (Paul y Weinbach, 2008, *IJSF*). El «movimiento inverso de la línea» (la cuota va contra el lado con más apuestas) no fue rentable en totales de fútbol americano universitario (Francisco y Moore, 2019). Lo que se vende como «dinero sharp» sin datos detrás no tiene respaldo.
- **El movimiento de la cuota ya está en el cierre.** Del precio de apertura al de cierre hay momento y valor, pero el resultado deshace ese movimiento por completo y no cubre los costes: el cierre es eficiente (Moskowitz, 2021, *Journal of Finance*). Por eso se mide el CLV (la cuota frente al cierre) y no la tendencia.
- **Diferencias entre casas.** Hay arbitrajes entre casas, pocos y pequeños (Vlastakis, Dotsis y Markellos, 2009). Las casas blandas siguen a Pinnacle con retraso: 1xBet en unos 6 minutos y bet365 en unos 67 en la Premier League (blog de OddsPapi, «Soft Book Lag»). La mayoría de diferencias que duran son el margen de cada casa, no precios viejos. Las casas que toman posición mueven sus cuotas hacia las de las sharp (Oikonomidis, tesis de Southampton).
- **Quitar el margen.** El método de Shin es algo mejor que el proporcional (Štrumbelj, 2014, *IJF*), pero en una bolsa con poco margen la diferencia es mínima.
- **Cuántas apuestas.** Con el CLV bastan unas 50–100 apuestas para saber si un método funciona; con el beneficio hacen falta cientos o miles (Buchdahl).

**Lo que dicen nuestros datos: fútbol** (`python -m nbavalue futbol`, sección «Qué dicen las otras casas»; 8 ligas, 2019/20 a 2026/27, football-data.co.uk)

*¿Qué casa acierta más?* Log loss de las probabilidades sin margen en los mismos 4.370 partidos (menos es mejor):

| Fuente | Margen antes | Log loss antes del partido | Margen al cierre | Log loss al cierre |
|---|---|---|---|---|
| bet365 | 5,9 % | 0,9724 | 6,0 % | 0,9695 |
| Betfair Exchange | 2,4 % | 0,9732 (igual que bet365) | 0,6 % | **0,9674** (la mejor) |
| Pinnacle | 4,1 % | **0,9710** (mejor que bet365, IC −0,0022 a −0,0006) | 3,2 % | 0,9679 |
| Media de unas 40 casas | 5,6 % | 0,9714 (mejor que bet365) | 5,4 % | 0,9685 |

Días antes del partido, cuando la cuota se toma, Betfair tiene poco dinero (margen medio 2,4 %) y no acierta más que bet365; Pinnacle y la media sí. Al cierre, con todo el dinero dentro (margen 0,6 %), Betfair es la mejor.

*¿Acierta menos Betfair cuando tiene poco dinero?* Su margen en el 1X2 (suma de 1/cuota − 1) mide lo separados que están comprar y vender:

| Margen de Betfair | Partidos | Betfair menos Pinnacle (log loss) | La regla con la oferta, ventaja ≥ 3 % (CLV) |
|---|---|---|---|
| menos de 1 % | 2.594 | −0,0006 (igual) | +4,2 % (355 apuestas) |
| 1–2 % | 1.196 | −0,0010 (igual) | +4,3 % (203) |
| 2–4 % | 411 | −0,0021 (igual) | +3,4 % (85) |
| 4 % o más | 169 | **+0,0779** (IC +0,0355 a +0,1203: mucho peor) | **+1,4 %** (IC −1,0 % a +3,8 %; 57) |

*La regla partida por lo que dicen las demás casas* (Betfair ve ventaja ≥ 3 % con la oferta; 700 apuestas, CLV +3,9 %):

| Grupo | Apuestas | CLV frente al cierre |
|---|---|---|
| Pinnacle también ve ≥ 3 % | 313 | **+5,0 %** (+3,9 % a +6,1 %) |
| Pinnacle ve 0–3 % | 66 | +2,4 % |
| Pinnacle no ve ventaja (−3 a 0 %) | 27 | +1,0 % (−2,5 % a +4,5 %) |
| La media del mercado también ve ≥ 3 % | 596 | +4,2 % |
| La media ve 0–3 % | 72 | +2,0 % |

Con Pinnacle de referencia (3.696 apuestas, CLV +4,0 %) pasa lo mismo: si Betfair también ve ≥ 3 %, +4,9 %; si Betfair ve −3 a 0 %, +0,2 % (122 apuestas).

- **Si bet365 paga lo que más paga el mercado** (su cuota es la máxima de unas 40 casas): +5,2 % (1.059 apuestas, IC +4,5 % a +5,8 %), frente a +3,5 % y +3,4 % cuando otra casa paga más (regla con Pinnacle). Con Betfair, +4,3 % frente a +3,1 % y +3,7 %.
- **Que bet365 pague mucho más que la media no es mala señal:** el CLV sube con la diferencia (con Pinnacle: menos de 3 %, +2,7 %; 3–6 %, +4,3 %; 6–10 %, +6,1 %; 10 % o más, +11,3 % con 69 apuestas). Con tan pocas apuestas en el último tramo, el beneficio todavía es ruido (−19 %, IC −60 % a +22 %). Ojo: una cuota muy por encima del resto también puede ser un error que la casa anule (las condiciones de bet365 lo permiten con «errores evidentes»).
- **Cuando las casas no se ponen de acuerdo** (cuota máxima un 10 % o más por encima de la media), el CLV es mayor (+6,4 %): hay más precios viejos.

**Lo que dicen nuestros datos: NBA** (workflow *cuotas*, `reports/cuotas_otras_casas.md`). El historial gratuito de OddsPapi trae Pinnacle (también DraftKings, FanDuel, William Hill, Unibet, SBOBET y Singbet) para los partidos terminados. Informe del 15/12/2026: 341 partidos terminados, 340 con Pinnacle; decisión 7 h antes del inicio; Betfair con sus dos lados y el punto medio. Todo está dentro de la muestra con la que se eligió la regla.

*¿Qué casa acierta más?* Log loss de la línea principal (menos es mejor) y diferencia con bet365, con su IC 95 % bootstrap por partido; mismas selecciones para todas las fuentes de cada fila:

| Mercado | Momento | Selecciones | bet365 | Pinnacle | Betfair | Pinnacle − bet365 | Betfair − bet365 |
|---|---|---|---|---|---|---|---|
| Ganador | 7 h antes | 280 | 0,6599 | 0,6574 | 0,6577 | −0,0025 (−0,0069 a +0,0017) | −0,0022 (−0,0064 a +0,0019) |
| Ganador | cierre | 280 | 0,6581 | 0,6554 | 0,6551 | −0,0027 (−0,0073 a +0,0016) | −0,0030 (−0,0072 a +0,0012) |
| Hándicap | 7 h antes | 372 | 0,6926 | 0,6899 | – | −0,0027 (−0,0062 a +0,0008) | – |
| Hándicap | cierre | 366 | 0,6903 | 0,6885 | – | −0,0018 (−0,0092 a +0,0058) | – |
| Totales | 7 h antes | 648 | 0,6931 | 0,6903 | – | −0,0028 (−0,0064 a +0,0009) | – |
| Totales | cierre | 590 | 0,6899 | 0,6884 | – | −0,0015 (−0,0063 a +0,0033) | – |

- Mismo orden que en el fútbol: Pinnacle y Betfair aciertan algo más que bet365 en todas las filas. Pero ninguna diferencia se distingue del azar: todos los intervalos cruzan el cero. Con la ejecución del 13/12 (método antiguo, intervalos normales y más selecciones), Betfair al cierre en el Ganador era la única que no lo cruzaba. La dirección encaja con lo que aprovecha la regla (Betfair va por delante de bet365, y más cerca del inicio), pero aún no está demostrada en la NBA.
- *La regla de Betfair en el Ganador* (bet365 paga un 3 % o más, 7 h antes): 3 apuestas, con CLV +11,7 % frente al cierre de Betfair; en las 3, Pinnacle también veía ventaja. Son demasiado pocas para partirlas por lo que dice Pinnacle (con menos de 10 partidos el informe no da intervalo).
- *Con Pinnacle de referencia* (bet365 paga un 3 % o más que Pinnacle sin margen; todas las líneas): 75 apuestas. En totales, 60 apuestas de 19 partidos con CLV +6,3 % frente al cierre de Pinnacle (IC bootstrap por partido +4,5 % a +8,1 %) y +5,2 % frente al del propio bet365 (+3,8 % a +6,6 %); los dos aguantan la corrección de Holm, aunque con solo 19 partidos. Su rentabilidad (+5,0 %, IC −38 % a +47 %) todavía es ruido. En el Ganador, 13 apuestas con +9,8 % y +8,0 %, pero a cuotas largas (4,60 de media) y solo 1 acertada. Es el retraso de las casas blandas: bet365 tarda en seguir a Pinnacle y después mueve su cuota en la misma dirección. Apostar todo bet365 sin elegir pierde lo que cuesta su margen (CLV −6,2 % frente al cierre de Pinnacle, 4.806 apuestas).
- Para la NBA: la regla de dinero en Betfair y la comprobación de Pinnacle se aplican por analogía con el fútbol, y los datos van en la misma dirección. Pinnacle en directo daría más apuestas (sobre todo en totales), pero cada informe gastaría 1 petición más y no cabe en el plan gratuito. La muestra crece cada vez que corre el workflow (a mano o al cambiar el estudio), y cada ejecución sube su informe al repositorio con los ids de los partidos usados, así que las cifras se pueden comprobar aunque se pierda la caché. La caché de GitHub se borra tras 7 días sin usarse; si pasa, el historial se rehace con las 3 semanas que guarda la caché del informe, o desde la fecha que se quiera con «desde» (1 petición). La primera ejecución tras el 14/12/2026 añade el segundo lado de Betfair a los partidos ya descargados (una llamada gratuita más por partido, unos 5 s).

**Qué cambia en la app**

- **Dinero en Betfair** (`BF_MAX_MARGIN` = 4 %): si el margen de Betfair en el mercado es del 4 % o más, su precio no basta para recomendar. En el fútbol, la apuesta queda de prueba; en la NBA (por analogía, sin estudio propio aún), «No apostar». OddsPapi da con cada precio de Betfair su libro de órdenes: la página lleva en sus datos cuánto se puede apostar a favor a la mejor cuota y cuánto en contra, y el registro de señales guarda el margen y el dinero de cada señal para medir más adelante si el CLV depende de ellos.
- **Otras casas:** antes de apostar conviene mirar un comparador: es mejor si bet365 es la que más paga y si Pinnacle también ve ventaja. En la NBA, cuando bet365 paga un 3 % o más que Pinnacle en totales, el CLV es de +5 % a +6 %. La página sencilla ya no lo recuerda en cada apuesta.
- **Lo que no se usa:** el porcentaje de apuestas del público (no hay datos gratis y no sirve), el movimiento de la cuota como señal (ya está en el cierre; se mide con el CLV) y las cuotas de otras casas en directo. Cada casa más cuesta 1 petición por informe: Pinnacle en la NBA y en el fútbol serían unas 3 al día, unas 90 al mes, y el plan gratuito (250) ya va justo con la NBA y el fútbol.
- **Pinnacle a posteriori, en real:** en vez de pedir Pinnacle en directo, el registro de señales lo comprueba gratis cuando el partido ha terminado (`signals.pinnacle`): qué probabilidad daba Pinnacle cuando se vio la cuota y si también veía ventaja, y el CLV frente a su cierre. Así se sabrá con apuestas reales si, como en el estudio, las señales que Pinnacle confirma ganan más al cierre, antes de gastar peticiones en ello.

### Más alcance: otras ligas y deportes con pago anticipado (14 de diciembre de 2026)

Toda la ventaja de la app sale de las ofertas de pago anticipado de bet365 valoradas con el precio de Betfair: sin la oferta, las recomendadas de la NBA y del fútbol tienen EV negativo (de −1,4 % a −5 % en las de la banca de la app). Por eso, para tener más apuestas hay que buscar más partidos con oferta, no otras reglas.

**Ofertas de bet365.es** (páginas de promociones, 14/12/2026; todas «para clientes elegibles», en el mercado Ganador o Resultado final, sencillas y sin *cash out*):

| Oferta | Dónde |
|---|---|
| NBA, 20 puntos | Toda la NBA (en uso) |
| Fútbol, 2 goles | Premier, LaLiga, Serie A, Bundesliga, Ligue 1, Championship, Segunda División, Champions, Europa League, Conference, Copa del Rey, Libertadores y selecciones. No la Eredivisie ni la Primeira |
| Baloncesto, 18 puntos | Euroliga, Liga ACB, Copa del Rey y Supercopa (y torneos FIBA) |
| NFL, 17 puntos | Toda la NFL hasta la Super Bowl (14/02/2027) |

La NHL (3 goles) y la MLB (5 carreras) solo tienen oferta en bet365 de Estados Unidos.

**Fútbol: ligas con oferta que no estaban.** El estudio de fútbol (`futbol.py`, mismas funciones, regla con ventaja ≥ 3 %):

| Liga | Betfair 2024-26: apuestas/semana, CLV [IC 95 %] | Pinnacle 2019-26: CLV [IC 95 %] | Partidos con poco dinero en Betfair (margen ≥ 4 %) | Decisión |
|---|---|---|---|---|
| Championship | 1,2, +4,4 % [+2,6; +6,2] (por temporada +6,3 %, +3,4 %, +2,4 %) | +4,5 % [+3,8; +5,1], ninguna temporada por debajo de +2,7 % | 0,2 % | **Recomendada**, como las grandes |
| Segunda División | 1,6, +0,8 % [−0,8; +2,5] | +3,6 % [+2,6; +4,6] | 42,7 % | Fuera: con Betfair no gana al cierre, la oferta paga menos que la media (1,47 % frente a 1,81 %) y con su propia tabla de la oferta da −1,2 % |

La Championship añade unas 1,2 recomendadas por semana con Betfair (3,3 con Pinnacle) y aguanta con la tabla de la oferta calculada solo con sus partidos. Su id en OddsPapi es 18 (página de la liga en oddspapi.io). La Champions, la Europa League y la Conference también tienen la oferta; el historial gratuito de OddsPapi (desde enero de 2026) permitió probar la regla en las dos primeras y no gana al cierre (backtest abajo).

**Otros deportes: cuánto vale la oferta.** Misma medida que en la NBA: de cada partido-equipo, si llegó a la ventaja de la oferta y no ganó (el empate cuenta como no ganar). Fuentes gratuitas: ESPN (NFL y NBA), la API oficial de la Euroliga y la de la ACB; la probabilidad de ganar, de la cuota de cierre (NFL de nflverse, NBA de `historico/`) o de un Elo (Euroliga y ACB).

| Oferta | Partidos-equipo | Llega y no gana [IC 95 %] | En cuotas de 2,5 a 5 | EV que añade por apuesta | Apuestas a cuota 2,5-5 por semana | Temporada |
|---|---|---|---|---|---|---|
| NBA +20 | 5.150 | 1,20 % [0,94; 1,54] | 1,73 % | +5,8 % | 25 | oct–abr |
| NFL +17 | 5.934 (2016-26) | 0,98 % [0,76; 1,26] | 1,51 % [1,0; 2,3] | +5,1 % | 6,5 | sep–feb |
| Euroliga +18 | 3.102 (2022-27) | 0,58 % [0,37; 0,92] | 0,50 % | +1,6 % | 6,4 | oct–may |
| ACB +18 | 2.236 (2023-27) | 0,63 % [0,37; 1,05] | 0,77 % | +2,6 % | 4,5 | sep–jun |

- **Euroliga y ACB, no:** a 40 minutos, ponerse 18 arriba casi cierra el partido (solo lo pierde el 3 % de los que llegan, frente al 5 % de la NBA a +20). La oferta añade un 1,5-2,5 %, menos de la mitad que en la NBA y muy por debajo del margen de bet365 en el ganador (~6 %). Además Betfair mueve poco dinero en la ACB.
- **NFL, la única que vale por apuesta lo mismo que la NBA,** pero con cuatro veces menos partidos, casi todos el domingo, y una temporada que acaba el 14/02/2027. No se añade ahora:
  - **Presupuesto:** cada franja de partidos (jueves, domingo a las 19:00, 22:05 y 02:20, lunes) costaría 2 peticiones; unas 35 al mes, que con la NBA y el fútbol no caben en las 250 del plan gratuito.
  - **La regla, sin una oferta fiable:** con el historial de Betfair gana al cierre, pero solo por una tasa de la oferta medida con muy pocos casos (backtest abajo).
  - **Cuándo:** para la temporada 2027 (septiembre), si la oferta aguanta (ver abajo) y con un plan de pago de OddsPapi si hace falta. Lo que hay que añadir: el torneo de la NFL en OddsPapi (id 31, ganador en el mercado 141), el calendario y la jugada a jugada de ESPN para liquidar la oferta.

**Backtest con el historial gratuito de OddsPapi (14/12/2026).** La regla de la app (Betfair sin margen + la oferta ≥ 3 % frente a bet365), con las cuotas 2 h antes del inicio y el CLV frente al cierre. Gastó 3 peticiones (la lista de partidos de cada competición); el historial no cuesta nada.

| Competición | Partidos | Apuestas (por semana) | CLV frente a Betfair | CLV frente a Pinnacle | CLV sin la oferta | Decisión |
|---|---|---|---|---|---|---|
| NFL 2026 (15 semanas) | 207 | 14 (0,9) | +7,4 % [+4,8; +10,5] | +10,3 % [+7,0; +13,7] | −0,6 % | No por ahora |
| Champions 2026/27 (6 semanas) | 108 | 4 (0,7) | −3,5 % | −2,5 % | −9,9 % | No |
| Europa League 2026/27 (6 semanas) | 108 | 8 (1,3) | +0,5 % | +1,1 % | −6,3 % | No |
| Las dos copas juntas | 216 | 12 | −0,8 % [−6,1; +4,0] | −0,1 % [−5,1; +4,7] | −7,5 % | No |

- **NFL:** pasa la vara de la app, pero toda la ventaja es la oferta, y casi todas las apuestas caen en el tramo de 20–30 % de probabilidad, donde «llega a +17 y no gana» sale del 2,02 % con solo 14 casos (el doble que los tramos vecinos; en 2023–2025, 1,06 %). Con la tasa media (1,0 %) la regla deja 3 apuestas en toda la temporada. Hace falta una medida de la oferta más firme antes de añadirla; montar un deporte nuevo para 9 semanas que quedan no compensa.
- **Copas europeas:** bet365 cobra en ellas de 6 a 10 puntos de margen frente al cierre, y la oferta de 2 goles casi nunca lo cubre. Además, en el 27 % de los partidos bet365 no tenía precio 2 h antes. El resultado cambia de signo entre 2 h y 4 h: es ruido.

**De dónde sacar los datos.** El límite real de la app es el presupuesto de peticiones, así que se revisaron todas las fuentes (14/12/2026):

| Fuente | Qué da | Coste | Uso en la app |
|---|---|---|---|
| OddsPapi | bet365.es, Betfair (con libro de órdenes) y Pinnacle; historial de los partidos terminados desde enero de 2026 | 250 peticiones/mes; el historial, gratis | bet365.es (la única fuente gratuita con sus cuotas), Betfair de la NBA, cierres y backtests |
| The Odds API | Betfair Exchange (`betfair_ex_eu`), Pinnacle y unas 40 casas; NBA, NFL, Euroliga y casi todas las ligas y copas de fútbol. bet365 solo de Australia | 500 créditos/mes gratis (1 por liga y mercado; sin partidos, gratis) | **Nueva, opcional:** Betfair y Pinnacle del fútbol, para que OddsPapi solo pague bet365 |
| API de Betfair | Betfair directo, con una clave «diferida» gratuita | Gratis con cuenta | No sirve: bloquea las IP de EE. UU., que son las de GitHub Actions |
| dino.markets | bet365 de EE. UU. (Nueva Jersey) y el 1X2 del fútbol de bet365; 2.500 créditos/mes | Gratis | No: no son las cuotas de bet365.es ni lleva sus ofertas |
| Odds-API.io, SportsGameOdds, SharpAPI, OpticOdds, OddsRelay | bet365 (varias, también bet365.es) | De 65 a 499 $/mes; OddsRelay, 14 días de prueba | No: de pago |
| football-data.co.uk, ESPN, API de la Euroliga y de la ACB, nflverse | Históricos de cuotas del fútbol, resultados, jugada a jugada, cierres de la NFL | Gratis | Estudios y liquidación |

Con The Odds API cada consulta del fútbol cuesta 1 petición de OddsPapi en vez de 2 o 3 (unas 30–40 al mes menos), y añadir una liga que juega a la misma hora que otra no cuesta nada de OddsPapi: bet365 trae todas las ligas en la misma petición.

**Volumen y presupuesto con la Championship:** sus partidos del sábado coinciden casi siempre con los de la Premier (la misma consulta: bet365 trae todas las ligas en 1 petición y Betfair 3 por petición). Los de entre semana y los viernes añaden consultas, unas 10-15 peticiones al mes. Si el mes va justo, la reserva de la NBA manda y alguna franja de fútbol se queda sin consultar (`futbol_diario.refresh` lo dice en el registro).

### Salir del modo prueba (15 de diciembre de 2026)

**Cómo van las apuestas de la app** (banca de 100 €, `senales.json`, liquidada el 15/12 a las 8:19):

| Tipo | Apuestas | Ganadas | Apostado | Beneficio | Lo esperado | CLV medio |
|---|---|---|---|---|---|---|
| Recomendadas | 8 | 3 | 5,83 € | +3,37 € | +0,25 € | +8,3 % |
| De prueba | 10 | 5 | 1,00 € | +0,50 € | +0,04 € | −2,5 % |

- **Las recomendadas van por delante de lo esperado** (+3,37 € frente a +0,25 €), y es suerte: se ganaron 3 de 8 a cuotas de 3,90 a 4,40, cuando lo normal eran 2. Con 8 apuestas el beneficio no dice nada. El CLV medio (+8,3 %) va en la buena dirección, pero su error típico es de 4,7 puntos: aún no se distingue de cero.
- **Las de prueba ganan dinero y pierden frente al cierre** (CLV −2,5 %): el +0,50 € también es suerte. Dejan de proponerse (`APUESTAS_PRUEBA=0`) porque para medir un tipo de apuesta no hace falta apostarlo: el registro de señales mide igual todas las señales. (El 16/12 vuelven, con otra mezcla: ver «Más apuestas de prueba, con criterio».)
- **El caso de los Wizards (14/12, perdieron 103-134):** la app la propuso por la mañana a 4,50 con +5,8 % de ventaja (Betfair le daba un 21,9 %, y la oferta +20 sumaba 1,6 puntos). Casi dos horas antes del partido, bet365 la pagaba a 3,60, y el cierre le daba un 28,1 %. Es la apuesta con mejor precio de todas (CLV +33,8 % frente al cierre de bet365 y +38 % frente al de Pinnacle), y aun así perdió, como pasa 7 de cada 10 veces con esa probabilidad. Una noche no dice si la app funciona; el CLV de muchas, sí.

**De dónde sale la ventaja.** Toda la ventaja de las recomendadas viene de las ofertas de bet365 (la +20 de la NBA y los dos goles del fútbol). Sin ellas, las cuotas de bet365 quedan por debajo del precio justo de Betfair: los Wizards, sin la oferta, tenían un −3,6 %. La oferta suma 1,6 puntos de probabilidad, unos 7 puntos de ventaja a cuota 4,5.

- En el fútbol eso está medido con 700 apuestas frente a Betfair (CLV +3,9 %) y 3.696 frente a Pinnacle (CLV +4,0 %; la rentabilidad, +4,4 %, cuadra con él).
- En la NBA, el valor de la oferta a cuota 3,5–5 sale de 429 partidos: unos 7 casos de «llega a +20 y pierde». Es la parte más incierta.
- Juntando los tramos de 2 a 5, que dan casi lo mismo (1,5–1,65 %), son unos 2.000 partidos, con un intervalo del 95 % del 1,0 % al 2,1 %. Con eso, la ventaja de una apuesta como la de los Wizards (+3,8 % con el método nuevo) estaría entre +1 % y +6 %.

**Betfair sin margen: punto medio (cambio del 15/12/2026).** En una bolsa, el margen de un mercado de dos resultados es la distancia entre comprar y vender, y vender un lado es comprar el otro. Por eso el precio justo de cada lado es el punto medio: (1/b1 + 1 − 1/b2) / 2.

- La app repartía el margen de forma proporcional, como en una casa de apuestas. Eso deja al no favorito por encima del punto medio, que es justo donde están casi todas las recomendadas.
- Con el margen de 1,6 % de los Wizards eran 2 puntos de ventaja de más (+5,8 % en lugar de +3,8 %). Con un margen del 0,5 %, unos 0,6 puntos a cuota 4,5.
- Con un margen como el de los Wizards, los Bucks del 12/12 (+3,8 %) se habrían quedado en un 2 % y no habrían pasado.
- Desde el 15/12, la NBA usa el punto medio (`probability.devig_mid`). El workflow *cuotas* compara los dos métodos con las mismas selecciones (`backtest_cuotas.devig_report`).
- **Resultado (informe del 15/12, unas 300 selecciones por hora):** en precisión no se distinguen: el log loss del punto medio sale 0,0003–0,0005 peor, sin significación. Con la regla de la app (ventaja ≥ 3 % con la oferta +20), el punto medio quita 2 apuestas de cada 25–27, y las que quedan tienen el mismo CLV o algo mejor. Media hora antes, por ejemplo, son 25 apuestas con +11,4 % frente al cierre de Pinnacle, en lugar de 27 con +11,0 %. Es el método más prudente con los no favoritos, sin perder nada medible.
- En el fútbol (tres resultados) sigue el reparto proporcional: la regla ya se probó también con el método de potencia (616 apuestas, CLV +3,4 %).

**Qué es normal aunque la app funcione.** Simulación con una ventaja real del +4 % a cuota 4 (se cobra el 26 % de las veces) y siempre el mismo importe:

| Apuestas | Probabilidad de ir en pérdidas |
|---|---|
| 50 | 45 % |
| 200 | 35 % |
| 1.000 | 23 % |

- La peor racha de derrotas seguidas en 50 apuestas es, de mediana, de 9. La mitad de las veces llega a 10 o más.
- Un mes con unas 45 recomendadas de 0,73 € (la media de ahora, con la banca de 100 €) deja de media +1,4 €. En 9 de cada 10 meses el resultado está entre −13 € y +15 €, y 4 de cada 10 meses acaban en pérdidas.
- Por eso el dinero no sirve para decidir si la app funciona. Sirve el CLV.

**Cuándo pasar a dinero de verdad.**

1. **Solo las recomendadas**, en apuestas sencillas, con el importe de la página y nunca por debajo de la cuota mínima. Si bet365 ya paga menos que la mínima, la ventaja ha desaparecido.
2. **Con una banca de verdad:** decide cuánto dinero dedicas, y que sea dinero que puedes perder sin problema. Los importes de la página son para 100 €; con otra banca, se ajustan en proporción. Con una banca pequeña, muchas apuestas se quedan en el mínimo de bet365 (0,10 €).
3. **Mirar la prueba del registro.** «Qué funciona» dice «funciona» cuando la regla de un deporte lleva al menos 50 partidos con el CLV por encima de cero, corregido por mirar varias veces (`signals._state`). Al ritmo de estos días (unas 5 señales de la regla del fútbol por fin de semana y menos de una al día en la NBA), eso son 2 o 3 meses. El fútbol ya tiene detrás los backtests de 700 y 3.696 apuestas; la NBA tiene mucho menos, así que ahí conviene ir con más cuidado hasta que el registro lo confirme.
4. **Parar** en cualquiera de estos casos:
   - el registro dice «no funciona» (se decide a partir de 20 partidos);
   - desaparece la oferta: la +20 de la NBA vale hasta el 31/12/2026 según bet365. Compruébalo en Ofertas; si no está, pon `NBA_OFERTA_20=0` (y `FUTBOL_PAGO_ANTICIPADO=0` si cae la del fútbol);
   - bet365 te limita el importe.

### Más apuestas de prueba, con criterio (16 de diciembre de 2026)

**Por qué el 15/12 no hubo ninguna apuesta.** No falló nada: las revisiones de cada media hora corrieron todas, y ningún partido pedía cuotas todavía.

- **Fútbol:** no jugaba ninguna de las seis ligas del informe el martes ni el miércoles. Las dos ejecuciones a mano (15:36 y 22:46 UTC) dicen «ningún partido de las ligas del informe en las próximas 36 h».
- **NBA:** a las 15:36, OddsPapi aún no tenía los partidos de la noche. A las 22:46 había cuatro con cuotas (SA–CLE y DEN–POR esa noche y LAC–CHA la siguiente), y en los seis lados bet365 cobraba más margen de lo que suma la oferta +20: ventajas de −3,4 % a −5,4 %. Para llegar al 3 %, por ejemplo, los Spurs tendrían que pagar 1,50 y no 1,40.
- **Las de prueba** estaban apagadas (`APUESTAS_PRUEBA=0` desde esa mañana).
- **Es normal.** En el informe *cuotas*, una hora antes, 23 de los 148 partidos con Betfair pasan del 3 % con la oferta: 1 de cada 6 o 7. Con 2 partidos esa noche, lo raro sería tener apuesta.

**Qué tipos de prueba tienen pruebas.** Registro de señales del 15/12, con el CLV frente al cierre de bet365 sin margen:

| Tipo | Partidos | CLV | IC 95 % |
|---|---|---|---|
| Ganador NBA que cumple la regla | 3 | +16,9 % | −0,8 a +34,5 |
| Ganador NBA desde 1 % sin cumplirla | 3 | −12,0 % | −23,2 a −0,8 |
| Línea principal NBA, desde 3 % | 2 | +0,9 % | −3,9 a +5,7 |
| Alternativas NBA, desde 3 % | 7 | −0,8 % | −5,8 a +4,2 |
| Alternativas NBA, de 1 a 3 % | 12 | −2,6 % | −7,2 a +2,0 |
| Fútbol que cumple la regla | 5 | +3,1 % | −5,5 a +11,8 |
| Fútbol desde 1 % sin cumplirla | 10 | +3,6 % | +0,4 a +6,8 |

Con tan pocos partidos, el registro aún no decide nada (con 2 o 3, el intervalo apenas significa algo). Lo que cambia la decisión son los backtests:

- **Fútbol de 1 a 3 %, con el pago anticipado:** en el backtest de Betfair 2024-26 son unas 10 por semana, con un CLV de +1,5 % [+1,0; +2,0]. En el registro, las 8 señales de este tramo van +4,1 % (6 de 8 por encima de cero). Hasta ahora solo se apuntaban; desde el 16/12 son de prueba (`selection.explore_type`).
- **Ganador de la NBA de 1 a 3 %, con la oferta +20:** antes de mirar el informe se fijó la regla. Se queda de prueba si gana al cierre de Betfair y de Pinnacle al menos un 1 % a las horas de la app (1 h y 0,5 h). Tabla nueva del informe *cuotas* («Ganador con la oferta +20 por tramos de ventaja», `backtest_cuotas.band_report`; Betfair con el punto medio):

| Horas antes | Ventaja | Apuestas | CLV cierre Betfair | CLV cierre Pinnacle | CLV cierre bet365 |
|---|---|---|---|---|---|
| 1 h | 0 a 1 % | 4 | −8,1 % (–) | −5,0 % (–) | −7,4 % (–) |
| 1 h | 1 a 3 % | 13 | +2,0 % (+0,6 a +3,3) * | +4,2 % (+2,2 a +6,4) * | +1,2 % (−0,1 a +2,6) |
| 1 h | ≥ 3 % | 23 | +8,4 % (+5,6 a +12,1) * | +9,9 % (+7,1 a +13,4) * | +6,4 % (+3,4 a +10,1) * |
| 0,5 h | 0 a 1 % | 14 | +0,8 % (−0,4 a +1,9) | +2,5 % (+1,1 a +4,1) * | −0,4 % (−1,3 a +0,4) |
| 0,5 h | 1 a 3 % | 11 | +1,5 % (+0,2 a +2,8) | +4,0 % (+2,0 a +6,0) * | −0,8 % (−4,5 a +2,1) |
| 0,5 h | ≥ 3 % | 25 | +9,9 % (+7,0 a +13,4) * | +11,4 % (+8,4 a +14,9) * | +6,7 % (+3,4 a +10,4) * |

Pasa la regla, así que se queda. Pero son 11 a 13 partidos de la misma muestra con la que se eligió la regla, y frente al cierre de bet365 apenas se separa de cero. Es una apuesta de prueba, no una recomendada. En el registro, sus 3 señales van −12,0 % frente al cierre de bet365: con 3 partidos no se distingue nada, pero si sigue así, a los 20 partidos el registro dirá «no funciona» y habrá que quitarlas. El tramo de 0 a 1 % no pasa la regla, así que el suelo sigue en el 1 %.
- **No vuelven las alternativas** de hándicap y puntos: van negativas en el registro, y en un mercado sin dinero en Betfair su precio no es fiable. La línea principal de la NBA tampoco sale: The Odds API no da Betfair de esos mercados.
- **Tope del fútbol:** de 4 a 6 pruebas al día, porque se juntan en el fin de semana. En la NBA sigue en 4.

**Qué cambia en la práctica.** Habrá más apuestas: unas 10 de prueba de fútbol a la semana, casi todas el sábado y el domingo, y unas 4 de la NBA. Siguen con el mínimo (0,10 €). Más apuestas no es más dinero: 10 a la semana con un CLV del +1,5 % dejan de media unos 0,015 € por semana. Lo que dan es datos. Si el registro las confirma (50 partidos con todo el intervalo del CLV por encima de cero), pueden pasar a recomendadas con el importe de Kelly. Si no, se vuelven a quitar.

## 2. Plan

### Configuración (en `.github/workflows/daily.yml`)

| Clave | Valor | Motivo |
|---|---|---|
| `REF_BOOKMAKER` | `betfair-ex` | Única referencia con CLV positivo; 2 peticiones por informe |
| `MIN_EV` | `0.03` | Margen frente al ruido de la muestra |
| `MAX_ODDS` | `5` | La oferta +20 vale más en cuotas de 3,5 a 5 |
| `KELLY_FRACTION` | `0.5` | Riesgo alto pero acotado (antes era `1.0`) |
| `MIN_STAKE` | `0.10` | Mínimo de bet365.es |
| `NBA_OFERTA_20` | `1` | bet365 renueva la oferta +20 cada pocos meses: se da por hecha; `0` si desaparece o no te la ofrecen |
| `FUTBOL` | `1` | 1X2 de las cinco grandes ligas y la Championship: recomendada en cinco, de prueba en la Serie A y con cuota < 2,50 |
| `FUTBOL_PAGO_ANTICIPADO` | `1` | Suma el «Pago anticipado» de bet365 (dos goles de ventaja); sin él no hay ventaja: `0` si bet365 lo quita |
| `APUESTAS_PRUEBA` | `1` | Apuestas de prueba con el mínimo (0,10 €). Del 15 al 16/12/2026 estuvo en `0` (solo recomendadas); desde el 16/12, otra vez `1`, con el tramo de 1 a 3 % del fútbol |

Todo se ejecuta en GitHub Actions, sin tu PC. Cada media hora (minutos 17 y 47, lanzado por cron-job.org) una comprobación gratuita con el calendario de ESPN decide si toca pedir cuotas: las de cada partido se piden una vez, entre 30 min y 2 h antes del inicio (normalmente de 45 min a 1¼ h), y cada consulta trae todos los partidos de ese deporte que empiezan en las 2 h siguientes. En la NBA eso es de madrugada en España: las apuestas llegan con el aviso al móvil (`NTFY_TOPIC`); si estás dormido, no se apuestan por la mañana con cuotas viejas. Además, una ejecución fija cada mañana (la primera después de las 8:00 de Madrid) liquida resultados y apuestas. Las peticiones salen de las 250 del plan gratuito (el tope del programa es 240; ver «Presupuesto de peticiones» en el README). La clave de OddsPapi va en el secreto `ODDSPAPI_KEY` del repositorio.

### Rutina (una o dos horas antes de cada partido)

1. Abre la página: salen, por días y horas, las apuestas que propone la app en el alcance del informe (unas 36 h), las **recomendadas** (las que cumplen la regla de su deporte) y las **de prueba** (con el mínimo), cada una dicha en palabras («Gana X», «Más de 215,5 puntos») con lo que tiene que pasar para cobrar, su importe y su cuota mínima. Si no hay ninguna, ese día no se apuesta.
2. Para cada recomendada (en la NBA, siempre el **Ganador del partido**; en el fútbol, el 1 o el 2) y cada apuesta **de prueba** (con 0,10 €):
   - abre el partido en bet365;
   - si la cuota es **igual o mayor que la mínima** que indica la página, apuesta el importe indicado como **sencilla**: nada de combinadas, *Crear apuesta* ni *cash out*;
   - si la cuota ha bajado, no apuestes: la ventaja suele desaparecer justo así;
   - si ha subido mucho, desconfía: suele ser una noticia que Betfair ya ha descontado;
   - si quieres cuotas más recientes, pulsa «Actualizar» en la página: lanza una ejecución completa (gasta de 2 a 5 peticiones de las 240 del mes);
   - en el fútbol, apuesta solo si el partido muestra «Pago anticipado». Compara con la cuota mínima: sus cuotas son las de la última consulta, poco antes del inicio.
3. Cuenta por el chat lo que apuestes (qué, a qué cuota y cuánto) y, cuando acabe, si ganaste o perdiste: entra en el estudio. La página no guarda nada tuyo.
4. No hagas nada más. Las apuestas de la app (su banca de 100 €, en `senales.json`) se apuntan, se liquidan (incluida la oferta +20) y miden su CLV solas en la nube. El balance está al final de la página, plegado: «Si sigues la app».

### Control del riesgo

- **Stake:** medio Kelly sobre tu banca: la página lo da en euros con una banca de 100 €; con otra banca, en proporción. Con 10 € suele quedar entre 0,10 y 0,50 € por apuesta.
- **Parar y revisar** si tu banca cae a la mitad, o si tras 50 apuestas el CLV de las recomendadas es negativo (registro de señales y banca de la app, en `senales.json`). Hasta diciembre de 2026 la página lo calculaba sola con el registro de apuestas del navegador; ahora se mira con esos dos resúmenes y lo que cuentas por el chat.
- **Señales de alarma:** una caída del 30 % desde el máximo, un CLV por debajo de −2 % tras 30 apuestas o un beneficio real muy por debajo del esperado.

### Qué esperar

- **Validación:** unas 50 apuestas, es decir, 2–4 meses.
- **Volumen:** de 0 a 2 recomendadas de la NBA al día y unas 4 o más de fútbol a la semana (sobre todo en fin de semana). Las de prueba, como mucho 4 al día en la NBA (el Ganador de 1 a 3 %: 1 de cada 11 partidos, unas 4 por semana) y 6 en el fútbol (unas 10 a la semana, casi todas en fin de semana). El registro de señales apunta muchas más (todas las líneas con señal), así que el resumen por tipo de señal tendrá muestra mucho antes que tus apuestas.
- **Beneficio esperado:** si la ventaja es la que calcula la app, con la banca de 100 € de la página son unos +1,4 € al mes de media, con meses de −13 € a +15 € (ver «Salir del modo prueba»). Con 10 € es una **prueba del método**, no una fuente de ingresos.
- **Si tras 50 apuestas el CLV es positivo:**
  - se puede plantear subir la banca;
  - el stake crece con ella, porque Kelly es proporcional a la banca.
- **Señal de alarma: bet365 limita tu stake máximo.** Si pasa, se acaba la estrategia en esa cuenta.

### Fuera del plan, salvo que la evidencia cambie

- Props, cuartos y puntos de un equipo (sin precio de Betfair; la app ya no los valora). El modelo propio que los valoraba se quitó el 13/12/2026.
- Hándicap y puntos totales con importe de Kelly: por ahora la línea principal solo como prueba con el mínimo, hasta que el registro de señales diga que funciona. Las líneas alternativas, ni de prueba: en el registro pierden frente al cierre (CLV −2,5 % en 43 señales, 14/12/2026); se siguen apuntando.
- Referencias de Kalshi y Polymarket, y apuestas combinadas.
- Seguir los movimientos de bet365.
- Recuperar pérdidas subiendo el stake.
