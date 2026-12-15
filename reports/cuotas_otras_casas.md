## NBA: qué dicen las otras casas (historial gratuito de OddsPapi)

341 partidos terminados; 340 con cuotas de Pinnacle. Decisión 7 h antes del inicio; cierre = última cuota antes del inicio. Probabilidades sin margen: bet365 y Pinnacle, método proporcional; Betfair, el punto medio entre comprar y vender cada lado (con sus dos lados). Todo es exploratorio: se mira la misma muestra con la que se eligió la regla.

IC 95 % bootstrap por partido entre paréntesis; «(–)»: menos de 10 partidos, sin intervalo. «*»: distinto de cero también con la corrección de Holm sobre todas las celdas con intervalo de la tabla; sin «*», no se distingue del azar aunque el intervalo no cruce el cero.

### ¿Qué casa acierta más? (línea principal, log loss: menos es mejor)

Mismas selecciones para todas las fuentes de cada fila. Diferencia con bet365: negativa = acierta más que bet365.

| Mercado | Momento | Selecciones | bet365 | Pinnacle | Betfair | Pinnacle − bet365 | Betfair − bet365 |
|---|---|---|---|---|---|---|---|
| moneyline | decisión | 280 | 0,6599 | 0,6574 | 0,6577 | −0,0025 (−0,0069 a +0,0017) | −0,0022 (−0,0064 a +0,0019) |
| moneyline | cierre | 280 | 0,6581 | 0,6554 | 0,6551 | −0,0027 (−0,0073 a +0,0016) | −0,0030 (−0,0072 a +0,0012) |
| spread | decisión | 372 | 0,6926 | 0,6899 | – | −0,0027 (−0,0062 a +0,0008) | – |
| spread | cierre | 366 | 0,6903 | 0,6885 | – | −0,0018 (−0,0092 a +0,0058) | – |
| total | decisión | 648 | 0,6931 | 0,6903 | – | −0,0028 (−0,0064 a +0,0009) | – |
| total | cierre | 590 | 0,6899 | 0,6884 | – | −0,0015 (−0,0063 a +0,0033) | – |

### Regla de Betfair en el ganador (bet365 paga 3 % o más): ¿qué dice Pinnacle?

«Pinnacle también ve…»: la ventaja de la misma cuota de bet365 con Pinnacle sin margen en el mismo momento. Betfair con un margen menor del 4 %, como en la app.

| Grupo | Apuestas | Partidos | Cuota media | Acierto | CLV cierre Betfair | CLV cierre Pinnacle | CLV cierre bet365 | Rentabilidad |
|---|---|---|---|---|---|---|---|---|
| Todas | 3 | 3 | 3,12 | 33 % | +11,7 % (–) | +12,3 % (–) | +11,3 % (–) | −21,3 % (–) |
| Pinnacle también ve 3 % o más | 3 | 3 | 3,12 | 33 % | +11,7 % (–) | +12,3 % (–) | +11,3 % (–) | −21,3 % (–) |

### Pinnacle de referencia (bet365 paga 3 % o más que Pinnacle sin margen)

Todas las líneas, no solo la principal: un partido puede dar varias apuestas, y el IC es por partido.

| Mercado | Apuestas | Partidos | Cuota media | Acierto | CLV cierre Pinnacle | CLV cierre bet365 | Rentabilidad |
|---|---|---|---|---|---|---|---|
| Todo bet365, sin elegir | 4806 | 340 | 1,94 | 50 % | −6,2 % (−6,3 % a −6,1 %) * | −6,3 % (−6,4 % a −6,2 %) * | −6,6 % (−7,3 % a −5,9 %) * |
| moneyline | 13 | 13 | 4,60 | 8 % | +9,8 % (+5,8 % a +13,7 %) * | +8,0 % (+4,9 % a +11,4 %) * | −81,8 % (−100,0 % a −45,5 %) * |
| spread | 2 | 2 | 2,06 | 0 % | +5,2 % (–) | +3,3 % (–) | −100,0 % (–) |
| total | 60 | 19 | 2,13 | 50 % | +6,3 % (+4,5 % a +8,1 %) * | +5,2 % (+3,8 % a +6,6 %) * | +5,0 % (−37,6 % a +47,4 %) |

