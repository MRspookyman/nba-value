"""Páginas HTML estáticas (GitHub Pages): «Hoy» con el plan del día y «Mis apuestas».

Diseño para el móvil y de noche (cuando se apuesta): oscuro, una columna, la acción principal al alcance del pulgar y
navegación fija abajo. El registro de apuestas vive solo en el navegador del usuario (localStorage); Python no escribe
datos personales."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

_CSS = """
:root{color-scheme:dark;--bg:#0D1014;--surface:#161B22;--raised:#202733;--line:#29313D;--text:#E9EDF2;--muted:#97A3B4;
  --good:#4ADE80;--good-ink:#05230F;--bad:#F87171;--warn:#FBBF24;--focus:#7DD3FC}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--text);font:16px/1.45 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;
  font-variant-numeric:tabular-nums;padding-bottom:calc(72px + env(safe-area-inset-bottom));-webkit-tap-highlight-color:transparent}
::selection{background:rgba(74,222,128,.3)}
main{max-width:560px;margin:0 auto;padding:calc(24px + env(safe-area-inset-top)) 16px 24px}
h1{font-size:30px;line-height:1.1;margin:0;font-weight:700;letter-spacing:-.02em}
h2{font-size:15px;font-weight:600;margin:32px 0 4px}
p{margin:0}
a{color:inherit}
.head{display:flex;align-items:flex-end;justify-content:space-between;gap:16px}
.sub,.meta{color:var(--muted);font-size:14px}
.sub{margin-top:6px}
.bank{text-align:right;font-size:13px;color:var(--muted);white-space:nowrap}
.bank b{display:block;font-size:18px;color:var(--text);font-weight:600}
.card{background:var(--surface);border-radius:16px;padding:16px;margin-top:16px}
.card h3{font-size:18px;margin:0 0 6px}
.card p+p{margin-top:8px}
.sel{font-size:24px;font-weight:700;line-height:1.2;margin:6px 0 2px;letter-spacing:-.01em}
.stats{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin:16px 0}
.stats span{display:block;font-size:12px;color:var(--muted)}
.stats b{font-size:18px;font-weight:600}
.pos{color:var(--good)}.neg{color:var(--bad)}
.btn{display:flex;align-items:center;justify-content:center;gap:8px;width:100%;min-height:48px;border:0;border-radius:12px;
  background:var(--good);color:var(--good-ink);font:600 16px/1 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;cursor:pointer;text-decoration:none}
.btn.quiet{background:var(--raised);color:var(--text)}
.btn:active{transform:scale(.98)}
.row{display:flex;gap:8px}
.row>*{flex:1}
.links{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;margin-top:4px}
.why[open]{flex-basis:100%;order:2}
.link{display:inline-flex;align-items:center;gap:6px;min-height:44px;color:var(--muted);font-size:14px;text-decoration:none;
  background:none;border:0;padding:0;font-family:inherit;cursor:pointer}
.warn{display:flex;gap:8px;align-items:flex-start;color:var(--warn);font-size:14px;margin-top:10px}
.warn svg,.done svg,.link svg{flex:none}
.done{display:flex;align-items:center;gap:8px;min-height:48px;color:var(--good);font-weight:600}
.done a{margin-left:auto;color:var(--muted);font-weight:400;font-size:14px}
svg{width:18px;height:18px;fill:none;stroke:currentColor;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}
details>summary{list-style:none;cursor:pointer}
details>summary::-webkit-details-marker{display:none}
.why{margin-top:8px;color:var(--muted);font-size:14px}
.why li{margin:4px 0}
.why ul{margin:8px 0 0;padding-left:18px}
.why[open]>summary{color:var(--text)}
.an{margin-top:4px;font-size:14px}
.an h4{font-size:13px;font-weight:600;color:var(--text);margin:16px 0 6px}
.an ul{margin:0;padding-left:18px;color:var(--muted)}
.an li{margin:4px 0}
.an li b{color:var(--text);font-weight:600}
.verdict{font-size:15px;color:var(--muted);margin-top:8px}
.verdict b{color:var(--text)}
.verdict.pos b,.meta.pos{color:var(--good)}
.verdict.warn b,.meta.warn,.warnt{color:var(--warn)}
.meta.neg{color:var(--bad)}
.tag{display:inline-flex;align-items:center;gap:6px;font-size:13px;font-weight:600;color:var(--muted)}
.tag i{width:8px;height:8px;border-radius:50%;background:currentColor}
.tag.pos{color:var(--good)}.tag.warn{color:var(--warn)}.tag.neg{color:var(--bad)}
.sig{list-style:none;padding:0!important}
.sig li{display:flex;gap:8px;align-items:flex-start;margin:6px 0}
.sig li svg{flex:none;margin-top:1px}
.sig li.pos{color:var(--good)}.sig li.neg{color:var(--bad)}
.sig li span{color:var(--text)}
.bars{display:grid;gap:6px}
.bar{display:grid;grid-template-columns:8.5em 1fr 4em;align-items:center;gap:8px;font-size:13px;color:var(--muted)}
.bar i{display:block;height:8px;border-radius:4px;background:var(--raised);overflow:hidden}
.bar i b{display:block;height:100%;background:var(--muted)}
.an p+p{margin-top:6px}
.bar.pay i b{background:var(--text)}
.bar em{font-style:normal;text-align:right;color:var(--text)}
.list>li.opt{display:block;padding:0}
.opt>details>summary{display:flex;justify-content:space-between;gap:12px;padding:12px 0}
.opt>details[open]{padding-bottom:16px}
.opt .r .meta{font-size:13px}
.more{margin-top:28px;border-top:1px solid var(--line)}
.more>summary{display:flex;justify-content:space-between;align-items:center;min-height:52px;font-weight:600}
.more>summary::after{content:"";width:8px;height:8px;border:solid var(--muted);border-width:0 2px 2px 0;transform:rotate(45deg);margin-right:4px}
.more[open]>summary::after{transform:rotate(-135deg)}
.list{list-style:none;margin:0;padding:0}
.list>li{display:flex;justify-content:space-between;align-items:center;gap:12px;padding:12px 0;border-bottom:1px solid var(--line)}
.list>li:last-child{border-bottom:0}
.list .r{text-align:right;white-space:nowrap}
label.f{display:block;font-size:13px;color:var(--muted)}
input{display:block;width:100%;margin-top:6px;min-height:48px;border:1px solid var(--line);border-radius:12px;background:var(--bg);
  color:var(--text);font:600 18px system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;padding:0 14px}
