# nbavalue: apuestas con valor en la NBA y el fútbol (bet365 frente a Betfair, el mercado sharp)

Todo funciona con recursos gratuitos y **nada se ejecuta ni se instala en tu ordenador**: el cálculo diario corre en GitHub Actions y la página se abre en el navegador o como app en el móvil.

| Dato | Fuente | Coste |
|---|---|---|
| Resultados, cajas de equipos y jugadores, calendario, jugada a jugada y lesiones | ESPN (`site.api.espn.com`) | Gratis, sin clave |
| Cuotas de bet365 y de la referencia (Betfair Exchange) | [OddsPapi](https://oddspapi.io) plan Free | 250 peticiones/mes, solo pre-partido |
| Betfair y Pinnacle del ganador de la NBA y del 1X2 del fútbol, para que OddsPapi solo se gaste en bet365 | [The Odds API](https://the-odds-api.com) plan Starter | 500 créditos/mes |
| Avisos al móvil | [ntfy](https://ntfy.sh) | Gratis, sin cuenta |

Por qué estas fuentes y no otras: bet365 no tiene API pública y, de las que la revenden, OddsPapi es la única gratuita con las cuotas de bet365.es (el resto cobra de 65 a 499 $ al mes o solo da bet365 de EE. UU. o Australia). La API de Betfair es gratis con una cuenta, pero bloquea las IP de Estados Unidos, que son las de GitHub Actions. La lista completa está en [ESTUDIO.md](ESTUDIO.md), «Más alcance».

## Puesta en marcha (una sola vez)

1. Regístrate gratis en [OddsPapi](https://oddspapi.io/us/sign-up) y copia tu clave.
2. En GitHub, en el repositorio: **Settings → Secrets and variables → Actions → New repository secret**, nombre `ODDSPAPI_KEY` y la clave como valor.
3. Regístrate gratis en [The Odds API](https://the-odds-api.com) y guarda la clave como secreto `THE_ODDS_API_KEY`. Con ella, Betfair (y Pinnacle) del ganador de la NBA y del fútbol salen de allí (1 crédito por consulta de la NBA y 1 por liga con partidos en cada una del fútbol; unos 235 de 500 al mes) y cada consulta gasta 1 petición de OddsPapi (bet365) en vez de 2 o 3: es lo que deja consultar cada media hora (ver «Presupuesto de peticiones»). Si falla o no trae un partido, Betfair sale de OddsPapi como antes.
4. Avisos al móvil: instala la app **ntfy** (Android o iPhone), pulsa **+** y suscríbete al canal que está en el secreto `NTFY_TOPIC` (un nombre largo y aleatorio: quien lo sepa puede leer los avisos). Ver «Avisos al móvil».
5. Reloj externo: GitHub casi nunca lanza las ejecuciones programadas de este repositorio, así que una cuenta gratuita de [cron-job.org](https://console.cron-job.org) lanza el workflow cada media hora (ver «Ejecución diaria en la nube»). Usa un token de GitHub *fine-grained* que solo puede lanzar workflows de `nba-value` (permiso Actions: lectura y escritura).
6. Listo. Para la primera página sin esperar a la hora programada: pestaña **Actions → daily → Run workflow**.

GitHub Pages publica `docs/` en **https://mrspookyman.github.io/nba-value/**, para verlo desde el móvil. La dirección antigua de «Mis apuestas» (`apuestas.html`) lleva ahí.

**Como app en el móvil:** en Android (Chrome), botón **Instalar en el móvil** al final de la página o menú ⋮ → «Instalar aplicación»; en iPhone (Safari), Compartir → «Añadir a pantalla de inicio». Se abre a pantalla completa y, sin conexión, enseña lo último que se cargó (`docs/manifest.webmanifest`, `docs/sw.js` y `docs/icons/`).

## Ejecución diaria en la nube

El workflow `.github/workflows/daily.yml` se lanza **cada media hora** (minutos 17 y 47); un primer paso gratuito (`python -m nbavalue due`, ESPN y `docs/estado.json`) decide si toca: cuando un partido de la NBA o de fútbol pide sus cuotas (entre 30 min y 2 h antes de su inicio, normalmente de 45 min a 1¼ h; una consulta sirve para los que empiezan en las 2 h siguientes) y una vez al día desde las 8:00 de España (liquidar). Si no toca, no gasta ni hace commit. A mano (botón «Actualizar» de la página o *Actions → daily → Run workflow*) siempre actualiza y pide las cuotas de los partidos del alcance (1 o 2 peticiones). Va en los minutos 17 y 47 y no en punto: al empezar cada hora GitHub tiene más carga y retrasa o se salta ejecuciones programadas.

**Reloj externo.** Del 10 al 14/12 GitHub lanzó una sola ejecución programada de este repositorio. Por eso el cronjob «nbavalue: lanzar daily cada media hora» de cron-job.org (cuenta de javiermartinezmegiass@gmail.com) hace en los minutos 17 y 47 un `POST` a `/repos/MRspookyman/nba-value/actions/workflows/daily.yml/dispatches` con `{"ref": "main", "inputs": {"programada": "true"}}`: con `programada`, el workflow se comporta como el programado (primero `due`; si no toca, acaba ahí). El token solo puede lanzar workflows de este repositorio (no puede tocar el código ni los secretos) y no caduca; si se revoca, el cronjob falla y, tras varios fallos seguidos, cron-job.org lo desactiva y avisa por correo. El cron de GitHub se queda de reserva: si llegan los dos, el segundo espera y ya no le toca. Cuando toca, `python -m nbavalue daily`:

1. actualiza `resultados.json` (resultados y cuotas de cierre de los últimos 21 días, también los goles del fútbol; ver abajo) y, con esas cuotas de cierre, el CLV de las señales de los partidos ya jugados (`senales.json`, ver «Registro de señales»);
2. descarga estadísticas y lesiones de ESPN y las cuotas de bet365 y Betfair (las de cada deporte cuando sus partidos las piden: entre 30 min y 2 h antes del inicio; ver «Fútbol en el informe diario»), y genera el informe con el plan del día (y las apuestas de prueba, solo con `APUESTAS_PRUEBA=1`);
3. escribe en `docs/` la página del día (`index.html`), apunta en `senales.json` las señales de hoy y las apuestas de la banca de la app (los datos de la página salen ya con ellas) y avisa al móvil de las apuestas nuevas (ver «Avisos al móvil»);
4. sube `docs/` al repositorio con el usuario `github-actions[bot]`; GitHub Pages lo publica en un par de minutos.

- **Por qué esas horas:** la ventaja de Betfair sobre bet365 aparece sobre todo en las últimas horas antes del inicio (ver [ESTUDIO.md](ESTUDIO.md)), y cuanto más cerca del partido, más se parece el precio de Betfair al de cierre: por eso las cuotas de cada partido se piden de 30 min a 2 h antes (con el calendario real, la mitad de los partidos empiezan con cuotas de hace menos de 35 min en la NBA y de 1 h en el fútbol; antes, de 1 a 4 h, era 1½ h). Así tampoco se pierden los partidos tempraneros (Navidad, fines de semana).
- **Ajustes:** los parámetros del plan (`MIN_EV`, `KELLY_FRACTION`, `INITIAL_BANKROLL`, `NBA_OFERTA_20`…) están en el bloque `env` del workflow; cámbialos ahí.
- **Si falla el informe**, el workflow sube igual `docs/estado.json` (las consultas ya hechas) y `docs/resultados.json`: así no se vuelven a pagar las mismas cuotas cada hora mientras dure el fallo.
- **Caché:** `data/` (estadísticas ESPN, catálogos y cuotas de OddsPapi) se guarda entre ejecuciones con `actions/cache`; nunca se sube al repositorio.
- **Si falla:** GitHub te avisa por correo, ntfy al móvil (con `NTFY_TOPIC`), y el detalle está en la pestaña *Actions*. Sin el secreto `ODDSPAPI_KEY` la ejecución se para con un error que lo indica. Si ESPN u OddsPapi fallan al pedir resultados o cuotas de cierre, se conserva el `resultados.json` anterior y se reintenta en la siguiente ejecución.
- **Privacidad:** la página es pública para quien tenga el enlace y no guarda nada tuyo: ni apuestas ni banca.

La app recomienda, pero decides tú. Cada cuota analizada lleva uno de cuatro niveles, con la misma escala en la NBA y en el fútbol (`selection.level`; la regla de cada deporte, en [ESTUDIO.md](ESTUDIO.md), «Cómo se decide si una apuesta es buena»):

| Nivel | Qué quiere decir | Importe |
|---|---|---|
| **Recomendada** | Cumple la regla validada de su deporte: a la larga deja beneficio (en el código, `ganadora`) | Kelly fraccionado, en el plan |
| **De prueba** | La misma lógica donde aún no hay pruebas suficientes (en el código, `explorar`). Del 15 al 16/12/2026 no se propusieron (`APUESTAS_PRUEBA=0`); desde el 16/12, otra vez, en los tipos que el backtest respalda | El mínimo (`MIN_STAKE`) |
| **Aceptable** | Precio justo según Betfair: pierde como mucho un 2 % por euro (`FAIR_EV`), sin ventaja demostrada. Para quien apuesta por gusto | Fuera del plan |
| **No apostar** | bet365 cobra de más, no hay precio de Betfair, el mercado no tiene dinero detrás o falla un filtro de seguridad | — |

La página («Qué apostar») empieza por lo más sencillo, para ir creciendo desde ahí: enseña solo **las apuestas que propone la app**, las recomendadas del plan (y las de prueba con `APUESTAS_PRUEBA=1`), de los partidos que aún no han empezado dentro del **alcance** del informe: los que empiezan en las `HOURS_AHEAD` horas siguientes a la ejecución (36 por defecto; la página dice hasta qué día y hora). Los de más adelante salen en las revisiones siguientes: la ventaja de Betfair sobre bet365 aparece sobre todo en las últimas horas antes del inicio. Van **por días** («Hoy», «Mañana» o el día de la semana, con la fecha, cuántas apuestas son y cuánto suman) y, dentro de cada día, por hora. Cada apuesta es una tarjeta con:

- la hora, la liga y cuánto falta;
- **qué se apuesta, en palabras** («Gana Knicks», «Empate», «Celtics +4», «Más de 215,5 puntos»), el partido y el mercado, y la cuota de bet365;
- **qué tiene que pasar para cobrar** («Ganas si…»), con las reglas con las que se liquida (`bets.grade`): si cuenta la prórroga, la devolución en las líneas enteras y la oferta +20 o el «Pago anticipado»;
- el importe con la banca de la app (`signals.BANK`, 100 €), la cuota mínima para apostar (nunca por debajo de 1,30, ni de 2,50 en las recomendadas del fútbol; en el fútbol, además, que el partido muestre «Pago anticipado») y un enlace a bet365;
- en el fútbol, la página solo enseña cuotas de menos de 2 h: se piden entre 30 min y 2 h antes del partido.

Si no hay ninguna, lo dice (o que las de ese informe ya han empezado) y recuerda que las cuotas se miran entre 30 min y 2 h antes de cada partido; si las cuotas tienen más de 3 h, avisa (haya apuestas o no) con el enlace para actualizar.

Al final, plegado, **«Si sigues la app»**: el balance de las recomendadas con la banca de 100 € (`signals.bank`, ver «La banca de la app»): beneficio, ganadas, perdidas y pendientes, lo apostado, la rentabilidad, lo esperado (Σ importe × ventaja) y el CLV; las de prueba, aparte, y las 15 últimas apuestas con su resultado. Con pocas apuestas el beneficio es sobre todo suerte (a cuota 4 se pierden 3 de cada 4): lo esperado y el CLV dicen más.

**Botón «Actualizar».** Abre el workflow `daily.yml` en GitHub Actions (https://github.com/MRspookyman/nba-value/actions/workflows/daily.yml): allí, *Run workflow* → *Run workflow* lanza la actualización completa (unos 3 min; 1 o 2 peticiones) y GitHub Pages publica la página nueva un par de minutos después. Hace falta tener la sesión de GitHub abierta en el navegador; la página no guarda nada.

- **Recomendadas:**
  - **NBA:** Ganador del partido, con Betfair sin margen viendo una ventaja ≥ `MIN_EV` frente a la cuota de bet365 (con la oferta +20 si aplica);
  - **fútbol:** el 1 o el 2 del resultado final con una ventaja ≥ `MIN_EV` contando el «Pago anticipado» de bet365, con cuota de 2,50 o más, en la Premier League, LaLiga, la Bundesliga, la Ligue 1 o la Championship (las ligas donde la regla gana al cierre con claridad, `FOOTBALL_LEAGUES`);
  - en los dos, Betfair y bet365 sin margen a menos de 12 puntos, cuota entre 1,30 y `MAX_ODDS` y dinero en Betfair: el margen del mercado en la bolsa (suma de 1/cuota − 1) por debajo del 4 % (`BF_MAX_MARGIN`). Con más margen hay poco dinero y su precio es menos fiable: en el fútbol la apuesta queda de prueba; en la NBA, «No apostar».

  Importe: Kelly fraccionado (`KELLY_FRACTION`) con una banca de 100 €; con otra banca, en proporción. «Recomendada» quiere decir que deja beneficio a la larga, no que gane esa noche.
- **De prueba** (con `APUESTAS_PRUEBA=1`, el valor del workflow; del 15 al 16/12/2026 estuvo en 0): apuestas con el importe mínimo (sin Kelly) para medir dónde más funciona la lógica de las recomendadas. El 15/12 se dejaron de proponer, porque el registro de señales mide igual cada tipo, se apueste o no, y en la banca de la app su CLV salía negativo (−2,5 % en 10 apuestas, frente al +8,3 % de las 8 recomendadas). El 16/12 vuelven, con los tipos que ganan al cierre en el backtest (ver [ESTUDIO.md](ESTUDIO.md), «Más apuestas de prueba, con criterio»). Son las señales (Betfair sin margen frente a bet365, con los mismos filtros de seguridad) que aún no tienen pruebas suficientes:
  - **Ganador con poca ventaja:** de un 1 % hasta `MIN_EV`, contando la oferta +20. En el informe *cuotas* del 15/12/2026 gana al cierre (1 h antes: +2,0 % frente a Betfair y +4,2 % frente a Pinnacle, en 13 partidos; en el registro, −12 % en 3 señales, aún sin peso); sale en 1 de cada 11 partidos, unas 4 por semana;
  - **línea principal** de hándicap y de puntos (la más cercana al 50 %) con al menos `MIN_EV`, solo cuando Betfair sale de OddsPapi: The Odds API no da Betfair de hándicap ni de puntos, así que con `THE_ODDS_API_KEY` la NBA solo valora el Ganador (el mercado de las recomendadas). Desde el 15/12/2026 dejan de salir;
  - **fútbol:** la regla del fútbol en la Serie A o con cuota por debajo de 2,50, y desde el 16/12/2026 también las de un 1 % a `MIN_EV` con el pago anticipado, que en el backtest ganan al cierre (ver «Fútbol en el informe diario»).

  Como mucho 4 de la NBA y 6 de fútbol al día (por el día de inicio, en hora de España; el fútbol, 4 hasta el 16/12/2026: sus pruebas se juntan en el fin de semana), una por familia y partido, sin repetir la familia de una recomendada y con un máximo de 2 apuestas por partido entre las dos secciones. Los topes cuentan también las apuestas que propusieron las ejecuciones anteriores (`signals.placed`): con una consulta por partido hay varias al día. En la banca de la app se cuentan aparte.

  Las **líneas alternativas** de hándicap y de puntos ya no son de prueba (desde el 14/12/2026): en el registro de señales perdían frente al cierre (CLV −2,5 % en 43 señales) y el registro las sigue midiendo sin apostarlas.
- **Aceptable** y **No apostar** no salen. Siguen en los datos de la página, para ir añadiendo vistas: todas las cuotas que importan de cada partido (el Ganador y la línea principal de hándicap y de puntos, los dos lados, hasta 4 líneas alternativas o de un equipo donde alguien ve valor y, en el fútbol, los tres resultados), cada una con su nivel, su veredicto (cumple la regla, de prueba, sin validar, descartada, poca ventaja o sin valor) y el dinero de Betfair; la ficha de cada partido de fútbol; las reglas, y el resumen del registro de señales y de la banca de la app. La ficha de los partidos de la NBA (predicción del modelo, descanso, últimos resultados, plantilla…) se quitó con el modelo el 13/12/2026; las dudas de lesión siguen como aviso en cada cuota.
  - **Ficha del partido, fútbol:** las tres cuotas del 1X2 de bet365 frente a Betfair, con la probabilidad de cobrar (con el pago anticipado) y la ventaja de cada una; el margen de cada casa y el dinero de Betfair a la mejor cuota; la forma de cada equipo según ESPN (si la da); el resultado de la regla en esa liga en el backtest.

    Es contexto, no señal: en los estudios de la NBA y del fútbol ninguno de estos factores gana a la cuota de cierre (ver [ESTUDIO.md](ESTUDIO.md)).
- **Tus apuestas** no se apuntan en la página: «Ya la he apostado» y «Mis apuestas» se quitaron en diciembre de 2026 para dejarla sencilla. Lo que apuestes y cómo te va, cuéntalo por el chat con el asistente: lo usa para el estudio.

## Registro de señales (`docs/senales.json`)

Para saber qué funciona no hace falta apostarlo todo: basta con apuntar cada señal y medir su CLV. En cada ejecución, `nbavalue/signals.py`:

- **apunta** las cuotas de bet365 de partidos que aún no han empezado donde Betfair sin margen ve al menos un 1 % de ventaja (Ganador, hándicap y puntos totales del partido —estos dos, solo con Betfair de OddsPapi—, y el 1 o el 2 del fútbol con el pago anticipado; el empate y las cuotas sin la oferta, no) y que pasan los filtros de seguridad de las ganadoras, se propongan o no. Vale la primera vez que la vio la página; si se vuelve a ver, se guarda aparte la última cuota. Las cuotas de más de 3 h (`cuotas_de`: en el fútbol, las de su consulta; en la NBA, las reutilizadas de una consulta anterior cuando la ejecución la pide el fútbol) se apuntan con su hora, pero la app no las apuesta;
- **mide el CLV** cuando el partido ya tiene cuotas de cierre en `resultados.json`: la cuota frente a la probabilidad de cierre sin margen de bet365 (con el empate exacto y la oferta +20, como el EV; en el fútbol, el pago anticipado se recalcula con la probabilidad de cierre, como en el backtest). Sin cierre en 5 días, queda sin medir; a los 120 días, se borra;
- **guarda el dinero de Betfair** cuando salió la señal (`bf_margen`, el margen del mercado en la bolsa, y `bf_dinero`, lo que se podía apostar a la mejor cuota), para medir más adelante si el CLV depende de él;
- **la comprueba con Pinnacle a posteriori** (`signals.pinnacle`, gratis): cuando el partido ha terminado, pide el historial de Pinnacle, la casa de referencia, y guarda su probabilidad sin margen cuando se vieron las cuotas (`p_pin`; en el fútbol, a la hora de sus cuotas, `cuotas_de`) con la ventaja que daba a la cuota de la señal (`ev_pin`), y al cierre (`p_pin_cierre`, con el CLV frente a él, `clv_pin`). Si Pinnacle no da esa línea (pasa con las alternativas), `sin_pin`. Con `THE_ODDS_API_KEY`, en el fútbol y en el Ganador de la NBA se apunta además Pinnacle en el momento de decidir (`p_pin_vivo` y su ventaja con la oferta, `ev_pin_vivo`): de momento no decide nada, se mide. Una llamada por partido, unos 5 s. El resumen (`signals.pinnacle_summary`) parte el CLV según Pinnacle también viera ventaja o no: en el estudio del fútbol, +5,0 % cuando la veía y +1,0 % cuando no. Si en real pasa lo mismo, el siguiente paso es usar Pinnacle en directo para decidir: ya llega con The Odds API (`p_pin_vivo`) en los dos deportes;
- **resume** por tipo (Ganador, línea principal, alternativas, fútbol) y tramo: en el Ganador y el fútbol, «cumple la regla» (la página la dio por recomendada, con todos sus filtros; su CLV, con la cuota de ese momento) o no; en hándicap y puntos, ventaja desde `MIN_EV` o de 1 % a `MIN_EV`. CLV medio e intervalo del 95 % (orientativo). Cada partido y mercado cuenta una vez, porque sus líneas se mueven juntas. El estado solo se decide en las revisiones de 20, 50, 100, 200 y 400 partidos, con un 5 % de error repartido entre los 8 grupos y las 5 revisiones (Bonferroni): **funciona** desde 50 partidos si la cota inferior pasa de 0 (entonces se puede pasar a ganadora) y **no funciona** si la superior queda por debajo. Cada revisión se hace una sola vez, cuando llega, y su resultado se guarda en `senales.json` (`revisiones`): si se repitiera cuando las señales viejas salen de los 120 días, cambiaría la muestra y la corrección dejaría de valer.

El resumen va en los datos de la página, aunque ahora no se enseña. El tramo «cumple la regla» del Ganador y del fútbol es exactamente la regla de las ganadoras (`regla` y `cuota_regla` en cada señal): el registro la sigue validando con todas sus señales, no solo con las que apuestas. El archivo lleva una señal por línea para que los cambios se lean bien en git; no tiene datos personales.

### La banca de la app (100 €)

El registro también lleva la cuenta de lo que habría ganado la app apostando todo lo que propone, como un tipster:

- **Apuesta:** la primera vez que la página propone una cuota, como recomendada o de prueba, se apunta en su señal (`apuesta`) con la cuota de ese momento y un stake sobre una banca fija de 100 € (`signals.BANK`): las recomendadas, Kelly fraccionado (`KELLY_FRACTION`, medio Kelly) como en la página; las de prueba, el mínimo (`MIN_STAKE`). Si una prueba pasa luego a recomendada antes del partido, se apunta de nuevo como recomendada; al revés, no. El stake es sobre los 100 € iniciales, no sobre la banca del momento, para que cada apuesta pese lo mismo.
- **Liquidación:** 4 horas después del inicio, con `resultados.json` y las reglas de `nbavalue/bets.py` (prórroga, empate exacto, oferta +20 de la NBA y pago anticipado del fútbol). Sin resultado en 5 días queda «sin resultado» y no cuenta. Si hay resultado pero en 5 días no se puede comprobar la oferta (falta la jugada a jugada o el orden de los goles; solo pasa con apuestas que han perdido), cuenta como **perdida**: sacarla de los totales solo quitaría derrotas e inflaría el yield.
- **Resumen** (`signals.bank`, en los datos de la página y, plegado al final, en «Si sigues la app»): banca (100 € + beneficio), beneficio, apostado, **yield = beneficio / apostado**, acierto (ganadas / ganadas y perdidas), cuota media, CLV medio con la cuota apostada, beneficio esperado (Σ stake × EV) y caída máxima (la mayor bajada de la banca desde su máximo); en total y por tipo (recomendadas y de prueba), con las 15 últimas apuestas.
- Las señales con apuesta no se borran a los 120 días, para que los totales no cambien; el resumen por tipo de señal mira solo las de los últimos 120 días.
- Las apuestas de antes de que existiera la banca (del 11/12/2026 a las 16:08 UTC, cuando empezó el registro de señales, al 12/12 a las 22:25 UTC) se apuntaron a mano repasando las versiones publicadas de la página, como lo habría hecho cada ejecución, menos la prueba ORL @ PHI Menos de 204,5, que salió por un fallo ya arreglado.

Con pocas apuestas el beneficio y el yield son sobre todo suerte: para saber si la app acierta, mira antes el CLV y compara el beneficio con el esperado.

## Liquidación y CLV (`resultados.json`)

Cada ejecución publica en `docs/resultados.json` los resultados y las cuotas de cierre de los últimos **21 días** (`nbavalue/cloud.py`). Con ellos:

- **se liquidan las apuestas de la banca de la app**, con las reglas de `nbavalue/bets.py`:
  - prórroga incluida o no, según el mercado (sin prórroga = suma de los cuatro cuartos);
  - ganador empatado a tiempo reglamentario, push en líneas enteras de hándicap o total: devuelta;
  - ganador con la oferta +20 activa: si se pierde, se mira la ventaja máxima del equipo en la jugada a jugada y se da por ganada si llegó a +20; si ESPN no da la jugada a jugada, solo cuenta la ventaja al final de cada periodo: si ya llegó a +20 se da por ganada y, si no, se espera a la jugada a jugada (un resultado sin ella se vuelve a pedir a ESPN cada 6 h) y a los 5 días se cuenta perdida;
  - fútbol, resultado final: el 1 o el 2 ganan si el equipo gana o, con el pago anticipado, si llegó a ir dos goles por delante (los goles salen de ESPN); el empate, solo con empate. Sin la secuencia de goles, si el equipo marcó menos de dos, perdida; si no, se espera y a los 5 días se cuenta perdida.
- **se mide el CLV** de las señales y de las apuestas de la app: `resultados.json` trae la cuota de cierre de bet365 (último precio activo antes del inicio) de los dos lados de cada mercado de ganador, hándicap y total de partido completo, y de los tres resultados del 1X2 del fútbol. Se les quita el margen y **CLV = probabilidad de cierre sin margen × cuota − 1**, más la oferta +20 si la tenía. Comparar las cuotas tal cual (cuota / cierre − 1) inflaría el CLV con todo el margen de bet365, unos 4–6 puntos. Sin el otro lado del mercado, el CLV queda en blanco.

## Ejecución en local (opcional)

No hace falta, pero sigue siendo posible: `pip install -r requirements.txt`, copia `.env.example` a `.env` con tu `ODDSPAPI_KEY` y usa:

- `python -m nbavalue report`: informe en `reports/value_AAAAMMDD_HHMM.html` (y CSV); `--no-open` evita que se abra solo. Opciones: `--min-ev 0.05`, `--all`, `--no-ref` (ahorra una petición), `--refresh-odds`.
- `python -m nbavalue show`: vuelve a abrir el último informe sin gastar peticiones.
- `python -m nbavalue account`: casas y props que incluye tu plan (no gasta peticiones).
- `python -m nbavalue historico --season 2025-26`: descarga una temporada de ESPN en `historico/` (ver «Histórico de ESPN»).
- `python -m nbavalue backtest-cuotas`: ver "Backtest con cuotas reales".
- `python -m nbavalue futbol`: estudio de fútbol, ver "Estudio de fútbol".

Ojo: cada `report` local gasta peticiones del mismo presupuesto mensual que usa la nube.

## Sistema a largo plazo (banca inicial 10 €)

### 1. Nota de cada selección: por qué es buena y por qué no
Cada cuota recibe una puntuación de 0 a 100, una nota y un veredicto, que van en los datos de la página; el CSV del informe trae además los motivos a favor y en contra (`a_favor`, `en_contra`) y el veredicto con su motivo (`veredicto`, `motivo`).

| Criterio | Puntos |
|---|---|
| EV (hasta un +10 %) | hasta +25 |
| Precio de Betfair (la referencia sharp) | +30 |
| Referencia Kalshi/Polymarket (si se añaden a `REF_BOOKMAKER`) | +8 y como mucho nota C |
| Betfair **por sí solo** ve un EV ≥ `MIN_EV` (con su probabilidad sin margen y la oferta +20 si aplica) | +15 |
| Cuota entre 1,5 y 3,5 / por encima de 3,5 | +10 / −10 |
| Probabilidad ≥ 45 % / < 20 % | +5 / −5 |
| Aviso de lesión (jugador o titular en duda) | −15 |
| Prop de jugador o mercado de cuarto/mitad | −5 |

- **Nota:** si se cumple la regla validada, A (≥ 60 puntos) o B (el resto: dudas de lesiones, cuota alta…). Si no, C (≥ 20) o X. **A o B = «ganadora».** La puntuación solo ordena: una duda de lesión baja de A a B, pero no quita la ventaja medida.
- **Como mucho C** (se ve en el informe, nunca entra en el plan):
  - cualquier mercado que no sea el **Ganador del partido** (hándicaps, totales, líneas alternativas, props, cuartos): la ventaja de Betfair solo se ha medido en el Ganador, y en el resto Betfair mueve poco dinero;
  - la referencia es Kalshi o Polymarket: su ventaja frente a bet365 no está validada.

  Los backtests coinciden en que solo la regla de Betfair gana al cierre.
- **Descartada (X)** si se cumple cualquiera de estas condiciones:
  - EV menor que `MIN_EV`;
  - cuota fuera de 1,30–`MAX_ODDS`;
  - Betfair y bet365 sin margen discrepan más de 12 puntos (precio erróneo o retirado).

  Sin precio de Betfair la cuota ni se valora (props de jugadores, cuartos y mitades).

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

bet365.es paga la apuesta sencilla pre-partido al **ganador** si el equipo llega a +20 en cualquier momento, aunque luego pierda ([condiciones](https://www.bet365.es/promos/es-es/home/nba-early-payout-offer); solo clientes elegibles, compruébalo en *Ofertas*). bet365 la renueva cada pocos meses, así que la app la da por hecha (`NBA_OFERTA_20=1`; ponlo a 0 si desaparece o no te la ofrecen) y suma esa probabilidad al cobro: entre un 0,8 % y un 1,7 % según la cuota, medida en 2.547 partidos. En cuotas de 2,5 a 5 vale de +3 % a +7 % de EV. No basta por sí sola (el margen de bet365 en el ganador ronda el 6 %), pero suma a las señales de Betfair. Si haces *cash out* total, la oferta no se aplica.


## Avisos al móvil

Cuando una ejecución propone apuestas nuevas (las que entran en la banca de la app: `signals.new_bets`), `nbavalue/avisos.py` publica un aviso en [ntfy](https://ntfy.sh) en el canal del secreto `NTFY_TOPIC`:

- **título:** cuántas son («Apuesta nueva: 1 recomendada», «Apuestas nuevas: 1 recomendada y 2 de prueba»);
- **una entrada por apuesta:** qué se apuesta, la cuota y, en las recomendadas, **desde qué cuota aún vale** (por debajo ya no llega a `MIN_EV`) y el importe en % de la banca; en las de prueba, el mínimo. Debajo, el partido y la hora;
- con alguna recomendada suena y vibra (prioridad alta); si solo son de prueba, llega sin sonido. Tocar el aviso abre la página.

Una apuesta se avisa una vez: cuando la app la propone. Si una de prueba pasa a recomendada, se avisa otra vez. Si falla la actualización, el workflow avisa por el mismo canal con el enlace al registro. Sin `NTFY_TOPIC` no se avisa de nada.

El nombre del canal es la única llave: quien lo sepa puede leer los avisos (no publican nada tuyo, solo las apuestas que ya están en la página pública). Por eso va en un secreto y es largo y aleatorio.

## Presupuesto de peticiones

`report` usa `/v4/odds-by-tournaments`, que devuelve **todos los partidos NBA con todos sus mercados en una sola petición por casa**:

- Cada informe gasta **1 petición** (bet365) con `THE_ODDS_API_KEY`, que da Betfair y Pinnacle del Ganador (1 crédito, en la caché como las de OddsPapi); sin ella, 2: bet365 y Betfair. Cada referencia extra de `REF_BOOKMAKER` suma una; con `--no-ref` se queda en 1.
- Las cuotas de cierre de `resultados.json` gastan **1 petición al día** (`/v4/fixtures`, lista de partidos terminados, en la primera ejecución del día); el historial de cada partido (`/v4/historical-odds`) es gratis, aunque tarda 5 s por partido. Los partidos con señales que esperan su cierre se piden por su id, primero y aunque no estén en esa lista (la fase final de la Copa NBA va en otro torneo, y la lista pedida de madrugada aún no trae los partidos de esa noche).
- **Cuándo:** la NBA solo pide cuotas cuando un partido entra en su ventana (de 30 min a 2 h antes, `nbavalue/horario.py`); los días sin partidos no gasta nada.
- El catálogo de mercados y el de equipos se cachean (7 y 30 días).
- **Copa NBA:** la fase final (cuartos, semifinales y final, en diciembre) no viene en el torneo de la liga regular (`NBA_TOURNAMENT_ID=132`). Si ESPN tiene partidos que empiezan en las próximas 12 h y OddsPapi no los trae, el informe lo dice en el registro, busca los otros torneos NBA con partidos (`/v4/tournaments`, 1 petición, caché de 3 días) y pide también sus cuotas (1 petición más por casa). El resto del año no gasta nada.
- Repetir el informe en menos de `ODDS_CACHE_MINUTES` minutos no gasta nada.
- La NBA pide unas 3 o 4 veces por noche (1 petición) más 1 al día de cierres: unas 140 al mes.
- **Fútbol** (`FUTBOL=1`): 1 petición de bet365 por consulta (todas las ligas) y, sin `THE_ODDS_API_KEY`, 1 de Betfair por cada 3 ligas, cuando sus partidos lo piden (de 30 min a 2 h antes), solo las ligas que juegan en las próximas 2 h. Antes de pedirlas deja 5 peticiones por día que queda del mes (hoy incluido) para la NBA y 2 por día que falta para el fútbol: si no llegan, no hay fútbol. Unas 67 al mes. Los goles (ESPN) y el cierre (`/v4/historical-odds`) son gratis.
- En total unas 206 de 240 al mes y unos 235 créditos de The Odds API de 500 (simulado en `nbavalue/horario.py` con los calendarios reales del 15/12 al 14/01). Sin `THE_ODDS_API_KEY`, Betfair costaría otra petición por consulta y no cabe: habría que volver a consultar de 1 a 4 h antes (`CONSULTA_ANTES_H`).
- `MONTHLY_REQUEST_BUDGET` corta las llamadas antes de llegar al límite. El consumo real se lee de `/v4/account`, que es gratuito.

## Cómo se calcula el valor

1. **Probabilidad: la de la referencia sin margen.** Las casas de `REF_BOOKMAKER` (por defecto solo Betfair Exchange, la única con CLV positivo en el backtest). Para cada selección se usa la primera que tenga un precio fiable. Sus cuotas sin margen son la probabilidad, que ya incluye lesiones, alineaciones, descanso y forma. En Betfair, una bolsa, el margen de un mercado de dos resultados es la distancia entre comprar y vender: vender un lado es comprar el otro, así que el precio justo de cada lado es el **punto medio**, (1/b1 + 1 − 1/b2) / 2 (`probability.devig_mid`, desde el 15/12/2026). El reparto proporcional (método multiplicativo, el de las casas de apuestas, que se usaba antes) deja al no favorito por encima de ese punto medio: con Betfair a 4,60 y 1,26, 21,5 % en lugar de 21,2 %, 1,4 puntos de ventaja de más a cuota 4,3, justo donde están casi todas las recomendadas. Con un margen del 1,6 %, como el de los Wizards del 14/12, la diferencia es de 2 puntos de ventaja a cuota 4,5; con un margen del 0,5 %, unos 0,6 puntos. En el backtest no acierta más que el proporcional (log loss igual), pero con la regla de la app quita 2 apuestas de cada 25–27 y las que quedan tienen el mismo CLV o algo mejor (ESTUDIO.md, «Salir del modo prueba»). bet365 (para comparar), Pinnacle y el 1X2 del fútbol siguen con el proporcional: en el fútbol, con tres resultados, el punto medio no es tan sencillo y la regla ya se probó con el proporcional y con el de potencia (ESTUDIO.md). Se descartan los mercados cuya suma de probabilidades supera 1,06: en las bolsas son órdenes de relleno (1.01 en ambos lados) sin liquidez.

   - Pinnacle: OddsPapi da gratis su historial de los partidos terminados de la NBA (lo usa el estudio `backtest-cuotas`). En el momento de decidir llega con The Odds API, en la misma llamada que Betfair: se apunta (`p_pin_vivo`), no decide.
   - **Dinero en Betfair:** OddsPapi da con cada precio de Betfair su libro de órdenes (`exchangeMeta`): la mejor cuota a favor y en contra y el dinero de cada una. Se guarda en `bf_dinero`, `bf_venta` y `bf_dinero_venta`, que van en los datos de la página. The Odds API no lo da: con ella no hay `bf_dinero`. El margen de Betfair en el mercado decide si su precio es fiable (`BF_MAX_MARGIN`).
   - **Kalshi y Polymarket** (opcionales) tienen poca liquidez: solo se usan si su probabilidad coincide (±3 puntos) con la de bet365 sin margen en esa misma línea, y nunca pasan de nota C.
   - En la práctica Betfair solo tiene precio fiable en el ganador del partido.
   - **Sin precio de la referencia, la cuota no se valora:** las props de jugadores, los cuartos y las mitades (Betfair no los cotiza) no salen.
   - **Líneas enteras** de hándicap y de puntos: la probabilidad sin margen es la de ganar si no hay empate (el empate devuelve la apuesta). El EV sale algo inflado, unos 3 céntimos por cada euro de EV; el Kelly es el mismo.
2. **Lesiones** (`injuries.py`): parte de ESPN (gratis, sin clave, caché de 30 min), revisado en cada `report`. No cambian la probabilidad, porque el precio de Betfair ya las recoge: solo avisan.
   - Impacto de cada baja ≈ 0,2 · (Game Score por 36 min − 8) · minutos/36, con sus últimos 10 partidos. Una estrella vale unos 3–4 puntos de margen y un rotacional unos 0–0,5.
   - Solo cuentan los jugadores que venían jugando (2 de los últimos 4 partidos del equipo). Las bajas largas ya están en las cuotas.
   - Un jugador en duda (Day-To-Day, Questionable, Doubtful…) que vale 1,5 puntos o más pone un aviso ⚠ «Duda: …» en todas las cuotas de su partido: la cuota se moverá cuando se sepa si juega. Resta 15 a la puntuación. Una baja segura (Out) no avisa: ya está en el precio.
3. **Valor**:
   - EV: $EV = (p + p_{+20})·cuota − 1$, donde $p_{+20}$ es la probabilidad de ir +20 y perder (solo con la oferta activa, en el ganador).
   - Stake: Kelly fraccionado (`KELLY_FRACTION`) sobre la banca actual, contando la oferta.

**Sin modelo propio.** Hasta el 13/12/2026 la app tenía además un modelo de equipos, de jugadores y de alineaciones que se mezclaba con la referencia. Se quitó: acertaba menos que bet365 sin margen en los tres mercados y cualquier peso le quitaba ventaja a la regla de Betfair (ver «Backtest con cuotas reales» y [ESTUDIO.md](ESTUDIO.md)). Cada informe se guarda completo en `reports/value_*.csv` (con la nota y los motivos de cada selección); los datos de la página llevan las cuotas que importan de cada partido con su veredicto (`html_report.candidates`), y la página enseña las recomendadas y las de prueba.

## Limitaciones conocidas

- **Props de jugadores**: no se valoran. Betfair no las cotiza y, sin modelo, no hay probabilidad con la que compararlas.
- **Lesiones**: el impacto es una estimación de la producción en caja y solo decide qué dudas avisan. ESPN puede ir con retraso respecto al parte oficial de la NBA: revisa los avisos ⚠ cerca del inicio.
- **Convención del hándicap**: se asume que el hándicap del catálogo aplica al participante 1. Se comprueba automáticamente contra el favorito del moneyline y se corrige el signo si está invertido (avisa con `[aviso]`).
- **bet365 limita cuentas ganadoras.** Ninguna regla es rentable sin validarla: guarda los CSV y compara tus cuotas con las de cierre (CLV) antes de apostar dinero real.

## Histórico de ESPN

`python -m nbavalue historico --season 2025-26` descarga una temporada de ESPN (resultados, caja de cada jugador y, cuando las hay, líneas de cierre) y la guarda en CSV en `historico/` (`--export` cambia la carpeta). El workflow *historico* lo hace con la temporada actual (la única que lee el código; a mano, las que se le pidan) y la sube al repositorio. Con estos datos se hicieron los estudios de contexto de [ESTUDIO.md](ESTUDIO.md) (casa o fuera, descanso, forma, lesiones) y el banco de pruebas del antiguo modelo, que se quitó con él.

## Backtest con cuotas reales

`python -m nbavalue backtest-cuotas` descarga gratis (`/v4/historical-odds`, sin gastar cuota) el historial de bet365, Pinnacle y Betfair de cada partido terminado: bet365 y Pinnacle en una llamada y cada lado del Ganador de Betfair en otra (se les quita el margen con los dos lados, como en la app). Solo `/v4/fixtures` gasta 1 petición; con `--solo-cache` usa los partidos terminados que ya están en la caché del informe diario (sus últimas 3 semanas) y no gasta ninguna. El historial se guarda en `data/historical/` y cada ejecución solo descarga los partidos nuevos (y añade Pinnacle o el segundo lado de Betfair a los que no los tengan), a unos 16 s por partido.

En la nube corre el workflow *cuotas* (a mano o al cambiar `nbavalue/backtest_cuotas.py` en main; nunca dos a la vez; si coincide con el informe diario, que usa la misma clave, el cliente espera y reintenta cuando la API responde RATE_LIMITED): usa `--solo-cache`, lleva `MONTHLY_REQUEST_BUDGET=0` para que ninguna llamada de pago pueda pasar y guarda el historial en su propia caché, así que la muestra crece en cada ejecución. A mano se le puede dar una fecha, «desde» (*Actions → cuotas → Run workflow*): entonces pide la lista de partidos terminados desde ese día (1 petición) y descarga el historial de los que falten, para no quedarse en las 3 semanas de la caché. Además de lo de abajo, escribe `reports/cuotas_otras_casas.md` («qué dicen las otras casas»): el log loss de bet365, Pinnacle y Betfair en la línea principal, con la diferencia con bet365, su intervalo bootstrap por partido (sin intervalo con menos de 10 partidos) y «*» si aguanta la corrección de Holm; la regla de Betfair en el Ganador partida por lo que dice Pinnacle en el mismo momento; la regla con Pinnacle de referencia en cada mercado, y la regla de Betfair en el Ganador según las horas antes del inicio a las que se decide (12, 7, 4, 3, 2, 1 y 0,5), en toda la muestra (exploratoria) y solo con los partidos posteriores a la elección de la regla (10/12/2026, confirmación). El informe se sube al repositorio con los ids de los partidos usados. Los resultados están en [ESTUDIO.md](ESTUDIO.md) («Otras casas, el dinero y el volumen»).

Compara con los precios reales de bet365 a la hora del informe (`--decision-hours`, por defecto 7 h antes del inicio). Mide dos cosas:

- **Precisión** (log loss, menor es mejor) de bet365 sin margen, en la decisión y al cierre, y de Betfair.
- **EV al cierre** de cada regla de apuesta: $EV = p_{cierre}\cdot cuota - 1$, es decir, el CLV. Predice el beneficio real con mucho menos ruido que el propio beneficio: en 98.000 partidos de fútbol, el beneficio sube uno a uno con el CLV ([Sackfield, 2026](http://open-familyoffice.com/research/closing-line-value/index.html)).

Resultado con los partidos del 20 oct al 12 dic 2026 (ejecución del 13/12, la última que medía el modelo de equipos, sin lesiones), línea principal de cada partido 7 h antes del inicio; n = selecciones:

| Mercado | n | bet365 | Modelo | Mezcla w=0,1 | Mezcla w=0,35 |
|---|---|---|---|---|---|
| Ganador | 536 | **0,6031** | 0,6381 | 0,6044 | 0,6098 |
| Hándicap | 316 | **0,6934** | 0,7373 | 0,6954 | 0,7026 |
| Total | 570 | **0,6935** | 0,7141 | 0,6940 | 0,6968 |

- **Modelo frente a mercado:** el modelo es peor que bet365 sin margen en los tres mercados.
- **Peso del modelo:** subir su peso empeora la mezcla en los tres mercados; el óptimo es 0. Por eso se quitó el modelo.
- **Referencia:** Betfair parece algo más preciso que bet365 en el mismo instante. En el informe del 15/12/2026 (341 partidos, Betfair con sus dos lados), en el Ganador: 7 h antes, log loss 0,6577 frente a 0,6599 (280 selecciones; diferencia −0,0022, IC −0,0064 a +0,0019); al cierre, 0,6551 frente a 0,6581 (−0,0030, IC −0,0072 a +0,0012). Va en la dirección esperada, pero ninguna diferencia se distingue del azar.
- **Apostar con el modelo contra bet365:** todas las reglas pierden al cierre, entre un −0,9 % y un −9,6 %. En totales y hándicaps quedan como apostar todo sin elegir (−6,7 % y −6,9 %), o peor.
- **Apostar cuando Betfair ve valor en bet365** (sin modelo): es la única regla con EV al cierre positivo en la muestra. En el informe del 15/12/2026 (Betfair con el punto medio de sus dos lados; de 130 a 153 partidos medidos por hora): 7 h antes, +14,6 % en 7 apuestas, y +11,7 % en 3 con ventaja ≥ 3 %; media hora antes, +10,5 % en 17, y +17,2 % en 10 con ≥ 3 %. Con un 10 % de modelo caía a −1,4 % (41 apuestas, con los 314 partidos que valoraba el modelo). Es la base de las recomendadas, pero son cifras dentro de la muestra con la que se eligió la regla: solo los partidos posteriores al 10/12 la confirman, y aún no hay ninguno con apuesta. La tabla por hora de decisión está en [ESTUDIO.md](ESTUDIO.md).

Sin el modelo, el estudio ya no mide ni el modelo ni sus mezclas, y cuenta también los partidos de los primeros días de la temporada, que antes se saltaba porque el modelo necesitaba 30 partidos jugados para ajustarse.

Qué dice la literatura y cómo se aplica:

| Hallazgo | Fuente | Aplicación |
|---|---|---|
| El cierre de un mercado sharp es la mejor estimación de la probabilidad, y ganarle predice el beneficio. | [Pinnacle](https://www.pinnacle.com/betting-resources/en/betting-strategy/using-the-closing-line-to-test-your-skill-in-betting/7e6jwjm5ykejuwkq); [Sackfield 2026](http://open-familyoffice.com/research/closing-line-value/index.html) | El CLV es el indicador del registro de señales y del backtest. |
| Las casas blandas se pueden batir con las probabilidades del consenso del mercado, sin modelo propio, pero limitan las cuentas ganadoras. | [Kaunitz et al. 2017](https://arxiv.org/abs/1710.02824) | El valor lo tiene que ver la referencia (+15 y requisito para A/B). |
| En la NBA, la línea de apertura falla cuando falta un jugador importante; al cierre el sesgo ha desaparecido. | [Player absence and betting lines in the NBA](https://www.sciencedirect.com/science/article/pii/S1544612315000227) | Las lesiones no cambian la probabilidad: el precio de Betfair ya las recoge. Las dudas de jugadores importantes avisan y restan 15. |
| Para apostar importa más la calibración que el acierto: con un modelo NBA, elegir por calibración dio +34,7 % de ROI frente a −35,2 %. | [Walsh y Joshi 2024](https://www.sciencedirect.com/science/article/pii/S266682702400015X) | La probabilidad es la de Betfair sin margen, calibrada por el mercado, no la de un modelo propio. |
| Kalshi muestra sesgo favorito-longshot: los contratos baratos ganan menos de lo que cuestan. | [Bürgi, Deng y Whelan 2025](https://cepr.org/voxeu/columns/economics-kalshi-prediction-market) | Las cuotas por encima de 3,5 restan 10 y `MAX_ODDS` queda en 5. |
| Quitar el margen de bet365 en el ganador NBA: el método multiplicativo es el más preciso. | [vigged, 725.000 resultados](https://vigged.com/learn/de-vig-methods) | Se mantiene el método multiplicativo. |
| Con probabilidades estimadas, el Kelly completo sobreapuesta; medio Kelly o menos rinde más. | [Baker y McHale 2013](https://doi.org/10.1287/deca.2013.0271) | El workflow usa medio Kelly (`KELLY_FRACTION=0.5`; 0,25 por defecto en local). |

## Fútbol en el informe diario

Con `FUTBOL=1` (activado en el workflow), el informe añade el resultado final (1X2) de la Premier League, LaLiga, la Serie A, la Bundesliga, la Ligue 1 y la Championship (`nbavalue/futbol_diario.py`). Son ligas con el pago anticipado en bet365.es y backtest; la Eredivisie y la Primeira no tienen la oferta en bet365.es y la Segunda División sí, pero no pasa el backtest (ver [ESTUDIO.md](ESTUDIO.md), «Más alcance»):

- **Cuotas:** las de bet365.es y Betfair Exchange de las ligas que juegan en las próximas 4 h según ESPN, cuando un partido entra en su ventana (1–4 h antes). Se guardan en `docs/futbol.json`, un partido por línea, con la hora de las de cada partido. La página solo usa las de menos de 4 h; si tienen más de 3 h, cada apuesta dice de cuándo son: antes de apostar, comprueba que bet365 sigue pagando la cuota mínima.
- **Ventaja:** la lógica de las ganadoras con los tres resultados. Betfair sin margen (1, X y 2) frente a la cuota de bet365, más el **pago anticipado** de bet365: si tu equipo se pone dos goles por delante, la apuesta se paga como ganada aunque luego no gane. Esa probabilidad sale del estudio: entre un 1,2 % y un 2,2 % según la probabilidad de ganar.
- **Nivel** (`selection.football_rule`), con al menos `MIN_EV` y los filtros de seguridad (cuota entre 1,30 y `MAX_ODDS`; Betfair y bet365 sin margen a menos de 12 puntos):
  - **Recomendada** en la Premier League, LaLiga, la Bundesliga, la Ligue 1 y la Championship con cuota de 2,50 o más. En el backtest la regla con la oferta gana al cierre en las cinco con las dos referencias (Betfair 2024-26 y Pinnacle 2019-26), con el intervalo del 95 % por encima de 0;
  - **De prueba** en la Serie A (gana menos al cierre y no todas las temporadas), con cuota por debajo de 2,50 (casi sin casos en el backtest) y cuando Betfair tiene poco dinero en el partido (margen del 1X2 en la bolsa del 4 % o más: en el estudio, ahí Betfair acierta mucho menos que Pinnacle y la regla casi no gana al cierre). Como mucho 6 al día (4 hasta el 16/12/2026), una por partido, con el importe mínimo;
  - **El empate** no tiene oferta y bet365 le cobra 5–6 puntos de margen: casi siempre «No apostar»;
  - **de un 1 % a `MIN_EV`, de prueba** (desde el 16/12/2026; antes solo se apuntaba en el registro de señales): en el backtest de fútbol ese tramo gana al cierre (+1,5 % [+1,0; +2,0] con Betfair, unas 10 apuestas por semana) y en el registro también (+4,1 % en sus 8 señales el 15/12). Entra en el mismo tope de pruebas de fútbol (6 al día); primero las de más ventaja.
- **Contexto:** jugar en casa o fuera, la forma, el puesto en la tabla y el momento de la temporada no cambian el nivel. En el estudio ya están en la cuota de cierre y la regla gana igual en todos los grupos. La ficha enseña la forma de ESPN como contexto.
- **La oferta:** sin el pago anticipado el estudio no ve ventaja (CLV −4 %), así que toda la ventaja es la oferta. Apuesta solo si el partido muestra «Pago anticipado» en bet365.es. Si bet365 la quita o no te la ofrece, pon `FUTBOL_PAGO_ANTICIPADO=0` (deja de sumarla y, con ella, desaparecen casi todas las pruebas) o `FUTBOL=0`.
- **Resultados y cierre:** cuando el partido termina, `resultados.json` guarda los goles y la ventaja máxima de cada equipo (de ESPN) y la cuota de cierre de bet365 de los tres resultados. Con eso la app (el registro de señales, en el workflow) liquida la apuesta y calcula el CLV, y mide el tipo «Fútbol».
- **Peticiones:** 2 o 3 por consulta, unas 2 consultas los días con partidos: unas 60 al mes, con una reserva fija para la NBA (ver «Presupuesto de peticiones»).

## Estudio de fútbol

`python -m nbavalue futbol` prueba la regla de las ganadoras en el 1X2 de ocho ligas europeas, sin gastar peticiones:

- **Cuotas:** las de bet365, Betfair Exchange y Pinnacle desde 2019/20, con su cierre y el resultado, en los CSV gratuitos de [football-data.co.uk](https://www.football-data.co.uk/data.php).
- **Goles:** el orden de los goles sale de ESPN. Sirve para medir el «Pago anticipado» de bet365, que paga el 1 o el 2 si el equipo se pone dos goles por delante.
- **Informe:** escribe `reports/futbol_backtest.md`.
- **Sondeo de OddsPapi:** con `--oddspapi` mira además qué ligas tienen ahora bet365.es y Betfair y qué señales hay. Gasta como mucho 7 peticiones y no sigue si no deja las reservas de la NBA y del fútbol para el resto del mes.

En la nube corre el workflow *futbol*:

- se lanza a mano o al cambiar `nbavalue/futbol.py`;
- el sondeo solo se hace si se pide al lanzarlo o si el commit lleva `[oddspapi]`;
- el informe sale en la página de la ejecución y en el artefacto «futbol».

El informe también mide **qué dicen las otras casas** («Qué dicen las otras casas»): qué fuente acierta más antes del partido y al cierre (bet365, Betfair, Pinnacle y la media de unas 40 casas), si Betfair acierta menos cuando tiene poco dinero (por tramos de su margen) y la regla con la oferta partida por si Pinnacle y la media también ven ventaja, por si bet365 da la cuota máxima del mercado, por lo que se aleja de la media y por la dispersión entre casas.

Las conclusiones están en [ESTUDIO.md](ESTUDIO.md). Con ellas el fútbol entra en el informe diario: recomendada en cinco ligas y de prueba en la Serie A y por debajo de 2,50 (ver «Fútbol en el informe diario»). El informe también parte la regla por liga y temporada y por contexto (casa o fuera, cuota, forma, puesto, descanso y momento de la temporada), y mide si el cierre ya incluye cada factor.

## Tests

```bash
python -m pytest -q
```

Son pruebas offline: usan datos NBA sintéticos y respuestas de OddsPapi con el esquema documentado.
