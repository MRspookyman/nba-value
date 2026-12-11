# Estudio de estrategias y plan de apuestas (diciembre 2026)

**Condiciones de partida**

| | |
|---|---|
| Banca | 10 € |
| Casa donde se apuesta | solo bet365.es |
| Disponibilidad | puedes apostar a cualquier hora |
| Riesgo aceptado | alto: perder media banca |
| Datos | 208 partidos NBA (8 nov – 8 dic 2026) con el historial de cuotas de bet365 y Betfair de OddsPapi, y 2.547 partidos con jugada a jugada de ESPN |

## 1. Qué funciona y qué no

### Pruebas propias

**Ventaja medida con el CLV.** Se mide como $EV = p_{cierre}\cdot cuota - 1$, donde $p_{cierre}$ es la probabilidad sin margen del cierre de bet365. Los intervalos de confianza son bootstrap por partido.

| Estrategia | Resultado | Veredicto |
|---|---|---|
| Modelo propio contra bet365 | CLV de −2,5 % a −9,5 % en todos los umbrales | ✗ |
| Kalshi/Polymarket "confirmados" | Sin histórico para probarlo. La regla elige justo los casos en que su ruido cae a tu favor | ✗ (no validado) |
| Seguir el movimiento de bet365 (*steam*) | El movimiento no continúa hasta el cierre: CLV de −4 % a −13 % | ✗ |
| Incoherencias en la escalera de líneas alternativas de bet365 | Las escaleras son coherentes: CLV de −0,4 % a −8 % | ✗ |
| Señal de Betfair en el ganador, apostando al hándicap del mismo lado | El hándicap de bet365 no va retrasado: CLV de −5 % a −7 % | ✗ |
| **Betfair ve valor en el ganador de bet365, sin modelo** | Ver la tabla siguiente | ✓ (muestra pequeña) |
| **Oferta "+20 puntos" de bet365 en el ganador** | De +0,8 a +1,7 puntos de probabilidad de cobro | ✓ (complemento) |

**Regla de Betfair según la hora de decisión.** Se apuesta en bet365 cuando la probabilidad sin margen de Betfair × la cuota de bet365 es mayor que 1, y Betfair y bet365 no discrepan más de 12 puntos.

| Horas antes del inicio | n | CLV medio | IC 95 % | ROI real |
|---|---|---|---|---|
| 24 | 0 | – | – | – |
| 12 | 7 | +10,2 % | [+3,3 %, +19,0 %] | +90 % |
| 7 | 6 | +12,8 % | [+5,1 %, +20,4 %] | +22 % |
| 4 | 13 | +6,6 % | [−0,2 %, +15,4 %] | +48 % |
| 2 | 9 | +9,3 % | [+0,6 %, +21,2 %] | +38 % |
| 1 | 15 | +9,5 % | [+3,5 %, +17,3 %] | +65 % |
| 0,5 | 19 | +8,9 % | [+3,7 %, +15,1 %] | +71 % |

