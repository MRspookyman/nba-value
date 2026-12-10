"""Páginas HTML estáticas (GitHub Pages): informe con el plan del día y panel «Mis apuestas».

El registro de apuestas vive solo en el navegador del usuario (localStorage); Python no escribe datos personales."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd


_TEMPLATE = """<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Valor NBA · __TITLE__</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Barlow+Condensed:wght@500;600;700&family=Barlow:wght@400;500;600&display=swap" rel="stylesheet">
<style>
:root{--bg:#EEF2F6;--ink:#13233F;--muted:#5A6B82;--line:#D5DDE7;--sheet:#FFFFFF;--edge:#14855B;--edge-soft:#DDF2E8;
  --short:#C0412B;--short-soft:#F8E1DC;--ball:#E8702A;--ball-soft:#FDEBDF;--navy:#0F1C33}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.45 Barlow,system-ui,sans-serif}
a{color:inherit}
.cond{font-family:"Barlow Condensed",sans-serif}
.top{background:linear-gradient(135deg,var(--navy),#1B3157);color:#fff;padding:22px 0 64px}
.wrap{max-width:1120px;margin:0 auto;padding:0 18px}
.brand{display:flex;align-items:center;gap:12px;flex-wrap:wrap}
.brand h1{font:700 40px/1 "Barlow Condensed",sans-serif;margin:0;letter-spacing:.3px}
.brand h1 span{color:var(--ball)}
.nav{margin-left:auto;display:flex;gap:6px}
.nav a{text-decoration:none;padding:6px 14px;border-radius:999px;border:1px solid rgba(255,255,255,.25);font-weight:600;font-size:14px}
.nav a.on{background:#fff;color:var(--navy)}
.meta{color:#B8C4D6;margin:8px 0 0;font-size:14px}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin-top:-44px}
.kpi{background:var(--sheet);border-radius:14px;padding:12px 14px;box-shadow:0 2px 10px rgba(15,28,51,.08)}
.kpi b{display:block;font:700 28px/1.1 "Barlow Condensed",sans-serif}
.kpi span{color:var(--muted);font-size:13px}
.kpi .bar{height:6px;border-radius:3px;background:var(--bg);margin-top:6px;overflow:hidden}
.kpi .bar i{display:block;height:100%;background:var(--ball)}
h2.sec{font:700 28px/1 "Barlow Condensed",sans-serif;margin:30px 0 12px;display:flex;align-items:baseline;gap:10px}
h2.sec small{font:500 14px Barlow,sans-serif;color:var(--muted)}
.review{background:var(--ball-soft);color:#8A3F10;border-radius:10px;padding:8px 12px;margin:8px 0;font-size:14px}
/* plan */
.tickets{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:12px}
.ticket{background:var(--sheet);border-radius:16px;padding:14px 16px;box-shadow:0 2px 12px rgba(15,28,51,.08);border-top:5px solid var(--edge);position:relative}
.ticket.gB{border-top-color:#5FB08E}.ticket.gC{border-top-color:var(--ball)}
.t-top{display:flex;align-items:center;gap:8px;color:var(--muted);font-size:13px}
.t-top .when{margin-left:auto}
.t-sel{font:700 24px/1.1 "Barlow Condensed",sans-serif;margin:8px 0 2px}
.nums{display:grid;grid-template-columns:repeat(4,1fr);gap:6px;margin:12px 0 10px;text-align:center}
.nums div{background:var(--bg);border-radius:10px;padding:6px 2px}
.nums b{display:block;font:700 22px/1.1 "Barlow Condensed",sans-serif}
.nums span{font-size:11px;color:var(--muted);text-transform:uppercase;letter-spacing:.4px}
.nums .ev b{color:var(--edge)}
.noplan{background:var(--sheet);border-radius:16px;padding:22px;display:flex;gap:16px;align-items:center;box-shadow:0 2px 12px rgba(15,28,51,.06)}
.noplan .ico{font-size:34px}
.noplan p{margin:2px 0;color:var(--muted)}
/* medidor de probabilidad */
.meter{position:relative;height:12px;border-radius:6px;background:var(--bg);margin:14px 0 4px}
.meter .fill{position:absolute;left:0;top:0;bottom:0;border-radius:6px;background:linear-gradient(90deg,#8FD3B5,var(--edge))}
.meter .fill.neg{background:linear-gradient(90deg,#F0B3A6,var(--short))}
.meter i{position:absolute;top:-5px;width:3px;height:22px;margin-left:-1.5px;background:var(--ink);border-radius:2px}
.meter i.m{background:var(--ball);width:9px;height:9px;top:1.5px;margin-left:-4.5px;border-radius:50%;border:2px solid #fff}
.meter i.r{background:#6C5CE7;width:9px;height:9px;top:1.5px;margin-left:-4.5px;border-radius:50%;border:2px solid #fff}
.mlegend{display:flex;flex-wrap:wrap;gap:4px 12px;font-size:12px;color:var(--muted)}
.mlegend em{font-style:normal;display:inline-flex;align-items:center;gap:4px}
.mlegend em::before{content:"";width:9px;height:9px;border-radius:50%;background:var(--c)}
.mlegend em.bk::before{width:3px;height:11px;border-radius:1px}
/* insignias */
.badge{display:inline-grid;place-items:center;min-width:26px;height:26px;border-radius:8px;font:700 17px "Barlow Condensed",sans-serif;padding:0 6px}
.g-A{background:var(--edge);color:#fff}.g-B{background:var(--edge-soft);color:var(--edge)}.g-C{background:var(--ball-soft);color:#9A4A15}.g-X{background:var(--short-soft);color:var(--short)}
.chip{display:inline-flex;align-items:center;gap:4px;border-radius:999px;padding:2px 9px;font-size:12px;font-weight:600;background:var(--bg);color:var(--muted)}
.chip.out{background:var(--short-soft);color:var(--short)}.chip.val{background:var(--edge-soft);color:var(--edge)}.chip.b2b{background:var(--ball-soft);color:#9A4A15}
.why summary{cursor:pointer;color:var(--muted);font-size:13px;margin-top:6px}
.why ul{margin:4px 0 0;padding:0;list-style:none;font-size:13px}
.why li{padding:2px 0}.why .pro{color:var(--edge)}.why .con{color:var(--short)}
.save{margin-top:8px;border:1px solid var(--line);background:var(--sheet);border-radius:8px;padding:4px 10px;font:600 12px Barlow,sans-serif;color:var(--muted);cursor:pointer}
.save:hover{border-color:var(--ink);color:var(--ink)}
.warn{color:var(--short);font-size:13px;font-weight:600;margin-top:4px}
.ctx{color:var(--muted);font-size:12px;margin-top:2px}
.mkt{color:var(--muted);font-size:13px}
.save.done{border-color:var(--edge);color:var(--edge)}
.saveform{display:flex;flex-wrap:wrap;align-items:center;gap:8px;margin-top:8px;background:var(--bg);border-radius:10px;padding:8px 10px}
.saveform label{display:flex;align-items:center;gap:6px;font-size:13px;color:var(--muted)}
.saveform input,.setup input{width:84px;border:1px solid var(--line);border-radius:8px;padding:6px 8px;font:600 15px Barlow,sans-serif;color:var(--ink);background:var(--sheet)}
.saveform .evnow{font:700 15px "Barlow Condensed",sans-serif;color:var(--edge)}
.saveform .evnow.neg{color:var(--short)}
.go{border:0;background:var(--ink);color:#fff;border-radius:8px;padding:7px 14px;font:600 13px Barlow,sans-serif;cursor:pointer}
.cancel{border:0;background:none;color:var(--muted);font:600 13px Barlow,sans-serif;cursor:pointer;padding:7px 4px}
.setup{background:var(--sheet);border-radius:16px;padding:14px 16px;margin-top:12px;display:flex;flex-wrap:wrap;gap:10px 16px;align-items:center;box-shadow:0 2px 12px rgba(15,28,51,.08);border-left:5px solid var(--ball)}
.setup div{flex:1 1 260px}
.setup p{margin:2px 0 0;color:var(--muted);font-size:13px}
.setup label{display:flex;align-items:center;gap:6px;font-weight:600}
.setup input{width:110px}
/* partidos */
.games{display:grid;grid-template-columns:repeat(auto-fill,minmax(340px,1fr));gap:12px}
.gcard{background:var(--sheet);border-radius:16px;box-shadow:0 2px 12px rgba(15,28,51,.06);overflow:hidden}
.gcard[open]{grid-column:1/-1}
.gcard summary{list-style:none;cursor:pointer;padding:14px 16px}
.gcard summary::-webkit-details-marker{display:none}
.match{display:grid;grid-template-columns:1fr auto 1fr;align-items:center;gap:8px}
.tm{display:flex;align-items:center;gap:8px;font:700 22px "Barlow Condensed",sans-serif}
.tm.h{justify-content:flex-end}
.logo{width:38px;height:38px;border-radius:50%;display:grid;place-items:center;color:#fff;font:700 13px "Barlow Condensed",sans-serif;background:var(--c);flex:none}
.tm small{display:block;font:500 12px Barlow,sans-serif;color:var(--muted)}
.score{font:700 30px/1 "Barlow Condensed",sans-serif;text-align:center;white-space:nowrap}
.score small{display:block;font:500 12px Barlow,sans-serif;color:var(--muted);margin-top:3px}
.wp{display:flex;height:10px;border-radius:5px;overflow:hidden;margin:12px 0 4px;background:var(--bg)}
.wp div{height:100%}
.wpl{display:flex;justify-content:space-between;font:600 13px Barlow,sans-serif}
.facts{display:flex;flex-wrap:wrap;gap:6px;margin-top:10px}
.more{color:var(--muted);font-size:12px;margin-top:8px;text-align:center}
.gcard[open] .more{display:none}
.gbody{border-top:1px solid var(--bg);padding:14px 16px 16px;display:grid;grid-template-columns:minmax(0,1.2fr) minmax(0,1fr);gap:22px}
.cmpt{font:600 13px Barlow,sans-serif;color:var(--muted);text-transform:uppercase;letter-spacing:.4px;margin:0 0 8px}
.cmp{display:grid;grid-template-columns:1fr auto 1fr;gap:4px 10px;align-items:center;font-size:13px}
.cmp .lab{text-align:center;color:var(--muted);font-size:12px;white-space:nowrap}
.cmp .side{display:flex;align-items:center;gap:6px}
.cmp .side.a{flex-direction:row-reverse}
.cmp .side .b{height:8px;border-radius:4px;background:var(--c);opacity:.85}
.cmp .side span{font:600 15px "Barlow Condensed",sans-serif;white-space:nowrap}
.cmp .side small{color:var(--muted);font:400 11px Barlow,sans-serif}
.inj h4{font:700 17px "Barlow Condensed",sans-serif;margin:4px 0 6px;display:flex;align-items:center;gap:6px}
.inj ul{margin:0 0 10px;padding:0;list-style:none}
.inj li{padding:5px 0;border-bottom:1px solid var(--bg);font-size:14px}
.inj .imp{float:right;font:600 14px "Barlow Condensed",sans-serif;color:var(--short)}
.inj .nota{color:var(--muted);font-size:12px}
/* selecciones */
.controls{display:flex;flex-wrap:wrap;gap:10px 18px;align-items:center;background:var(--sheet);border-radius:14px;padding:12px 16px;position:sticky;top:0;z-index:3;box-shadow:0 2px 12px rgba(15,28,51,.08)}
.controls label{display:flex;gap:8px;align-items:center;color:var(--muted);font-size:14px}
.controls output{font:700 18px "Barlow Condensed",sans-serif;color:var(--ink);min-width:44px}
input[type=search]{border:1px solid var(--line);border-radius:8px;padding:7px 10px;font:inherit;min-width:200px;flex:1}
input[type=range]{accent-color:var(--ball)}
.seg{display:inline-flex;border:1px solid var(--line);border-radius:8px;overflow:hidden}
.seg button{border:0;background:none;padding:6px 11px;font:500 14px Barlow,sans-serif;color:var(--muted);cursor:pointer}
.seg button[aria-pressed=true]{background:var(--ink);color:#fff}
:focus-visible{outline:2px solid var(--ball);outline-offset:2px}
.group h3{font:700 22px "Barlow Condensed",sans-serif;margin:22px 0 8px;display:flex;gap:10px;align-items:baseline}
.group h3 small{font:400 14px Barlow,sans-serif;color:var(--muted)}
.group h3 a{margin-left:auto;font:500 13px Barlow,sans-serif;color:var(--muted)}
.pick{background:var(--sheet);border-radius:14px;padding:12px 14px;margin-bottom:8px;display:grid;grid-template-columns:auto minmax(0,1fr) auto;gap:4px 12px;box-shadow:0 1px 6px rgba(15,28,51,.05)}
.pick .sel{font-weight:600}
.pick .right{text-align:right}
.pick .odds{font:700 24px/1 "Barlow Condensed",sans-serif}
.pick .evp{display:inline-block;margin-top:4px;border-radius:999px;padding:1px 8px;font:700 14px "Barlow Condensed",sans-serif}
.evp.pos{background:var(--edge-soft);color:var(--edge)}.evp.neg{background:var(--short-soft);color:var(--short)}
.pick .stk{font-size:12px;color:var(--muted);margin-top:3px}
.pick .prob{font:700 16px/1 "Barlow Condensed",sans-serif;margin-top:4px}.pick .prob small{font:500 11px system-ui,sans-serif;color:var(--muted);margin-left:3px}
.pick .full{grid-column:2/-1}
.inplan{font-size:11px;font-weight:700;color:#fff;background:var(--ball);border-radius:999px;padding:1px 7px;margin-left:6px;vertical-align:2px}
.empty{background:var(--sheet);border:1px dashed var(--line);border-radius:14px;padding:22px;margin-top:16px;color:var(--muted)}
.foot{color:var(--muted);font-size:12px;margin:34px 0 10px}
@media (max-width:760px){.kpis{grid-template-columns:repeat(3,1fr);gap:8px}.kpi{padding:9px 10px}.kpi b{font-size:21px}.kpi span{font-size:11px;line-height:1.25;display:block}h2.sec{flex-wrap:wrap;font-size:25px}h2.sec small{flex-basis:100%}.score{font-size:26px}.tm{font-size:19px}.logo{width:32px;height:32px;font-size:11px}.brand h1{font-size:32px}.nav{margin-left:0}.gbody{grid-template-columns:1fr}.pick{grid-template-columns:auto minmax(0,1fr)}.pick .right{grid-column:2;text-align:left;display:flex;gap:10px;align-items:center}.pick .full{grid-column:1/-1}.tickets,.games{grid-template-columns:1fr}.hide-sm{display:none}}
</style>
</head>
<body>
<header class="top"><div class="wrap">
  <div class="brand"><h1>Valor <span>NBA</span></h1>
    <nav class="nav"><a class="on" href="index.html">Informe</a><a href="apuestas.html">Mis apuestas</a></nav></div>
  <p class="meta">__META__</p>
</div></header>
<main class="wrap">
<section class="kpis" id="kpis" aria-label="Resumen"></section>
<div id="setup"></div>
<h2 class="sec">Plan del día <small id="planSub"></small></h2>
<div id="reviews"></div>
<section id="plan" aria-label="Plan del día"></section>
<h2 class="sec">Partidos <small>predicción del modelo · toca una tarjeta para ver la ficha</small></h2>
<section class="games" id="games"></section>
<h2 class="sec">Todas las selecciones <small id="selSub"></small></h2>
<div class="controls" role="region" aria-label="Filtros">
  <label>EV mín. <input id="ev" type="range" min="-10" max="20" step="0.5" value="__MINEV__"><output id="evOut"></output></label>
  <label>Cuota máx. <input id="odds" type="range" min="1.2" max="15" step="0.1" value="__MAXODDS__"><output id="oddsOut"></output></label>
  <span class="seg" role="group" aria-label="Nota" id="grade">
    <button type="button" data-g="A" aria-pressed="true">A</button>
    <button type="button" data-g="B" aria-pressed="true">B</button>
    <button type="button" data-g="C" aria-pressed="true">C</button>
    <button type="button" data-g="X" aria-pressed="false" title="Descartadas por alguna condición eliminatoria">Descartadas</button>
  </span>
  <span class="seg" role="group" aria-label="Origen de la probabilidad" id="src">
    <button type="button" data-src="modelo+ref" aria-pressed="true">Modelo + sharp</button>
    <button type="button" data-src="modelo+casa" aria-pressed="true">Modelo + __BOOK__</button>
    <button type="button" data-src="ref" aria-pressed="true">Solo sharp</button>
  </span>
  <span class="seg" role="group" aria-label="Vista" id="view">
    <button type="button" data-view="game" aria-pressed="true">Por partido</button>
    <button type="button" data-view="rank" aria-pressed="false">Ranking</button>
  </span>
  <span class="seg" role="group" aria-label="Ordenar (hasta dos criterios a la vez)" id="sort"
        title="Ordena por uno o dos criterios: el primero manda y el segundo desempata. Toca otra vez para invertir y una tercera para quitarlo.">
    <button type="button" data-k="score" aria-pressed="true">Nota</button>
    <button type="button" data-k="p" aria-pressed="false">Probabilidad</button>
    <button type="button" data-k="cuota" aria-pressed="false">Cuota</button>
    <button type="button" data-k="EV" aria-pressed="false">EV</button>
  </span>
  <input id="q" type="search" placeholder="Equipo, jugador o mercado" aria-label="Buscar">
</div>
<div id="out"></div>
<p class="foot">Barra de probabilidad: <b>relleno</b> = probabilidad media de que ocurra (modelo y mercado ponderados), <b>raya negra</b> = la que paga la casa con su cuota,
<span style="color:var(--ball)">●</span> modelo, <span style="color:#6C5CE7">●</span> mercado sin margen. Si el relleno pasa de la raya, la cuota paga más de lo que vale.
Las apuestas que guardas se quedan solo en este navegador (ver <a href="apuestas.html">Mis apuestas</a>, con copia de seguridad).
Las apuestas tienen riesgo: el modelo no está demostrado frente al mercado (ver README).</p>
</main>
<script id="data" type="application/json">__DATA__</script>
<script id="cards" type="application/json">__CARDS__</script>
<script id="planinfo" type="application/json">__PLAN__</script>
<script>__LEDGER__</script>
<script>
const rows = JSON.parse(document.getElementById('data').textContent);
const cards = JSON.parse(document.getElementById('cards').textContent);
const planInfo = JSON.parse(document.getElementById('planinfo').textContent);
const byId = new Map(rows.map(r => [r.id, r]));
try { localStorage.setItem(RULES_KEY, JSON.stringify(planInfo)); } catch {}  // reglas para «Mis apuestas»
const $ = id => document.getElementById(id);
const state = {view: 'game', src: new Set(['modelo+ref', 'modelo+casa', 'ref']), grades: new Set(['A', 'B', 'C']),
               sort: [{k: 'score', d: -1}]};
const SORT_LABEL = {score: 'Nota', p: 'Probabilidad', cuota: 'Cuota', EV: 'EV'};
// Con dos criterios, el primero se compara a la precisión que se muestra (probabilidad en % entero, EV en 0,1 %)
// para que el segundo desempate de verdad: «probabilidad y cuota a la vez».
const sortVal = (r, k, coarse) => k === 'p' ? (coarse ? Math.round(r.p * 100) : r.p)
  : k === 'EV' ? (coarse ? Math.round(r.EV * 1000) : r.EV) : r[k];
function byOrder(a, b) {
  for (const [i, {k, d}] of state.sort.entries()) {
    const coarse = i < state.sort.length - 1, x = sortVal(a, k, coarse), y = sortVal(b, k, coarse);
    if (x !== y) return d * (x - y);
  }
  return b.score - a.score || b.EV - a.EV;
}
function sortButtons() {
  for (const b of $('sort').querySelectorAll('button')) {
    const i = state.sort.findIndex(s => s.k === b.dataset.k);
    b.setAttribute('aria-pressed', i >= 0);
    b.textContent = SORT_LABEL[b.dataset.k] + (i < 0 ? '' : (state.sort[i].d < 0 ? ' ↓' : ' ↑') + (state.sort.length > 1 ? ` ${i + 1}` : ''));
  }
}
const pct = (x, d = 0) => x == null ? '–' : (x * 100).toFixed(d) + '%';
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const srcLabel = r => r.fuente === 'modelo' ? 'modelo' : (r.fuente.startsWith('modelo') ? 'modelo + ' : '') + r.casa_ref;
const num = s => parseFloat(String(s).replace(',', '.'));

// Banca, fase y plan según TU registro en este navegador (si aún no hay, la banca nominal del informe).
let led;
function refreshLedger() {
  const saved = loadStore();
  const store = saved || {banca_inicial: planInfo.banca_nominal, apuestas: []};
  const bank = bankState(store), ph = phaseOf(store.apuestas, bank, planInfo);
  led = {saved: !!saved, store, bank, ph, plan: localPlan(store, bank, ph), ids: new Set(store.apuestas.map(b => b.id))};
}
// Los stakes del plan vienen calculados para banca_nominal; Kelly es lineal en la banca, así que se reescalan a la
// tuya, se quitan los que no llegan al mínimo de la casa y el total no pasa de max_exposure × banca.
function localPlan(store, bank, ph) {
  const plan = new Map();
  if (!ph.notas.length || !(bank.actual > 0)) return plan;
  const k = bank.actual / planInfo.banca_nominal;
  let picks = rows.filter(r => r.stake_plan != null && ph.notas.includes(r.nota))
    .map(r => [r, round2(r.stake_plan * k)]).filter(([, s]) => s >= planInfo.min_stake);
  // Lo que ya has guardado de este mismo plan no cuenta contra su propio tope
  const ids = new Set(picks.map(([r]) => r.id));
  const other = store.apuestas.filter(b => b.estado === 'pendiente' && !ids.has(b.id)).reduce((s, b) => s + +b.stake, 0);
  const budget = Math.max(0, bank.actual * planInfo.max_exposure - other);
  const total = picks.reduce((s, [, x]) => s + x, 0);
  if (budget <= 0) picks = [];
  else if (total > budget) picks = picks.map(([r, s]) => [r, round2(s * budget / total)]).filter(([, s]) => s >= planInfo.min_stake);
  for (const [r, s] of picks) plan.set(r.id, s);
  return plan;
}
const pPaid = r => r.p + (r.p_extra || 0);
const evAt = (r, price) => pPaid(r) * price + (r.p_push || 0) - 1;
const kellyStake = (r, price) => round2(planInfo.kelly * kellyFrac(pPaid(r), r.p_push || 0, price) * Math.max(led.bank.actual, 0));
const stakeOf = r => led.plan.has(r.id) ? led.plan.get(r.id) : kellyStake(r, r.cuota);
const COLORS = {ATL:'#E03A3E',BOS:'#007A33',BKN:'#222222',CHA:'#1D1160',CHI:'#CE1141',CLE:'#860038',DAL:'#00538C',DEN:'#0E2240',
  DET:'#C8102E',GSW:'#1D428A',HOU:'#CE1141',IND:'#002D62',LAC:'#C8102E',LAL:'#552583',MEM:'#5D76A9',MIA:'#98002E',MIL:'#00471B',
  MIN:'#236192',NOP:'#0C2340',NYK:'#F58426',OKC:'#007AC1',ORL:'#0077C0',PHI:'#006BB6',PHX:'#E56020',POR:'#E03A3E',SAC:'#5A2D81',
  SAS:'#6B7378',TOR:'#CE1141',UTA:'#3E2680',WAS:'#002B5C'};
const col = t => COLORS[t] || '#5A6B82';
const rgb = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16));
// Si los dos equipos tienen colores parecidos, el local se aclara para que la barra se distinga.
const homeCol = (a, h) => Math.hypot(...rgb(col(a)).map((v, i) => v - rgb(col(h))[i])) < 110
  ? `color-mix(in srgb, ${col(h)} 40%, #ffffff)` : col(h);
const logo = t => `<span class="logo" style="--c:${col(t)}">${esc(t)}</span>`;

// Probabilidad media de que ocurra: la que usa la app para el EV, media ponderada del modelo y del mercado.
function probTitle(r) {
  const w = planInfo.peso_modelo ?? 0;
  if (r.p_modelo != null && r.p_ref != null)
    return `Probabilidad media de que ocurra: ${pct(w, 0)} modelo (${pct(r.p_modelo, 1)}) + ${pct(1 - w, 0)} mercado (${pct(r.p_ref, 1)})`;
  return `Probabilidad de que ocurra según ${r.p_ref != null ? 'el mercado' : 'el modelo'}`;
}

function meter(r) {
  const imp = 1 / r.cuota, p = r.p;
  const marks = [r.p_modelo != null ? `<i class="m" style="left:${(r.p_modelo * 100).toFixed(1)}%" title="Modelo ${pct(r.p_modelo, 1)}"></i>` : '',
                 r.p_ref != null ? `<i class="r" style="left:${(r.p_ref * 100).toFixed(1)}%" title="Mercado ${pct(r.p_ref, 1)}"></i>` : ''];
  return `<div class="meter" role="img" aria-label="Probabilidad media ${pct(p, 1)} frente a ${pct(imp, 1)} que paga la casa">
    <div class="fill ${p < imp ? 'neg' : ''}" style="width:${(p * 100).toFixed(1)}%"></div>
    <i style="left:${(imp * 100).toFixed(1)}%" title="La casa paga como ${pct(imp, 1)}"></i>${marks.join('')}</div>
    <div class="mlegend"><span title="${esc(probTitle(r))}">Prob. media <b>${pct(p, 1)}</b></span><em class="bk" style="--c:var(--ink)">paga ${pct(imp, 1)}</em>
    ${r.p_modelo != null ? `<em style="--c:var(--ball)">modelo ${pct(r.p_modelo, 1)}</em>` : ''}
    ${r.p_ref != null ? `<em style="--c:#6C5CE7">${esc(r.casa_ref || 'mercado')} ${pct(r.p_ref, 1)}</em>` : ''}</div>`;
}

function whyHtml(r) {
  const pros = (r.a_favor || '').split(' | ').filter(Boolean), cons = (r.en_contra || '').split(' | ').filter(Boolean);
  return `<details class="why"><summary>Por qué nota ${esc(r.nota)} (${r.score}/100)</summary><ul>
    ${pros.map(t => `<li class="pro">✓ ${esc(t)}</li>`).join('')}${cons.map(t => `<li class="con">✗ ${esc(t)}</li>`).join('')}</ul></details>`;
}

function saveBtn(r) {
  const done = led.ids.has(r.id);
  return `<button type="button" class="save${done ? ' done' : ''}" data-id="${esc(r.id)}">${done ? '✓ Guardada · guardar otra' : 'Guardar apuesta'}</button>`;
}

function saveForm(r) {
  return `<form class="saveform" data-id="${esc(r.id)}" aria-label="Guardar apuesta">
    <label>Cuota <input name="cuota" inputmode="decimal" autocomplete="off" value="${r.cuota.toFixed(2)}"></label>
    <label>Stake € <input name="stake" inputmode="decimal" autocomplete="off" value="${stakeOf(r).toFixed(2)}"></label>
    <span class="evnow"></span><button type="submit" class="go">Guardar</button><button type="button" class="cancel">Cancelar</button></form>`;
}

function formInfo(f) {
  const r = byId.get(f.dataset.id), c = num(f.elements.cuota.value), ev = c > 1 ? evAt(r, c) : null, out = f.querySelector('.evnow');
  out.textContent = ev == null ? '' : `EV ${fmtPct(ev)}`;
  out.classList.toggle('neg', ev != null && ev < 0);
}

function newBet(r, cuota, stake) {
  return {uid: Date.now().toString(36) + Math.random().toString(36).slice(2, 8), id: r.id, partido: r.partido,
          mercado: r.mercado, seleccion: r.seleccion, cuota, cuota_informe: r.cuota, stake, p: r.p,
          p_extra: r.p_extra || 0, p_push: r.p_push || 0, ev: evAt(r, cuota), nota: r.nota, score: r.score,
          fuente: r.fuente, liquidacion: r.liquidacion, fixture_id: r.fixture_id, market_id: r.market_id,
          outcome_id: r.outcome_id, game_id: r.game_id, inicio_utc: r.inicio_utc, creada: new Date().toISOString(),
          estado: 'pendiente', beneficio: null, cuota_cierre: null, detalle: ''};
}

function persist(store) {
  try { saveStore(store); return true; }
  catch { alert('No se pudo guardar en este navegador (¿modo privado o almacenamiento lleno?).'); return false; }
}

function ticket(r) {
  return `<article class="ticket g${esc(r.nota)}">
    <div class="t-top"><span class="badge g-${esc(r.nota)}">${esc(r.nota)}</span><span>${r.score}/100</span><span class="when">${esc(r.partido)} · ${esc(r.inicio)}</span></div>
    <div class="t-sel">${esc(r.seleccion)}</div><div class="mkt">${esc(r.mercado)}</div>
    ${r.aviso ? `<div class="warn">⚠ ${esc(r.aviso)}</div>` : ''}
    <div class="nums"><div><b>${r.cuota.toFixed(2)}</b><span>cuota</span></div><div class="ev"><b>${r.EV >= 0 ? '+' : ''}${(r.EV * 100).toFixed(1)}%</b><span>EV</span></div>
      <div><b>${eur(stakeOf(r))}</b><span>stake</span></div><div title="${esc(probTitle(r))}"><b>${pct(r.p)}</b><span>prob. media</span></div></div>
    ${meter(r)}${whyHtml(r)}${saveBtn(r)}</article>`;
}

function renderTop() {
  const {bank, ph, plan} = led;
  const value = rows.filter(r => r.nota !== 'X');
  const v = ph.validacion;
  const kpi = (val, t, extra = '') => `<div class="kpi"><b>${val}</b><span>${t}</span>${extra}</div>`;
  $('kpis').innerHTML = [
    kpi(eur(bank.actual), `Tu banca · inicial ${eur(bank.inicial)}`),
    kpi(eur(bank.en_juego), 'En juego ahora'),
    v ? kpi(`${v[0]}/${v[1]}`, 'Validación (notas A y B)', `<div class="bar"><i style="width:${Math.min(100, v[0] / v[1] * 100)}%"></i></div>`)
      : kpi(ph.pausa ? 'Pausa' : esc(ph.notas.join('+')), ph.pausa ? 'Fase' : 'Notas permitidas'),
    kpi(cards.length, 'Partidos analizados'),
    kpi(value.length, 'Selecciones no descartadas'),
    kpi(plan.size, 'Apuestas en el plan'),
  ].join('');
  $('setup').innerHTML = led.saved ? '' : `<form class="setup" id="setupForm"><div><b>¿Con qué banca empiezas?</b>
    <p>Tus apuestas se guardan solo en este navegador. Los stakes se ajustan a tu banca; puedes cambiarla luego en Mis apuestas.</p></div>
    <label>Banca inicial <input name="banca" inputmode="decimal" autocomplete="off" value="${planInfo.banca_nominal.toFixed(2)}"> €</label>
    <button type="submit" class="go">Empezar</button></form>`;
  $('planSub').textContent = `${ph.fase} · Kelly ×${planInfo.kelly}`;
  $('reviews').innerHTML = ph.revisiones.map(t => `<p class="review">⚑ ${esc(t)}</p>`).join('');
  if (ph.pausa) {
    $('plan').innerHTML = `<div class="noplan"><span class="ico">⏸</span><div><b>Plan en pausa</b><p>${esc(ph.fase)}.</p>
      <p>La fase sale de tus apuestas guardadas en este navegador. Las selecciones siguen abajo, pero el método recomienda no apostar hasta revisarlo.</p></div></div>`;
    return;
  }
  const picks = rows.filter(r => plan.has(r.id));
  if (!picks.length) {
    const small = rows.some(r => r.stake_plan != null);
    $('plan').innerHTML = `<div class="noplan"><span class="ico">🛑</span><div><b>Hoy no se apuesta</b>
      <p>${small ? `Con tu banca (${eur(bank.actual)}) los stakes del plan no llegan al mínimo de ${eur(planInfo.min_stake)} o ya tienes demasiado en juego.`
        : `Ninguna selección cumple los criterios del plan (${esc(ph.notas.join(' o '))}, EV mínimo y sin correlación).`}</p>
      <p>No apostar también es una decisión con valor: evita apuestas sin ventaja real.</p></div></div>`;
    return;
  }
  const total = picks.reduce((s, r) => s + plan.get(r.id), 0), gain = picks.reduce((s, r) => s + plan.get(r.id) * r.EV, 0);
  const pMean = picks.reduce((s, r) => s + r.p, 0) / picks.length;
  $('plan').innerHTML = `<div class="tickets">${picks.sort((a, c) => c.score - a.score).map(ticket).join('')}</div>
    <p class="mkt" style="margin-top:10px">${picks.length} apuestas · ${eur(total)} en total · ganancia esperada ${gain >= 0 ? '+' : ''}${eur(gain)} · probabilidad media de acierto ${pct(pMean)}</p>`;
}

function cmpRow(label, a, h, key, fmt = v => v) {
  const bar = t => t[key + '_rank'] ? (31 - t[key + '_rank']) / 30 * 100 : 0;
  const side = (t, cls) => `<div class="side ${cls}" style="--c:${col(t.tri)}"><div class="b" style="width:${bar(t).toFixed(0)}%"></div>
    <span>${t[key] != null ? fmt(t[key]) : '–'}</span>${t[key + '_rank'] ? `<small>${t[key + '_rank']}º</small>` : ''}</div>`;
  return `${side(a, 'a')}<div class="lab">${label}</div>${side(h, 'h')}`;
}

function gameCard(c) {
  const [a, h] = c.equipos, p = c.pred, pa = 1 - p.p_local;
  const vals = rows.filter(r => r.partido === c.partido && r.nota !== 'X').length;
  const outs = t => t.bajas.filter(b => b.impacto > 0).length;
  const chips = [
    vals ? `<span class="chip val">${vals} con valor</span>` : '',
    ...[a, h].map(t => outs(t) ? `<span class="chip out">⚕ ${esc(t.tri)} ${outs(t)} baja${outs(t) > 1 ? 's' : ''} · −${t.ajuste_lesiones}</span>` : ''),
    ...[a, h].map(t => t.b2b ? `<span class="chip b2b">${esc(t.tri)} back-to-back</span>` : ''),
  ].join('');
  const spread = p.spread_local > 0 ? `${h.tri} +${p.spread_local}` : p.spread_local < 0 ? `${h.tri} ${p.spread_local}` : 'pick';
  const inj = t => !t.bajas.length ? '<p class="nota">Sin bajas en el parte.</p>' : `<ul>${t.bajas.map(b =>
    `<li><span class="chip ${b.estado.toLowerCase() === 'out' ? 'out' : ''}">${esc(b.estado)}</span> <b>${esc(b.jugador)}</b>
     ${b.impacto > 0 ? `<span class="imp">−${b.impacto.toFixed(1)}</span>` : `<span class="nota"> · ${b.cuenta ? 'impacto bajo' : 'ya estaba fuera'}</span>`}
     ${b.nota ? `<div class="nota">${esc(b.nota)}</div>` : ''}</li>`).join('')}</ul>`;
  const moved = p.visit_base !== p.visit || p.local_base !== p.local ? `<br>sin bajas ${p.visit_base}–${p.local_base}` : '';
  return `<details class="gcard"><summary>
    <div class="match">
      <div class="tm">${logo(a.tri)}<div>${esc(a.tri)}<small>${esc(a.balance ?? '')} · visitante</small></div></div>
      <div class="score">${Math.round(p.visit)}–${Math.round(p.local)}<small>${esc(c.inicio)}</small></div>
      <div class="tm h"><div style="text-align:right">${esc(h.tri)}<small>local · ${esc(h.balance ?? '')}</small></div>${logo(h.tri)}</div>
    </div>
    <div class="wp" role="img" aria-label="Probabilidad de victoria ${esc(a.tri)} ${pct(pa)}, ${esc(h.tri)} ${pct(p.p_local)}">
      <div style="width:${(pa * 100).toFixed(1)}%;background:${col(a.tri)}"></div><div style="flex:1;background:${homeCol(a.tri, h.tri)}"></div></div>
    <div class="wpl"><span>${pct(pa)}</span><span class="mkt">gana</span><span>${pct(p.p_local)}</span></div>
    <div class="facts"><span class="chip">Hándicap ${esc(spread)}</span><span class="chip">Total ${p.total}</span>${chips}</div>
    <div class="more">Ver ficha ▾</div>
  </summary>
  <div class="gbody">
    <div><p class="cmpt">Comparativa · barra más larga = mejor puesto en la liga</p><div class="cmp">
      ${cmpRow('Ataque /100', a, h, 'ORtg')}${cmpRow('Defensa /100', a, h, 'DRtg')}${cmpRow('Ritmo', a, h, 'ritmo')}
      ${cmpRow('Puntos a favor', a, h, 'pts')}${cmpRow('Puntos en contra', a, h, 'pts_allowed')}
      ${cmpRow('Rebotes concede', a, h, 'REB_allowed')}${cmpRow('Asist. concede', a, h, 'AST_allowed')}${cmpRow('Triples concede', a, h, 'FG3M_allowed')}
    </div><p class="mkt" style="margin-top:10px">Últimos 10: ${esc(a.tri)} ${esc(a.ult10 ?? '–')} · ${esc(h.tri)} ${esc(h.ult10 ?? '–')}${moved ? ' · predicción' + moved : ''}</p></div>
    <div class="inj"><h4>${logo(a.tri)} Bajas ${esc(a.tri)}</h4>${inj(a)}<h4>${logo(h.tri)} Bajas ${esc(h.tri)}</h4>${inj(h)}</div>
  </div></details>`;
}

function pickHtml(r, withGame) {
  return `<div class="pick"><span class="badge g-${esc(r.nota)}">${esc(r.nota)}</span>
    <div>${withGame ? `<div class="mkt">${esc(r.partido)} · ${esc(r.inicio)}</div>` : ''}<div class="sel">${esc(r.seleccion)}${led.plan.has(r.id) ? '<span class="inplan">EN EL PLAN</span>' : ''}</div>
      <div class="mkt">${esc(r.mercado)} · <span class="hide-sm">${esc(srcLabel(r))}</span></div>
      ${r.contexto ? `<div class="ctx">${esc(r.contexto)}</div>` : ''}${r.aviso ? `<div class="warn">⚠ ${esc(r.aviso)}</div>` : ''}</div>
    <div class="right"><div class="odds">${r.cuota.toFixed(2)}</div><span class="evp ${r.EV >= 0 ? 'pos' : 'neg'}">${r.EV >= 0 ? '+' : ''}${(r.EV * 100).toFixed(1)}%</span>
      <div class="prob" title="${esc(probTitle(r))}">${pct(r.p)}<small>prob. media</small></div>
      <div class="stk">${stakeOf(r) > 0 ? 'stake ' + eur(stakeOf(r)) : 'sin stake'}</div></div>
    <div class="full">${meter(r)}${whyHtml(r)}${saveBtn(r)}</div></div>`;
}

function render() {
  const minEv = +$('ev').value / 100, maxOdds = +$('odds').value, q = $('q').value.trim().toLowerCase();
  $('evOut').textContent = $('ev').value + '%';
  $('oddsOut').textContent = (+$('odds').value).toFixed(1);
  const vis = rows.filter(r => r.EV >= minEv && r.cuota <= maxOdds && state.src.has(r.fuente) && state.grades.has(r.nota)
    && (!q || `${r.partido} ${r.seleccion} ${r.mercado}`.toLowerCase().includes(q)))
    .sort(byOrder);
  $('selSub').textContent = vis.length
    ? `${vis.length} con estos filtros · probabilidad media ${pct(vis.reduce((s, r) => s + r.p, 0) / vis.length)}` : '0 con estos filtros';
  if (!vis.length) { $('out').innerHTML = '<div class="empty">Ninguna selección cumple los filtros. Baja el EV mínimo o activa más notas.</div>'; return; }
  if (state.view === 'rank') { $('out').innerHTML = `<div class="group">${vis.map(r => pickHtml(r, true)).join('')}</div>`; return; }
  const byGame = new Map();
  for (const r of vis) { if (!byGame.has(r.partido)) byGame.set(r.partido, []); byGame.get(r.partido).push(r); }
  $('out').innerHTML = [...byGame.entries()].map(([g, rs]) => `<div class="group"><h3>${esc(g)} <small>${esc(rs[0].inicio)} · ${rs.length}</small>
    ${rs[0].link ? `<a href="${esc(rs[0].link)}" target="_blank" rel="noopener">Abrir en la casa ↗</a>` : ''}</h3>${rs.map(r => pickHtml(r, false)).join('')}</div>`).join('');
}

for (const id of ['ev', 'odds', 'q']) $(id).addEventListener('input', render);
function refreshAll() { refreshLedger(); renderTop(); render(); }
document.addEventListener('click', e => {
  const c = e.target.closest('button.cancel');
  if (c) { const f = c.closest('form'); f.previousElementSibling.hidden = false; f.remove(); return; }
  const b = e.target.closest('button.save'); if (!b) return;
  const r = byId.get(b.dataset.id); if (!r) return;
  b.hidden = true;
  b.insertAdjacentHTML('afterend', saveForm(r));
  const f = b.nextElementSibling; formInfo(f); f.elements.cuota.focus();
});
document.addEventListener('input', e => {
  const f = e.target.closest('form.saveform'); if (!f) return;
  const r = byId.get(f.dataset.id);
  if (e.target.name === 'stake') f.dataset.touched = '1';
  else if (!f.dataset.touched && !led.plan.has(r.id)) {  // fuera del plan, el stake Kelly sigue a la cuota tomada
    const c = num(f.elements.cuota.value);
    if (c > 1) f.elements.stake.value = kellyStake(r, c).toFixed(2);
  }
  formInfo(f);
});
document.addEventListener('submit', e => {
  const f = e.target;
  e.preventDefault();
  if (f.id === 'setupForm') {
    const v = num(f.elements.banca.value);
    if (!(v > 0)) { f.elements.banca.focus(); return; }
    if (persist({banca_inicial: round2(v), apuestas: []})) refreshAll();
    return;
  }
  if (!f.classList.contains('saveform')) return;
  const r = byId.get(f.dataset.id), c = num(f.elements.cuota.value), s = num(f.elements.stake.value);
  if (!(c > 1)) { f.elements.cuota.focus(); return; }
  if (!(s > 0)) { f.elements.stake.focus(); return; }
  const store = loadStore() || {banca_inicial: planInfo.banca_nominal, apuestas: []};
  store.apuestas.push(newBet(r, round2(c), round2(s)));
  if (persist(store)) refreshAll();
});
window.addEventListener('storage', e => { if (e.key === STORE_KEY) refreshAll(); });
for (const [id, key, set] of [['grade', 'g', state.grades], ['src', 'src', state.src]]) $(id).addEventListener('click', e => {
  const b = e.target.closest('button'); if (!b) return;
  const on = b.getAttribute('aria-pressed') !== 'true';
  b.setAttribute('aria-pressed', on); on ? set.add(b.dataset[key]) : set.delete(b.dataset[key]); render();
});
$('view').addEventListener('click', e => {
  const b = e.target.closest('button'); if (!b) return;
  state.view = b.dataset.view;
  for (const x of $('view').querySelectorAll('button')) x.setAttribute('aria-pressed', x === b);
  render();
});
$('sort').addEventListener('click', e => {
  const b = e.target.closest('button'); if (!b) return;
  const i = state.sort.findIndex(s => s.k === b.dataset.k);
  if (i < 0) {
    if (state.sort.length === 1 && state.sort[0].k === 'score') state.sort = [];  // el orden por defecto se sustituye
    state.sort.push({k: b.dataset.k, d: -1}); if (state.sort.length > 2) state.sort.shift();
  }
  else if (state.sort[i].d < 0) state.sort[i].d = 1;
  else { state.sort.splice(i, 1); if (!state.sort.length) state.sort.push({k: 'score', d: -1}); }
  sortButtons(); render();
});
sortButtons();
refreshLedger();
renderTop();
$('games').innerHTML = cards.map(gameCard).join('') || '<div class="empty">No hay partidos en el horizonte del informe.</div>';
render();
</script>
</body>
</html>
"""


_PAGE_COLS = ["id", "inicio", "inicio_utc", "partido", "mercado", "seleccion", "cuota", "p", "p_modelo", "p_ref",
              "p_push", "p_extra", "EV", "stake_plan", "fuente", "casa_ref", "aviso", "contexto", "link", "nota",
              "score", "a_favor", "en_contra", "liquidacion", "fixture_id", "market_id", "outcome_id", "game_id"]


def _json(obj) -> str:
    """JSON seguro dentro de <script>."""
    return json.dumps(obj, ensure_ascii=False, default=float).replace("</", "<\\/")


def write_html(df: pd.DataFrame, path: Path, meta: str, min_ev: float, max_odds: float, book: str,
               cards: list[dict], state: dict) -> Path:
    """Informe del día. `state` lleva las reglas de la banca; los stakes del plan (`stake_plan`) están calculados
    para `state["banca_nominal"]` y la página los reescala a la banca que el usuario tiene en su navegador."""
    web = page_rows(df)
    meta = f"{meta} ({len(web)} en esta página)"
    data = web.reindex(columns=_PAGE_COLS).to_json(orient="records", force_ascii=False).replace("</", "<\\/")
    html = (_TEMPLATE.replace("__LEDGER__", _LEDGER_JS)
            .replace("__META__", _escape(meta))
            .replace("__TITLE__", _escape(meta.split("|")[0].strip()))
            .replace("__BOOK__", _escape(book))
            .replace("__MINEV__", f"{min_ev * 100:g}")
            .replace("__MAXODDS__", f"{min(max_odds, 15):g}")
            .replace("__CARDS__", _json(cards))
            .replace("__PLAN__", _json(state))
            .replace("__DATA__", data))
    path.write_text(html, encoding="utf-8")
    return path


MAX_DISCARDED_ON_PAGE = 150


def page_rows(df: pd.DataFrame) -> pd.DataFrame:
    """Filas que van en la página: las no descartadas, las del plan y, para el filtro "Descartadas", las
    descartadas con EV positivo que tienen precio de mercado (las mejores por EV). Las demás solo van al CSV:
    con todas, la página pesaba más de 4 MB en el móvil."""
    keep = (df["nota"] != "X") | df["stake_plan"].notna()
    extra = df[~keep & (df["EV"] >= 0) & (df["fuente"] != "modelo")].nlargest(MAX_DISCARDED_ON_PAGE, "EV")
    return pd.concat([df[keep], extra])


def _escape(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


# ------------------------------------------------------- registro de apuestas en el navegador
# Compartido por index.html y apuestas.html. La parte entre grading:start y grading:end replica bets.grade para los
# mercados de equipo (los tests la ejecutan con node si está disponible).
_LEDGER_JS = r"""
const STORE_KEY = 'nbavalue.v1', RULES_KEY = 'nbavalue.reglas';
const SETTLED = ['ganada', 'perdida', 'devuelta'];
/* grading:start */
const AUTO_KINDS = ['moneyline', 'spread', 'total', 'team_total'];
const round2 = x => Math.round(x * 100) / 100;
const parseInfo = x => { if (x && typeof x === 'object') return x; try { return JSON.parse(x); } catch { return null; } };
// Puntos del equipo: con prórroga si ot; si no, la suma de los 4 cuartos. null si faltan datos.
function gamePoints(game, team, ot) {
  const k = String(team);
  if (ot) return game.pts && game.pts[k] != null ? +game.pts[k] : null;
  const q = game.quarters && game.quarters[k];
  return Array.isArray(q) && q.length === 4 ? q.reduce((s, v) => s + +v, 0) : null;
}
const cmpLine = (value, line, over) => value === line ? 'devuelta' : (value > line) === over ? 'ganada' : 'perdida';
// [estado, detalle] con las reglas de bet365 (como bets.grade); null si no se puede liquidar sola (queda a mano).
function gradeBet(info, game) {
  if (!info || !game || !AUTO_KINDS.includes(info.kind) || info.period !== 'game') return null;
  const hp = gamePoints(game, info.home, info.ot), ap = gamePoints(game, info.away, info.ot);
  if (hp == null || ap == null) return null;
  const detail = `${ap}-${hp} (visitante-local${info.ot ? '' : ', sin prórroga'})`;
  const home = String(info.team) === String(info.home), mine = home ? hp : ap, theirs = home ? ap : hp;
  if (info.kind === 'moneyline') {
    if (mine === theirs) return ['devuelta', detail];
    if (mine > theirs) return ['ganada', detail];
    if (!info.early20) return ['perdida', detail];
    // Oferta +20: perdió, pero se cobra si llegó a ir 20 arriba
    const lead = game.max_lead ? game.max_lead[String(info.team)] : null;
    if (lead == null) return null;
    return lead >= 20 ? ['ganada', `${detail} · oferta +20 (llegó a +${lead})`] : ['perdida', `${detail} · ventaja máx. +${lead}`];
  }
  if (info.kind === 'spread') return [cmpLine(mine - theirs + +info.line, 0, true), detail];
  if (info.kind === 'total') return [cmpLine(hp + ap, +info.line, info.outcome === 'Over'), detail];
  return [cmpLine(mine, +info.line, info.outcome === 'Over'), detail];  // team_total
}
function setResult(b, estado, detalle) {
  b.estado = estado;
  b.detalle = detalle || '';
  b.beneficio = estado === 'ganada' ? round2(b.stake * (b.cuota - 1)) : estado === 'perdida' ? -b.stake
    : estado === 'devuelta' ? 0 : null;
}
// Liquida las pendientes con resultados.json y completa la cuota de cierre. Devuelve cuántas apuestas cambió.
function applyResults(store, res) {
  let n = 0;
  for (const b of store.apuestas) {
    let changed = false;
    const close = res.cierre ? res.cierre[`${b.fixture_id}|${b.market_id}|${b.outcome_id}`] : null;
    if (b.cuota_cierre == null && close > 0) { b.cuota_cierre = +close; changed = true; }
    if (b.estado === 'pendiente') {
      const g = gradeBet(parseInfo(b.liquidacion), res.partidos ? res.partidos[b.game_id] : null);
      if (g) { setResult(b, g[0], g[1]); changed = true; }
    }
    n += changed;
  }
  return n;
}
/* grading:end */
function loadStore() {
  try { const s = JSON.parse(localStorage.getItem(STORE_KEY)); return s && Array.isArray(s.apuestas) ? s : null; }
  catch { return null; }
}
const saveStore = s => localStorage.setItem(STORE_KEY, JSON.stringify(s));
const eur = x => (+x).toFixed(2).replace('.', ',') + ' €';
const fmtPct = (x, d = 1) => (x >= 0 ? '+' : '') + (x * 100).toFixed(d).replace('.', ',') + '%';
// Kelly completo con push (stake devuelto), como probability.kelly
function kellyFrac(pWin, pPush, price) {
  const b = price - 1, pLose = 1 - pWin - pPush;
  if (b <= 0 || pWin + pLose <= 0) return 0;
  return Math.max(0, (pWin * b - pLose) / (b * (pWin + pLose)));
}
const bySettleOrder = (a, b) => (Date.parse(a.inicio_utc) || 0) - (Date.parse(b.inicio_utc) || 0)
  || String(a.creada).localeCompare(String(b.creada));
function bankState(store) {
  const ini = +store.banca_inicial;
  let cur = ini, peak = ini;
  for (const b of store.apuestas.filter(b => SETTLED.includes(b.estado)).sort(bySettleOrder)) {
    cur += +b.beneficio || 0;
    peak = Math.max(peak, cur);
  }
  const open = store.apuestas.filter(b => b.estado === 'pendiente').reduce((s, b) => s + +b.stake, 0);
  return {inicial: ini, actual: round2(cur), maximo: round2(peak), caida: peak > 0 ? (peak - cur) / peak : 0,
          en_juego: round2(open), disponible: round2(cur - open)};
}
function summarize(bets) {
  const st = bets.filter(b => SETTLED.includes(b.estado)), dec = st.filter(b => b.estado !== 'devuelta');
  const sum = (xs, f) => xs.reduce((s, b) => s + f(b), 0);
  const staked = sum(st, b => +b.stake), profit = sum(st, b => +b.beneficio || 0);
  const clvs = st.filter(b => b.cuota_cierre > 0).map(b => b.cuota / b.cuota_cierre - 1);
  return {apuestas: bets.length, liquidadas: st.length, pendientes: bets.length - st.length,
          apostado: round2(staked), beneficio: round2(profit), roi: staked ? profit / staked : 0,
          acierto: dec.length ? dec.filter(b => b.estado === 'ganada').length / dec.length : 0,
          beneficio_esperado: round2(sum(st, b => (+b.ev || 0) * b.stake)),
          clv: clvs.length ? clvs.reduce((s, x) => s + x, 0) / clvs.length : null};
}
// Notas permitidas según la experiencia acumulada y avisos de revisión (como selection.phase).
function phaseOf(bets, bank, rules) {
  const s = summarize(bets), n = s.liquidadas, v = rules.validation_bets ?? 50, reviews = [];
  let notas = ['A', 'B'], fase, validacion = null;
  if (bank.actual <= 0.5 * bank.inicial) {
    notas = [];
    fase = `Pausa: la banca (${eur(bank.actual)}) ha caído a la mitad de la inicial. Revisa el CLV y el estudio antes de seguir`;
  } else if (n < v) {
    fase = `Validación: ${n}/${v} apuestas liquidadas, notas A y B`;
    validacion = [n, v];
  } else if (s.clv != null && s.clv < 0) {
    notas = [];
    fase = `Pausa: CLV medio ${fmtPct(s.clv)} tras ${n} apuestas; la ventaja no se confirma`;
  } else fase = 'Crecimiento: CLV no negativo, se permiten notas A y B';
  if (bank.caida >= 0.30)
    reviews.push(`La banca está un ${Math.round(bank.caida * 100)}% por debajo de su máximo (${eur(bank.maximo)}). Revisa en el panel qué nota y tipo de mercado están perdiendo.`);
  if (n && n % 50 === 0)
    reviews.push(`Revisión de ${n} apuestas: ROI ${fmtPct(s.roi)}, CLV ${s.clv == null ? '–' : fmtPct(s.clv)}. Compara con el beneficio esperado.`);
  if (n >= 30 && s.clv != null && s.clv < -0.02)
    reviews.push(`Tus cuotas quedan un ${(Math.abs(s.clv) * 100).toFixed(1).replace('.', ',')}% por debajo del cierre: apuesta antes (cuando sale el informe) o sube MIN_EV.`);
  if (n >= 50 && s.beneficio < s.beneficio_esperado - 3 * Math.max(1, bank.inicial * 0.1))
    reviews.push('El beneficio real va muy por debajo del esperado: el modelo puede estar sobrestimando su ventaja.');
  return {fase, notas, revisiones: reviews, liquidadas: n, validacion, pausa: !notas.length};
}
"""

_BETS_TEMPLATE = """<!doctype html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Mis apuestas NBA</title>
<link href="https://fonts.googleapis.com/css2?family=Barlow+Condensed:wght@500;700&family=Barlow:wght@400;600&display=swap" rel="stylesheet">
<style>
:root{--court:#E9EEF3;--ink:#13233F;--muted:#5A6B82;--line:#C8D2DE;--sheet:#FFFFFF;--edge:#167A55;--short:#B4412F;--ball:#E36F26}
*{box-sizing:border-box}
body{margin:0;background:var(--court);color:var(--ink);font:15px/1.45 Barlow,system-ui,sans-serif}
.wrap{max-width:1100px;margin:0 auto;padding:28px 20px 60px}
h1{font:700 44px/1 "Barlow Condensed",sans-serif;margin:0}
h2{font:700 26px/1 "Barlow Condensed",sans-serif;margin:30px 0 10px;display:flex;align-items:baseline;gap:10px;flex-wrap:wrap}
h2 small{font:500 14px Barlow,sans-serif;color:var(--muted)}
.sub{color:var(--muted);margin:6px 0 22px}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px}
.kpi{background:var(--sheet);padding:12px 14px}
.kpi b{display:block;font:700 30px/1.1 "Barlow Condensed",sans-serif}
.kpi span{color:var(--muted);font-size:13px}
.pos{color:var(--edge)} .neg{color:var(--short)}
.chart{background:var(--sheet);padding:10px}
.tw{overflow-x:auto;border-radius:14px;box-shadow:0 2px 10px rgba(15,28,51,.07)}
table{width:100%;border-collapse:collapse;background:var(--sheet)}
th{font-weight:600;color:var(--muted);text-align:left;padding:8px 12px;border-bottom:1px solid var(--line);font-size:13px}
td{padding:8px 12px;border-bottom:1px solid var(--court)}
td.num,th.num{text-align:right;white-space:nowrap}
td.num{font:500 18px "Barlow Condensed",sans-serif}
.mkt{color:var(--muted);font-size:13px}
.chip{display:inline-block;padding:1px 8px;border-radius:10px;font-size:12px;font-weight:600}
.chip.won{background:#D7EFE4;color:var(--edge)} .chip.lost{background:#F3DAD5;color:var(--short)}
.chip.void{background:var(--court);color:var(--muted)} .chip.pend{background:#FBE7D9;color:#9A4A15}
.note{color:var(--muted);font-size:13px;margin-top:8px;max-width:75ch}
.phase{font-weight:600;margin:0 0 8px}
.review{color:#9A4A15;margin:4px 0}
.top{background:linear-gradient(135deg,#0F1C33,#1B3157);color:#fff;padding:22px 0 26px;margin-bottom:22px}
.brand{display:flex;align-items:center;gap:12px;flex-wrap:wrap}
.brand h1 span{color:var(--ball)}
.nav{margin-left:auto;display:flex;gap:6px}
.nav a{text-decoration:none;color:#fff;padding:6px 14px;border-radius:999px;border:1px solid rgba(255,255,255,.25);font-weight:600;font-size:14px}
.nav a.on{background:#fff;color:#0F1C33}
.top .sub{color:#B8C4D6;margin:8px 0 0}
.kpi,.chart{box-shadow:0 2px 10px rgba(15,28,51,.07);border-radius:14px}
.bet{background:var(--sheet);border-radius:14px;padding:12px 14px;margin-bottom:8px;display:grid;grid-template-columns:minmax(0,1fr) auto;gap:4px 14px;box-shadow:0 1px 6px rgba(15,28,51,.05)}
.bet .sel{font-weight:600}
.bet .right{text-align:right}
.bet .odds{font:700 22px/1.1 "Barlow Condensed",sans-serif;margin-top:4px;white-space:nowrap}
.bet .pl{font:700 20px/1.1 "Barlow Condensed",sans-serif}
.acts{grid-column:1/-1;display:flex;flex-wrap:wrap;gap:6px;margin-top:4px}
.btn{border:1px solid var(--line);background:var(--sheet);border-radius:8px;padding:5px 11px;font:600 13px Barlow,sans-serif;color:var(--ink);cursor:pointer}
.btn:hover{border-color:var(--ink)}
.btn.won{color:var(--edge);border-color:#A9D8C2}.btn.lost{color:var(--short);border-color:#E6B8AE}
.btn.ghost{border-color:transparent;color:var(--muted);margin-left:auto}
.btn.dark{background:var(--ink);border-color:var(--ink);color:#fff}
.tools{display:flex;flex-wrap:wrap;gap:10px;align-items:center;background:var(--sheet);border-radius:14px;padding:12px 14px;box-shadow:0 2px 10px rgba(15,28,51,.07)}
.tools form{display:flex;gap:8px;align-items:center;margin-right:auto}
.tools input[name=banca]{width:110px;border:1px solid var(--line);border-radius:8px;padding:6px 8px;font:600 15px Barlow,sans-serif;color:var(--ink)}
.empty{background:var(--sheet);border:1px dashed var(--line);border-radius:14px;padding:22px;color:var(--muted)}
:focus-visible{outline:2px solid var(--ball);outline-offset:2px}
@media (max-width:760px){.hide-sm{display:none}h1{font-size:34px}.nav{margin-left:0}.kpis{grid-template-columns:repeat(2,1fr);gap:8px}.kpi b{font-size:24px}td,th{padding:7px 8px}}
</style></head><body>
<header class="top"><div class="wrap" style="padding-top:0;padding-bottom:0">
<div class="brand"><h1>Valor <span>NBA</span></h1><nav class="nav"><a href="index.html">Informe</a><a class="on" href="apuestas.html">Mis apuestas</a></nav></div>
<p class="sub" id="meta">Cargando…</p></div></header>
<main class="wrap" style="padding-top:0">
<p class="phase" id="phase"></p>
<div id="reviews"></div>
<section class="kpis" id="kpis" aria-label="Resumen"></section>
<h2>Beneficio acumulado</h2>
<div class="chart" id="chart"></div>
<p class="note">La línea naranja es el beneficio real. La gris discontinua es el que esperaba la app (suma de EV × stake).
A corto plazo la real oscila mucho alrededor de la esperada; lo importante es que con cientos de apuestas no se quede
sistemáticamente por debajo. El CLV compara tu cuota con la de cierre de la casa: si es positivo de media, estás
consiguiendo mejores precios que el mercado final, que es la mejor señal temprana de que el método funciona.</p>
<h2>Por nota de la selección</h2><div id="byGrade"></div>
<p class="note">Si la nota funciona, el ROI y el CLV deberían ser mejores en A que en B, y en B que en C.</p>
<h2>Por mercado</h2><div id="byMarket"></div>
<h2>Todas las apuestas <small id="listSub"></small></h2>
<div id="list"></div>
<h2>Tu banca y copia de seguridad</h2>
<div class="tools">
  <form id="bankForm"><label for="banca">Banca inicial</label><input id="banca" name="banca" inputmode="decimal" autocomplete="off"> €
    <button type="submit" class="btn dark">Guardar</button></form>
  <button type="button" class="btn" id="export">Exportar copia (JSON)</button>
  <label class="btn" for="import">Importar copia</label><input type="file" id="import" accept="application/json,.json" hidden>
</div>
<p class="note">Tus apuestas se guardan <b>solo en este navegador y en este dispositivo</b> (almacenamiento local): no se envían a
ningún servidor. Si borras los datos del navegador o cambias de móvil se pierden, así que exporta una copia de vez en cuando
e impórtala donde quieras seguir (se combinan sin duplicar). La página solo descarga los resultados públicos
(resultados.json) para liquidar sola las apuestas de ganador, hándicap y totales del partido; las demás se marcan a mano.</p>
</main>
<script>__LEDGER__</script>
<script>
const $ = id => document.getElementById(id);
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const num = s => parseFloat(String(s).replace(',', '.'));
const signed = x => (x > 0 ? '+' : x < 0 ? '−' : '') + eur(Math.abs(x));
const cls = x => x > 0 ? 'pos' : x < 0 ? 'neg' : '';
const when = iso => iso ? new Date(iso).toLocaleString('es-ES', {day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit'}) : '';
const STATUS = {ganada: 'won', perdida: 'lost', devuelta: 'void', pendiente: 'pend'};
// Reglas que guardó el último informe abierto en este navegador; si no, las de por defecto
const RULES = (() => {
  const d = {validation_bets: 50};
  try { return {...d, ...JSON.parse(localStorage.getItem(RULES_KEY) || '{}')}; } catch { return d; }
})();
let store = loadStore() || {banca_inicial: RULES.banca_nominal || 100, apuestas: []};
let results = null, resultsNote = 'cargando resultados…';

function persist() {
  try { saveStore(store); return true; }
  catch { alert('No se pudo guardar en este navegador (¿modo privado o almacenamiento lleno?).'); return false; }
}

function chart(st) {
  if (!st.length) return '<p class="note">Aún no hay apuestas liquidadas.</p>';
  const real = [0], exp = [0];
  for (const b of st) { real.push(real.at(-1) + (+b.beneficio || 0)); exp.push(exp.at(-1) + (+b.ev || 0) * b.stake); }
  // Se dibuja al ancho real del contenedor para que el texto no encoja en el móvil
  const w = Math.max(300, ($('chart').clientWidth || 640) - 20), h = 240, pad = 30;
  const lo = Math.min(...real, ...exp), hi = Math.max(...real, ...exp), span = (hi - lo) || 1;
  const x = i => pad + i * (w - 2 * pad) / Math.max(real.length - 1, 1), y = v => h - pad - (v - lo) * (h - 2 * pad) / span;
  const pts = vals => vals.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(' ');
  return `<svg viewBox="0 0 ${w} ${h}" width="100%" role="img" aria-label="Beneficio acumulado real y esperado">
    <line x1="${pad}" x2="${w - pad}" y1="${y(0).toFixed(1)}" y2="${y(0).toFixed(1)}" stroke="#C8D2DE"/>
    <text x="${pad}" y="${(y(0) - 6).toFixed(1)}" font-size="13" fill="#5A6B82">0 €</text>
    <polyline points="${pts(exp)}" fill="none" stroke="#5A6B82" stroke-width="2" stroke-dasharray="6 5"/>
    <polyline points="${pts(real)}" fill="none" stroke="#E36F26" stroke-width="3"/>
    <text x="${w - pad}" y="${Math.max(16, y(real.at(-1)) - 8).toFixed(1)}" font-size="15" text-anchor="end" fill="#13233F">${signed(real.at(-1))}</text>
    <text x="${w - pad}" y="${h - 8}" font-size="13" text-anchor="end" fill="#5A6B82">${st.length} apuestas liquidadas</text></svg>`;
}

function breakdown(st, key, label) {
  if (!st.length) return '<p class="note">Aún no hay apuestas liquidadas.</p>';
  const groups = new Map();
  for (const b of st) { const k = b[key] || 'sin dato'; if (!groups.has(k)) groups.set(k, []); groups.get(k).push(b); }
  const rows = [...groups].map(([k, bs]) => [k, summarize(bs)]).sort((a, b) => b[1].apostado - a[1].apostado);
  return `<div class="tw"><table><thead><tr><th>${label}</th><th class="num">Apuestas</th><th class="num hide-sm">Apostado</th>
    <th class="num">Beneficio</th><th class="num">ROI</th><th class="num">CLV</th></tr></thead><tbody>${rows.map(([k, s]) =>
    `<tr><td>${esc(k)}</td><td class="num">${s.liquidadas}</td><td class="num hide-sm">${eur(s.apostado)}</td>
     <td class="num ${cls(s.beneficio)}">${signed(s.beneficio)}</td><td class="num">${fmtPct(s.roi)}</td>
     <td class="num">${s.clv == null ? '–' : fmtPct(s.clv)}</td></tr>`).join('')}</tbody></table></div>`;
}

function betCard(b) {
  const info = parseInfo(b.liquidacion);
  const auto = info && AUTO_KINDS.includes(info.kind) && info.period === 'game';
  const clv = b.cuota_cierre > 0 ? ` · cierre ${(+b.cuota_cierre).toFixed(2)} (CLV ${fmtPct(b.cuota / b.cuota_cierre - 1)})` : '';
  const acts = b.estado === 'pendiente'
    ? `<button type="button" class="btn won" data-act="ganada">✓ Ganada</button><button type="button" class="btn lost" data-act="perdida">✗ Perdida</button>
       <button type="button" class="btn" data-act="devuelta">Devuelta</button>`
    : b.detalle === 'manual' ? '<button type="button" class="btn" data-act="reabrir">Reabrir</button>' : '';
  return `<article class="bet" data-uid="${esc(b.uid)}">
    <div><div class="mkt">${esc(b.partido)} · ${when(b.inicio_utc)}</div><div class="sel">${esc(b.seleccion)}</div>
      <div class="mkt">${esc(b.mercado)}${b.nota ? ` · nota ${esc(b.nota)}` : ''} · EV ${fmtPct(+b.ev || 0)}${clv}</div>
      ${b.detalle ? `<div class="mkt">${b.detalle === 'manual' ? 'Marcada a mano' : `Resultado: ${esc(b.detalle)}`}</div>` : ''}
      ${b.estado === 'pendiente' && !auto ? '<div class="mkt">Este mercado no se liquida solo: márcalo cuando acabe.</div>' : ''}</div>
    <div class="right"><span class="chip ${STATUS[b.estado] || ''}">${esc(b.estado)}</span>
      <div class="odds">${(+b.cuota).toFixed(2)} · ${eur(b.stake)}</div>
      ${b.beneficio != null ? `<div class="pl ${cls(b.beneficio)}">${signed(+b.beneficio)}</div>` : ''}</div>
    <div class="acts">${acts}<button type="button" class="btn ghost" data-act="borrar">Borrar</button></div></article>`;
}

function render() {
  const bets = store.apuestas, bank = bankState(store), s = summarize(bets), ph = phaseOf(bets, bank, RULES);
  const st = bets.filter(b => SETTLED.includes(b.estado)).sort(bySettleOrder);
  $('meta').textContent = `${s.apuestas} apuestas · ${s.liquidadas} liquidadas · ${resultsNote}`;
  $('phase').textContent = ph.fase;
  $('reviews').innerHTML = ph.revisiones.map(t => `<p class="review">⚑ ${esc(t)}</p>`).join('');
  const kpis = [
    [eur(bank.actual), `Banca (inicial ${eur(bank.inicial)}, máx. ${eur(bank.maximo)})`, cls(bank.actual - bank.inicial)],
    [signed(s.beneficio), 'Beneficio', cls(s.beneficio)],
    [fmtPct(s.roi), 'ROI (beneficio / apostado)', cls(s.roi)],
    [eur(s.apostado), 'Apostado en liquidadas', ''],
    [`${Math.round(s.acierto * 100)}%`, 'Acierto (sin devueltas)', ''],
    [signed(s.beneficio_esperado), 'Beneficio esperado (Σ EV × stake)', cls(s.beneficio_esperado)],
    [s.clv == null ? '–' : fmtPct(s.clv), 'CLV medio (tu cuota / cierre − 1)', cls(s.clv || 0)],
    [String(s.pendientes), `Pendientes (${eur(bank.en_juego)} en juego)`, ''],
  ];
  $('kpis').innerHTML = kpis.map(([v, t, c]) => `<div class="kpi"><b class="${c}">${v}</b><span>${t}</span></div>`).join('');
  $('chart').innerHTML = chart(st);
  $('byGrade').innerHTML = breakdown(st, 'nota', 'Nota');
  $('byMarket').innerHTML = breakdown(st, 'mercado', 'Mercado');
  const list = [...bets].sort((a, b) => (a.estado === 'pendiente') !== (b.estado === 'pendiente')
    ? (a.estado === 'pendiente' ? -1 : 1) : -bySettleOrder(a, b));
  $('listSub').textContent = s.pendientes ? 'pendientes primero' : '';
  $('list').innerHTML = list.map(betCard).join('')
    || '<div class="empty">Aún no has guardado apuestas. Guárdalas desde el <a href="index.html">Informe</a> con «Guardar apuesta».</div>';
  if (document.activeElement !== $('banca')) $('banca').value = (+store.banca_inicial).toFixed(2);
}

$('list').addEventListener('click', e => {
  const btn = e.target.closest('button[data-act]'); if (!btn) return;
  const uid = btn.closest('.bet').dataset.uid, b = store.apuestas.find(x => x.uid === uid), act = btn.dataset.act;
  if (!b) return;
  if (act === 'borrar') {
    if (!confirm(`¿Borrar la apuesta «${b.seleccion}» (${b.partido})?`)) return;
    store.apuestas = store.apuestas.filter(x => x !== b);
  } else if (act === 'reabrir') setResult(b, 'pendiente', '');
  else setResult(b, act, 'manual');
  if (persist()) render();
});
$('bankForm').addEventListener('submit', e => {
  e.preventDefault();
  const v = num($('banca').value);
  if (!(v > 0)) { $('banca').focus(); return; }
  store.banca_inicial = round2(v);
  $('banca').blur();
  if (persist()) render();
});
$('export').addEventListener('click', () => {
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([JSON.stringify(store, null, 1)], {type: 'application/json'}));
  a.download = `nbavalue-apuestas-${new Date().toISOString().slice(0, 10)}.json`;
  document.body.append(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
});
// Importar combina por uid: no duplica y una liquidada sustituye a su copia pendiente.
$('import').addEventListener('change', async e => {
  const file = e.target.files[0]; e.target.value = '';
  if (!file) return;
  let data;
  try { data = JSON.parse(await file.text()); } catch { data = null; }
  if (!data || !Array.isArray(data.apuestas)) { alert('Ese archivo no es una copia de Mis apuestas.'); return; }
  if (!loadStore() && data.banca_inicial > 0) store.banca_inicial = +data.banca_inicial;
  const idx = new Map(store.apuestas.map((b, i) => [b.uid, i]));
  let added = 0, updated = 0;
  for (const b of data.apuestas) {
    if (!b || !b.uid) continue;
    if (!idx.has(b.uid)) { idx.set(b.uid, store.apuestas.push(b) - 1); added++; }
    else if (store.apuestas[idx.get(b.uid)].estado === 'pendiente' && b.estado !== 'pendiente') {
      store.apuestas[idx.get(b.uid)] = b; updated++;
    }
  }
  if (results) applyResults(store, results);
  if (persist()) { render(); alert(`Copia importada: ${added} apuestas nuevas, ${updated} actualizadas.`); }
});
window.addEventListener('storage', e => { if (e.key === STORE_KEY) { store = loadStore() || store; render(); } });

render();
fetch('resultados.json', {cache: 'no-store'})
  .then(r => { if (!r.ok) throw new Error(r.status); return r.json(); })
  .then(res => {
    results = res;
    const n = applyResults(store, res);
    if (n) persist();
    resultsNote = `resultados del ${when(res.generado)}${n ? ` · ${n} actualizadas ahora` : ''}`;
    render();
  })
  .catch(() => { resultsNote = 'no se pudieron cargar los resultados: liquida a mano'; render(); });
</script>
</body></html>
"""


def write_bets_page(path: Path) -> Path:
    """Panel «Mis apuestas»: página fija, todo ocurre en el navegador (localStorage + resultados.json)."""
    path.write_text(_BETS_TEMPLATE.replace("__LEDGER__", _LEDGER_JS), encoding="utf-8")
    return path
