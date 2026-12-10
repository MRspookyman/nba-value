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

### Literatura y contexto

- **Apostar contra el consenso del mercado** ([Kaunitz, Zhong y Kreiner 2017](https://arxiv.org/abs/1710.02824)):
  - +3,5 % de retorno en 56.435 apuestas simuladas;
  - +6,2 % en 672 apuestas reales;
  - las casas les **limitaron las cuentas en pocos meses**. Es la misma lógica que la regla de Betfair.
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

Todo se ejecuta en GitHub Actions a las 18:00 y a las 23:00 (hora de Madrid en invierno), sin tu PC. Gasta unas 125 peticiones al mes de las 250 del plan gratuito. La clave de OddsPapi va en el secreto `ODDSPAPI_KEY` del repositorio.

### Rutina (a las 18:00 y a las 23:00)

1. Abre la página (pestaña *Hoy*). Si no hay apuesta, ese día no se apuesta. Será lo más habitual.
2. Para cada apuesta del plan (solo notas A/B, y todas tienen respaldo de Betfair):
   - abre el partido en bet365 y busca el mercado que indica la página (casi siempre el **Ganador**);
   - si la cuota es **igual o mayor que la mínima** que indica la página, apuesta el importe indicado como **sencilla**: nada de combinadas, *Crear apuesta* ni *cash out*;
   - si la cuota ha bajado, no apuestes: la ventaja suele desaparecer justo así.
3. Pulsa **Ya la he apostado** en la página y pon la cuota real. Se guarda en tu navegador; exporta una copia de vez en cuando desde *Mis apuestas*.
4. No hagas nada más. La liquidación (incluida la oferta +20), el CLV y las pausas se calculan en la página con los resultados que publica la nube.

### Control del riesgo (automático)

- **Stake:** medio Kelly sobre la banca actual. Con 10 € suele quedar entre 0,10 y 0,50 € por apuesta.
- **Pausa** si la banca cae a 5 €, o si tras 50 apuestas el CLV medio es negativo.
- **Avisos** con una caída del 30 % desde el máximo, con un CLV por debajo de −2 % tras 30 apuestas, o si el beneficio real va muy por debajo del esperado.

### Qué esperar

- **Validación:** unas 50 apuestas, es decir, 2–4 meses.
- **Beneficio esperado:** de céntimos a pocos euros, por ejemplo 15 apuestas al mes × 0,30 € × un 5 % de ventaja ≈ +0,25 € al mes. Con 10 € esto es una **prueba del método**, no una fuente de ingresos.
- **Si tras 50 apuestas el CLV es positivo:**
  - se puede plantear subir la banca;
  - el stake crece con ella, porque Kelly es proporcional a la banca.
- **Señal de alarma: bet365 limita tu stake máximo.** Si pasa, se acaba la estrategia en esa cuenta.

### Fuera del plan, salvo que la evidencia cambie

- Apuestas del modelo propio, props, cuartos y líneas alternativas.
- Referencias de Kalshi y Polymarket, y apuestas combinadas.
- Seguir los movimientos de bet365.
- Recuperar pérdidas subiendo el stake.