- **Peso del modelo:** con un 10 % de modelo en la mezcla, la ventaja desaparece (7 h antes: +0,4 % con n = 19). Por eso `MODEL_WEIGHT=0`.
- **Cómo nace la ventaja:** en las 19 apuestas de la tabla (media hora antes), Betfair se movió +4,7 puntos entre las 2 h y la media hora previas, y bet365 no se movió. Al cierre, bet365 se movió +5,1 puntos. Es la ventaja clásica de una cuota que se ha quedado atrás ([Kaunitz et al. 2017](https://arxiv.org/abs/1710.02824)).

**Advertencias sobre estos datos:**

- **El historial de bet365 tiene huecos.** Media hora antes del inicio, el último precio guardado del ganador tiene una antigüedad mediana de unas 2 h, y en 7 de las 19 señales supera las 3 h. Parte de la ventaja puede ser un artefacto: bet365 ya había movido la cuota, pero OddsPapi no lo guardó. En las 7 señales con datos de menos de 30 minutos, el CLV sigue siendo positivo, alrededor de +6 %.
- **Consecuencia práctica:** antes de apostar, comprueba en bet365 que la cuota sigue igual o mejor. Si ha bajado, no apuestes.
- **La muestra es pequeña:** 6–19 apuestas por fila. La ventaja real puede ser bastante menor.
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

Ninguno entra en el plan. La página los enseña en la ficha de cada partido como contexto, no como señal.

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
| **Ganadoras** | Ganador del partido, Betfair ve ≥ `MIN_EV` (la regla validada) | Medio Kelly | Validación de 50 apuestas en *Mis apuestas* y registro de señales |
| **Para explorar** | Ganador con un 1 % a `MIN_EV`; línea principal o alternativas de hándicap y puntos con ≥ `MIN_EV`; mismos filtros de seguridad | El mínimo (0,10 €), como mucho 4 al día | *Mis apuestas*, aparte («Para explorar», por tipo) y registro de señales |
| **Registro de señales** | Todas las señales anteriores, se apuesten o no | Nada | CLV al cierre por tipo y tramo de ventaja: tabla «Qué funciona» |

- **Por qué el CLV y no el beneficio:** con cuotas de 2 a 4 y un 5 % de ventaja, el beneficio necesita más de mil apuestas para separar la suerte de la ventaja; el CLV, unas 50. El 10/12 se acertaron 6 de 8 apuestas cuando lo esperado era 3,5: ese día no dice nada del método.
- **Cuándo un tipo pasa a ganadora:** con 50 partidos o más y todo el intervalo del 95 % del CLV por encima de 0. Con 20 o más y todo el intervalo por debajo, se deja. Las líneas de un mismo partido cuentan como una, porque ganan o pierden juntas.
- **Por qué con el mínimo:** el importe de prueba no sigue a Kelly, porque la ventaja no está probada; 0,10 € es el precio de medir. Cuatro pruebas al día son 0,40 € en juego, el 5 % de una banca de 8–10 €. Las pruebas no cuentan en la validación de las ganadoras ni les quitan sitio en el tope de exposición.
- **El 10/12 con estas reglas** (cuotas de las 17:30): ganadora Chicago @3,65 (ganó 106–101). Pruebas: CLE–MIA Menos de 232,5 @2,23 (ganada, 228), MIN–SAC Menos de 206,5 @3,35 (perdida, 215) y Sacramento @4,25 con +1,0 % (ganada, 109–106). Es un solo día: sirve para ver qué propondría, no para medirlo.
- **Fútbol:** es la ampliación con más fundamento. Franck, Verbeek y Nüesch (2010) midieron justo esta regla (Betfair frente a las casas) en fútbol europeo, y allí Betfair mueve mucho más dinero que en la NBA. Antes de proponerlo hace falta un backtest con cuotas históricas, revisar cuántas peticiones de OddsPapi cuesta (Betfair admite 1–3 competiciones por petición) y la liquidación (1X2, con empate).

## 2. Plan

### Configuración (en `.github/workflows/daily.yml`)

| Clave | Valor | Motivo |
|---|---|---|
| `REF_BOOKMAKER` | `betfair-ex` | Única referencia con CLV positivo; 2 peticiones por informe |
| `MODEL_WEIGHT` | `0` | El modelo diluye la señal |
| `MIN_EV` | `0.03` | Margen frente al ruido de la muestra |
| `MAX_ODDS` | `5` | La oferta +20 vale más en cuotas de 3,5 a 5 |
| `KELLY_FRACTION` | `0.5` | Riesgo alto pero acotado (antes era `1.0`) |
| `MIN_STAKE` | `0.10` | Mínimo de bet365.es |
| `EARLY_PAYOUT_UNTIL` | `2026-12-31` | Te aparece la oferta; si bet365 la renueva, cambia la fecha; si desaparece, déjalo vacío |

Todo se ejecuta en GitHub Actions hacia las 18:17 y las 23:17 (hora de Madrid en invierno), sin tu PC. Gasta unas 125 peticiones al mes de las 250 del plan gratuito. La clave de OddsPapi va en el secreto `ODDSPAPI_KEY` del repositorio.

### Rutina (hacia las 18:17 y las 23:17)

1. Abre la página (pestaña *Hoy*).
   - Arriba salen las **ganadoras**: las que cumplen la regla. Si no hay ninguna, ese día no se apuesta. Será lo más habitual.
   - Debajo están todas las cuotas de cada partido, con su veredicto y su análisis, y la ficha del partido.
2. Para cada ganadora (siempre el **Ganador del partido**, con respaldo de Betfair) y cada apuesta **para explorar** (con 0,10 €):
   - abre el partido en bet365;
   - si la cuota es **igual o mayor que la mínima** que indica la página, apuesta el importe indicado como **sencilla**: nada de combinadas, *Crear apuesta* ni *cash out*;
   - si la cuota ha bajado, no apuestes: la ventaja suele desaparecer justo así;
   - si ha subido mucho, desconfía: suele ser una noticia que Betfair ya ha descontado;
   - si la página avisa de que las cuotas tienen más de 3 h, lanza antes una ejecución nueva con el enlace del aviso (gasta 2 peticiones de las 240 del mes).
3. Pulsa **Ya la he apostado** en la página y pon la cuota real. Se guarda en tu navegador; exporta una copia de vez en cuando desde *Mis apuestas*. Las pruebas se guardan aparte y no cuentan en la validación de las ganadoras.
4. No hagas nada más. La liquidación (incluida la oferta +20), el CLV y las pausas se calculan en la página con los resultados que publica la nube.

### Control del riesgo (automático)

- **Stake:** medio Kelly sobre la banca actual. Con 10 € suele quedar entre 0,10 y 0,50 € por apuesta.
- **Pausa** si la banca cae a 5 €, o si tras 50 apuestas el CLV medio es negativo.
- **Avisos** con una caída del 30 % desde el máximo, con un CLV por debajo de −2 % tras 30 apuestas, o si el beneficio real va muy por debajo del esperado.

### Qué esperar

- **Validación:** unas 50 apuestas, es decir, 2–4 meses.
- **Volumen:** de 0 a 2 ganadoras al día y de 0 a 4 pruebas. El registro de señales apunta muchas más (todas las líneas con señal), así que la tabla «Qué funciona» tendrá muestra mucho antes que tus apuestas.
- **Beneficio esperado:** de céntimos a pocos euros, por ejemplo 15 apuestas al mes × 0,30 € × un 5 % de ventaja ≈ +0,25 € al mes. Con 10 € esto es una **prueba del método**, no una fuente de ingresos.
- **Si tras 50 apuestas el CLV es positivo:**
  - se puede plantear subir la banca;
  - el stake crece con ella, porque Kelly es proporcional a la banca.
- **Señal de alarma: bet365 limita tu stake máximo.** Si pasa, se acaba la estrategia en esa cuenta.

### Fuera del plan, salvo que la evidencia cambie

- Apuestas del modelo propio, props, cuartos y puntos de un equipo.
- Hándicap, puntos totales y líneas alternativas con importe de Kelly: por ahora solo como prueba con el mínimo, hasta que el registro de señales diga que funcionan.
- Referencias de Kalshi y Polymarket, y apuestas combinadas.
- Seguir los movimientos de bet365.
- Recuperar pérdidas subiendo el stake.
