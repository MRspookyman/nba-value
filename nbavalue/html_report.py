"""Informe HTML autocontenido (sin servidor): filtros por EV, origen y texto; vista por partido o ranking."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import pandas as pd

from .bets import breakdown

_LOCAL_TZ = datetime.now().astimezone().tzinfo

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
__NOTICE__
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
Las apuestas tienen riesgo: el modelo no está demostrado frente al mercado (ver README).</p>
</main>
<script id="data" type="application/json">__DATA__</script>
<script id="cards" type="application/json">__CARDS__</script>
<script id="planinfo" type="application/json">__PLAN__</script>
<script>
const rows = JSON.parse(document.getElementById('data').textContent);
const cards = JSON.parse(document.getElementById('cards').textContent);
const planInfo = JSON.parse(document.getElementById('planinfo').textContent);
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
const stakeOf = r => r.stake_plan != null ? r.stake_plan : r.stake;
const eur = x => x.toFixed(2).replace('.', ',') + ' €';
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
  const s = stakeOf(r);
  return `<button type="button" class="save" data-cmd="python -m nbavalue bet add ${esc(r.id)}${s > 0 ? ' --stake ' + s.toFixed(2) : ''}" title="Copia el comando para guardar esta apuesta">Guardar apuesta · ${esc(r.id)}</button>`;
}

function ticket(r) {
  return `<article class="ticket g${esc(r.nota)}">
    <div class="t-top"><span class="badge g-${esc(r.nota)}">${esc(r.nota)}</span><span>${r.score}/100</span><span class="when">${esc(r.partido)} · ${esc(r.inicio)}</span></div>
    <div class="t-sel">${esc(r.seleccion)}</div><div class="mkt">${esc(r.mercado)}</div>
    ${r.aviso ? `<div class="warn">⚠ ${esc(r.aviso)}</div>` : ''}
    <div class="nums"><div><b>${r.cuota.toFixed(2)}</b><span>cuota</span></div><div class="ev"><b>${r.EV >= 0 ? '+' : ''}${(r.EV * 100).toFixed(1)}%</b><span>EV</span></div>
      <div><b>${eur(r.stake_plan)}</b><span>stake</span></div><div title="${esc(probTitle(r))}"><b>${pct(r.p)}</b><span>prob. media</span></div></div>
    ${meter(r)}${whyHtml(r)}${saveBtn(r)}</article>`;
}

function renderTop() {
  const b = planInfo.banca, f = planInfo.fase;
  const picks = rows.filter(r => r.stake_plan != null);
  const value = rows.filter(r => r.nota !== 'X');
  const best = value.reduce((m, r) => Math.max(m, r.EV), -1);
  const m = /(\\d+)\\/(\\d+)/.exec(f.fase);
  const kpi = (v, t, extra = '') => `<div class="kpi"><b>${v}</b><span>${t}</span>${extra}</div>`;
  $('kpis').innerHTML = [
    kpi(eur(b.actual), `Banca · inicial ${eur(b.inicial)}`),
    kpi(eur(b.en_juego), 'En juego ahora'),
    kpi(m ? `${m[1]}/${m[2]}` : esc(f.notas.join('+')), m ? `Validación (notas ${esc(f.notas.join(' y '))})` : 'Notas permitidas',
        m ? `<div class="bar"><i style="width:${Math.min(100, m[1] / m[2] * 100)}%"></i></div>` : ''),
    kpi(cards.length, 'Partidos analizados'),
    kpi(value.length, 'Selecciones no descartadas'),
    kpi(picks.length, 'Apuestas en el plan'),
  ].join('');
  $('planSub').textContent = `${esc(f.fase)} · Kelly ×${planInfo.kelly}`;
  $('reviews').innerHTML = f.revisiones.map(t => `<p class="review">⚑ ${esc(t)}</p>`).join('');
  if (!picks.length) {
    $('plan').innerHTML = `<div class="noplan"><span class="ico">🛑</span><div><b>Hoy no se apuesta</b>
      <p>Ninguna selección cumple los criterios del plan (${esc(f.notas.join(' o '))}, EV mínimo y sin correlación).</p>
      <p>No apostar también es una decisión con valor: evita apuestas sin ventaja real.</p></div></div>`;
    return;
  }
  const total = picks.reduce((s, r) => s + r.stake_plan, 0), gain = picks.reduce((s, r) => s + r.stake_plan * r.EV, 0);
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
    <div>${withGame ? `<div class="mkt">${esc(r.partido)} · ${esc(r.inicio)}</div>` : ''}<div class="sel">${esc(r.seleccion)}${r.stake_plan != null ? '<span class="inplan">EN EL PLAN</span>' : ''}</div>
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
document.addEventListener('click', async e => {
  const b = e.target.closest('button.save'); if (!b) return;
  try { await navigator.clipboard.writeText(b.dataset.cmd); b.textContent = 'Comando copiado: pégalo en la terminal'; }
  catch { b.textContent = b.dataset.cmd; }
});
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
renderTop();
$('games').innerHTML = cards.map(gameCard).join('') || '<div class="empty">No hay partidos en el horizonte del informe.</div>';
render();
</script>
</body>
</html>
"""


