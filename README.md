# nbavalue: apuestas con valor en la NBA (bet365 frente a modelo y mercado sharp)

Todo funciona con recursos gratuitos y **nada se ejecuta ni se instala en tu ordenador**: el cálculo diario corre en GitHub Actions y la página se abre en el navegador o como app en el móvil.

| Dato | Fuente | Coste |
|---|---|---|
| Resultados, cajas de equipos y jugadores, calendario, jugada a jugada y lesiones | ESPN (`site.api.espn.com`) | Gratis, sin clave |
| Cuotas de bet365 y de la referencia (Betfair Exchange) | [OddsPapi](https://oddspapi.io) plan Free | 250 peticiones/mes, solo pre-partido |

## Puesta en marcha (una sola vez)

1. Regístrate gratis en [OddsPapi](https://oddspapi.io/us/sign-up) y copia tu clave.
2. En GitHub, en el repositorio: **Settings → Secrets and variables → Actions → New repository secret**, nombre `ODDSPAPI_KEY` y la clave como valor.
3. Listo. Para la primera página sin esperar a la hora programada: pestaña **Actions → daily → Run workflow**.

GitHub Pages publica `docs/` en **https://mrspookyman.github.io/nba-value/**, para verlo desde el móvil. La dirección antigua de «Mis apuestas» (`apuestas.html`) lleva ahí.

**Como app en el móvil:** en Android (Chrome), botón **Instalar en el móvil** al final de la página o menú ⋮ → «Instalar aplicación»; en iPhone (Safari), Compartir → «Añadir a pantalla de inicio». Se abre a pantalla completa y, sin conexión, enseña lo último que se cargó (`docs/manifest.webmanifest`, `docs/sw.js` y `docs/icons/`).

## Ejecución diaria en la nube

El workflow `.github/workflows/daily.yml` lanza `python -m nbavalue daily` a las **17:17 y 22:17 UTC** (18:17 y 23:17 en Madrid en invierno; 19:17 y 0:17 con el horario de verano), los sábados y domingos también a las **10:17 UTC** (11:17 en Madrid), y cuando lo lanzas a mano desde *Actions*. Va en el minuto 17 y no en punto: al empezar cada hora GitHub tiene más carga y retrasa o se salta ejecuciones programadas. Del 10 al 12/12 GitHub no lanzó ninguna programada; si vuelve a pasar, la ejecución a mano (enlace «Actualizar ahora» de la página o *Actions → daily → Run workflow*) hace lo mismo. En cada ejecución:

1. actualiza `resultados.json` (resultados y cuotas de cierre de los últimos 21 días, también los goles del fútbol; ver abajo) y, con esas cuotas de cierre, el CLV de las señales de los partidos ya jugados (`senales.json`, ver «Registro de señales»);
2. descarga estadísticas y lesiones de ESPN y las cuotas de bet365 y Betfair (las de la NBA, si su primer partido empieza en las próximas 8 h; las del fútbol, la primera vez del día y a veces otra antes de los partidos de la tarde: ver «Fútbol en el informe diario»), y genera el informe con el plan del día y las apuestas de prueba;
3. escribe en `docs/` la página del día (`index.html`) y apunta en `senales.json` las señales de hoy y las apuestas de la banca de la app (los datos de la página salen ya con ellas);
4. sube `docs/` al repositorio con el usuario `github-actions[bot]`; GitHub Pages lo publica en un par de minutos.

- **Por qué esas horas:** la ventaja de Betfair sobre bet365 aparece sobre todo en las últimas horas antes del inicio (ver [ESTUDIO.md](ESTUDIO.md)). A las 23:17 los partidos de la NBA de esa noche empiezan en 1,5–5,5 h. La de las 11:17 de los fines de semana es para el fútbol, que juega desde mediodía: sus cuotas son del mismo día, y no del anterior. La NBA no gasta en ella salvo si tiene partido de tarde (primer partido en menos de 8 h, `NBA_ODDS_WITHIN`).
- **Ajustes:** los parámetros del plan (`MIN_EV`, `KELLY_FRACTION`, `INITIAL_BANKROLL`, `EARLY_PAYOUT_UNTIL`…) están en el bloque `env` del workflow; cámbialos ahí.
- **Caché:** `data/` (estadísticas ESPN, catálogos y cuotas de OddsPapi) se guarda entre ejecuciones con `actions/cache`; nunca se sube al repositorio.
- **Si falla:** GitHub te avisa por correo y el detalle está en la pestaña *Actions*. Sin el secreto `ODDSPAPI_KEY` la ejecución se para con un error que lo indica. Si ESPN u OddsPapi fallan al pedir resultados o cuotas de cierre, se conserva el `resultados.json` anterior y se reintenta en la siguiente ejecución.
- **Privacidad:** la página es pública para quien tenga el enlace y no guarda nada tuyo: ni apuestas ni banca.

La app recomienda, pero decides tú. Cada cuota analizada lleva uno de cuatro niveles, con la misma escala en la NBA y en el fútbol (`selection.level`; la regla de cada deporte, en [ESTUDIO.md](ESTUDIO.md), «Cómo se decide si una apuesta es buena»):

| Nivel | Qué quiere decir | Importe |
|---|---|---|
| **Recomendada** | Cumple la regla validada de su deporte: a la larga deja beneficio (en el código, `ganadora`) | Kelly fraccionado, en el plan |
| **De prueba** | La misma lógica donde aún no hay pruebas suficientes (en el código, `explorar`) | El mínimo (`MIN_STAKE`) |
| **Aceptable** | Precio justo según Betfair: pierde como mucho un 2 % por euro (`FAIR_EV`), sin ventaja demostrada. Para quien apuesta por gusto | Fuera del plan |
| **No apostar** | bet365 cobra de más, no hay precio de Betfair, el mercado no tiene dinero detrás o falla un filtro de seguridad | — |

La página («Qué apostar») empieza por lo más sencillo, para ir creciendo desde ahí: enseña solo **las apuestas que propone la app**, las recomendadas del plan y las de prueba, de los partidos que aún no han empezado dentro del **alcance** del informe: los que empiezan en las `HOURS_AHEAD` horas siguientes a la ejecución (36 por defecto; la página dice hasta qué día y hora). Los de más adelante salen en las revisiones siguientes: la ventaja de Betfair sobre bet365 aparece sobre todo en las últimas horas antes del inicio. Van **por días** («Hoy», «Mañana» o el día de la semana, con la fecha, cuántas apuestas son y cuánto suman) y, dentro de cada día, por hora. Cada apuesta es una tarjeta con:

- la hora, la liga y cuánto falta;
- **qué se apuesta, en palabras** («Gana Knicks», «Empate», «Celtics +4», «Más de 215,5 puntos»), el partido y el mercado, y la cuota de bet365;
- **qué tiene que pasar para cobrar** («Ganas si…»), con las reglas con las que se liquida (`bets.grade`): si cuenta la prórroga, la devolución en las líneas enteras y la oferta +20 o el «Pago anticipado»;
- el importe con una banca de 100 €, la cuota mínima para apostar (en el fútbol, además, que el partido muestre «Pago anticipado») y un enlace a bet365;
- en el fútbol, si su cuota tiene más de 3 h, de cuándo es: se pide una vez al día y puede ser bastante más vieja que la página.

Si no hay ninguna, lo dice (o que las de ese informe ya han empezado) con la hora de la próxima revisión; si las cuotas tienen más de 3 h, avisa con un enlace para lanzar una ejecución nueva.

- **Recomendadas:**
  - **NBA:** Ganador del partido, con Betfair sin margen viendo una ventaja ≥ `MIN_EV` frente a la cuota de bet365 (con la oferta +20 si aplica);
  - **fútbol:** el 1 o el 2 del resultado final con una ventaja ≥ `MIN_EV` contando el «Pago anticipado» de bet365, con cuota de 2,50 o más, en la Premier League, LaLiga, la Bundesliga o la Ligue 1 (las ligas donde la regla gana al cierre con claridad, `FOOTBALL_LEAGUES`);
  - en los dos, Betfair y bet365 sin margen a menos de 12 puntos, cuota entre 1,30 y `MAX_ODDS` y dinero en Betfair: el margen del mercado en la bolsa (suma de 1/cuota − 1) por debajo del 4 % (`BF_MAX_MARGIN`). Con más margen hay poco dinero y su precio es menos fiable: en el fútbol la apuesta queda de prueba; en la NBA, «No apostar».

  Importe: Kelly fraccionado (`KELLY_FRACTION`) con una banca de 100 €; con otra banca, en proporción. «Recomendada» quiere decir que deja beneficio a la larga, no que gane esa noche.
- **De prueba:** apuestas con el importe mínimo (sin Kelly) para medir dónde más funciona la lógica de las recomendadas. Son las señales (Betfair sin margen frente a bet365, con los mismos filtros de seguridad) que aún no tienen pruebas:
  - **Ganador con poca ventaja:** de un 1 % hasta `MIN_EV`;
  - **línea principal** de hándicap y de puntos (la más cercana al 50 %) con al menos `MIN_EV`;
  - **líneas alternativas** de hándicap y de puntos con al menos `MIN_EV`. Betfair mueve poco dinero en ellas: es el tipo con menos garantías;
  - **fútbol:** la regla del fútbol en la Serie A o con cuota por debajo de 2,50 (ver «Fútbol en el informe diario»).

  Como mucho 4 de la NBA y 4 de fútbol por informe, una por familia y partido, sin repetir la familia de una recomendada y con un máximo de 2 apuestas por partido entre las dos secciones. En la banca de la app se cuentan aparte.
- **Aceptable** y **No apostar** no salen. Siguen en los datos de la página, para ir añadiendo vistas: todas las cuotas que importan de cada partido (el Ganador y la línea principal de hándicap y de puntos, los dos lados, hasta 4 líneas alternativas o de un equipo donde alguien ve valor y, en el fútbol, los tres resultados), cada una con su nivel, su veredicto (cumple la regla, de prueba, sin validar, descartada, poca ventaja, solo el modelo o sin valor) y el dinero de Betfair; la ficha de cada partido; las reglas, y el resumen del registro de señales y de la banca de la app.
  - **Ficha del partido, NBA:** predicción del modelo; casa/fuera de la temporada; descanso y back-to-back; últimos 5 resultados; enfrentamientos de la temporada; llegadas, salidas y continuidad de la plantilla respecto a la temporada anterior; bajas.
  - **Ficha del partido, fútbol:** las tres cuotas del 1X2 de bet365 frente a Betfair, con la probabilidad de cobrar (con el pago anticipado) y la ventaja de cada una; el margen de cada casa y el dinero de Betfair a la mejor cuota; la forma de cada equipo según ESPN (si la da); el resultado de la regla en esa liga en el backtest.

    Es contexto, no señal: en los estudios de la NBA y del fútbol ninguno de estos factores gana a la cuota de cierre (ver [ESTUDIO.md](ESTUDIO.md)).
- **Tus apuestas** no se apuntan en la página: «Ya la he apostado» y «Mis apuestas» se quitaron en diciembre de 2026 para dejarla sencilla. Lo que apuestes y cómo te va, cuéntalo por el chat con el asistente: lo usa para el estudio.

## Registro de señales (`docs/senales.json`)

Para saber qué funciona no hace falta apostarlo todo: basta con apuntar cada señal y medir su CLV. En cada ejecución, `nbavalue/signals.py`:

- **apunta** las cuotas de bet365 de partidos que aún no han empezado donde Betfair sin margen ve al menos un 1 % de ventaja (Ganador, hándicap y puntos totales del partido, y el 1X2 del fútbol) y que pasan los filtros de seguridad de las ganadoras, se propongan o no. Vale la primera vez que la vio la página; si se vuelve a ver, se guarda aparte la última cuota;
- **mide el CLV** cuando el partido ya tiene cuotas de cierre en `resultados.json`: la cuota frente a la probabilidad de cierre sin margen de bet365 (con el empate exacto y la oferta +20, como el EV). Sin cierre en 5 días, queda sin medir; a los 120 días, se borra;
- **guarda el dinero de Betfair** cuando salió la señal (`bf_margen`, el margen del mercado en la bolsa, y `bf_dinero`, lo que se podía apostar a la mejor cuota), para medir más adelante si el CLV depende de él;
- **la comprueba con Pinnacle a posteriori** (`signals.pinnacle`, gratis): cuando el partido ha terminado, pide el historial de Pinnacle, la casa de referencia, y guarda su probabilidad sin margen cuando se vieron las cuotas (`p_pin`; en el fútbol, a la hora de sus cuotas, `cuotas_de`) con la ventaja que daba a la cuota de la señal (`ev_pin`), y al cierre (`p_pin_cierre`, con el CLV frente a él, `clv_pin`). Si Pinnacle no da esa línea (pasa con las alternativas), `sin_pin`. Una llamada por partido, unos 5 s. El resumen (`signals.pinnacle_summary`) parte el CLV según Pinnacle también viera ventaja o no: en el estudio del fútbol, +5,0 % cuando la veía y +1,0 % cuando no. Si en real pasa lo mismo, pedir Pinnacle en directo antes de apostar (unas 60–90 peticiones al mes, que hoy no caben) sería la siguiente mejora;
- **resume** por tipo (Ganador, línea principal, alternativas, fútbol) y tramo de ventaja (desde `MIN_EV` o de 1 % a `MIN_EV`): CLV medio e intervalo del 95 %. Cada partido y mercado cuenta una vez, porque sus líneas se mueven juntas. Un tipo **funciona** con 50 partidos o más y todo el intervalo por encima de 0 (entonces se puede pasar a ganadora) y **no funciona** con 20 o más y todo el intervalo por debajo.

El resumen va en los datos de la página, aunque ahora no se enseña. El tramo «Ganador desde `MIN_EV`» es la regla de las ganadoras: el registro la sigue validando con todas sus señales, no solo con las que apuestas. El archivo lleva una señal por línea para que los cambios se lean bien en git; no tiene datos personales.

### La banca de la app (100 €)

El registro también lleva la cuenta de lo que habría ganado la app apostando todo lo que propone, como un tipster:

- **Apuesta:** la primera vez que la página propone una cuota, como recomendada o de prueba, se apunta en su señal (`apuesta`) con la cuota de ese momento y un stake sobre una banca fija de 100 € (`signals.BANK`): las recomendadas, Kelly fraccionado (`KELLY_FRACTION`, medio Kelly) como en la página; las de prueba, el mínimo (`MIN_STAKE`). Si una prueba pasa luego a recomendada antes del partido, se apunta de nuevo como recomendada; al revés, no. El stake es sobre los 100 € iniciales, no sobre la banca del momento, para que cada apuesta pese lo mismo.
- **Liquidación:** 4 horas después del inicio, con `resultados.json` y las reglas de `nbavalue/bets.py` (prórroga, empate exacto, oferta +20 de la NBA y pago anticipado del fútbol). Sin resultado en 5 días queda «sin resultado» y no cuenta.
- **Resumen** (`signals.bank`, en los datos de la página aunque ahora no se enseña): banca (100 € + beneficio), beneficio, apostado, **yield = beneficio / apostado**, acierto (ganadas / ganadas y perdidas), cuota media, CLV medio con la cuota apostada, beneficio esperado (Σ stake × EV) y caída máxima (la mayor bajada de la banca desde su máximo); en total y por tipo (recomendadas y de prueba), con las 15 últimas apuestas.
- Las señales con apuesta no se borran a los 120 días, para que los totales no cambien; el resumen por tipo de señal mira solo las de los últimos 120 días.
- Las apuestas de antes de que existiera la banca (del 11/12/2026 a las 16:08 UTC, cuando empezó el registro de señales, al 12/12 a las 22:25 UTC) se apuntaron a mano repasando las versiones publicadas de la página, como lo habría hecho cada ejecución, menos la prueba ORL @ PHI Menos de 204,5, que salió por un fallo ya arreglado.

Con pocas apuestas el beneficio y el yield son sobre todo suerte: para saber si la app acierta, mira antes el CLV y compara el beneficio con el esperado.

## Liquidación y CLV (`resultados.json`)

Cada ejecución publica en `docs/resultados.json` los resultados y las cuotas de cierre de los últimos **21 días** (`nbavalue/cloud.py`). Con ellos:

- **se liquidan las apuestas de la banca de la app**, con las reglas de `nbavalue/bets.py`:
  - prórroga incluida o no, según el mercado (sin prórroga = suma de los cuatro cuartos);
  - ganador empatado a tiempo reglamentario, push en líneas enteras de hándicap o total: devuelta;
  - ganador con la oferta +20 activa: si se pierde, se mira la ventaja máxima del equipo en la jugada a jugada y se da por ganada si llegó a +20;
  - fútbol, resultado final: el 1 o el 2 ganan si el equipo gana o, con el pago anticipado, si llegó a ir dos goles por delante (los goles salen de ESPN); el empate, solo con empate.
- **se mide el CLV** de las señales y de las apuestas de la app: `resultados.json` trae la cuota de cierre de bet365 (último precio activo antes del inicio) de los dos lados de cada mercado de ganador, hándicap y total de partido completo, y de los tres resultados del 1X2 del fútbol. Se les quita el margen y **CLV = probabilidad de cierre sin margen × cuota − 1**, más la oferta +20 si la tenía. Comparar las cuotas tal cual (cuota / cierre − 1) inflaría el CLV con todo el margen de bet365, unos 4–6 puntos. Sin el otro lado del mercado, el CLV queda en blanco.

## Ejecución en local (opcional)

No hace falta, pero sigue siendo posible: `pip install -r requirements.txt`, copia `.env.example` a `.env` con tu `ODDSPAPI_KEY` y usa:

- `python -m nbavalue report`: informe en `reports/value_AAAAMMDD_HHMM.html` (y CSV); `--no-open` evita que se abra solo. Opciones: `--min-ev 0.05`, `--all`, `--source modelo+ref`, `--no-ref` (ahorra una petición), `--refresh-odds`.
- `python -m nbavalue show`: vuelve a abrir el último informe sin gastar peticiones.
- `python -m nbavalue account`: casas y props que incluye tu plan (no gasta peticiones).
- `python -m nbavalue predict --hours 48` y `python -m nbavalue ratings`: predicciones y ratings del modelo (sin OddsPapi).
- `python -m nbavalue backtest-cuotas`: ver "Backtest con cuotas reales".
- `python -m nbavalue futbol`: estudio de fútbol, ver "Estudio de fútbol".

Ojo: cada `report` local gasta peticiones del mismo presupuesto mensual que usa la nube.

## Sistema a largo plazo (banca inicial 10 €)

### 1. Nota de cada selección: por qué es buena y por qué no
Cada cuota recibe una puntuación de 0 a 100, una nota y un veredicto. En la página, «Cómo se ha analizado» enseña la regla punto por punto (✓ cumple, ✗ no cumple, ⚠ aviso) y el cálculo; el CSV del informe trae además los motivos a favor y en contra (`a_favor`, `en_contra`) y el veredicto con su motivo (`veredicto`, `motivo`).

| Criterio | Puntos |
|---|---|
| EV (hasta un +10 %) | hasta +25 |
| Origen: modelo + Betfair / solo Betfair | +30 / +20 |
| Referencia Kalshi/Polymarket (si se añaden a `REF_BOOKMAKER`) | +8 y como mucho nota C |
| Betfair **por sí solo** ve un EV ≥ `MIN_EV` (con su probabilidad sin margen y la oferta +20 si aplica) | +15 |
| Modelo y mercado discrepan más de 12 puntos de probabilidad | −20 |
| Cuota entre 1,5 y 3,5 / por encima de 3,5 | +10 / −10 |
| Probabilidad ≥ 45 % / < 20 % | +5 / −5 |
| Aviso de lesión (jugador o titular en duda) | −15 |
| Prop de jugador o mercado de cuarto/mitad | −5 |

- **Nota:** si se cumple la regla validada, A (≥ 60 puntos) o B (el resto: dudas de lesiones, cuota alta…). Si no, C (≥ 20) o X. **A o B = «ganadora».** La puntuación solo ordena: una duda de lesión baja de A a B, pero no quita la ventaja medida.
- **Como mucho C** (se ve en el informe, nunca entra en el plan):
  - cualquier mercado que no sea el **Ganador del partido** (hándicaps, totales, líneas alternativas, props, cuartos): la ventaja de Betfair solo se ha medido en el Ganador, y en el resto Betfair mueve poco dinero;
  - origen `modelo+casa`: no hay mercado sharp y el valor sale solo de que el modelo discrepa de bet365;
  - Betfair por sí solo no llega a `MIN_EV` y el resto lo pone el modelo;
  - la referencia es Kalshi o Polymarket: su ventaja frente a bet365 no está validada.

  Los backtests coinciden en que el modelo acierta menos que el mercado y solo la regla de Betfair gana al cierre.
- **Descartada (X)** si se cumple cualquiera de estas condiciones:
  - EV menor que `MIN_EV`;
  - solo modelo, sin precio de mercado;
  - cuota fuera de 1,30–`MAX_ODDS`;
  - discrepancia modelo/mercado mayor de 18 puntos;
  - Betfair y bet365 sin margen discrepan más de 12 puntos (precio erróneo o retirado).

### 2. Plan del día
La nube calcula el plan sobre la **banca nominal** `INITIAL_BANKROLL` sin nada en juego. De las selecciones permitidas (notas A y B) se eligen las mejores (nota, puntuación y EV) con estas reglas:
- **Sin correlación:** una sola apuesta por familia en cada partido (lado: ganador o hándicap; puntos: totales; o el mismo jugador) y como mucho 2 por partido.
- **Límite diario:** como mucho `MAX_PICKS_DAY` apuestas.
- **Stake:** Kelly fraccionado (`KELLY_FRACTION`) sobre la banca.
- **Mínimo de la casa:** si el Kelly fraccionado no llega a `MIN_STAKE` pero el Kelly completo sí, se apuesta `MIN_STAKE` (por debajo del Kelly completo el crecimiento esperado sigue siendo positivo). Si ni el completo llega, se descarta.
- **Tope de exposición:** si el total de las apuestas abiertas supera `MAX_EXPOSURE` × banca, todos los stakes se escalan a la baja.

El plan son las recomendadas de la página. La nube marca qué apuestas entran (`en_plan`) y la página da el importe con una banca de 100 € (el Kelly fraccionado, nunca por debajo del mínimo); con otra banca, en proporción.

### 3. Cómo se vigila que funciona
- **Registro de señales** (`senales.json`): el CLV de cada tipo de señal con su intervalo del 95 %, se apueste o no. Es lo que dice antes si una regla gana al cierre.
- **Banca de la app** (`senales.json`): banca, yield y CLV de lo que propone, con una banca de 100 €.
- **Tus resultados:** se cuentan por el chat.

Ninguno sale ahora en la página: se consultan en `senales.json` o por el chat.

Hasta diciembre de 2026 la página llevaba además fases (validación de 50 apuestas, pausas por CLV negativo o por caída de la banca y avisos de revisión) calculadas con el registro de apuestas del navegador; se quitaron con él. Si la regla de las recomendadas deja de ganar al cierre en el registro de señales, se revisa a mano.

> **Kelly fraccionado (`KELLY_FRACTION`, 0,25 por defecto en local; el workflow usa 0,5 como el plan de [ESTUDIO.md](ESTUDIO.md)):** el Kelly completo solo es óptimo si las probabilidades son exactas. Con probabilidades estimadas sobreapuesta siempre ([Baker y McHale, 2013](https://doi.org/10.1287/deca.2013.0271)): con una banca de 10 € proponía el 10–20 % en una sola apuesta y caídas del 50 % o más. Su factor de encogimiento $k = s^2 / (s^2 + ((b+1)/b)^2\sigma^2)$, con una ventaja típica $s \approx 4\%$ a cuota 2 y un error de probabilidad $\sigma \approx 3$ puntos, da $k \approx 0{,}3$. Con stakes tan pequeños, muchas apuestas no llegan a `MIN_STAKE`: se suben al mínimo si el Kelly completo lo cubre y, si no, se quedan fuera del plan. Es lo esperado con 10 €.

### 4. Oferta "20 puntos de ventaja - NBA" de bet365

bet365.es paga la apuesta sencilla pre-partido al **ganador** si el equipo llega a +20 en cualquier momento, aunque luego pierda ([condiciones](https://www.bet365.es/promos/es-es/home/nba-early-payout-offer); solo clientes elegibles, compruébalo en *Ofertas*). Con `EARLY_PAYOUT_UNTIL=AAAA-MM-DD` (último día de la oferta) el informe suma esa probabilidad al cobro: entre un 0,8 % y un 1,7 % según la cuota, medida en 2.547 partidos. En cuotas de 2,5 a 5 vale de +3 % a +7 % de EV. No basta por sí sola (el margen de bet365 en el ganador ronda el 6 %), pero suma a las señales de Betfair. Si haces *cash out* total, la oferta no se aplica.


## Presupuesto de peticiones

`report` usa `/v4/odds-by-tournaments`, que devuelve **todos los partidos NBA con todos sus mercados en una sola petición por casa**:

- Cada informe gasta **2 peticiones**: bet365 y Betfair. Cada referencia extra de `REF_BOOKMAKER` suma una; con `--no-ref` se queda en 1.
- Las cuotas de cierre de `resultados.json` gastan **1 petición al día** (`/v4/fixtures`, lista de partidos terminados, en la primera ejecución del día); el historial de cada partido (`/v4/historical-odds`) es gratis, aunque tarda 5 s por partido.
- **NBA lejos:** si el primer partido de la NBA empieza dentro de más de 8 h (`NBA_ODDS_WITHIN`, según el calendario de ESPN), el informe no pide sus cuotas: la revisión de las 10:17 de los fines de semana y los días sin partidos no gastan nada de la NBA.
- El catálogo de mercados y el de equipos se cachean (7 y 30 días).
- **Copa NBA:** la fase final (cuartos, semifinales y final, en diciembre) no viene en el torneo de la liga regular (`NBA_TOURNAMENT_ID=132`). Si ESPN tiene partidos que empiezan en las próximas 12 h y OddsPapi no los trae, el informe lo dice en el registro, busca los otros torneos NBA con partidos (`/v4/tournaments`, 1 petición, caché de 3 días) y pide también sus cuotas (1 petición más por casa). El resto del año no gasta nada.
- Repetir el informe en menos de `ODDS_CACHE_MINUTES` minutos no gasta nada.
- Con las dos ejecuciones diarias de la nube, la NBA gasta unas 150–170 peticiones al mes, por debajo de las 240 de `MONTHLY_REQUEST_BUDGET`.
- **Fútbol** (`FUTBOL=1`): 1 petición de bet365 y 1 de Betfair por cada 3 ligas (3 con las cinco), la primera vez de cada día en que ESPN dice que alguna liga juega en las próximas `HOURS_AHEAD` horas. Antes de pedirlas deja una reserva de 6 peticiones por cada día que queda del mes para la NBA: si no llega, ese día no hay fútbol. Así se queda en unas 50 al mes. Los goles (ESPN) y el cierre (`/v4/historical-odds`) son gratis.
- **Fútbol, renovación:** si las cuotas de hoy tienen 6 h o más y alguna liga juega en las próximas 6 h, se vuelven a pedir las de esas ligas (2 o 3 peticiones): los fines de semana, las de las 11:17 se renuevan a las 18:17 para los partidos de la tarde. Solo si, además de la reserva de la NBA, quedan 2 peticiones por cada día que falta del mes para la primera toma del fútbol: renovar nunca deja otro día sin cuotas. A principios de mes casi nunca cabe; con lo que sobra de las reservas, hacia la segunda quincena sí.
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
4. **Referencia**: las casas de `REF_BOOKMAKER` (por defecto solo Betfair Exchange, la única con CLV positivo en el backtest). Para cada selección se usa la primera que tenga un precio fiable. Sus cuotas sin margen (método multiplicativo) son la probabilidad de mercado, que ya incluye lesiones y alineaciones que el modelo no ve. Se descartan los mercados cuya suma de probabilidades supera 1,06: en las bolsas son órdenes de relleno (1.01 en ambos lados) sin liquidez.

   - Pinnacle: OddsPapi da gratis su historial de los partidos terminados de la NBA (lo usa el estudio `backtest-cuotas`). Para el informe, cada casa más cuesta 1 petición por ejecución y no cabe en el plan gratuito (ver «Presupuesto de peticiones»).
   - **Dinero en Betfair:** OddsPapi da con cada precio de Betfair su libro de órdenes (`exchangeMeta`): la mejor cuota a favor y en contra y el dinero de cada una. Se guarda en `bf_dinero`, `bf_venta` y `bf_dinero_venta` y sale en la página. El margen de Betfair en el mercado decide si su precio es fiable (`BF_MAX_MARGIN`).
   - **Kalshi y Polymarket** (opcionales) tienen poca liquidez: solo se usan si su probabilidad coincide (±3 puntos) con la de bet365 sin margen en esa misma línea, y nunca pasan de nota C.
   - En la práctica Betfair solo tiene precio fiable en el ganador del partido.
   - En props y mercados por cuarto se usan las cuotas de la propia bet365 sin margen para moderar al modelo (`fuente = modelo+casa`). Así un modelo desviado no genera EVs absurdos.
   - Las escaleras "4+" se valoran con el Over 3.5 equivalente.
5. **Probabilidad final**: `p = MODEL_WEIGHT·p_modelo + (1−MODEL_WEIGHT)·p_ref` cuando existen las dos (`MODEL_WEIGHT=0` por defecto: en [ESTUDIO.md](ESTUDIO.md) cualquier peso del modelo diluye la ventaja de Betfair). Si solo hay una, se usa esa; la columna `fuente` indica cuál.
6. **Valor**:
   - EV: $EV = (p + p_{+20})·cuota + p_{push} − 1$, donde $p_{+20}$ es la probabilidad de ir +20 y perder (solo con la oferta activa, en el ganador).
   - Stake: Kelly fraccionado (`KELLY_FRACTION`) sobre la banca actual, corregido para el push y la oferta.

Los mercados que el modelo no sabe valorar (primera canasta, props por cuarto, periodos desconocidos) se analizan solo frente a la referencia, si esta los ofrece. Cada informe se guarda completo en `reports/value_*.csv` (con la nota y los motivos de cada selección); la página solo lleva las apuestas del plan.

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
página de la ejecución y el detalle por partido se descarga como artefacto.

## Backtest con cuotas reales

`python -m nbavalue backtest-cuotas` descarga gratis (`/v4/historical-odds`, sin gastar cuota) el historial de bet365, Pinnacle y Betfair de cada partido terminado: bet365 y Pinnacle en una llamada y el Ganador de Betfair en otra. Solo `/v4/fixtures` gasta 1 petición; con `--solo-cache` usa los partidos terminados que ya están en la caché del informe diario (sus últimas 3 semanas) y no gasta ninguna. El historial se guarda en `data/historical/` y cada ejecución solo descarga los partidos nuevos (y añade Pinnacle a los que no lo tengan), a unos 11 s por partido.

En la nube corre el workflow *cuotas* (a mano o al cambiar `nbavalue/backtest_cuotas.py` en main; nunca dos a la vez, porque el historial admite una llamada cada 5 s): usa `--solo-cache`, lleva `MONTHLY_REQUEST_BUDGET=0` para que ninguna llamada de pago pueda pasar y guarda el historial en su propia caché, así que la muestra crece en cada ejecución. A mano se le puede dar una fecha, «desde» (*Actions → cuotas → Run workflow*): entonces pide la lista de partidos terminados desde ese día (1 petición) y descarga el historial de los que falten, para no quedarse en las 3 semanas de la caché. Además de lo de abajo, escribe `reports/cuotas_otras_casas.md` («qué dicen las otras casas»): el log loss de bet365, Pinnacle y Betfair en la línea principal, con la diferencia con bet365 y su intervalo de confianza por partido; la regla de Betfair en el Ganador partida por lo que dice Pinnacle en el mismo momento; la regla con Pinnacle de referencia en cada mercado, y la regla de Betfair en el Ganador según las horas antes del inicio a las que se decide (12, 7, 4, 2, 1 y 0,5). Los resultados están en [ESTUDIO.md](ESTUDIO.md) («Otras casas, el dinero y el volumen»).

A diferencia de `backtest`, que usa las líneas de cierre de ESPN, este compara con los precios reales de bet365 a la hora del informe (`--decision-hours`, por defecto 7 h antes del inicio). Mide dos cosas:

- **Precisión** (log loss, menor es mejor) de bet365 sin margen, Betfair, el modelo y sus mezclas.
- **EV al cierre** de cada regla de apuesta: $EV = p_{cierre}\cdot cuota - 1$, es decir, el CLV. Predice el beneficio real con mucho menos ruido que el propio beneficio: en 98.000 partidos de fútbol, el beneficio sube uno a uno con el CLV ([Sackfield, 2026](http://open-familyoffice.com/research/closing-line-value/index.html)).

Resultado con los partidos del 20 oct al 12 dic 2026 (ejecución del 13/12), línea principal de cada partido 7 h antes del inicio; n = selecciones (modelo de equipos sin lesiones):

| Mercado | n | bet365 | Modelo | Mezcla w=0,1 | Mezcla w=0,35 |
|---|---|---|---|---|---|
| Ganador | 536 | **0,6031** | 0,6381 | 0,6044 | 0,6098 |
| Hándicap | 316 | **0,6934** | 0,7373 | 0,6954 | 0,7026 |
| Total | 570 | **0,6935** | 0,7141 | 0,6940 | 0,6968 |

- **Modelo frente a mercado:** el modelo es peor que bet365 sin margen en los tres mercados.
- **Peso del modelo:** subir su peso empeora la mezcla en los tres mercados; el óptimo es 0. Por eso `MODEL_WEIGHT=0`.
- **Referencia:** Betfair es más preciso que bet365 en el mismo instante, con una diferencia pequeña pero significativa: en el Ganador, 7 h antes, log loss 0,5996 frente a 0,6030 (520 selecciones; diferencia −0,0034, IC −0,0063 a −0,0005).
- **Apostar con el modelo contra bet365:** todas las reglas pierden al cierre, entre un −0,9 % y un −9,6 %. En totales y hándicaps quedan como apostar todo sin elegir (−6,7 % y −6,9 %), o peor. Por eso `modelo+casa` no pasa de C.
- **Apostar cuando Betfair ve valor en bet365** (sin modelo): es la única regla con EV al cierre claramente positivo. 7 h antes, +13,3 % en 8 apuestas, y +15,5 % en 5 con ventaja ≥ 3 %; media hora antes, +8,7 % en 29, y +13,7 % en 17 con ≥ 3 %. Con un 10 % de modelo cae a −1,4 % (41 apuestas). Es la base de las recomendadas, aunque la muestra sigue siendo pequeña; la tabla por hora de decisión está en [ESTUDIO.md](ESTUDIO.md).

Qué dice la literatura y cómo se aplica:

| Hallazgo | Fuente | Aplicación |
|---|---|---|
| El cierre de un mercado sharp es la mejor estimación de la probabilidad, y ganarle predice el beneficio. | [Pinnacle](https://www.pinnacle.com/betting-resources/en/betting-strategy/using-the-closing-line-to-test-your-skill-in-betting/7e6jwjm5ykejuwkq); [Sackfield 2026](http://open-familyoffice.com/research/closing-line-value/index.html) | El CLV es el indicador del registro de señales y del backtest. |
| Las casas blandas se pueden batir con las probabilidades del consenso del mercado, sin modelo propio, pero limitan las cuentas ganadoras. | [Kaunitz et al. 2017](https://arxiv.org/abs/1710.02824) | El valor lo tiene que ver la referencia (+15 y requisito para A/B). |
| En la NBA, la línea de apertura falla cuando falta un jugador importante; al cierre el sesgo ha desaparecido. | [Player absence and betting lines in the NBA](https://www.sciencedirect.com/science/article/pii/S1544612315000227) | Un modelo sin las alineaciones del día no gana al cierre. Los avisos de lesión restan 15. |
| Para apostar importa más la calibración que el acierto: con un modelo NBA, elegir por calibración dio +34,7 % de ROI frente a −35,2 %. | [Walsh y Joshi 2024](https://www.sciencedirect.com/science/article/pii/S266682702400015X) | La dispersión del modelo se calcula con residuos leave-one-out. |
| Kalshi muestra sesgo favorito-longshot: los contratos baratos ganan menos de lo que cuestan. | [Bürgi, Deng y Whelan 2025](https://cepr.org/voxeu/columns/economics-kalshi-prediction-market) | Las cuotas por encima de 3,5 restan 10 y `MAX_ODDS` baja a 4. |
| Quitar el margen de bet365 en el ganador NBA: el método multiplicativo es el más preciso. | [vigged, 725.000 resultados](https://vigged.com/learn/de-vig-methods) | Se mantiene el método multiplicativo. |
| Con probabilidades estimadas, el Kelly completo sobreapuesta; medio Kelly o menos rinde más. | [Baker y McHale 2013](https://doi.org/10.1287/deca.2013.0271) | `KELLY_FRACTION` pasa a 0,25. |

## Fútbol en el informe diario

Con `FUTBOL=1` (activado en el workflow), el informe añade el resultado final (1X2) de la Premier League, LaLiga, la Serie A, la Bundesliga y la Ligue 1 (`nbavalue/futbol_diario.py`):

- **Cuotas:** las de bet365.es y Betfair Exchange de las ligas que juegan en las próximas `HOURS_AHEAD` horas según ESPN, la primera vez de cada día (los fines de semana, a las 11:17, antes de los partidos de mediodía). Se guardan en `docs/futbol.json`, un partido por línea, con la hora de las de cada partido. Las ejecuciones siguientes del día las reutilizan, salvo la renovación: si tienen 6 h o más y una liga juega en las próximas 6 h, se piden otra vez las de esa liga, si caben en el presupuesto (ver «Presupuesto de peticiones»). Si tienen más de 3 h, cada apuesta dice de cuándo son: antes de apostar, comprueba que bet365 sigue pagando la cuota mínima.
- **Ventaja:** la lógica de las ganadoras con los tres resultados. Betfair sin margen (1, X y 2) frente a la cuota de bet365, más el **pago anticipado** de bet365: si tu equipo se pone dos goles por delante, la apuesta se paga como ganada aunque luego no gane. Esa probabilidad sale del estudio: entre un 1,2 % y un 2,2 % según la probabilidad de ganar.
- **Nivel** (`selection.football_rule`), con al menos `MIN_EV` y los filtros de seguridad (cuota entre 1,30 y `MAX_ODDS`; Betfair y bet365 sin margen a menos de 12 puntos):
  - **Recomendada** en la Premier League, LaLiga, la Bundesliga y la Ligue 1 con cuota de 2,50 o más. En el backtest la regla con la oferta gana al cierre en las cuatro con las dos referencias (Betfair 2024-26 y Pinnacle 2019-26), con el intervalo del 95 % por encima de 0;
  - **De prueba** en la Serie A (gana menos al cierre y no todas las temporadas), con cuota por debajo de 2,50 (casi sin casos en el backtest) y cuando Betfair tiene poco dinero en el partido (margen del 1X2 en la bolsa del 4 % o más: en el estudio, ahí Betfair acierta mucho menos que Pinnacle y la regla casi no gana al cierre). Como mucho 4 por informe, una por partido, con el importe mínimo;
  - **El empate** no tiene oferta y bet365 le cobra 5–6 puntos de margen: casi siempre «No apostar»;
  - de un 1 % a `MIN_EV`, solo se apunta en el registro de señales.
- **Contexto:** jugar en casa o fuera, la forma, el puesto en la tabla y el momento de la temporada no cambian el nivel. En el estudio ya están en la cuota de cierre y la regla gana igual en todos los grupos. La ficha enseña la forma de ESPN como contexto.
- **La oferta:** sin el pago anticipado el estudio no ve ventaja (CLV −4 %), así que toda la ventaja es la oferta. Apuesta solo si el partido muestra «Pago anticipado» en bet365.es. Si bet365 la quita o no te la ofrece, pon `FUTBOL_PAGO_ANTICIPADO=0` (deja de sumarla y, con ella, desaparecen casi todas las pruebas) o `FUTBOL=0`.
- **Resultados y cierre:** cuando el partido termina, `resultados.json` guarda los goles y la ventaja máxima de cada equipo (de ESPN) y la cuota de cierre de bet365 de los tres resultados. Con eso la página liquida la apuesta y calcula el CLV, y el registro de señales mide el tipo «Fútbol».
- **Peticiones:** unas 3 los días con partidos y unas 50 al mes, con una reserva fija para la NBA; la renovación, 2 o 3 más cuando cabe (ver «Presupuesto de peticiones»).

## Estudio de fútbol

`python -m nbavalue futbol` prueba la regla de las ganadoras en el 1X2 de ocho ligas europeas, sin gastar peticiones:

- **Cuotas:** las de bet365, Betfair Exchange y Pinnacle desde 2019/20, con su cierre y el resultado, en los CSV gratuitos de [football-data.co.uk](https://www.football-data.co.uk/data.php).
- **Goles:** el orden de los goles sale de ESPN. Sirve para medir el «Pago anticipado» de bet365, que paga el 1 o el 2 si el equipo se pone dos goles por delante.
- **Informe:** escribe `reports/futbol_backtest.md`.
- **Sondeo de OddsPapi:** con `--oddspapi` mira además qué ligas tienen ahora bet365.es y Betfair y qué señales hay. Gasta como mucho 7 peticiones y no sigue si el mes se queda con menos de 120 libres.

En la nube corre el workflow *futbol*:

- se lanza a mano o al cambiar `nbavalue/futbol.py`;
- el sondeo solo se hace si se pide al lanzarlo o si el commit lleva `[oddspapi]`;
- el informe sale en la página de la ejecución y en el artefacto «futbol».

El informe también mide **qué dicen las otras casas** («Qué dicen las otras casas»): qué fuente acierta más antes del partido y al cierre (bet365, Betfair, Pinnacle y la media de unas 40 casas), si Betfair acierta menos cuando tiene poco dinero (por tramos de su margen) y la regla con la oferta partida por si Pinnacle y la media también ven ventaja, por si bet365 da la cuota máxima del mercado, por lo que se aleja de la media y por la dispersión entre casas.

Las conclusiones están en [ESTUDIO.md](ESTUDIO.md). Con ellas el fútbol entra en el informe diario: recomendada en cuatro ligas y de prueba en la Serie A y por debajo de 2,50 (ver «Fútbol en el informe diario»). El informe también parte la regla por liga y temporada y por contexto (casa o fuera, cuota, forma, puesto, descanso y momento de la temporada), y mide si el cierre ya incluye cada factor.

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
ESPN; la plantilla de cada equipo son los jugadores de sus últimos 10 partidos, con sus minutos medios
reducidos según la probabilidad de baja del parte de ESPN; los minutos de los ausentes se reparten entre el
resto. Solo cambia el margen, no el total.

## Tests

```bash
python -m pytest -q
```

Son pruebas offline: usan datos NBA sintéticos y respuestas de OddsPapi con el esquema documentado.