### Betfair sin margen: punto medio o reparto proporcional

En una bolsa de dos resultados, vender un lado es comprar el otro: el precio justo de cada lado es el punto medio entre comprar y vender, (1/b1 + 1 − 1/b2) / 2. El reparto proporcional del margen, el de las casas de apuestas, que la app usó hasta el 15/12/2026, deja al no favorito algo por encima. Mismas selecciones que la tabla de la hora de decisión (Betfair con sus dos lados y margen menor del 4 %).

IC 95 % bootstrap por partido entre paréntesis; «(–)»: menos de 10 partidos, sin intervalo. «*»: distinto de cero también con la corrección de Holm sobre todas las celdas con intervalo de la tabla; sin «*», no se distingue del azar aunque el intervalo no cruce el cero.

#### Precisión en el ganador (log loss: menos es mejor)

| Momento | Selecciones | Punto medio | Proporcional | Punto medio − proporcional |
|---|---|---|---|---|
| 2 h antes | 292 | 0,6734 | 0,6729 | +0,0005 (−0,0002 a +0,0012) |
| 1 h antes | 296 | 0,6658 | 0,6656 | +0,0003 (−0,0003 a +0,0009) |
| 0,5 h antes | 306 | 0,6629 | 0,6623 | +0,0005 (−0,0000 a +0,0012) |
| cierre | 306 | 0,6644 | 0,6640 | +0,0005 (−0,0002 a +0,0011) |

#### La regla de la app con cada método: ventaja ≥ 3 % con la oferta +20, cuota de 1,30 a 5

El CLV lleva la oferta, como el registro de señales: con su probabilidad de `value.early_payout_prob`, a cuota 4 suma unos 6,5 puntos a las dos columnas. «Acierto»: gana el equipo, sin contar la oferta.

| Horas antes | Método | Apuestas | Partidos | Cuota media | Acierto | CLV cierre Betfair (mismo método) | CLV cierre Pinnacle | CLV cierre bet365 |
|---|---|---|---|---|---|---|---|---|
| 2 h antes | punto medio | 12 | 12 | 3,53 | 42 % | +9,9 % (+6,4 % a +14,2 %) * | +11,8 % (+8,9 % a +15,2 %) * | +6,8 % (+2,5 % a +12,0 %) * |
| 2 h antes | proporcional | 14 | 14 | 3,50 | 50 % | +9,4 % (+6,3 % a +13,2 %) * | +10,5 % (+7,6 % a +13,9 %) * | +5,8 % (+2,0 % a +10,4 %) * |
| 1 h antes | punto medio | 23 | 23 | 3,20 | 57 % | +8,4 % (+5,6 % a +12,1 %) * | +9,9 % (+7,1 % a +13,4 %) * | +6,4 % (+3,4 % a +10,1 %) * |
| 1 h antes | proporcional | 25 | 25 | 3,24 | 56 % | +8,4 % (+5,8 % a +11,9 %) * | +9,5 % (+6,9 % a +12,7 %) * | +6,0 % (+3,2 % a +9,5 %) * |
| 0,5 h antes | punto medio | 25 | 25 | 3,17 | 48 % | +9,9 % (+7,0 % a +13,4 %) * | +11,4 % (+8,4 % a +14,9 %) * | +6,7 % (+3,4 % a +10,4 %) * |
| 0,5 h antes | proporcional | 27 | 27 | 3,22 | 48 % | +9,7 % (+6,9 % a +13,1 %) * | +11,0 % (+8,0 % a +14,3 %) * | +6,2 % (+3,2 % a +9,8 %) * |

### Ganador con la oferta +20 por tramos de ventaja

Betfair sin margen con el punto medio, cuota de 1,30 a 5 y las mismas selecciones que la tabla de la hora de decisión. De 1 a 3 % son las apuestas de prueba del Ganador; desde 3 %, las recomendadas. El CLV lleva la oferta, como en la tabla anterior.