.fields{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin:16px 0 10px}
.hint{font-size:14px;color:var(--muted);min-height:20px;margin-bottom:12px}
.hint.bad{color:var(--warn)}
.foot{color:var(--muted);font-size:13px;margin-top:28px}
:focus-visible{outline:2px solid var(--focus);outline-offset:2px;border-radius:6px}
.nav{position:fixed;left:0;right:0;bottom:0;z-index:5;display:flex;justify-content:center;background:rgba(13,16,20,.94);
  border-top:1px solid var(--line);padding-bottom:env(safe-area-inset-bottom)}
.nav a{flex:1;max-width:240px;display:flex;flex-direction:column;align-items:center;gap:2px;padding:9px 0 8px;color:var(--muted);
  text-decoration:none;font-size:12px;font-weight:600}
.nav a[aria-current=page]{color:var(--text)}
.nav svg{width:24px;height:24px}
@media (min-width:700px){main{padding-top:48px}}
"""

# Iconos dibujados con el mismo trazo (24×24, línea 1.8)
_ICONS = {
    "hoy": '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3.5" y="5" width="17" height="15" rx="2.5"/><path d="M8 3v4M16 3v4M3.5 10h17"/></svg>',
    "lista": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 6h11M9 12h11M9 18h11"/><circle cx="4.5" cy="6" r="1"/><circle cx="4.5" cy="12" r="1"/><circle cx="4.5" cy="18" r="1"/></svg>',
    "ok": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4.5 12.5l5 5 10-11"/></svg>',
    "aviso": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 4l9 16H3z"/><path d="M12 10v4M12 17h.01"/></svg>',
    "fuera": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/></svg>',
    "alto": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8.5 3h7L21 8.5v7L15.5 21h-7L3 15.5v-7z"/><path d="M8.5 8.5l7 7M15.5 8.5l-7 7"/></svg>',
}


def _nav(current: str) -> str:
    def item(href: str, key: str, label: str, icon: str) -> str:
        cur = ' aria-current="page"' if key == current else ""
        return f'<a href="{href}"{cur}>{_ICONS[icon]}{label}</a>'
    return (f'<nav class="nav" aria-label="Secciones">{item("index.html", "hoy", "Hoy", "hoy")}'
            f'{item("apuestas.html", "apuestas", "Mis apuestas", "lista")}</nav>')


_HEAD = """<!doctype html>
<html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="theme-color" content="#0D1014">
<title>{title}</title>
<style>{css}</style></head><body>"""

# Funciones de presentación compartidas por las dos páginas
_UI_JS = r"""
const $ = id => document.getElementById(id);
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const num = s => parseFloat(String(s).replace(',', '.'));
const dec = (x, d = 2) => (+x).toLocaleString('es-ES', {minimumFractionDigits: d, maximumFractionDigits: d});
const pctx = (x, d = 0) => dec(x * 100, d) + ' %';
const signedEur = x => (x > 0 ? '+' : x < 0 ? '−' : '') + eur(Math.abs(x));
const tone = x => x > 0 ? 'pos' : x < 0 ? 'neg' : '';
const when = iso => iso ? new Date(iso).toLocaleString('es-ES', {weekday: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit'}) : '';
const MKT = [[/^Winner/i, 'Ganador del partido'], [/^Over Under Team/i, 'Puntos de un equipo'],
  [/^Over Under First Half/i, 'Puntos en la 1.ª parte'], [/^Over Under/i, 'Puntos totales'],
  [/First Half Result/i, 'Ganador de la 1.ª parte'], [/handicap|spread/i, 'Hándicap']];
const mktLabel = m => { for (const [re, t] of MKT) if (re.test(m || '')) return t + (/incl\. overtime/i.test(m) ? ', con prórroga' : ''); return m || ''; };
const selLabel = s => String(s || '').replace(/\bOver\b/g, 'Más de').replace(/\bUnder\b/g, 'Menos de').replace(/(\d)\.(\d)/g, '$1,$2');
const ICON = __ICONS__;
"""

_TEMPLATE = _HEAD + """
<main>
<header class="head"><div><h1>Hoy</h1><p class="sub" id="when"></p></div><p class="bank" id="bank"></p></header>
<div id="notice"></div>
<section id="plan" aria-label="Apuestas recomendadas" aria-live="polite"></section>
<section id="options" aria-label="Otras opciones"></section>
<details class="more" id="gamesBox"><summary id="gamesSum">Partidos de hoy</summary>
  <p class="meta">Favorito y su probabilidad de ganar según el modelo.</p><ul class="list" id="games"></ul></details>
<p class="foot">Solo se propone una apuesta cuando Betfair, el mercado de referencia, ve más probabilidad de la que paga bet365.
Lo que guardas se queda en este dispositivo.</p>
</main>
__NAV__
<script id="data" type="application/json">__DATA__</script>
<script id="cards" type="application/json">__CARDS__</script>
<script id="planinfo" type="application/json">__PLAN__</script>
<script>__LEDGER__</script>
<script>__UI__</script>
<script>
const rows = JSON.parse($('data').textContent);
const cards = JSON.parse($('cards').textContent);
const planInfo = JSON.parse($('planinfo').textContent);
const UPDATED = '__UPDATED__', BOOK = '__BOOK__';
const byId = new Map(rows.map(r => [r.id, r]));
try { localStorage.setItem(RULES_KEY, JSON.stringify(planInfo)); } catch {}  // reglas para «Mis apuestas»

// Banca, fase y plan según TU registro en este navegador (si aún no hay, la banca nominal del informe).
let led;
function refreshLedger() {
  const saved = loadStore();
  const store = saved || {banca_inicial: planInfo.banca_nominal, apuestas: []};
  const bank = bankState(store), ph = phaseOf(store.apuestas, bank, planInfo);
  led = {saved: !!saved, store, bank, ph, plan: localPlan(store, bank, ph)};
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
// Cuota mínima: la que aún deja el EV mínimo del plan
const minOdds = r => Math.ceil((1 + planInfo.min_ev - (r.p_push || 0)) / pPaid(r) * 100) / 100;
function nextRun() {
  const h = new Date().getHours() + new Date().getMinutes() / 60;
  return h < 18 ? 'hoy a las 18:00' : h < 23 ? 'hoy a las 23:00' : 'mañana a las 18:00';
}

function newBet(r, cuota, stake) {
  return {uid: Date.now().toString(36) + Math.random().toString(36).slice(2, 8), id: r.id, partido: r.partido,
          mercado: r.mercado, seleccion: r.seleccion, cuota, cuota_informe: r.cuota, stake, p: r.p,
          p_extra: r.p_extra || 0, p_push: r.p_push || 0, ev: evAt(r, cuota), nota: r.nota, score: r.score,
          fuente: r.fuente, liquidacion: r.liquidacion, fixture_id: r.fixture_id, market_id: r.market_id,
          outcome_id: r.outcome_id, game_id: r.game_id, inicio_utc: r.inicio_utc, categoria: r.categoria || 'recomendada',
          semaforo: light(r),
          creada: new Date().toISOString(),
          estado: 'pendiente', beneficio: null, cuota_cierre: null, detalle: ''};
}
function persist(store) {
  try { saveStore(store); return true; }
  catch { alert('No se pudo guardar en este navegador (¿modo privado o almacenamiento lleno?).'); return false; }
}

// Lo que dice cada fuente: el veredicto de la app y en qué se basa. La decisión es tuya.
const CAT = {
  recomendada: ['Recomendada', 'pos', 'La regla del plan: Betfair, por sí solo, ve una ventaja de al menos el mínimo frente a la cuota de bet365. En el backtest (nov–dic 2026) estas apuestas ganaron al cierre un +9 % de media en 19 casos: muestra pequeña.'],
  mercado: ['Valor de mercado', '', 'El mercado de referencia ve algo de valor, pero menos que el mínimo del plan: el margen es tan pequeño que el ruido puede comérselo.'],
  modelo: ['Solo modelo', 'warn', 'Solo el modelo propio ve valor; el mercado no. En el backtest, apostar con el modelo contra bet365 perdió al cierre entre un −2,5 % y un −9,5 %: el mercado acierta más que el modelo.'],
};
const sgn = (x, d = 1) => (x > 0 ? '+' : x < 0 ? '−' : '') + dec(Math.abs(x), d);
const refName = r => r.casa_ref === 'betfair-ex' ? 'Betfair' : r.casa_ref && !String(r.casa_ref).startsWith('bet365') ? r.casa_ref : '';
function verdict(r) {
  const [label, cls] = CAT[r.categoria] || CAT.modelo;
  const txt = r.categoria === 'recomendada' ? `${refName(r) || 'el mercado'} ve una ventaja de ${sgn(r.ev_mercado * 100)} %`
    : r.categoria === 'mercado' ? `el mercado ve ${sgn(r.ev_mercado * 100)} %, por debajo del mínimo (${dec(planInfo.min_ev * 100, 0)} %)`
    : `el modelo ve ${sgn(r.ev_modelo * 100)} %, el mercado ${r.ev_mercado == null ? 'no da precio' : sgn(r.ev_mercado * 100) + ' %'}`;
  return `<p class="verdict ${cls}"><b>${label}</b> · ${esc(txt)}</p>`;
}
function bars(r) {
  const rows = [];
  if (refName(r) && r.p_ref != null) rows.push([refName(r), r.p_ref]);
  if (r.p_casa != null) rows.push([`${BOOK} sin margen`, r.p_casa]);
  if (r.p_modelo != null) rows.push(['Modelo', r.p_modelo]);
  rows.push(['La cuota paga', 1 / r.cuota, 'pay']);
  return `<div class="bars">${rows.map(([l, v, c]) => `<div class="bar ${c || ''}"><span>${esc(l)}</span><i><b style="width:${(v * 100).toFixed(1)}%"></b></i><em>${pctx(v, 1)}</em></div>`).join('')}</div>`;
}
const cardOf = r => cards.find(c => c.partido === r.partido);
function gameLines(r, c) {
  const i = parseInfo(r.liquidacion) || {}, p = c.pred, [a, h] = c.equipos, out = [];
  out.push(`Predicción del modelo: ${a.tri} ${dec(p.visit, 0)} – ${dec(p.local, 0)} ${h.tri} · total ${dec(p.total, 1)} · gana ${p.p_local >= 0.5 ? h.tri : a.tri} (${pctx(Math.max(p.p_local, 1 - p.p_local))}).`);
  const home = String(i.team) === String(i.home);
  if (i.period === 'game' && i.kind === 'total') out.push(`Línea ${dec(i.line, 1)}: el modelo espera ${dec(p.total, 1)} puntos (${sgn(p.total - i.line)}).`);
  if (i.period === 'game' && i.kind === 'spread') {
    const m = home ? p.local - p.visit : p.visit - p.local;
    out.push(`Con el hándicap ${sgn(+i.line)} gana si saca más de ${dec(-i.line, 1)}; el modelo le da un margen de ${sgn(m)}.`);
  }
  if (i.period === 'game' && i.kind === 'team_total') out.push(`Línea ${dec(i.line, 1)}: el modelo espera ${dec(home ? p.local : p.visit, 1)} puntos de este equipo.`);
  if (p.visit_base !== p.visit || p.local_base !== p.local) out.push(`Sin las bajas, el modelo daría ${dec(p.visit_base, 0)} – ${dec(p.local_base, 0)}.`);
  for (const t of [a, h]) {
    const r10 = t.ult10 ? ` · últimos 10: ${t.ult10}` : '';
    const rk = t.ORtg_rank ? ` · ataque ${t.ORtg_rank}º, defensa ${t.DRtg_rank}º, ritmo ${t.ritmo_rank}º` : '';
    out.push(`<b>${esc(t.tri)}</b> (${esc((t.rol || '').toLowerCase())}) ${esc(t.balance || '')}${r10}${rk}${t.pts != null ? ` · anota ${dec(t.pts, 1)}, recibe ${dec(t.pts_allowed, 1)}` : ''}${t.b2b ? ' · back-to-back' : ''}`);
    for (const x of t.bajas.filter(x => x.impacto > 0)) out.push(`<span class="warnt">${esc(x.estado)}: ${esc(x.jugador)} (−${dec(x.impacto, 1)} pts)</span>`);
  }
  return out;
}
function track(r) {
  const mine = led.store.apuestas.filter(b => SETTLED.includes(b.estado) && (b.categoria || 'recomendada') === r.categoria);
  if (!mine.length) return 'Aún no tienes apuestas terminadas de este tipo.';
  const s = summarize(mine), w = mine.filter(b => b.estado === 'ganada').length;
  return `Tus apuestas «${CAT[r.categoria][0].toLowerCase()}»: ${w} de ${s.liquidadas - mine.filter(b => b.estado === 'devuelta').length} ganadas · ROI ${pctx(s.roi, 1)} · CLV ${s.clv == null ? '–' : pctx(s.clv, 1)}.`;
}
// Señales a favor (✓) y alarmas (⚠ leve, ⛔ grave) con su motivo, y un semáforo que las resume.
const GAP_ALARM = 0.10, BOOK_GAP = 0.05;
function signals(r) {
  const good = [], bad = [], ref = refName(r), em = r.ev_mercado;
  const gap = r.p_modelo != null && r.p_ref != null ? Math.abs(r.p_modelo - r.p_ref) : null;
  const info = parseInfo(r.liquidacion) || {};
  if (ref && em != null) {
    if (em >= planInfo.min_ev) good.push(`${ref} ve una ventaja de ${sgn(em * 100)} %, por encima del mínimo del método (${dec(planInfo.min_ev * 100, 0)} %).`);
    else if (em >= 0) good.push(`${ref} ve algo de ventaja (${sgn(em * 100)} %), aunque menos del mínimo del método.`);
    else bad.push([2, `${ref} no ve ventaja (${sgn(em * 100)} %): el valor lo pone solo el modelo, y en el backtest eso pierde.`]);
  } else bad.push([2, `No hay precio de Betfair para contrastar: solo se compara con ${BOOK}, que lleva su propio margen.`]);
  if (gap != null && ref) {
    if (gap > GAP_ALARM) bad.push([2, `El modelo (${pctx(r.p_modelo)}) y el mercado (${pctx(r.p_ref)}) se separan ${dec(gap * 100, 0)} puntos: lo normal es que al modelo le falte información (bajas, minutos).`]);
    else if (gap <= 0.05) good.push(`El modelo coincide con el mercado (${dec(gap * 100, 0)} puntos de diferencia).`);
  }
  if (ref && ref !== 'Betfair') bad.push([1, `${ref} tiene poca liquidez: un precio suelto puede ser ruido.`]);
  if (ref && r.p_casa != null && r.p_ref != null && Math.abs(r.p_ref - r.p_casa) > BOOK_GAP)
    bad.push([1, `${ref} y ${BOOK} se separan ${dec(Math.abs(r.p_ref - r.p_casa) * 100, 0)} puntos: comprueba que la cuota sigue igual antes de apostar.`]);
  if (r.cuota > 3.5) bad.push([1, `Cuota ${dec(r.cuota)} alta: los no favoritos suelen estar sobrevalorados y traen rachas largas.`]);
  else if (r.cuota >= 1.5) good.push(`Cuota ${dec(r.cuota)}: varianza razonable.`);
  const p = r.p_ref ?? r.p;
  if (p < 0.25) bad.push([1, `Solo ocurre un ${pctx(p)} de las veces: espera rachas largas sin ganar.`]);
  else if (p >= 0.45) good.push(`Ocurre un ${pctx(p)} de las veces según el mercado.`);
  if (String(info.kind || '').startsWith('player')) bad.push([1, 'Apuesta de jugador: depende de sus minutos y su papel esa noche.']);
  if (r.aviso) bad.push([2, `${r.aviso}: el partido puede cambiar si no juega.`]);
  if (r.p_extra) good.push(`La oferta +20 de bet365 suma ${sgn(r.p_extra * r.cuota * 100)} % de ventaja.`);
  return {good, bad};
}
const LIGHT = {buena: ['Buena', 'pos'], dudas: ['Con dudas', 'warn'], evitar: ['Evitar', 'neg']};
function light(r, s = signals(r)) {
  const serious = s.bad.filter(b => b[0] === 2).length, mild = s.bad.length - serious;
  if (serious >= 2 || (serious && r.categoria === 'modelo')) return 'evitar';
  if (serious || mild >= 2) return 'dudas';
  return 'buena';
}
function lightTag(r) {
  const s = signals(r), [label, cls] = LIGHT[light(r, s)];
  return `<span class="tag ${cls}"><i></i>${label}${s.bad.length ? ` · ${s.bad.length} alarma${s.bad.length > 1 ? 's' : ''}` : ''}</span>`;
}
function analysis(r) {
  const c = cardOf(r), s = signals(r);
  const list = xs => `<ul>${xs.map(t => `<li>${t}</li>`).join('')}</ul>`;
  const sig = `<ul class="sig">${s.bad.sort((a, b) => b[0] - a[0]).map(([lvl, t]) => `<li class="${lvl === 2 ? 'neg' : 'warnt'}">${lvl === 2 ? ICON.alto : ICON.aviso}<span>${esc(t)}</span></li>`).join('')}
    ${s.good.map(t => `<li class="pos">${ICON.ok}<span>${esc(t)}</span></li>`).join('')}</ul>`;
  return `<div class="an">${verdict(r)}
    <h4>Señales</h4>${sig}
    <h4>Probabilidad de que ocurra</h4>${bars(r)}
    ${c ? `<h4>El partido</h4>${list(gameLines(r, c))}` : ''}
    ${r.contexto ? `<h4>El jugador</h4><p class="meta">${esc(r.contexto)}</p>` : ''}
    <h4>Historial</h4><p class="meta">${esc(CAT[r.categoria][2])}</p><p class="meta">${esc(track(r))}</p></div>`;
}
// Importe sugerido: el del plan; si no, Kelly con la probabilidad del mercado (0 si el mercado no ve valor)
function suggested(r) {
  if (led.plan.has(r.id)) return led.plan.get(r.id);
  const s = round2(planInfo.kelly * kellyFrac(pPaid(r), r.p_push || 0, r.cuota) * Math.max(led.bank.actual, 0));
  return s >= planInfo.min_stake ? s : null;
}
function action(r) {
  const mine = led.store.apuestas.find(b => b.id === r.id);
  return mine ? `<p class="done">${ICON.ok}Apostada a ${dec(mine.cuota)} · ${eur(mine.stake)}<a href="apuestas.html">Ver</a></p>`
    : `<button type="button" class="btn${r.categoria === 'recomendada' ? '' : ' quiet'}" data-save="${esc(r.id)}">Ya la he apostado</button>`;
}
function openLink(r) {
  return r.link ? `<a class="link" href="${esc(r.link)}" target="_blank" rel="noopener">Abrir ${esc(BOOK)}${ICON.fuera}</a>` : '';
}

function pickCard(r) {
  const stake = led.plan.get(r.id);
  return `<article class="card" id="p-${esc(r.id)}">
    <p class="meta">${esc(r.partido)} · ${esc(when(r.inicio_utc))}</p>
    <p class="sel">${esc(selLabel(r.seleccion))}</p>
    <p class="meta">${esc(mktLabel(r.mercado))}</p>
    <p style="margin-top:10px">${lightTag(r)}</p>
    <div class="stats"><div><span>Cuota</span><b>${dec(r.cuota)}</b><span>mínima ${dec(minOdds(r))}</span></div>
      <div><span>Apuesta</span><b>${eur(stake)}</b></div>
      <div><span>Si gana</span><b class="pos">+${eur(stake * (r.cuota - 1))}</b></div></div>
    <div class="act">${action(r)}</div>
    <div class="links"><details class="why"><summary class="link">Por qué y en qué se basa</summary>${analysis(r)}</details>${openLink(r)}</div>
  </article>`;
}

function optionRow(r) {
  const s = suggested(r), sig = signals(r), top = sig.bad.sort((a, b) => b[0] - a[0])[0];
  return `<li class="opt"><details><summary>
      <div><b>${esc(selLabel(r.seleccion))}</b><p class="meta">${esc(r.partido)} · ${esc(when(r.inicio_utc))} · ${esc(mktLabel(r.mercado))}</p>
        <p class="meta" style="margin-top:4px">${lightTag(r)}</p>
        <p class="meta ${top ? (top[0] === 2 ? 'neg' : 'warn') : 'pos'}" style="margin-top:2px">${esc(top ? top[1] : sig.good[0] || '')}</p></div>
      <div class="r"><b>${dec(r.cuota)}</b><p class="meta">mercado ${r.ev_mercado == null ? '–' : sgn(r.ev_mercado * 100, 0) + ' %'}</p></div></summary>
    ${analysis(r)}
    <p class="meta" style="margin:12px 0">${s ? `Importe que sugeriría la app con su método: ${eur(s)}.`
      : r.ev_mercado > 0 ? `Con el método, el importe no llegaría al mínimo de ${eur(planInfo.min_stake)}. Si la apuestas, es decisión tuya.`
      : 'La app no sugiere importe: según el mercado no hay ventaja. Si la apuestas, es decisión tuya.'}</p>
    <div class="act">${action(r)}</div><div class="links"><span></span>${openLink(r)}</div></details></li>`;
}

function saveForm(r) {
  return `<form class="save" data-id="${esc(r.id)}" aria-label="Guardar apuesta">
    <div class="fields"><label class="f">Cuota que te dan<input name="cuota" inputmode="decimal" autocomplete="off" value="${dec(r.cuota)}"></label>
      <label class="f">Apuesta (€)<input name="stake" inputmode="decimal" autocomplete="off" value="${dec(suggested(r) || planInfo.min_stake)}"></label></div>
    <p class="hint" aria-live="polite"></p>
    <div class="row"><button type="button" class="btn quiet" data-cancel>Cancelar</button><button type="submit" class="btn">Guardar</button></div></form>`;
}
function hint(f) {
  const r = byId.get(f.dataset.id), c = num(f.elements.cuota.value), out = f.querySelector('.hint');
  if (!(c > 1)) { out.textContent = 'Escribe la cuota que te ofrece la casa.'; out.className = 'hint bad'; return; }
  const ev = evAt(r, c);
  out.className = 'hint' + (ev < planInfo.min_ev ? ' bad' : '');
  out.textContent = ev < planInfo.min_ev ? `Según el mercado, con esta cuota la ventaja es ${sgn(ev * 100)} %: por debajo del mínimo del método.`
    : `Ventaja según el mercado con esta cuota: ${dec(ev * 100, 1)} céntimos por euro.`;
}

function render() {
  refreshLedger();
  const {bank, ph, plan} = led;
  $('when').textContent = `Actualizado ${UPDATED}`;
  $('bank').innerHTML = `Banca<b>${eur(bank.actual)}</b>`;
  const notes = ph.revisiones.map(t => `<p class="warn">${ICON.aviso}${esc(t)}</p>`);
  $('notice').innerHTML = notes.join('');
  if (!led.saved) {
    $('plan').innerHTML = `<form class="card" id="setup"><h3>¿Con cuánto empiezas?</h3>
      <p class="meta">Las apuestas se calculan sobre tu banca. Se guarda solo en este dispositivo.</p>
      <div class="fields" style="grid-template-columns:1fr"><label class="f">Banca inicial (€)<input name="banca" inputmode="decimal" autocomplete="off" value="${dec(planInfo.banca_nominal)}"></label></div>
      <button type="submit" class="btn">Empezar</button></form>`;
  } else if (ph.pausa) {
    $('plan').innerHTML = `<div class="card"><h3>En pausa</h3><p class="meta">${esc(ph.fase)}.</p></div>`;
  } else {
    const picks = rows.filter(r => plan.has(r.id)).sort((a, b) => b.score - a.score);
    const tooSmall = !picks.length && rows.some(r => r.stake_plan != null);
    $('plan').innerHTML = `<h2>Recomendadas</h2>` + (picks.length ? picks.map(pickCard).join('') : `<div class="card"><h3>Hoy no hay apuesta recomendada</h3>
      <p class="meta">${tooSmall ? `Con tu banca, la apuesta propuesta no llega al mínimo de ${eur(planInfo.min_stake)} o ya tienes bastante en juego.`
        : 'Ninguna cuota de bet365 tiene ventaja suficiente frente a Betfair ahora mismo.'}</p>
      <p class="meta">Próxima revisión ${nextRun()}. Abajo tienes otras opciones para juzgar tú.</p></div>`);
  }
  // Otras opciones agrupadas por semáforo y, dentro, por la ventaja que ve el mercado
  const others = rows.filter(r => !plan.has(r.id)).map(r => [r, light(r)])
    .sort((a, b) => (b[0].ev_mercado ?? -9) - (a[0].ev_mercado ?? -9));
  const groups = [['buena', 'Buenas', 'El mercado ve valor y no hay alarmas graves.'],
                  ['dudas', 'Con dudas', 'Tienen alguna alarma: mira el motivo antes de decidir.'],
                  ['evitar', 'Mejor evitar', 'Alarmas graves: casi siempre, solo el modelo ve valor.']];
  $('options').innerHTML = groups.map(([k, t, sub]) => {
    const xs = others.filter(([, l]) => l === k).map(([r]) => r);
    return xs.length ? `<details class="more" ${k === 'evitar' ? '' : 'open'}><summary>${t} (${xs.length})</summary><p class="meta">${sub} Toca una para ver en qué se basa.</p>
      <ul class="list">${xs.map(optionRow).join('')}</ul></details>` : '';
  }).join('');
  $('gamesSum').textContent = `Partidos de hoy (${cards.length})`;
  $('games').innerHTML = cards.map(c => {
    const [a, h] = c.equipos, pl = c.pred.p_local, fav = pl >= 0.5 ? [h.tri, pl] : [a.tri, 1 - pl];
    const outs = [a, h].reduce((s, t) => s + t.bajas.filter(x => x.impacto > 0).length, 0);
    return `<li><div><b>${esc(a.tri)} @ ${esc(h.tri)}</b><p class="meta">${esc(c.inicio.split(' ')[1] || c.inicio)}${outs ? ` · ${outs} baja${outs > 1 ? 's' : ''}` : ''}</p></div>
      <div class="r"><b>${esc(fav[0])} ${pctx(fav[1])}</b></div></li>`;
  }).join('') || '<li class="meta">No hay partidos en las próximas horas.</li>';
  $('gamesBox').hidden = !cards.length;
}

document.addEventListener('click', e => {
  const s = e.target.closest('[data-save]');
  if (s) { const r = byId.get(s.dataset.save), box = s.parentElement; box.innerHTML = saveForm(r); hint(box.firstElementChild); box.querySelector('input').select(); return; }
  if (e.target.closest('[data-cancel]')) { const f = e.target.closest('form.save'); f.parentElement.innerHTML = action(byId.get(f.dataset.id)); }
});
document.addEventListener('input', e => { const f = e.target.closest('form.save'); if (f) hint(f); });
document.addEventListener('submit', e => {
  const f = e.target;
  e.preventDefault();
  if (f.id === 'setup') {
    const v = num(f.elements.banca.value);
    if (!(v > 0)) { f.elements.banca.focus(); return; }
    if (persist({banca_inicial: round2(v), apuestas: []})) render();
    return;
  }
  if (!f.classList.contains('save')) return;
  const r = byId.get(f.dataset.id), c = num(f.elements.cuota.value), s = num(f.elements.stake.value);
  if (!(c > 1)) { f.elements.cuota.focus(); return; }
  if (!(s > 0)) { f.elements.stake.focus(); return; }
  const store = loadStore() || {banca_inicial: planInfo.banca_nominal, apuestas: []};
  store.apuestas.push(newBet(r, round2(c), round2(s)));
  if (persist(store)) render();
});
window.addEventListener('storage', e => { if (e.key === STORE_KEY) render(); });
render();
</script>
</body></html>
"""


_PAGE_COLS = ["id", "inicio", "inicio_utc", "partido", "mercado", "seleccion", "cuota", "p", "p_modelo", "p_ref",
              "p_casa", "p_push", "p_extra", "EV", "ev_mercado", "ev_modelo", "categoria", "stake_plan", "fuente",
              "casa_ref", "aviso", "contexto", "link", "nota", "score", "a_favor", "en_contra", "liquidacion",
              "fixture_id", "market_id", "outcome_id", "game_id"]

# Opciones que la página enseña además del plan, para que el usuario juzgue. Solo mercados de partido completo y
# props (los cuartos y mitades tienen un modelo más flojo) y una línea por lado de cada mercado (las alternativas
# repetirían la misma idea con otra cuota).
MAX_OPTIONS = 60
MAX_PER_GAME = 5
MODEL_MIN_EDGE = 0.05
MODEL_MAX_GAP = 0.15
_CAT_ORDER = {"recomendada": 0, "mercado": 1, "modelo": 2}


def candidates(df: pd.DataFrame, min_odds: float = 1.30, max_odds: float = 5.0) -> pd.DataFrame:
    """Plan del día + apuestas «más o menos decentes», con su categoría:
    - recomendada: está en el plan;
    - mercado: la referencia (o bet365 sin margen) ya ve EV ≥ 0, aunque no llegue al mínimo;
    - modelo: solo el modelo ve EV ≥ 5 % y no discrepa del mercado más de 15 puntos.
    `ev_mercado` y `ev_modelo` son el EV con cada probabilidad (incluida la oferta +20 si aplica)."""
    if df.empty:
        return df.assign(categoria=pd.Series(dtype=str), ev_mercado=pd.Series(dtype=float),
                         ev_modelo=pd.Series(dtype=float))
    d = df.copy()
    push = d["p_push"].fillna(0.0) if "p_push" in d else 0.0
    extra = d["p_extra"].fillna(0.0) if "p_extra" in d else 0.0
    priced = d["fuente"].isin(["modelo+ref", "modelo+casa", "ref"])
    d["ev_mercado"] = (d["p_ref"] * (1 - push) + extra) * d["cuota"] + push - 1
    d.loc[~priced, "ev_mercado"] = float("nan")
    d["ev_modelo"] = (d["p_modelo"] + extra) * d["cuota"] + push - 1
    info = d["liquidacion"].map(lambda s: json.loads(s) if isinstance(s, str) else {})
    whole = info.map(lambda i: i.get("period", "game") == "game" or str(i.get("kind", "")).startswith("player"))
    odds_ok = d["cuota"].between(min_odds, max_odds)
    market = priced & d["fuente"].isin(["modelo+ref", "ref"]) & (d["ev_mercado"] >= 0) & odds_ok
    model = (priced & (d["ev_modelo"] >= MODEL_MIN_EDGE) & ((d["p_modelo"] - d["p_ref"]).abs() <= MODEL_MAX_GAP)
             & odds_ok & whole)
    d["categoria"] = None
    d.loc[model, "categoria"] = "modelo"
    d.loc[market, "categoria"] = "mercado"
    d.loc[d["stake_plan"].notna(), "categoria"] = "recomendada"
    d = d[d["categoria"].notna()].copy()
    d["_cat"] = d["categoria"].map(_CAT_ORDER)
    d["_ev"] = d["ev_mercado"].where(d["categoria"] != "modelo", d["ev_modelo"])
    # Una línea por lado de cada mercado: «Over 220.5» y «Over 222.5» son la misma idea
    d["_lado"] = d["seleccion"].str.replace(r"[-+]?\d+(\.\d+)?", "", regex=True).str.strip()
    d = d.sort_values(["_cat", "score", "_ev"], ascending=[True, False, False])
    d = d.drop_duplicates(["partido", "mercado", "_lado"])
    d = d.groupby("partido", sort=False).head(MAX_PER_GAME)
    keep = d["_cat"].eq(0) | d.index.isin(d[d["_cat"] > 0].head(MAX_OPTIONS).index)
    return d[keep].drop(columns=["_cat", "_ev", "_lado"]).sort_values(["inicio_utc", "score"], ascending=[True, False])


def _json(obj) -> str:
    """JSON seguro dentro de <script>."""
    return json.dumps(obj, ensure_ascii=False, default=float).replace("</", "<\\/")


def _page(template: str, title: str, nav: str) -> str:
    return (template.replace("{title}", title).replace("{css}", _CSS).replace("__NAV__", _nav(nav))
            .replace("__LEDGER__", _LEDGER_JS).replace("__UI__", _UI_JS.replace("__ICONS__", _json(_ICONS))))


def write_html(df: pd.DataFrame, path: Path, meta: str, book: str, cards: list[dict], state: dict) -> Path:
    """Página «Hoy»: el plan (recomendadas) y las demás opciones decentes con su análisis, para que el usuario decida.
    `state` lleva las reglas de la banca; `stake_plan` está calculado para `state["banca_nominal"]` y la página lo
    reescala a la banca que el usuario tiene en su navegador. `meta` empieza por la fecha y hora del informe."""
    web = candidates(df, max_odds=state.get("max_odds", 5.0)).reindex(columns=_PAGE_COLS)
    data = web.to_json(orient="records", force_ascii=False).replace("</", "<\\/")
    stamp = meta.split("|")[0].strip()
    html = (_page(_TEMPLATE, "Hoy · Valor NBA", "hoy")
            .replace("__UPDATED__", _escape(stamp[:5] + stamp[10:] if len(stamp) >= 16 else stamp))
            .replace("__BOOK__", _escape(book.split(".")[0]))
            .replace("__CARDS__", _json(cards))
            .replace("__PLAN__", _json(state))
            .replace("__DATA__", data))
    path.write_text(html, encoding="utf-8")
    return path


def _escape(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;").replace("'", "&#39;")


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

_BETS_TEMPLATE = _HEAD + """
<main>
<header class="head"><div><h1>Mis apuestas</h1><p class="sub" id="sub">Cargando…</p></div></header>
<section class="card" aria-label="Resumen">
  <div class="stats" style="margin:0" id="kpis"></div>
  <p class="meta" id="record" style="margin-top:12px"></p>
  <p class="meta" id="phase" style="margin-top:4px"></p>
</section>
<div id="notice"></div>
<div id="chart"></div>
<h2 id="pendH">Pendientes</h2><ul class="list" id="pend"></ul>
<h2 id="histH">Historial</h2><ul class="list" id="hist"></ul>
<details class="more" id="breakBox" open><summary>Tu criterio frente al de la app</summary><div id="breaks"></div></details>
<details class="more"><summary>Banca y copia de seguridad</summary>
  <form id="bankForm"><div class="fields" style="grid-template-columns:1fr;margin-top:4px"><label class="f">Banca inicial (€)<input id="banca" name="banca" inputmode="decimal" autocomplete="off"></label></div>
    <button type="submit" class="btn quiet">Guardar banca</button></form>
  <div class="row" style="margin-top:12px"><button type="button" class="btn quiet" id="export">Exportar copia</button>
    <label class="btn quiet" for="import">Importar copia</label><input type="file" id="import" accept="application/json,.json" hidden></div>
  <p class="foot" style="margin-top:12px">Tus apuestas están solo en este navegador. Si cambias de móvil o borras los datos, se pierden:
  exporta una copia de vez en cuando. Al importar se combinan sin duplicar.</p>
</details>
</main>
__NAV__
<script>__LEDGER__</script>
<script>__UI__</script>
<script>
// Reglas que guardó la página «Hoy» en este navegador; si no, las de por defecto
const RULES = (() => {
  const d = {validation_bets: 50};
  try { return {...d, ...JSON.parse(localStorage.getItem(RULES_KEY) || '{}')}; } catch { return d; }
})();
let store = loadStore() || {banca_inicial: RULES.banca_nominal || 10, apuestas: []};
let results = null, resultsNote = 'cargando resultados…';

function persist() {
  try { saveStore(store); return true; }
  catch { alert('No se pudo guardar en este navegador (¿modo privado o almacenamiento lleno?).'); return false; }
}

function chart(st) {
  if (st.length < 2) return '';
  const real = [0], exp = [0];
  for (const b of st) { real.push(real.at(-1) + (+b.beneficio || 0)); exp.push(exp.at(-1) + (+b.ev || 0) * b.stake); }
  const w = 600, h = 180, pad = 8;
  const lo = Math.min(...real, ...exp), hi = Math.max(...real, ...exp), span = (hi - lo) || 1;
  const x = i => pad + i * (w - 2 * pad) / (real.length - 1), y = v => h - pad - (v - lo) * (h - 2 * pad) / span;
  const pts = vals => vals.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(' ');
  const c = real.at(-1) >= 0 ? 'var(--good)' : 'var(--bad)';
  return `<div class="card"><p class="meta">Beneficio acumulado · línea discontinua: el esperado</p>
    <svg viewBox="0 0 ${w} ${h}" style="width:100%;height:auto;margin-top:8px" role="img" aria-label="Beneficio acumulado real y esperado">
    <line x1="0" x2="${w}" y1="${y(0).toFixed(1)}" y2="${y(0).toFixed(1)}" stroke="var(--line)" stroke-width="1"/>
    <polyline points="${pts(exp)}" fill="none" stroke="var(--muted)" stroke-width="1.5" stroke-dasharray="5 5"/>
    <polyline points="${pts(real)}" fill="none" stroke="${c}" stroke-width="2.5" stroke-linejoin="round"/></svg></div>`;
}

function breakdown(st, key, label, fmt = k => k) {
  const groups = new Map();
  for (const b of st) { const k = b[key] || 'sin dato'; if (!groups.has(k)) groups.set(k, []); groups.get(k).push(b); }
  const rows = [...groups].map(([k, bs]) => [k, summarize(bs)]).sort((a, b) => b[1].apostado - a[1].apostado);
  return `<h2>${label}</h2><ul class="list">${rows.map(([k, s]) => `<li><div>${esc(fmt(k))}<p class="meta">${s.liquidadas} apuestas · CLV ${s.clv == null ? '–' : pctx(s.clv, 1)}</p></div>
    <div class="r"><b class="${tone(s.beneficio)}">${signedEur(s.beneficio)}</b><p class="meta">ROI ${pctx(s.roi, 1)}</p></div></li>`).join('')}</ul>`;
}

const isAuto = b => { const i = parseInfo(b.liquidacion); return !!(i && AUTO_KINDS.includes(i.kind) && i.period === 'game'); };
function betRow(b) {
  const right = b.estado === 'pendiente' ? `<b>${eur(b.stake)}</b><p class="meta">a ${dec(b.cuota)}</p>`
    : `<b class="${tone(b.beneficio)}">${b.estado === 'devuelta' ? 'Devuelta' : signedEur(+b.beneficio)}</b><p class="meta">${b.estado}</p>`;
  const clv = b.cuota_cierre > 0 ? ` · cierre ${dec(b.cuota_cierre)} (CLV ${pctx(b.cuota / b.cuota_cierre - 1, 1)})` : '';
  const manual = b.estado === 'pendiente' && !isAuto(b);
  const acts = manual
    ? `<div class="row" style="margin-top:10px"><button type="button" class="btn quiet" data-act="ganada">Ganada</button>
       <button type="button" class="btn quiet" data-act="perdida">Perdida</button><button type="button" class="btn quiet" data-act="devuelta">Nula</button></div>` : '';
  return `<li style="display:block" data-uid="${esc(b.uid)}"><details><summary style="display:flex;justify-content:space-between;gap:12px">
      <div><b>${esc(selLabel(b.seleccion))}</b><p class="meta">${esc(b.partido)} · ${esc(when(b.inicio_utc))}</p></div><div class="r">${right}</div></summary>
      <p class="meta" style="margin-top:8px">${esc(mktLabel(b.mercado))} · cuota ${dec(b.cuota)} · ${eur(b.stake)} · ventaja ${pctx(+b.ev || 0, 1)}${clv}</p>
      ${b.detalle && b.detalle !== 'manual' ? `<p class="meta">Resultado: ${esc(b.detalle)}</p>` : ''}
      <div class="links">${b.detalle === 'manual' ? '<button type="button" class="link" data-act="reabrir">Deshacer resultado</button>' : '<span></span>'}
        <button type="button" class="link" data-act="borrar" style="color:var(--bad)">Borrar</button></div></details>
    ${manual ? '<p class="meta" style="margin-top:8px">Este mercado no se liquida solo: márcalo cuando acabe.</p>' : ''}${acts}</li>`;
}

function render() {
  const bets = store.apuestas, bank = bankState(store), s = summarize(bets), ph = phaseOf(bets, bank, RULES);
  const st = bets.filter(b => SETTLED.includes(b.estado)).sort(bySettleOrder);
  const won = st.filter(b => b.estado === 'ganada').length, lost = st.filter(b => b.estado === 'perdida').length;
  $('sub').textContent = resultsNote;
  $('kpis').innerHTML = [[eur(bank.actual), 'Banca', ''], [signedEur(s.beneficio), 'Beneficio', tone(s.beneficio)],
    [s.clv == null ? '–' : pctx(s.clv, 1), 'CLV medio', tone(s.clv || 0)]]
    .map(([v, t, c]) => `<div><span>${t}</span><b class="${c}">${v}</b></div>`).join('');
  $('record').textContent = (st.length ? `${won} ganadas · ${lost} perdidas · ROI ${pctx(s.roi, 1)}` : 'Aún no hay apuestas terminadas')
    + (bank.en_juego ? ` · ${eur(bank.en_juego)} en juego` : '');
  $('phase').textContent = ph.validacion ? `Fase de prueba: ${ph.validacion[0]} de ${ph.validacion[1]} apuestas` : ph.fase;
  $('notice').innerHTML = ph.revisiones.map(t => `<p class="warn">${ICON.aviso}${esc(t)}</p>`).join('');
  $('chart').innerHTML = chart(st);
  const pend = bets.filter(b => b.estado === 'pendiente').sort(bySettleOrder), hist = [...st].reverse();
  $('pendH').hidden = $('pend').hidden = !pend.length;
  $('pend').innerHTML = pend.map(betRow).join('');
  $('histH').hidden = !hist.length && !pend.length ? false : !hist.length;
  $('hist').innerHTML = hist.map(betRow).join('')
    || (pend.length ? '' : '<li class="meta" style="display:block">Aún no has guardado apuestas. En <a href="index.html">Hoy</a>, pulsa «Ya la he apostado» después de apostar.</li>');
  // Validación: cómo van las recomendadas frente a las que eliges tú (aceptables o solo del modelo)
  const CATN = {recomendada: 'Recomendadas por la app', mercado: 'Valor de mercado (bajo el mínimo)', modelo: 'Solo el modelo'};
  const LUZ = {buena: 'Semáforo verde (buenas)', dudas: 'Semáforo amarillo (con dudas)', evitar: 'Semáforo rojo (evitar)'};
  const withCat = st.map(b => ({...b, categoria: b.categoria || 'recomendada'}));
  $('breakBox').hidden = !st.length;
  $('breaks').innerHTML = !st.length ? '' : breakdown(withCat, 'categoria', 'Por tipo', k => CATN[k] || k)
    + (st.some(b => b.semaforo) ? breakdown(st.filter(b => b.semaforo), 'semaforo', 'Por semáforo', k => LUZ[k] || k) : '')
    + (st.length >= 5 ? breakdown(st, 'mercado', 'Por mercado', mktLabel) : '');
  if (document.activeElement !== $('banca')) $('banca').value = dec(store.banca_inicial);
}

document.querySelector('main').addEventListener('click', e => {
  const btn = e.target.closest('button[data-act]'); if (!btn) return;
  const uid = btn.closest('li[data-uid]').dataset.uid, b = store.apuestas.find(x => x.uid === uid), act = btn.dataset.act;
  if (!b) return;
  if (act === 'borrar') {
    if (!confirm(`¿Borrar «${selLabel(b.seleccion)}» (${b.partido})?`)) return;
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
    resultsNote = `Resultados de ${when(res.generado)}${n ? ` · ${n} actualizadas` : ''}`;
    render();
  })
  .catch(() => { resultsNote = 'Sin conexión con los resultados: puedes marcarlas a mano'; render(); });
</script>
</body></html>
"""


def write_bets_page(path: Path) -> Path:
    """Página «Mis apuestas»: fija, todo ocurre en el navegador (localStorage + resultados.json)."""
    path.write_text(_page(_BETS_TEMPLATE, "Mis apuestas · Valor NBA", "apuestas"), encoding="utf-8")
    return path