def write_html(df: pd.DataFrame, path: Path, meta: str, min_ev: float, max_odds: float, book: str,
               cards: list[dict], plan_info: dict, notice: str = "") -> Path:
    cols = ["id", "inicio", "partido", "mercado", "seleccion", "cuota", "cuota_justa", "p", "p_modelo", "p_ref",
            "EV", "stake", "stake_plan", "fuente", "casa_ref", "aviso", "contexto", "link", "nota", "score",
            "a_favor", "en_contra"]
    web = page_rows(df)
    meta = f"{meta} ({len(web)} en esta página)"
    data = web[cols].to_json(orient="records", force_ascii=False).replace("</", "<\\/")
    cards_json = json.dumps(cards, ensure_ascii=False, default=float).replace("</", "<\\/")
    html = (_TEMPLATE.replace("__META__", _escape(meta))
            .replace("__TITLE__", _escape(meta.split("|")[0].strip()))
            .replace("__BOOK__", _escape(book))
            .replace("__NOTICE__", f'<p class="review">{_escape(notice)}</p>' if notice else "")
            .replace("__MINEV__", f"{min_ev * 100:g}")
            .replace("__MAXODDS__", f"{min(max_odds, 15):g}")
            .replace("__CARDS__", cards_json)
            .replace("__PLAN__", json.dumps(plan_info, ensure_ascii=False, default=float).replace("</", "<\\/"))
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


# --------------------------------------------------------------- panel de apuestas
_STATUS_CLASS = {"ganada": "won", "perdida": "lost", "devuelta": "void", "pendiente": "pend"}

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
h2{font:700 26px/1 "Barlow Condensed",sans-serif;margin:30px 0 10px}
.sub{color:var(--muted);margin:6px 0 22px}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px}
.kpi{background:var(--sheet);border:1px solid var(--line);border-radius:10px;padding:12px 14px}
.kpi b{display:block;font:700 30px/1.1 "Barlow Condensed",sans-serif}
.kpi span{color:var(--muted);font-size:13px}
.pos{color:var(--edge)} .neg{color:var(--short)}
.chart{background:var(--sheet);border:1px solid var(--line);border-radius:10px;padding:10px}
table{width:100%;border-collapse:collapse;background:var(--sheet);border:1px solid var(--line);border-radius:10px;overflow:hidden}
th{font-weight:600;color:var(--muted);text-align:left;padding:8px 12px;border-bottom:1px solid var(--line);font-size:13px}
td{padding:8px 12px;border-bottom:1px solid var(--court)}
td.num,th.num{text-align:right;white-space:nowrap}
td.num{font:500 18px "Barlow Condensed",sans-serif}
.mkt{color:var(--muted);font-size:13px}
.chip{display:inline-block;padding:1px 8px;border-radius:10px;font-size:12px;font-weight:600}
.chip.won{background:#D7EFE4;color:var(--edge)} .chip.lost{background:#F3DAD5;color:var(--short)}
.chip.void{background:var(--court);color:var(--muted)} .chip.pend{background:#FBE7D9;color:#9A4A15}
.note{color:var(--muted);font-size:13px;margin-top:8px;max-width:75ch}
.phase{font-weight:600;margin:-12px 0 8px}
.review{color:#9A4A15;margin:4px 0}
.top{background:linear-gradient(135deg,#0F1C33,#1B3157);color:#fff;padding:22px 0 26px;margin-bottom:22px}
.brand{display:flex;align-items:center;gap:12px;flex-wrap:wrap}
.brand h1 span{color:var(--ball)}
.nav{margin-left:auto;display:flex;gap:6px}
.nav a{text-decoration:none;color:#fff;padding:6px 14px;border-radius:999px;border:1px solid rgba(255,255,255,.25);font-weight:600;font-size:14px}
.nav a.on{background:#fff;color:#0F1C33}
.top .sub{color:#B8C4D6;margin:8px 0 0}
.kpi,.chart,table{border:0;box-shadow:0 2px 10px rgba(15,28,51,.07);border-radius:14px}
@media (max-width:760px){.hide-sm{display:none}h1{font-size:34px}.nav{margin-left:0}}
</style></head><body>
<header class="top"><div class="wrap" style="padding-top:0;padding-bottom:0">
<div class="brand"><h1>Valor <span>NBA</span></h1><nav class="nav"><a href="index.html">Informe</a><a class="on" href="apuestas.html">Mis apuestas</a></nav></div>
<p class="sub">__META__</p></div></header>
<div class="wrap" style="padding-top:0">
<p class="phase">__PHASE__</p>
__REVIEWS__
<div class="kpis">__KPIS__</div>
<h2>Beneficio acumulado</h2>
<div class="chart">__CHART__</div>
<p class="note">La línea naranja es el beneficio real. La gris discontinua es el que esperaba la app (suma de EV × stake).
A corto plazo la real oscila mucho alrededor de la esperada; lo importante es que con cientos de apuestas no se quede
sistemáticamente por debajo. El CLV compara tu cuota con la de cierre de la casa: si es positivo de media, estás
consiguiendo mejores precios que el mercado final, que es la mejor señal temprana de que el método funciona.</p>
<h2>Por nota de la selección</h2>__BY_GRADE__
<p class="note">Si la nota funciona, el ROI y el CLV deberían ser mejores en A que en B, y en B que en C.</p>
<h2>Por origen de la probabilidad</h2>__BY_SOURCE__
<h2>Por tipo de mercado</h2>__BY_TYPE__
<h2>Todas las apuestas</h2>__TABLE__
</div></body></html>
"""


def write_bets_html(df: pd.DataFrame, s: dict, path: Path, bank: dict, ph: dict) -> Path:
    df = df.copy()
    df["tipo"] = df["liquidacion"].map(lambda j: "Jugador" if '"player' in (j or "") else "Equipo")
    clv = "–" if s["clv"] is None else f"{s['clv']:+.1%}"
    sign = lambda x: "pos" if x > 0 else ("neg" if x < 0 else "")  # noqa: E731
    kpis = [
        (f"{bank['actual']:.2f} €", f"Banca (inicial {bank['inicial']:.2f} €, máx. {bank['maximo']:.2f} €)",
         sign(bank["actual"] - bank["inicial"])),
        (f"{s['beneficio']:+.2f} €", "Beneficio", sign(s["beneficio"])),
        (f"{s['roi']:+.1%}", "ROI (beneficio / apostado)", sign(s["roi"])),
        (f"{s['apostado']:.2f} €", "Apostado en liquidadas", ""),
        (f"{s['acierto']:.0%}", "Acierto (sin devueltas)", ""),
        (f"{s['beneficio_esperado']:+.2f} €", "Beneficio esperado", sign(s["beneficio_esperado"])),
        (clv, "CLV medio", sign(s["clv"] or 0)),
        (str(s["pendientes"]), f"Pendientes ({s['pendiente_en_juego']:.2f} € en juego)", ""),
    ]
    df["nota"] = df["nota"].fillna("sin nota")
    html = (_BETS_TEMPLATE
            .replace("__META__", f"{s['apuestas']} apuestas · {s['liquidadas']} liquidadas · "
                                 f"actualizado {pd.Timestamp.now().strftime('%d/%m/%Y %H:%M')}")
            .replace("__PHASE__", _escape(ph["fase"]))
            .replace("__REVIEWS__", "".join(f'<p class="review">⚑ {_escape(r)}</p>' for r in ph["revisiones"]))
            .replace("__BY_GRADE__", _breakdown_table(breakdown(df, "nota"), "Nota"))
            .replace("__KPIS__", "".join(f'<div class="kpi"><b class="{c}">{_escape(v)}</b><span>{_escape(t)}</span></div>'
                                         for v, t, c in kpis))
            .replace("__CHART__", _profit_chart(df))
            .replace("__BY_SOURCE__", _breakdown_table(breakdown(df, "fuente"), "Origen"))
            .replace("__BY_TYPE__", _breakdown_table(breakdown(df, "tipo"), "Tipo"))
            .replace("__TABLE__", _bets_table(df)))
    path.write_text(html, encoding="utf-8")
    return path


def _profit_chart(df: pd.DataFrame) -> str:
    settled = df[df["estado"].isin(["ganada", "perdida", "devuelta"])].sort_values(["inicio_utc", "id"])
    if settled.empty:
        return '<p class="note">Aún no hay apuestas liquidadas.</p>'
    real = [0.0, *settled["beneficio"].cumsum().tolist()]
    expected = [0.0, *(settled["ev"] * settled["stake"]).cumsum().tolist()]
    w, h, pad = 1000, 260, 34
    lo, hi = min(real + expected), max(real + expected)
    span = (hi - lo) or 1.0
    x = lambda i: pad + i * (w - 2 * pad) / max(len(real) - 1, 1)  # noqa: E731
    y = lambda v: h - pad - (v - lo) * (h - 2 * pad) / span  # noqa: E731
    pts = lambda vals: " ".join(f"{x(i):.1f},{y(v):.1f}" for i, v in enumerate(vals))  # noqa: E731
    return (f'<svg viewBox="0 0 {w} {h}" width="100%" role="img" aria-label="Beneficio acumulado real y esperado">'
            f'<line x1="{pad}" x2="{w - pad}" y1="{y(0):.1f}" y2="{y(0):.1f}" stroke="#C8D2DE"/>'
            f'<text x="{pad}" y="{y(0) - 6:.1f}" font-size="12" fill="#5A6B82">0 €</text>'
            f'<polyline points="{pts(expected)}" fill="none" stroke="#5A6B82" stroke-width="2" stroke-dasharray="6 5"/>'
            f'<polyline points="{pts(real)}" fill="none" stroke="#E36F26" stroke-width="3"/>'
            f'<text x="{w - pad}" y="{y(real[-1]) - 8:.1f}" font-size="14" text-anchor="end" fill="#13233F">'
            f'{real[-1]:+.2f} €</text>'
            f'<text x="{w - pad}" y="{h - 8}" font-size="12" text-anchor="end" fill="#5A6B82">'
            f'{len(real) - 1} apuestas liquidadas</text></svg>')


def _breakdown_table(b: pd.DataFrame, label: str) -> str:
    if b.empty:
        return '<p class="note">Aún no hay apuestas liquidadas.</p>'
    rows = "".join(
        f'<tr><td>{_escape(str(k))}</td><td class="num">{int(r.apuestas)}</td><td class="num">{r.apostado:.2f} €</td>'
        f'<td class="num {"pos" if r.beneficio > 0 else "neg" if r.beneficio < 0 else ""}">{r.beneficio:+.2f} €</td>'
        f'<td class="num">{r.roi:+.1%}</td><td class="num">{"–" if pd.isna(r.clv) else format(r.clv, "+.1%")}</td></tr>'
        for k, r in b.iterrows())
    return (f'<table><thead><tr><th>{label}</th><th class="num">Apuestas</th><th class="num">Apostado</th>'
            f'<th class="num">Beneficio</th><th class="num">ROI</th><th class="num">CLV</th></tr></thead>'
            f'<tbody>{rows}</tbody></table>')


def _bets_table(df: pd.DataFrame) -> str:
    rows = []
    for r in df.sort_values(["inicio_utc", "id"], ascending=False).itertuples():
        start = pd.Timestamp(r.inicio_utc).tz_convert(_LOCAL_TZ).strftime("%d/%m %H:%M") if r.inicio_utc else ""
        profit = "" if pd.isna(r.beneficio) else f"{r.beneficio:+.2f} €"
        clv = "" if pd.isna(r.cuota_cierre) else f"{r.cuota_cierre:.2f} ({r.cuota / r.cuota_cierre - 1:+.0%})"
        rows.append(
            f'<tr><td class="num">#{r.id}</td><td><b>{_escape(str(r.seleccion))}</b>'
            f'<div class="mkt">{_escape(str(r.partido))} · {start} · {_escape(str(r.mercado))}</div>'
            f'{"" if pd.isna(r.resultado) or not r.resultado else f"<div class=mkt>Resultado: {_escape(str(r.resultado))}</div>"}</td>'
            f'<td class="num">{r.cuota:.2f}</td><td class="num">{r.stake:.2f} €</td>'
            f'<td class="num hide-sm">{r.ev:+.1%}</td><td class="num hide-sm">{clv}</td>'
            f'<td><span class="chip {_STATUS_CLASS.get(r.estado, "")}">{_escape(r.estado)}</span></td>'
            f'<td class="num">{profit}</td></tr>')
    return ('<table><thead><tr><th class="num">#</th><th>Apuesta</th><th class="num">Cuota</th><th class="num">Stake</th>'
            '<th class="num hide-sm">EV</th><th class="num hide-sm">Cierre (CLV)</th><th>Estado</th>'
            f'<th class="num">Beneficio</th></tr></thead><tbody>{"".join(rows)}</tbody></table>')