IC 95 % bootstrap por partido entre paréntesis; «(–)»: menos de 10 partidos, sin intervalo. «*»: distinto de cero también con la corrección de Holm sobre todas las celdas con intervalo de la tabla; sin «*», no se distingue del azar aunque el intervalo no cruce el cero.

| Horas antes | Ventaja | Apuestas | Partidos | Cuota media | Acierto | CLV cierre Betfair | CLV cierre Pinnacle | CLV cierre bet365 |
|---|---|---|---|---|---|---|---|---|
| 2 h antes | 0 a 1 % | 8 | 8 | 3,38 | 25 % | −5,2 % (–) | −2,0 % (–) | −5,8 % (–) |
| 2 h antes | 1 a 3 % | 10 | 10 | 3,10 | 70 % | +2,9 % (+0,6 % a +5,5 %) | +3,7 % (+1,6 % a +5,9 %) * | +2,1 % (+0,0 % a +4,6 %) |
| 2 h antes | ≥ 3 % | 12 | 12 | 3,53 | 42 % | +9,9 % (+6,4 % a +14,2 %) * | +11,8 % (+8,9 % a +15,2 %) * | +6,8 % (+2,5 % a +12,0 %) * |
| 1 h antes | 0 a 1 % | 4 | 4 | 2,92 | 25 % | −8,1 % (–) | −5,0 % (–) | −7,4 % (–) |
| 1 h antes | 1 a 3 % | 13 | 13 | 3,33 | 23 % | +2,0 % (+0,6 % a +3,3 %) * | +4,2 % (+2,2 % a +6,4 %) * | +1,2 % (−0,1 % a +2,6 %) |
| 1 h antes | ≥ 3 % | 23 | 23 | 3,20 | 57 % | +8,4 % (+5,6 % a +12,1 %) * | +9,9 % (+7,1 % a +13,4 %) * | +6,4 % (+3,4 % a +10,1 %) * |
| 0,5 h antes | 0 a 1 % | 14 | 14 | 3,33 | 50 % | +0,8 % (−0,4 % a +1,9 %) | +2,5 % (+1,1 % a +4,1 %) * | −0,4 % (−1,3 % a +0,4 %) |
| 0,5 h antes | 1 a 3 % | 11 | 11 | 3,40 | 27 % | +1,5 % (+0,2 % a +2,8 %) | +4,0 % (+2,0 % a +6,0 %) * | −0,8 % (−4,5 % a +2,1 %) |
| 0,5 h antes | ≥ 3 % | 25 | 25 | 3,17 | 48 % | +9,9 % (+7,0 % a +13,4 %) * | +11,4 % (+8,4 % a +14,9 %) * | +6,7 % (+3,4 % a +10,4 %) * |

### Regla de Betfair en el ganador según la hora de decisión

Se apuesta en bet365 si Betfair sin margen × su cuota − 1 pasa del umbral, con Betfair y bet365 sin margen a menos de 12 puntos y Betfair con un margen menor del 4 %; sin la oferta +20. «Medidos»: partidos de esa hora con los dos lados de Betfair en la decisión y al cierre.

IC 95 % bootstrap por partido entre paréntesis; «(–)»: menos de 10 partidos, sin intervalo. «*»: distinto de cero también con la corrección de Holm sobre todas las celdas con intervalo de la tabla; sin «*», no se distingue del azar aunque el intervalo no cruce el cero.

#### Toda la muestra (exploratoria)

La regla (umbral y hora) se eligió el 10/12/2026 entre las celdas de esta tabla mirando estos mismos partidos: sus intervalos describen la muestra, no prueban la regla.

