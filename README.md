# nbavalue: apuestas con valor en la NBA (bet365 frente a modelo y mercado sharp)

Todo funciona con recursos gratuitos:

| Dato | Fuente | Coste |
|---|---|---|
| Game logs de equipos y jugadores, y calendario | stats.nba.com vía `nba_api` | Gratis, sin clave (se cachea 6 h) |
| Cuotas de bet365 y de la referencia (Betfair Exchange, Kalshi o Polymarket) | [OddsPapi](https://oddspapi.io) plan Free | 250 peticiones/mes, solo pre-partido |

## Puesta en marcha

```bash
pip install -r requirements.txt
copy .env.example .env      # pon tu ODDSPAPI_KEY (registro gratis en https://oddspapi.io/us/sign-up)
python -m nbavalue account  # casas y props que incluye tu plan (no gasta peticiones)
python -m nbavalue report   # informe de apuestas con valor; se abre en el navegador
```

Cada `report` genera `reports/value_AAAAMMDD_HHMM.html`, una página que funciona sin servidor:

- Filtros en vivo: EV mínimo, cuota máxima, origen de la probabilidad y buscador por equipo, jugador o mercado.
- Dos vistas: agrupado por partido o ranking global por EV.
- Para cada selección, una barra muestra la cuota justa (punto blanco) frente a la de la casa (punto naranja).
- `python -m nbavalue show` vuelve a abrir el último informe sin gastar peticiones; `--no-open` evita que se abra solo.
- Se guarda también un CSV con las mismas filas, útil para Excel.

Otros comandos (no usan OddsPapi):

- `python -m nbavalue predict --hours 48`: marcador, spread, total y probabilidad de victoria del modelo.
- `python -m nbavalue ratings`: ratings ofensivo, defensivo y neto, y ritmo, ajustados por rival.
- `python -m nbavalue backtest-cuotas`: compara modelo, bet365 y Betfair con las cuotas históricas reales de OddsPapi y mide el EV al cierre de cada regla (ver "Backtest con cuotas reales").

Opciones de `report`:

- `--min-ev 0.05`: EV mínimo para mostrar una selección.
- `--all`: muestra todas las selecciones, también las que no tienen valor.
- `--source modelo+ref`: filtra por el origen de la probabilidad (`modelo+ref`, `modelo+casa`, `modelo` o `ref`).
- `--no-ref`: no pide la referencia y ahorra una petición.
- `--refresh-odds`: ignora la caché de cuotas.

## Ejecución diaria y página en el móvil

`python -m nbavalue daily` hace en una sola ejecución lo que harías a mano cada día:
1. liquida las apuestas terminadas;
2. descarga estadísticas, lesiones y cuotas, y genera el informe con el plan del día;
3. trae los cambios de GitHub (`git pull`), copia `index.html` (informe) y `apuestas.html` (panel) a `docs/` y los sube.

La página muestra arriba la banca y la fase, el plan del día como tarjetas con una barra de probabilidad (estimada frente a la que paga la casa), una tarjeta por partido con el marcador previsto, la probabilidad de victoria, las bajas y una comparativa visual de los dos equipos, y debajo todas las selecciones con filtros.

GitHub Pages publica `docs/` en **https://mrspookyman.github.io/nba-value/**, para verlo desde el móvil.

Para programarlo todos los días a las 18:00 (una vez):

```powershell
powershell -ExecutionPolicy Bypass -File scripts\install_task.ps1 -Time 18:00
```

- **PC apagado a esa hora:** la tarea se lanza en cuanto se encienda.
- **Registro:** la salida se guarda en `data\daily.log`.
- **Coste:** cada ejecución gasta unas 4 peticiones de OddsPapi, unas 120 al mes.
- **Privacidad:** la página es pública para quien tenga el enlace. `.env` (la clave) y `data/` (tu base de datos) no se suben nunca.

## Registro de apuestas

Cada selección del informe tiene un **ID** de 6 caracteres. Aparece en la columna `id` de la consola y en el botón "Guardar apuesta" de la página, que copia el comando.

```bash
python -m nbavalue bet add c8e586 --stake 2              # guarda la apuesta a la cuota del informe
python -m nbavalue bet add c8e586 --stake 2 --odds 6.50  # ...o a la cuota que te dieron realmente
python -m nbavalue bets                                   # liquida las terminadas y abre el panel
python -m nbavalue bet settle 7 ganada                    # liquidar a mano (ganada|perdida|devuelta)
python -m nbavalue bet remove 7                           # borrar
```

- **Liquidación automática** 3 horas después del inicio, con los resultados oficiales de stats.nba.com:
  - marcador final y por cuartos;
  - prórroga incluida o no, según el mercado;
  - push en líneas enteras;
  - prop de un jugador que no juega: devuelta, como hace bet365;
  - los mercados que no se saben liquidar (p. ej. primera canasta) se marcan para hacerlo a mano.
- **CLV**: compara tu cuota con la de cierre de la casa (último precio antes del inicio). Se obtiene gratis de `/v4/historical-odds`, sin gastar peticiones.
- **Panel** `reports/apuestas.html`:
  - indicadores: beneficio, ROI, acierto, beneficio esperado (suma de EV × stake) y CLV medio;
  - gráfica del beneficio acumulado real frente al esperado;
  - desglose por origen de la probabilidad y por tipo de mercado;
  - listado con el resultado de cada apuesta.
- Las apuestas se guardan en `data/nbavalue.sqlite`, tabla `bets`.

## Sistema a largo plazo (banca inicial 10 €)

### 1. Nota de cada selección: por qué es buena y por qué no
Cada cuota recibe una puntuación de 0 a 100 y una nota. En la página, "Por qué nota…" lista los motivos ✓ a favor y ✗ en contra.

| Criterio | Puntos |
|---|---|
| EV (hasta un +10 %) | hasta +25 |
| Origen: modelo + mercado sharp / solo sharp | +30 / +20 |
| Referencia Kalshi/Polymarket contrastada con bet365 (en vez de Betfair) | +20 / +12 |
| Referencia Kalshi/Polymarket sin poder contrastar | +8 y como mucho nota B |
| La referencia **por sí sola** ya ve valor (EV con su probabilidad sin margen > 0) | +15 |
| Modelo y mercado discrepan más de 12 puntos de probabilidad | −20 |
| Cuota entre 1,5 y 3,5 / por encima de 3,5 | +10 / −10 |
| Probabilidad ≥ 45 % / < 20 % | +5 / −5 |
| Aviso de lesión (jugador o titular en duda) | −15 |
| Prop de jugador o mercado de cuarto/mitad | −5 |

- **Nota:** A ≥ 60, B ≥ 40, C ≥ 20.
- **Como mucho C** (se ve en el informe, nunca entra en el plan):
  - origen `modelo+casa`: no hay mercado sharp y el valor sale solo de que el modelo discrepa de bet365;
  - la referencia no ve valor y lo pone solo el modelo.

  Los dos backtests coinciden en que esas apuestas pierden: el modelo acierta menos que el mercado.
- **Descartada (X)** si se cumple cualquiera de estas condiciones:
  - EV menor que `MIN_EV`;
  - solo modelo, sin precio de mercado;
  - cuota fuera de 1,30–`MAX_ODDS`;
  - discrepancia modelo/mercado mayor de 18 puntos.

### 2. Plan del día
De las selecciones permitidas por la fase actual, `report` elige las mejores (nota, puntuación y EV) con estas reglas:
- **Sin correlación:** una sola apuesta por familia en cada partido (lado: ganador o hándicap; puntos: totales; o el mismo jugador) y como mucho 2 por partido.
- **Límite diario:** como mucho `MAX_PICKS_DAY` apuestas.
- **Stake:** Kelly sobre la **banca actual**, que es `INITIAL_BANKROLL` más el beneficio de las apuestas liquidadas.
- **Mínimo de la casa:** se descartan las apuestas cuyo stake Kelly no llega a `MIN_STAKE`.
- **Tope de exposición:** si el total de las apuestas abiertas supera `MAX_EXPOSURE` × banca, todos los stakes se escalan a la baja.

El plan sale arriba en la consola y en la página. El botón "Guardar apuesta" copia el comando con el stake del plan, y `bet add <id>` sin `--stake` también usa ese stake.

### 3. Fases y revisiones (sin reducciones automáticas)
1. **Validación** (las primeras `VALIDATION_BETS` = 50 apuestas liquidadas): notas A y B. La B ya exige que la referencia vea valor por sí sola, así que entra en la validación para medir su CLV desde el principio.
2. **Crecimiento**: siguen A y B si el CLV medio no es negativo; si es negativo (**consolidación**), solo A.
3. **Revisiones** (avisos ⚑, nunca cambian los stakes):
   - caída del 30 % desde el máximo de la banca;
   - resumen cada 50 apuestas;
   - CLV por debajo de −2 % después de 30 apuestas;
   - beneficio real muy por debajo del esperado.

El panel `bets` desglosa ROI y CLV **por nota**. Si las A no rinden mejor que las B, hay que recalibrar los pesos de la puntuación.

> **Kelly fraccionado (`KELLY_FRACTION=0.25`):** el Kelly completo solo es óptimo si las probabilidades son exactas. Con probabilidades estimadas sobreapuesta siempre ([Baker y McHale, 2013](https://doi.org/10.1287/deca.2013.0271)): con una banca de 10 € proponía el 10–20 % en una sola apuesta y caídas del 50 % o más. Su factor de encogimiento $k = s^2 / (s^2 + ((b+1)/b)^2\sigma^2)$, con una ventaja típica $s \approx 4\%$ a cuota 2 y un error de probabilidad $\sigma \approx 3$ puntos, da $k \approx 0{,}3$. Con stakes tan pequeños, muchas apuestas no llegan a `MIN_STAKE` y se quedan fuera del plan: es lo esperado con 10 €.


## Presupuesto de peticiones

`report` usa `/v4/odds-by-tournaments`, que devuelve **todos los partidos NBA con todos sus mercados en una sola petición por casa**:

- Cada ejecución gasta unas **4 peticiones**: bet365 y las 3 referencias. Con `--no-ref` se queda en 1.
- El catálogo de mercados y el de equipos se cachean (7 y 30 días).
- Repetir el informe en menos de `ODDS_CACHE_MINUTES` minutos no gasta nada.
- Con 240 peticiones al mes puedes lanzarlo unas 3 o 4 veces al día.
- `MONTHLY_REQUEST_BUDGET` corta las llamadas antes de llegar al límite. El consumo real se lee de `/v4/account`, que es gratuito.

## Cómo se calcula el valor

1. **Modelo de equipos** (`team_model.py`):
   - Regresión ridge ponderada por recencia (semivida de 45 días) sobre puntos por 100 posesiones.
   - Variables: ataque, defensa rival, ventaja de campo y back-to-back de cada equipo; el ritmo se modela aparte.
   - La dispersión (sd por equipo y correlación entre marcadores) sale de los residuos **leave-one-out** (residuo / (1 − influencia del partido)) y se mezcla con valores NBA típicos. Los residuos dentro de la muestra subestiman el error de un partido nuevo y hacían el modelo sobreconfiado. En validación walk-forward (188 partidos de 2026-27), la sd del margen pasó de 13,35 a 14,0, frente a un error real de 13,6, y la del total de 17,9 a 18,8, frente a 19,1.
   - Periodos: mitades y cuartos escalan media y sd por la fracción de minutos. "Incl. overtime" suma la prórroga esperada.
   - Líneas enteras tienen push; el stake se devuelve.
2. **Lesiones** (`injuries.py`): parte de ESPN (gratis, sin clave, caché de 30 min), revisado en cada `report` y `predict`.
   - Impacto de cada baja ≈ 0,2 · (Game Score por 36 min − 8) · minutos/36, con sus últimos 10 partidos. Una estrella vale unos 3–4 puntos de margen y un rotacional unos 0–0,5 (calibrado con el banco de pruebas).
   - Se pondera por la probabilidad de no jugar: Out o suspensión 100 %, Doubtful 75 %, Day-To-Day o Questionable 50 %.
   - La mitad del impacto baja la anotación propia y la otra mitad sube la del rival: mueve el margen, no el total.
   - Además, el margen se mezcla al 50 % con el modelo de alineaciones (ver «Banco de pruebas»).
   - Solo cuentan los jugadores que venían jugando (2 de los últimos 4 partidos del equipo). Las bajas largas ya están en las medias y no se descuentan dos veces.
   - Las props de un jugador Out se descartan. Las de un jugador en duda y los mercados de un partido con un titular en duda llevan un aviso ⚠.
3. **Modelo de jugadores** (`player_model.py`):
   - Últimos 30 partidos ponderados (semivida de 10 partidos), con binomial negativa ajustada a media y varianza.
   - La media se multiplica por lo que **concede la defensa rival** en esa estadística respecto a la media de la liga (`matchup.py`), encogido hacia 1 con 15 partidos de prior.
   - Cubre puntos, rebotes, asistencias, triples, robos, tapones, pérdidas, combinados (PRA, P+R, P+A, A+R, R+T), escalas "20+" y doble/triple-doble.
   - Cada prop muestra la media del jugador, la de sus últimos 5 partidos, sus minutos y lo que concede el rival (con su puesto en la liga).
4. **Referencia**: las casas de `REF_BOOKMAKER` (por defecto Betfair Exchange, Kalshi y Polymarket). Para cada selección se usa la primera que tenga un precio fiable. Sus cuotas sin margen (método multiplicativo) son la probabilidad de mercado, que ya incluye lesiones y alineaciones que el modelo no ve. Se descartan los mercados cuya suma de probabilidades supera 1,06: en las bolsas son órdenes de relleno (1.01 en ambos lados) sin liquidez.

   - Pinnacle no cotiza la NBA en OddsPapi.
   - **Kalshi y Polymarket** tienen poca liquidez: un precio suelto puede ser ruido. Solo se usan si su probabilidad coincide (±3 puntos) con la de bet365 sin margen en esa misma línea; si se aleja, se ignoran y la selección pasa a `modelo+casa`. Si no hay precio de bet365 con el que compararlo, la selección no puede ser nota A. Betfair Exchange va siempre primero.
   - Las referencias solo cubren ganador, hándicaps y totales.
   - En props y mercados por cuarto se usan las cuotas de la propia bet365 sin margen para moderar al modelo (`fuente = modelo+casa`). Así un modelo desviado no genera EVs absurdos.
   - Las escaleras "4+" se valoran con el Over 3.5 equivalente.
5. **Probabilidad final**: `p = MODEL_WEIGHT·p_modelo + (1−MODEL_WEIGHT)·p_ref` cuando existen las dos (`MODEL_WEIGHT=0.1`, en el rango óptimo de los dos backtests). Si solo hay una, se usa esa; la columna `fuente` indica cuál.
6. **Valor**:
   - EV: $EV = p·cuota + p_{push} − 1$.
   - Stake: Kelly fraccionado (`KELLY_FRACTION`, por defecto 0,25) sobre la banca actual, corregido para el push.

Los mercados que el modelo no sabe valorar (primera canasta, props por cuarto, periodos desconocidos) se analizan solo frente a la referencia, si esta los ofrece. Cada informe se guarda completo en `reports/value_*.csv`; la página solo incluye las selecciones no descartadas y las 150 descartadas con más EV, para que cargue rápido en el móvil.

En la página, cada partido tiene una **ficha del partido** desplegable con:

- la predicción del modelo con y sin lesiones;
- balance total y de los últimos 10 partidos;
- puntos a favor y en contra (temporada y últimos 10) con su puesto en la liga;
- ataque, defensa y ritmo ajustados por rival;
- rebotes, asistencias y triples que concede;
- back-to-back;
- la lista de bajas con su estado, el impacto estimado y la nota de ESPN.

## Limitaciones conocidas

- **Props de jugadores**: OddsPapi solo los devuelve si tu plan los incluye (`account` lo indica).
- **Lesiones**: el impacto es una estimación de la producción en caja, no un on/off real. No sube los minutos ni el uso de los compañeros que sustituyen al lesionado. ESPN puede ir con retraso respecto al parte oficial de la NBA: revisa los avisos ⚠ cerca del inicio.
- **Convención del hándicap**: se asume que el hándicap del catálogo aplica al participante 1. Se comprueba automáticamente contra el favorito del moneyline y se corrige el signo si está invertido (avisa con `[aviso]`).
- **bet365 limita cuentas ganadoras.** Ningún modelo es rentable sin validarlo: guarda los CSV y compara tus cuotas con las de cierre (CLV) antes de apostar dinero real.

## Backtest del modelo

```bash
python -m nbavalue backtest --season 2025-26
```

Ajusta el modelo de equipos día a día solo con los partidos anteriores y compara sus predicciones con los
resultados y con las líneas de cierre de ESPN (gratis, sin clave). Mide:

- sesgo y error del total y del margen, del modelo y de la línea, también por mes;
- **peso óptimo del modelo**: cuánto mejora la línea al moverla hacia el modelo. Es comparable a `MODEL_WEIGHT`;
  si su intervalo incluye 0, no hay prueba de que el modelo aporte algo al mercado;
- ROI simulado a −110 y log-loss del ganador (modelo, mercado y mezcla).

El modelo va sin ajuste por lesiones (no hay partes históricos), así que es una cota pesimista.
También se lanza en GitHub Actions (pestaña *Actions* → *backtest* → *Run workflow*): el resumen sale en la
página de la ejecución y el detalle por partido se descarga como artefacto. Desde GitHub no se puede ejecutar el
informe diario porque stats.nba.com no responde a los servidores en la nube.

## Backtest con cuotas reales

`python -m nbavalue backtest-cuotas` descarga gratis (`/v4/historical-odds`, sin gastar cuota) el historial de bet365 y Betfair de cada partido terminado. Solo `/v4/fixtures` gasta 1 petición. El historial se guarda en `data/historical/` y cada ejecución solo descarga los partidos nuevos, a unos 11 s por partido.

A diferencia de `backtest`, que usa las líneas de cierre de ESPN, este compara con los precios reales de bet365 a la hora del informe (`--decision-hours`, por defecto 7 h antes del inicio). Mide dos cosas:

- **Precisión** (log loss, menor es mejor) de bet365 sin margen, Betfair, el modelo y sus mezclas.
- **EV al cierre** de cada regla de apuesta: $EV = p_{cierre}\cdot cuota - 1$, es decir, el CLV. Predice el beneficio real con mucho menos ruido que el propio beneficio: en 98.000 partidos de fútbol, el beneficio sube uno a uno con el CLV ([Sackfield, 2026](http://open-familyoffice.com/research/closing-line-value/index.html)).

Resultado con 183 partidos (8 nov – 8 dic 2026), línea principal de cada partido (modelo de equipos sin lesiones):

| Mercado | n | bet365 | Betfair | Modelo | Mezcla w=0,1 | Mezcla w=0,35 (antes) |
|---|---|---|---|---|---|---|
| Ganador | 304 | 0,6127 | **0,6096** | 0,6282 | 0,6125 | 0,6137 |
| Hándicap | 164 | **0,6922** | – | 0,7325 | 0,6944 | 0,7016 |
| Total | 338 | **0,6931** | – | 0,7171 | 0,6939 | 0,6974 |

- **Modelo frente a mercado:** el modelo es peor que bet365 sin margen en los tres mercados. En totales y hándicaps la diferencia es significativa (intervalo bootstrap del 95 % por encima de 0).
- **Peso del modelo:** subir su peso empeora la mezcla; el óptimo está entre 0 y 0,1, como en `backtest`. Por eso `MODEL_WEIGHT` pasa de 0,35 a 0,1.
- **Referencia:** Betfair es más preciso que bet365 en el mismo instante, con una diferencia pequeña pero significativa.
- **Apostar con el modelo contra bet365:** todas las reglas pierden al cierre, entre un −2,5 % y un −9,5 %. En totales y hándicaps lo hacen peor que apostar al azar (−6,7 % y −6,9 %). Por eso `modelo+casa` no pasa de C.
- **Apostar cuando Betfair ve valor en bet365** (peso del modelo 0–0,1): es la única regla con EV al cierre positivo, de +0,4 % a +13 %. Es lo que exige ahora la nota A/B, aunque con solo 6–19 apuestas la muestra es todavía pequeña.

Qué dice la literatura y cómo se aplica:

| Hallazgo | Fuente | Aplicación |
|---|---|---|
| El cierre de un mercado sharp es la mejor estimación de la probabilidad, y ganarle predice el beneficio. | [Pinnacle](https://www.pinnacle.com/betting-resources/en/betting-strategy/using-the-closing-line-to-test-your-skill-in-betting/7e6jwjm5ykejuwkq); [Sackfield 2026](http://open-familyoffice.com/research/closing-line-value/index.html) | El CLV es el indicador de las fases y del backtest. |
| Las casas blandas se pueden batir con las probabilidades del consenso del mercado, sin modelo propio, pero limitan las cuentas ganadoras. | [Kaunitz et al. 2017](https://arxiv.org/abs/1710.02824) | El valor lo tiene que ver la referencia (+15 y requisito para A/B). |
| En la NBA, la línea de apertura falla cuando falta un jugador importante; al cierre el sesgo ha desaparecido. | [Player absence and betting lines in the NBA](https://www.sciencedirect.com/science/article/pii/S1544612315000227) | Un modelo sin las alineaciones del día no gana al cierre. Los avisos de lesión restan 15. |
| Para apostar importa más la calibración que el acierto: con un modelo NBA, elegir por calibración dio +34,7 % de ROI frente a −35,2 %. | [Walsh y Joshi 2024](https://www.sciencedirect.com/science/article/pii/S266682702400015X) | La dispersión del modelo se calcula con residuos leave-one-out. |
| Kalshi muestra sesgo favorito-longshot: los contratos baratos ganan menos de lo que cuestan. | [Bürgi, Deng y Whelan 2025](https://cepr.org/voxeu/columns/economics-kalshi-prediction-market) | Las cuotas por encima de 3,5 restan 10 y `MAX_ODDS` baja a 4. |
| Quitar el margen de bet365 en el ganador NBA: el método multiplicativo es el más preciso. | [vigged, 725.000 resultados](https://vigged.com/learn/de-vig-methods) | Se mantiene el método multiplicativo. |
| Con probabilidades estimadas, el Kelly completo sobreapuesta; medio Kelly o menos rinde más. | [Baker y McHale 2013](https://doi.org/10.1287/deca.2013.0271) | `KELLY_FRACTION` pasa a 0,25. |

## Banco de pruebas y mejoras del modelo

`historico/` guarda seis temporadas de ESPN (2021-22 a 2026-27): resultados, caja de cada jugador y, en
2021-22, 2022-23, 2025-26 y 2026-27, las líneas de cierre. Se actualiza con el workflow *historico*.
`python -m nbavalue.research historico` recorre cada temporada día a día como si fuera real (el modelo solo ve
los partidos anteriores). Las variantes se eligen con 2021-22 a 2024-25 y se comprueban con 2025-26 y 2026-27.

| Variante probada (2021-22 a 2024-25) | Error del margen | Conclusión |
|---|---|---|
| Modelo anterior | 10,91 | referencia |
| Prior de la temporada anterior | 10,91–11,02 | no ayuda |
| Semivida 25 o 70 días / ridge 4 o 20 | 10,88–11,08 | sin mejora clara |
| Menos peso a las palizas | 11,01 | empeora |
| Ajuste por bajas con Game Score (0,3 / 0,2) | 10,81 / 10,79 | ayuda; 0,2 mejor que 0,3 |
| Modelo de alineaciones (valor de cada jugador por minutos) | 10,74 | ayuda más |
| **50 % alineaciones + 50 % equipos con bajas** | **10,68** | **el elegido** |

Comprobación en temporadas que no se usaron para elegir (2025-26 y 2026-27, 1.373 partidos): error del margen
**11,45 → 11,05** (línea de cierre: 10,97) y log-loss del ganador 0,604 → 0,587. Las bajas se simulan con quién
jugó de verdad (parte «perfecto»), así que en producción la mejora será algo menor.

Lo que **no** cambia: el modelo sigue sin batir al mercado. Mezclado con la probabilidad del mercado, cualquier
peso del modelo empeora el log-loss (0,5778 solo mercado; 0,5797 con 0,35), y el ROI simulado contra el hándicap
pasa de −6,8 % a −3,2 %, todavía negativo. Los totales no mejoran con ninguna variante. Por eso `MODEL_WEIGHT`
debería ser 0–0,1 en mercados de equipo.

En producción (`nbavalue/lineup.py`): el modelo de alineaciones usa la temporada actual y las dos anteriores de
stats.nba.com; la plantilla de cada equipo son los jugadores de sus últimos 10 partidos, con sus minutos medios
reducidos según la probabilidad de baja del parte de ESPN; los minutos de los ausentes se reparten entre el
resto. Solo cambia el margen, no el total.

## Tests

```bash
python -m pytest -q
```

Son pruebas offline: usan datos NBA sintéticos y respuestas de OddsPapi con el esquema documentado.