| Horas antes | Ventaja | Medidos | Apuestas | Partidos | Cuota media | Acierto | CLV cierre Betfair | CLV cierre Pinnacle | CLV cierre bet365 | Rentabilidad |
|---|---|---|---|---|---|---|---|---|---|---|
| 12 | > 0 % | 130 | 6 | 6 | 3,31 | 50 % | +7,2 % (–) | +9,2 % (–) | +6,6 % (–) | +68,5 % (–) |
| 12 | ≥ 3 % | 130 | 1 | 1 | 3,30 | 0 % | +30,4 % (–) | +31,0 % (–) | +32,7 % (–) | −100,0 % (–) |
| 7 | > 0 % | 140 | 7 | 7 | 2,81 | 43 % | +14,6 % (–) | +15,3 % (–) | +13,1 % (–) | +4,4 % (–) |
| 7 | ≥ 3 % | 140 | 3 | 3 | 3,12 | 33 % | +11,7 % (–) | +12,3 % (–) | +11,3 % (–) | −21,3 % (–) |
| 4 | > 0 % | 142 | 9 | 9 | 3,40 | 56 % | +10,5 % (–) | +12,0 % (–) | +7,6 % (–) | +101,9 % (–) |
| 4 | ≥ 3 % | 142 | 2 | 2 | 4,53 | 50 % | +35,4 % (–) | +36,2 % (–) | +35,6 % (–) | +200,0 % (–) |
| 3 | > 0 % | 141 | 7 | 7 | 3,73 | 71 % | +8,7 % (–) | +10,5 % (–) | +5,4 % (–) | +159,6 % (–) |
| 3 | ≥ 3 % | 141 | 2 | 2 | 5,88 | 50 % | +23,5 % (–) | +26,5 % (–) | +23,3 % (–) | +200,0 % (–) |
| 2 | > 0 % | 146 | 7 | 7 | 3,42 | 57 % | +12,3 % (–) | +13,7 % (–) | +9,5 % (–) | +96,7 % (–) |
| 2 | ≥ 3 % | 146 | 4 | 4 | 3,94 | 50 % | +19,0 % (–) | +20,2 % (–) | +17,7 % (–) | +92,8 % (–) |
| 1 | > 0 % | 148 | 15 | 15 | 3,21 | 67 % | +9,0 % (+2,8 % a +16,8 %) * | +10,1 % (+4,1 % a +17,8 %) * | +8,7 % (+2,7 % a +16,1 %) * | +111,0 % (+17,1 % a +209,8 %) |
| 1 | ≥ 3 % | 148 | 8 | 8 | 3,61 | 75 % | +16,2 % (–) | +17,2 % (–) | +15,7 % (–) | +130,0 % (–) |
| 0,5 | > 0 % | 153 | 17 | 17 | 3,03 | 65 % | +10,5 % (+5,0 % a +17,1 %) * | +11,7 % (+6,4 % a +18,3 %) * | +8,1 % (+2,3 % a +14,9 %) * | +77,8 % (+3,6 % a +158,1 %) |
| 0,5 | ≥ 3 % | 153 | 10 | 10 | 3,40 | 70 % | +17,2 % (+10,0 % a +26,0 %) * | +18,2 % (+11,2 % a +26,9 %) * | +14,4 % (+6,2 % a +23,8 %) * | +120,0 % (+11,5 % a +234,5 %) |

#### Confirmación: partidos desde el 10/12/2026 09:02 UTC

Solo estos partidos, posteriores a la elección de la regla, sirven para confirmarla.

| Horas antes | Ventaja | Medidos | Apuestas | Partidos | Cuota media | Acierto | CLV cierre Betfair | CLV cierre Pinnacle | CLV cierre bet365 | Rentabilidad |
|---|---|---|---|---|---|---|---|---|---|---|
| 12 | > 0 % | 27 | 0 | 0 |  |  | – | – | – | – |
| 12 | ≥ 3 % | 27 | 0 | 0 |  |  | – | – | – | – |
| 7 | > 0 % | 27 | 0 | 0 |  |  | – | – | – | – |
| 7 | ≥ 3 % | 27 | 0 | 0 |  |  | – | – | – | – |
| 4 | > 0 % | 27 | 0 | 0 |  |  | – | – | – | – |
| 4 | ≥ 3 % | 27 | 0 | 0 |  |  | – | – | – | – |
| 3 | > 0 % | 27 | 0 | 0 |  |  | – | – | – | – |
| 3 | ≥ 3 % | 27 | 0 | 0 |  |  | – | – | – | – |
| 2 | > 0 % | 27 | 0 | 0 |  |  | – | – | – | – |
| 2 | ≥ 3 % | 27 | 0 | 0 |  |  | – | – | – | – |
| 1 | > 0 % | 27 | 0 | 0 |  |  | – | – | – | – |
| 1 | ≥ 3 % | 27 | 0 | 0 |  |  | – | – | – | – |
| 0,5 | > 0 % | 27 | 0 | 0 |  |  | – | – | – | – |
| 0,5 | ≥ 3 % | 27 | 0 | 0 |  |  | – | – | – | – |

<details><summary>Partidos usados (357, ids de OddsPapi)</summary>

id1100013273682354, id1100013273682356, id1100013273682414, id1100013273682416, id1100013273682476, id1100013273682480, id1100013273682538, id1100013273682596, id1100013273682598, id1100013273696946, id1100013273696948, id1100013273696950, id1100013273696952, id1100013273696954, id1100013273696956, id1100013273696958, id1100013273696960, id1100013273696962, id1100013273696964, id1100013273696966, id1100013273696968, id1100013273696970, id1100013273696972, id1100013273696974, id1100013273696976, id1100013273696978, id1100013273696980, id1100013273696982, id1100013273696984, id1100013273696986, id1100013273696988, id1100013273696990, id1100013273696992, id1100013273696994, id1100013273696996, id1100013273696998, id1100013273697000, id1100013273697002, id1100013273697004, id1100013273697008, id1100013273697010, id1100013273697014, id1100013273697016, id1100013273697018, id1100013273697020, id1100013273697024, id1100013273697026, id1100013273697028, id1100013273697030, id1100013273697032, id1100013273697034, id1100013273697036, id1100013273697038, id1100013273697040, id1100013273697042, id1100013273697044, id1100013273697046, id1100013273697048, id1100013273697050, id1100013273697052, id1100013273697054, id1100013273697056, id1100013273697058, id1100013273697060, id1100013273697062, id1100013273697064, id1100013273719332, id1100013273719334, id1100013273719336, id1100013273719338, id1100013273719340, id1100013273719342, id1100013273719344, id1100013273719346, id1100013273719348, id1100013273719350, id1100013273719352, id1100013273719354, id1100013273719356, id1100013273719358, id1100013273719360, id1100013273719362, id1100013273719366, id1100013273719368, id1100013273719370, id1100013273719372, id1100013273719374, id1100013273719376, id1100013273719378, id1100013273719380, id1100013273719382, id1100013273719384, id1100013273719386, id1100013273719388, id1100013273719390, id1100013273719392, id1100013273719394, id1100013273719396, id1100013273719398, id1100013273719400, id1100013273719402, id1100013273719404, id1100013273719406, id1100013273719408, id1100013273719410, id1100013273719412, id1100013273719414, id1100013273719416, id1100013273719418, id1100013273719420, id1100013273719422, id1100013273719424, id1100013273719426, id1100013273719428, id1100013273719430, id1100013273719432, id1100013273719434, id1100013273719436, id1100013273719438, id1100013273719440, id1100013273719442, id1100013273719444, id1100013273719446, id1100013273719448, id1100013273719450, id1100013273719452, id1100013273719454, id1100013273719456, id1100013273719458, id1100013273719460, id1100013273719462, id1100013273719464, id1100013273719466, id1100013273719468, id1100013273719474, id1100013273719476, id1100013273719478, id1100013273719480, id1100013273719482, id1100013273719484, id1100013273719486, id1100013273719488, id1100013273719490, id1100013273719492, id1100013273719494, id1100013273719496, id1100013273719498, id1100013273719500, id1100013273719502, id1100013273719506, id1100013273719508, id1100013273719510, id1100013273719512, id1100013273719514, id1100013273719516, id1100013273719518, id1100013273719520, id1100013273719522, id1100013273719524, id1100013273719526, id1100013273719528, id1100013273719530, id1100013273719532, id1100013273719534, id1100013273719536, id1100013273719538, id1100013273719540, id1100013273719542, id1100013273719544, id1100013273719546, id1100013273719550, id1100013273719552, id1100013273719554, id1100013273719556, id1100013273719558, id1100013273719560, id1100013273719562, id1100013273719564, id1100013273719566, id1100013273719568, id1100013273719570, id1100013273719572, id1100013273719574, id1100013273719576, id1100013273719578, id1100013273719580, id1100013273719582, id1100013273719584, id1100013273719586, id1100013273719588, id1100013273719590, id1100013273719592, id1100013273719594, id1100013273719598, id1100013273719600, id1100013273719602, id1100013273719604, id1100013273719606, id1100013273719608, id1100013273719610, id1100013273719612, id1100013273719614, id1100013273719616, id1100013273719618, id1100013273719620, id1100013273719622, id1100013273719624, id1100013273719626, id1100013273719628, id1100013273719630, id1100013273719632, id1100013273719634, id1100013273719636, id1100013273719638, id1100013273719640, id1100013273719642, id1100013273719644, id1100013273719646, id1100013273719648, id1100013273719650, id1100013273719652, id1100013273719654, id1100013273719656, id1100013273719658, id1100013273719660, id1100013273719662, id1100013273719664, id1100013273719670, id1100013273719674, id1100013273719676, id1100013273719684, id1100013273719686, id1100013273719688, id1100013273719690, id1100013273719692, id1100013273719696, id1100013273719698, id1100013273719702, id1100013273719704, id1100013273719706, id1100013273719708, id1100013273719710, id1100013273719712, id1100013273719714, id1100013273719716, id1100013273719720, id1100013273719722, id1100013273719724, id1100013273719726, id1100013273719728, id1100013273719730, id1100013273719732, id1100013273719734, id1100013273719736, id1100013273719738, id1100013273719740, id1100013273719742, id1100013273719744, id1100013273719746, id1100013273719748, id1100013273719750, id1100013273719752, id1100013273719754, id1100013273719756, id1100013273719758, id1100013273719760, id1100013273719762, id1100013273719764, id1100013273719768, id1100013273719770, id1100013273719772, id1100013273719774, id1100013273719776, id1100013273719778, id1100013273719780, id1100013273719782, id1100013273719784, id1100013273719786, id1100013273719788, id1100013273719790, id1100013273719792, id1100013273719794, id1100013273719796, id1100013273719798, id1100013273719800, id1100013273719802, id1100013273719804, id1100013273719806, id1100013273719808, id1100013273719810, id1100013273719812, id1100013273719814, id1100013273719816, id1100013273719818, id1100013273719820, id1100013273719822, id1100013273719824, id1100013273719826, id1100013273719828, id1100013273719830, id1100013273719832, id1100013273719834, id1100013273719836, id1100013273719838, id1100013273719840, id1100013273719842, id1100013273719844, id1100013273719846, id1100013273719848, id1100013273719850, id1100013273719852, id1100013273719854, id1100013273719856, id1100013273719858, id1100013273719860, id1100013273719862, id1100013273719864, id1100013273719866, id1100013273719868, id1100013273719870, id1100013273719872, id1100013273719874, id1100013273719876, id1100013273719878, id1100013273719880, id1100013273719882, id1100013273722402, id1100013277258498, id1100013277258500, id1100013277258502, id1100013277258504, id1100013277265440, id1100013277265442, id1100013277265444, id1100013277265446, id1100013277265448, id1100013277265450, id1100013277265452, id1100013277265454, id1100013277265456, id1100013277265458, id1100013277265460, id1100013277265462, id1100013277265464, id1100013277265466, id1100013277265468, id1100013277265470, id1100013277265472, id1100013277265474, id1100013277265476, id1100013277265478, id1100013277265480, id1100013277265482, id1100013277535930, id1100013277536118, id1100013277539210, id1100013277539224

</details>
