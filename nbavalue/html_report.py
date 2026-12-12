"""Página HTML estática (GitHub Pages): «Hoy», las apuestas del día con su veredicto.

Diseño para el móvil y de noche (cuando se apuesta): oscuro, una columna, filtros arriba (tipo de apuesta y deporte) y
el análisis plegado. La página no guarda nada del usuario: los resultados de sus apuestas los cuenta él por el chat, y
lo que propone la app se mide solo con el registro de señales («Cómo va la app», `signals.bank`)."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from .selection import VERDICTS, main_lines

_CSS = """
:root{color-scheme:dark;--bg:#0B0E13;--card:#141922;--raised:#1D232E;--line:#262D39;--text:#ECEFF4;--muted:#95A1B3;
  --dim:#6F7B8D;--good:#3FD98A;--good-soft:rgba(63,217,138,.13);--blue:#74B8FF;--blue-soft:rgba(116,184,255,.13);
  --warn:#F2B84B;--bad:#F27D7D;--bad-soft:rgba(242,125,125,.12);--focus:#93C5FD}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%;scroll-padding-top:calc(110px + env(safe-area-inset-top))}
body{margin:0;background:var(--bg);color:var(--text);font:15px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;
  font-variant-numeric:tabular-nums;-webkit-tap-highlight-color:transparent;padding-bottom:env(safe-area-inset-bottom)}
body::before{content:"";position:fixed;left:0;right:0;top:0;height:env(safe-area-inset-top);background:var(--bg);z-index:9}
::selection{background:rgba(63,217,138,.3)}
main{max-width:600px;margin:0 auto;padding:calc(22px + env(safe-area-inset-top)) 16px 40px}
h1{font-size:30px;line-height:1.1;margin:0;font-weight:700;letter-spacing:-.02em}
h2{font-size:12px;font-weight:600;margin:36px 0 10px;color:var(--dim);text-transform:uppercase;letter-spacing:.08em}
h3{font-size:17px;margin:0 0 6px}
p{margin:0}
a{color:inherit}
.sub,.meta{color:var(--muted);font-size:13px}
.sub{margin-top:6px}
.lead{color:var(--muted);font-size:13px;margin:16px 0 0}
.pos{color:var(--good)}.neg{color:var(--bad)}
svg{width:18px;height:18px;fill:none;stroke:currentColor;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round;flex:none}
.warn{display:flex;gap:8px;align-items:flex-start;color:var(--warn);font-size:13px;margin-top:12px}
.warn a{color:var(--text);font-weight:600}
/* filtros: fijos arriba al bajar */
.filters{position:sticky;top:env(safe-area-inset-top);z-index:8;margin:16px -16px 0;padding:10px 16px;
  background:rgba(11,14,19,.92);-webkit-backdrop-filter:blur(14px);backdrop-filter:blur(14px);border-bottom:1px solid var(--line)}
.seg{display:flex;gap:6px;overflow-x:auto;scrollbar-width:none}
.seg::-webkit-scrollbar{display:none}
.seg+.seg{margin-top:8px}
.seg button{flex:none;display:inline-flex;align-items:center;gap:6px;min-height:36px;padding:0 14px;border-radius:999px;
  border:1px solid var(--line);background:none;color:var(--muted);font:600 14px/1 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;cursor:pointer}
.seg button .n{font-weight:500;font-size:12px;color:var(--dim)}
.seg button[aria-pressed=true]{background:var(--text);border-color:var(--text);color:var(--bg)}
.seg button[aria-pressed=true] .n{color:#5A6576}
.seg.small button{min-height:30px;padding:0 12px;font-size:13px}
.seg.tipo{gap:4px;padding:4px;border:1px solid var(--line);border-radius:14px;background:var(--card)}
.seg.tipo button{flex:1 1 0;flex-direction:column;justify-content:center;gap:3px;min-height:48px;padding:0 6px;border:0;
  border-radius:10px;font-size:clamp(11.5px,3.4vw,14px);letter-spacing:-.01em;white-space:nowrap}
.seg.tipo button .n{font-size:12px}
/* tarjeta de una apuesta */
.bet,.card{background:var(--card);border:1px solid var(--line);border-radius:18px;padding:16px;margin-top:12px}
.bet.win{border-color:rgba(63,217,138,.5)}
.bet.test{border-color:rgba(116,184,255,.45)}
.bet-h{display:flex;justify-content:space-between;align-items:center;gap:8px;font-size:13px;color:var(--muted)}
.bet-main{display:flex;justify-content:space-between;align-items:flex-end;gap:16px;margin-top:10px}
.sel{font-size:21px;font-weight:700;line-height:1.2;letter-spacing:-.01em}
.mkt{font-size:13px;color:var(--muted);margin-top:3px}
.odds{text-align:right;flex:none}
.odds b{display:block;font-size:28px;line-height:1;font-weight:700;letter-spacing:-.02em}
.odds span{display:block;font-size:12px;color:var(--muted);margin-top:5px;white-space:nowrap}
.facts{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin-top:14px;padding-top:12px;border-top:1px solid var(--line)}
.facts span,.kpis span{display:block;font-size:11px;color:var(--dim);text-transform:uppercase;letter-spacing:.05em}
.facts b{display:block;font-size:16px;font-weight:600;margin-top:2px}
.facts small{display:block;font-size:12px;color:var(--muted)}
.facts.mini{margin:2px 0 10px;padding-top:0;border-top:0}
.cond{font-size:13px;color:var(--muted);margin-top:12px}
.bet-f{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;margin-top:4px}
.bet-f>.why[open]{flex-basis:100%;order:2}
.open{display:inline-flex;align-items:center;gap:6px;min-height:40px;font-size:14px;font-weight:600;text-decoration:none}
.open svg{width:16px;height:16px}
.chip{display:inline-flex;align-items:center;gap:4px;font-size:12px;font-weight:600;line-height:1;padding:5px 9px;
  border-radius:999px;white-space:nowrap;background:var(--raised);color:var(--muted)}
.chip svg{width:13px;height:13px;stroke-width:2.6}
.chip.win{background:var(--good-soft);color:var(--good)}
.chip.explore{background:var(--blue-soft);color:var(--blue)}
.chip.fair{color:var(--text)}
.chip.no{background:none;box-shadow:inset 0 0 0 1px var(--line);color:var(--dim)}
/* desplegables */
details>summary{list-style:none;cursor:pointer}
details>summary::-webkit-details-marker{display:none}
.why>summary{display:inline-flex;align-items:center;gap:8px;min-height:40px;color:var(--muted);font-size:14px;font-weight:500}
.why>summary::after,.more>summary::after,.game>summary .r::after{content:"";width:6px;height:6px;border:solid currentColor;
  border-width:0 1.6px 1.6px 0;transform:translateY(-2px) rotate(45deg);flex:none}
.why[open]>summary{color:var(--text)}
.why[open]>summary::after,.more[open]>summary::after,.game[open]>summary .r::after{transform:translateY(1px) rotate(-135deg)}
.why.deep{margin-top:4px}
/* listas compactas: aceptables y todas */
.rows{list-style:none;margin:0;padding:0}
.opt{border-top:1px solid var(--line)}
.opt:first-child{border-top:0}
.opt>details>summary{display:flex;justify-content:space-between;align-items:center;gap:12px;padding:12px 0}
.opt .l{min-width:0}
.opt .l b{display:block;font-weight:600;line-height:1.3}
.opt .l .meta{display:block;margin-top:2px}
.opt .r{display:flex;align-items:center;gap:10px;flex:none}
.opt .r b{font-size:17px;font-weight:700}
.opt.recomendada .l b{color:var(--good)}.opt.prueba .l b{color:var(--blue)}
.opt>details[open]{padding-bottom:14px}
.card.list-card{padding-top:4px;padding-bottom:4px}
.game{background:var(--card);border:1px solid var(--line);border-radius:18px;margin-top:10px;padding:0 16px}
.game>summary{display:flex;justify-content:space-between;align-items:center;gap:12px;min-height:62px;padding:12px 0}
.game>summary b{display:block;font-weight:600;line-height:1.3}
.game>summary .r{display:flex;align-items:center;gap:8px;flex:none;color:var(--muted)}
.game[open]>summary{border-bottom:1px solid var(--line)}
.game>.why{margin:2px 0 8px}
.empty{border:1px dashed var(--line);border-radius:18px;padding:22px 18px;margin-top:12px;text-align:center}
.empty .meta+.meta{margin-top:6px}
.empty .seg{justify-content:center;margin-top:14px}
/* cómo va la app */
.kpis{display:grid;grid-template-columns:repeat(3,1fr);gap:8px}
.kpis b{display:block;font-size:21px;font-weight:700;margin-top:2px;letter-spacing:-.01em}
.list{list-style:none;margin:0;padding:0}
.list>li{display:flex;justify-content:space-between;align-items:center;gap:12px;padding:10px 0;border-bottom:1px solid var(--line)}
.list>li:last-child{border-bottom:0}
.list .r{text-align:right;white-space:nowrap}
h4.mini{font-size:12px;font-weight:600;color:var(--dim);margin:16px 0 0;text-transform:uppercase;letter-spacing:.06em}
/* análisis */
.an{margin-top:2px;font-size:14px;color:var(--text)}
.an>p{color:var(--muted)}
.an h4{font-size:12px;font-weight:600;color:var(--dim);margin:18px 0 6px;text-transform:uppercase;letter-spacing:.06em}
.an ul{margin:0;padding-left:18px;color:var(--muted)}
.an li{margin:4px 0}
.an li b{color:var(--text);font-weight:600}
.an .list{padding-left:0;color:var(--text)}
.an .list>li{margin:0}
.an .levels{list-style:none;padding-left:0;color:var(--text)}.an .levels li{margin:8px 0}
.an p+p{margin-top:6px}
.check{list-style:none;margin:10px 0 0;padding:0!important}
.check li{display:flex;gap:8px;align-items:flex-start;margin:6px 0;color:var(--text)}
.check li svg{margin-top:1px}
.check li.ok svg{color:var(--good)}.check li.no svg{color:var(--bad)}.check li.warn svg{color:var(--warn)}
.calc{margin:0;display:grid;grid-template-columns:1fr auto;gap:6px 12px}
.calc dt{color:var(--muted)}.calc dd{margin:0;text-align:right;font-weight:600;white-space:nowrap}
.calc .tot{border-top:1px solid var(--line);padding-top:6px;color:var(--text)}
.bars{display:grid;gap:6px}
.bar{display:grid;grid-template-columns:8.5em 1fr 4em;align-items:center;gap:8px;font-size:13px;color:var(--muted)}
.bar i{display:block;height:8px;border-radius:4px;background:var(--raised);overflow:hidden}
.bar i b{display:block;height:100%;background:var(--muted)}
.bar.pay i b{background:var(--text)}
.bar em{font-style:normal;text-align:right;color:var(--text)}
.ficha{font-size:14px}
.ficha p+p,.team p{margin-top:4px}
.team{margin-top:14px}
.team h5{font-size:15px;margin:0 0 4px}
.team h5 span{font-size:13px;font-weight:400;color:var(--muted)}
.form{display:flex;flex-wrap:wrap;gap:4px 12px;font-size:13px;color:var(--muted)}
.res{display:inline-block;width:18px;text-align:center;border-radius:4px;font-style:normal;font-weight:700;font-size:12px;margin-right:4px}
.res.g{background:var(--good-soft);color:var(--good)}.res.p{background:var(--bad-soft);color:var(--bad)}
.res.e{background:var(--raised);color:var(--muted)}
.mx{display:grid;grid-template-columns:minmax(0,1fr) repeat(4,auto);gap:6px 12px;font-size:13px;margin:4px 0 8px}
.mx span{text-align:right;white-space:nowrap}.mx span:nth-child(5n+1){text-align:left;white-space:normal}
.mx .h{color:var(--muted);font-size:12px}.mx .me{color:var(--text);font-weight:700}
.warnt{color:var(--warn)}
.more{margin-top:36px;border-top:1px solid var(--line)}
.more>summary{display:flex;justify-content:space-between;align-items:center;gap:12px;min-height:56px;font-weight:600}
.btn{display:flex;align-items:center;justify-content:center;width:100%;min-height:46px;border:1px solid var(--line);border-radius:12px;
  background:var(--raised);color:var(--text);font:600 15px/1 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;cursor:pointer;margin-top:20px}
.foot{color:var(--dim);font-size:12px;margin-top:20px}
:focus-visible{outline:2px solid var(--focus);outline-offset:2px;border-radius:8px}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
[hidden]{display:none!important}
@media (max-width:340px){.seg.tipo button{padding:0 3px;font-size:11px}}
@media (min-width:700px){main{padding-top:48px}}
"""

# Iconos dibujados con el mismo trazo (24×24, línea 1.8)
_ICONS = {
    "ok": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4.5 12.5l5 5 10-11"/></svg>',
    "aviso": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 4l9 16H3z"/><path d="M12 10v4M12 17h.01"/></svg>',
    "fuera": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/></svg>',
    "no": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6.5 6.5l11 11M17.5 6.5l-11 11"/></svg>',
}

_HEAD = """<!doctype html>
<html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="theme-color" content="#0B0E13">
<link rel="manifest" href="manifest.webmanifest">
<link rel="icon" href="icons/icon-192.png">
<link rel="apple-touch-icon" href="icons/apple-touch-icon.png">
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<meta name="apple-mobile-web-app-title" content="Valor NBA">
<title>{title}</title>
<style>{css}</style></head><body>"""

# Funciones de presentación
_UI_JS = r"""
const $ = id => document.getElementById(id);
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const dec = (x, d = 2) => (+x).toLocaleString('es-ES', {minimumFractionDigits: d, maximumFractionDigits: d});
const pctx = (x, d = 0) => dec(x * 100, d) + ' %';
const eur = x => dec(x) + ' €';
const round2 = x => Math.round(x * 100) / 100;
const signedEur = x => (x > 0 ? '+' : x < 0 ? '−' : '') + eur(Math.abs(x));
const tone = x => x > 0 ? 'pos' : x < 0 ? 'neg' : '';
const when = iso => {
  if (!iso) return '';
  const d = new Date(iso), far = Math.abs(d - Date.now()) > 6 * 864e5;
  return d.toLocaleString('es-ES', {weekday: 'short', day: 'numeric', ...(far ? {month: 'short'} : {}), hour: '2-digit', minute: '2-digit'});
};
const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;
const parseInfo = x => { if (x && typeof x === 'object') return x; try { return JSON.parse(x); } catch { return null; } };
// Kelly completo con push (stake devuelto), como probability.kelly
function kellyFrac(pWin, pPush, price) {
  const b = price - 1, pLose = 1 - pWin - pPush;
  if (b <= 0 || pWin + pLose <= 0) return 0;
  return Math.max(0, (pWin * b - pLose) / (b * (pWin + pLose)));
}
// Los <details> con data-k conservan abierto/cerrado al volver a pintar la página
const openState = () => new Map([...document.querySelectorAll('details[data-k]')].map(d => [d.dataset.k, d.open]));
const reopen = m => { for (const d of document.querySelectorAll('details[data-k]')) if (m.has(d.dataset.k)) d.open = m.get(d.dataset.k); };
const MKT = [[/^Winner/i, 'Ganador del partido'], [/^Over Under Team/i, 'Puntos de un equipo'],
  [/^Over Under First Half/i, 'Puntos en la 1.ª parte'], [/^Over Under/i, 'Puntos totales'],
  [/First Half Result/i, 'Ganador de la 1.ª parte'], [/handicap|spread/i, 'Hándicap']];
const mktLabel = m => { for (const [re, t] of MKT) if (re.test(m || '')) return t + (/incl\. overtime/i.test(m) ? ', con prórroga' : ''); return m || ''; };
const selLabel = s => String(s || '').replace(/\bOver\b/g, 'Más de').replace(/\bUnder\b/g, 'Menos de').replace(/(\d)\.(\d)/g, '$1,$2');
const ICON = __ICONS__;
// App instalable: service worker (sin conexión enseña lo último que se vio) y botón «Instalar» donde se pueda
if ('serviceWorker' in navigator) navigator.serviceWorker.register('sw.js').catch(() => {});
addEventListener('DOMContentLoaded', () => {
  const box = document.getElementById('install');
  if (!box || matchMedia('(display-mode: standalone)').matches || navigator.standalone) return;
  if (/iphone|ipad|ipod/i.test(navigator.userAgent))
    box.innerHTML = '<p class="foot">Para tenerla como app en el iPhone: botón Compartir de Safari → «Añadir a pantalla de inicio».</p>';
  addEventListener('beforeinstallprompt', e => {
    e.preventDefault();
    box.innerHTML = '<button type="button" class="btn">Instalar en el móvil</button>';
    box.querySelector('button').onclick = async () => { e.prompt(); await e.userChoice; box.innerHTML = ''; };
  });
});
"""

_TEMPLATE = _HEAD + r"""
<main>
<header><h1>Hoy</h1><p class="sub" id="when"></p></header>
<div id="notice"></div>
<div id="top"></div>
<nav class="filters" id="filters" aria-label="Filtrar las apuestas"></nav>
<section id="list" aria-live="polite"></section>
<section id="appbank" aria-label="Cómo va la app"></section>
<details class="more" id="method"><summary>Cómo se decide si una apuesta es buena</summary><div class="an" id="methodBody"></div></details>
<p class="foot">«Recomendada»: cumple la regla validada de su deporte; deja beneficio a la larga, no gana siempre. «De prueba»: la misma lógica donde aún no hay pruebas, con el mínimo para medirla. «Aceptable»: precio justo, sin ventaja. Apuesta solo si la cuota sigue en la mínima o más.</p>
<div id="install"></div>
</main>
<script id="data" type="application/json">__DATA__</script>
<script id="cards" type="application/json">__CARDS__</script>
<script id="planinfo" type="application/json">__PLAN__</script>
<script id="signals" type="application/json">__SIGNALS__</script>
<script>__UI__</script>
<script>
const rows = JSON.parse($('data').textContent);
const cards = JSON.parse($('cards').textContent);
const planInfo = JSON.parse($('planinfo').textContent);
const signals = JSON.parse($('signals').textContent);
const UPDATED = '__UPDATED__', BOOK = '__BOOK__';
for (const r of rows) r.veredicto = r.veredicto || (r.categoria === 'recomendada' ? 'ganadora' : 'sin_valor');
const STALE_H = 3;       // horas a partir de las que las cuotas del informe se consideran viejas
const GAP_ALARM = 0.10;  // modelo y mercado separados más de 10 puntos: aviso
const BANK100 = 100;     // banca de referencia del stake en euros (la de «Cómo va la app»)

const sgn = (x, d = 1) => (x > 0 ? '+' : x < 0 ? '−' : '') + dec(Math.abs(x), d);
const sgnp = (x, d = 1) => sgn(x * 100, d) + ' %';
const refName = r => String(r.casa_ref || '').split('+')[0] === 'betfair-ex' ? 'Betfair'
  : r.casa_ref && !String(r.casa_ref).startsWith('bet365') ? r.casa_ref : '';
const started = r => Date.parse(r.inicio_utc) <= Date.now();
const isFut = r => r.deporte === 'futbol';
const enLiga = l => !l ? 'una liga' : /^La/.test(l) ? l : 'la ' + l;  // «la Premier League», «LaLiga»
const infoOf = r => parseInfo(r.liquidacion) || {};
const pPaid = r => r.p + (r.p_extra || 0);
// Probabilidad de cobrar según Betfair: con la oferta de bet365 y sin el empate exacto (devuelve la apuesta)
const pCobro = r => { const p = r.p_ref ?? r.p; return p == null ? null : p * (1 - (r.p_push || 0)) + (r.p_extra || 0); };
// EV mínimo de cada cuota: el de las recomendadas; las pruebas del Ganador, desde explore_min_ev
const minEvOf = r => r.veredicto === 'explorar' && r.explorar_tipo === 'ganador' ? (planInfo.explore_min_ev ?? planInfo.min_ev) : planInfo.min_ev;
// Cuota mínima: la que aún deja ese EV mínimo
const minOdds = r => Math.ceil((1 + minEvOf(r) - (r.p_push || 0)) / pPaid(r) * 100) / 100;
const cardOf = r => cards.find(c => c.partido === r.partido);
const byStart = (a, b) => Date.parse(a.inicio_utc) - Date.parse(b.inicio_utc) || (b.score || 0) - (a.score || 0);
// Importe con Kelly fraccionado sobre una banca. Si no llega al mínimo de la casa pero el Kelly completo sí, se
// apuesta el mínimo (como selection.stake_to_bet). [importe o null, redondeado al mínimo]
function stakeFor(r, bank) {
  const full = kellyFrac(pPaid(r), r.p_push || 0, r.cuota) * bank, s = planInfo.kelly * full;
  if (!(s > 0)) return [null, false];
  if (s >= planInfo.min_stake) return [round2(s), false];
  return full >= planInfo.min_stake ? [planInfo.min_stake, true] : [null, false];
}// Próxima ejecución programada (planInfo.revisiones_utc, las del workflow), en tu hora local
function nextRun() {
  const now = new Date();
  let best = null;
  for (const t of planInfo.revisiones_utc || []) {
    const [h, m] = t.split(':').map(Number);
    for (const d of [0, 1]) {
      const x = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate() + d, h, m));
      if (x > now && (!best || x < best)) best = x;
    }
  }
  if (!best) return 'en la próxima ejecución';
  const day = best.toDateString() === now.toDateString() ? 'hoy' : 'mañana';
  return `${day} hacia las ${best.toLocaleTimeString('es-ES', {hour: '2-digit', minute: '2-digit'})}`;
}
// ------------------------------------------------------------------ veredicto y análisis
// Nivel de cada cuota (selection.level): la misma escala en la NBA y en el fútbol
const NIVEL = {recomendada: ['Recomendada', 'win'], prueba: ['De prueba', 'explore'], aceptable: ['Aceptable', 'fair'],
               no_apostar: ['No apostar', 'no']};
const nivelOf = r => r.nivel || (r.veredicto === 'ganadora' ? 'recomendada' : r.veredicto === 'explorar' ? 'prueba' : 'no_apostar');
const chipOf = n => { const [t, c] = NIVEL[n] || NIVEL.no_apostar; return `<span class="chip ${c}">${c === 'win' ? ICON.ok : ''}${t}</span>`; };
const chip = r => chipOf(nivelOf(r));
// La regla validada, punto por punto: [estado (ok, no, warn), texto]. Replica selection.assess para explicarla.
function checks(r) {
  const out = [], i = infoOf(r), ref = refName(r) || 'el mercado', em = r.ev_mercado, P = planInfo;
  const validated = i.kind === 'moneyline' && (i.period || 'game') === 'game';
  if (isFut(r)) {
    const lg = (planInfo.futbol_ligas || {})[r.liga];
    out.push([lg && lg.fuerte ? 'ok' : 'warn', lg && lg.fuerte ? `Fútbol, resultado final (${r.liga}): en el backtest la regla con el pago anticipado gana al cierre en esta liga (${sgnp(lg.betfair)} con Betfair, ${sgnp(lg.pinnacle)} con Pinnacle).`
      : lg ? `Fútbol, resultado final (${r.liga}): en el backtest la regla gana menos al cierre que en las otras ligas (${sgnp(lg.betfair)} con Betfair, ${sgnp(lg.pinnacle)} con Pinnacle): se mide con el mínimo.`
      : `Fútbol, resultado final${r.liga ? ` (${r.liga})` : ''}: liga sin backtest.`]);
    if (r.p_extra > 0 && r.cuota < (P.futbol_min_odds || 2.5)) out.push(['warn', `Cuota por debajo de ${dec(P.futbol_min_odds || 2.5)}: el backtest casi no tiene casos; se mide con el mínimo.`]);
  }
  else out.push([validated ? 'ok' : r.veredicto === 'explorar' ? 'warn' : 'no', validated ? 'Mercado: Ganador del partido, el único donde se ha medido la ventaja de Betfair.'
    : `Mercado: ${mktLabel(r.mercado).toLowerCase()}${r.veredicto === 'explorar' ? (r.explorar_tipo === 'principal' ? ', línea principal' : ', línea alternativa') : ''}. La ventaja de Betfair solo se ha medido en el Ganador del partido.`]);
  const sharp = refName(r) === 'Betfair' && r.p_ref != null && ['ref', 'modelo+ref'].includes(r.fuente) && (r.ref_fiable || 'sharp') === 'sharp';
  out.push([sharp ? 'ok' : 'no', sharp ? 'Probabilidad de Betfair Exchange, el mercado donde apuestan los profesionales.'
    : refName(r) && r.p_ref != null ? `Solo hay precio de ${refName(r)}, con poco dinero detrás.` : 'No hay precio de Betfair para esta cuota.']);
  const bm = sharp ? bfMargin(r) : null;
  if (bm != null) {
    const thin = bm >= (P.bf_max_margin ?? 0.04) - 1e-9, money = bfMoney(r);
    out.push([thin ? 'no' : 'ok', thin ? `Poco dinero en Betfair: margen del ${dec(bm * 100, 1)} %. Con un ${pctx(P.bf_max_margin ?? 0.04)} o más, en el estudio de fútbol Betfair acierta mucho menos que Pinnacle y la regla casi no gana al cierre.${money}`
      : `Dinero en Betfair: margen del ${dec(bm * 100, 1)} % (menos de un ${pctx(P.bf_max_margin ?? 0.04)}), su precio es fiable.${money}`]);
  }
  if (['ganadora', 'explorar'].includes(r.veredicto)) out.push(['warn', isFut(r)
    ? `Otras casas: compruébalo en un comparador. En el fútbol, cuando ${BOOK} paga lo que más paga el mercado la regla gana más al cierre (+5,2 % frente a +3,4 %), y cuando Pinnacle no ve ventaja, casi nada (+1 %).`
    : `Otras casas: compruébalo en un comparador; mejor si Pinnacle también ve ventaja. En la NBA, cuando ${BOOK} paga un 3 % más que Pinnacle sin margen, su cuota suele bajar antes del partido (CLV +6 % frente al cierre de ${BOOK}; 37 apuestas de 17 partidos en 3 semanas, aún pocas). En el fútbol, si Pinnacle no ve ventaja, la regla casi no gana al cierre (+1 %).`]);
  if (em != null) {
    const xg = r.veredicto === 'explorar' && r.explorar_tipo === 'ganador';
    out.push([em >= P.min_ev ? 'ok' : xg ? 'warn' : 'no', xg
      ? `Ventaja según ${ref}: ${sgnp(em)}. Las recomendadas piden un ${pctx(P.min_ev)}; las pruebas del Ganador, desde un ${pctx(minEvOf(r))}.`
      : `Ventaja según ${ref}: ${sgnp(em)} (mínimo ${pctx(P.min_ev)}).`]);
  }
  if (r.p_ref != null && r.p_casa != null) {
    const g = Math.abs(r.p_ref - r.p_casa);
    out.push([g <= P.max_gap ? 'ok' : 'no', g <= P.max_gap ? `${ref} y ${BOOK} sin margen coinciden (${dec(g * 100, 1)} puntos de diferencia; máximo ${dec(P.max_gap * 100, 0)}).`
      : `${ref} y ${BOOK} sin margen se separan ${dec(g * 100, 0)} puntos: suele ser un precio erróneo o una noticia.`]);
  }
  const inRange = r.cuota >= P.min_odds && r.cuota <= P.max_odds;
  out.push([inRange ? 'ok' : 'no', `Cuota ${dec(r.cuota)} ${inRange ? 'dentro' : 'fuera'} del rango ${dec(P.min_odds)}–${dec(P.max_odds, 0)}.`]);
  if (r.p_modelo != null && r.p_ref != null) {
    const g = Math.abs(r.p_modelo - r.p_ref);
    if (g > 1.5 * P.max_gap) out.push(['no', `El modelo propio (${pctx(r.p_modelo)}) y el mercado (${pctx(r.p_ref)}) se separan ${dec(g * 100, 0)} puntos: puede faltar información y se descarta por prudencia.`]);
    else if (g > GAP_ALARM) out.push(['warn', `El modelo propio (${pctx(r.p_modelo)}) se separa ${dec(g * 100, 0)} puntos del mercado (${pctx(r.p_ref)}). No decide, pero puede indicar una noticia.`]);
  }
  const extra = r.p_extra || 0, push = r.p_push || 0;
  if (extra > 0 && r.p_ref != null) {
    const bare = r.p_ref * (1 - push) * r.cuota + push - 1;
    if (isFut(r)) out.push(['warn', `Sin el pago anticipado la ventaja sería ${sgnp(bare)}; la oferta suma ${sgnp(extra * r.cuota)}. Apuesta solo si ${BOOK} muestra «Pago anticipado» en este partido: sin la oferta no hay ventaja.`]);
    else if (bare < P.min_ev) out.push(['warn', `Sin la oferta +20 la ventaja sería ${sgnp(bare)}: depende de que la oferta siga activa y de su valor estimado (${sgnp(extra * r.cuota)}).`]);
  }
  if (r.aviso) out.push(['warn', `${r.aviso}. Con novedades, Betfair se mueve antes que ${BOOK}: comprueba que la cuota sigue.`]);
  const p = r.p_ref ?? r.p;
  if (r.cuota > 3.5 || p < 0.25) out.push(['warn', `Ocurre un ${pctx(p)} de las veces: espera rachas largas sin ganar.`]);
  if (String(i.kind || '').startsWith('player')) out.push(['warn', 'Apuesta de jugador: depende de sus minutos esa noche.']);
  return out;
}const lower = t => t.charAt(0).toLowerCase() + t.slice(1);
const upper = t => t.charAt(0).toUpperCase() + t.slice(1);
// El porqué del veredicto en una frase
function motive(r) {
  const em = r.ev_mercado, ref = refName(r) || 'el mercado';
  if (nivelOf(r) === 'aceptable') return `${ref} ve ${sgnp(em)}: precio justo, sin ventaja demostrada. Si apuestas por gusto, es de lo menos malo`;
  switch (r.veredicto) {
    case 'ganadora': return isFut(r) ? `${ref} ve una ventaja de ${sgnp(em)} con el pago anticipado, en ${enLiga(r.liga)}, donde la regla gana al cierre, y pasa todos los filtros`
      : `${ref} ve una ventaja de ${sgnp(em)}${r.p_extra ? ' (con la oferta +20)' : ''} y pasa todos los filtros`;
    case 'explorar': return r.explorar_tipo === 'ganador' ? `${ref} ve ${sgnp(em)} en el Ganador: menos del ${pctx(planInfo.min_ev)} de las recomendadas. Prueba con el mínimo`
      : r.explorar_tipo === 'principal' ? `${ref} ve ${sgnp(em)} en la línea principal, un mercado aún sin validar. Prueba con el mínimo`
      : r.explorar_tipo === 'futbol' ? `${ref} ve ${sgnp(em)} contando el pago anticipado de ${BOOK} (dos goles de ventaja). ${futWhy(r)}. Prueba con el mínimo`
      : `${ref} ve ${sgnp(em)} en una línea alternativa, donde Betfair mueve poco dinero. Prueba con el mínimo`;
    case 'sin_validar': return `${ref} ve ${sgnp(em)}, pero en este mercado la regla no está probada`;
    case 'descartada': { const f = checks(r).find(c => c[0] === 'no'); return `${ref} ve ${sgnp(em)}, pero ${f ? lower(f[1]) : 'falla un filtro'}`; }
    case 'poca_ventaja': return `${ref} ve ${sgnp(em)}: menos del mínimo (${pctx(planInfo.min_ev)})`;
    case 'solo_modelo': return `solo el modelo ve ${sgnp(r.ev_modelo)}; ${ref} ${em == null ? 'no da precio' : 've ' + sgnp(em)}`;
    default: return em == null ? 'no hay precio de Betfair con el que compararla' : `${ref} ve ${sgnp(em)}: ${BOOK} paga menos de lo que vale`;
  }
}// Margen de Betfair en el mercado (selection.bf_margin): el 1X2 del fútbol o un mercado de dos resultados
function bfMargin(r) {
  if (r.suma_ref > 0) return r.suma_ref - 1;
  return r.cuota_ref > 1 && r.cuota_ref_otra > 1 ? 1 / r.cuota_ref + 1 / r.cuota_ref_otra - 1 : null;
}// Dinero del libro de órdenes de Betfair a la mejor cuota (a favor y en contra), si OddsPapi lo da
function bfMoney(r) {
  if (!(r.bf_dinero > 0) || !(r.cuota_ref > 1)) return '';
  return ` A ${dec(r.cuota_ref)} se pueden apostar ${eur(r.bf_dinero)}${r.bf_venta > 1 ? `; en contra, ${eur(r.bf_dinero_venta || 0)} a ${dec(r.bf_venta)}` : ''}.`;
}// Por qué una prueba de fútbol no es recomendada (selection.football_rule)
function futWhy(r) {
  const lg = (planInfo.futbol_ligas || {})[r.liga];
  const bm = bfMargin(r);
  if (lg && lg.fuerte && r.cuota >= (planInfo.futbol_min_odds || 2.5) && bm != null && bm >= (planInfo.bf_max_margin ?? 0.04) - 1e-9) return `Betfair tiene poco dinero en este partido (margen del ${dec(bm * 100, 1)} %): su precio es menos fiable`;
  if (lg && !lg.fuerte) return `En ${enLiga(r.liga)} la regla gana menos al cierre que en las otras ligas (${sgnp(lg.betfair)} con Betfair, ${sgnp(lg.pinnacle)} con Pinnacle)`;
  if (r.cuota < (planInfo.futbol_min_odds || 2.5)) return `Con cuota por debajo de ${dec(planInfo.futbol_min_odds || 2.5)} el backtest casi no tiene casos`;
  return 'Aún sin apuestas reales';
}function futBasis(r) {
  const lg = (planInfo.futbol_ligas || {})[r.liga];
  return `En el backtest de fútbol (8 ligas europeas; cuotas de bet365, Betfair y Pinnacle de football-data.co.uk y goles de ESPN), apostar al 1 o al 2 con al menos un ${pctx(planInfo.min_ev)} contando el pago anticipado batió al cierre en todas las ligas.${lg ? ` En ${enLiga(r.liga)}: ${sgnp(lg.betfair)} con Betfair (2024-26) y ${sgnp(lg.pinnacle)} con Pinnacle (2019-26).` : ''} Jugar en casa o fuera, la forma, el puesto en la tabla y el momento de la temporada ya están en la cuota de cierre y no cambian el resultado de la regla. Sin la oferta, el precio pierde un 4 % frente al cierre: toda la ventaja es la oferta, y ${BOOK} puede cambiarla o quitarla.`;
}// En qué se basa el veredicto
function basis(r) {
  if (isFut(r) && r.veredicto === 'ganadora') return futBasis(r);
  if (nivelOf(r) === 'aceptable') return `Según Betfair, ${BOOK} paga casi lo que vale: a la larga se pierde poco (${sgnp(r.ev_mercado)} por euro), pero no hay ventaja que lo compense. No entra en el plan ni en las pruebas. Las lesiones, el descanso o jugar en casa ya están en el precio de Betfair: no la convierten en buena.`;
  return {
    ganadora: `En Betfair los apostadores juegan entre ellos y el precio lo mueve el dinero de los profesionales. En 5.478 partidos de fútbol europeo, Betfair predijo mejor que las casas tradicionales, y apostar en la casa cuando pagaba más que Betfair dio rentabilidad por encima de la media, a veces positiva (Franck, Verbeek y Nüesch, 2010). En nuestro backtest de la NBA (nov–dic 2026), esta regla batió a la cuota de cierre un +8,9 % de media: 19 apuestas, intervalo del 95 % de +3,7 % a +15,1 %. Es poca muestra: el registro de señales la sigue midiendo cada día.`,
    explorar: `Es la lógica de las recomendadas (Betfair sin margen frente a ${BOOK}, con los mismos filtros de seguridad) donde aún no hay pruebas. ${{
      ganador: 'El Ganador es el mercado validado, pero con menos ventaja que el mínimo el error al medir la probabilidad puede comérsela.',
      principal: 'En la línea principal de hándicap y de puntos Betfair mueve bastante dinero, pero no hay cuotas históricas de Betfair de estos mercados para un backtest: solo se puede medir apostando o apuntando.',
      alternativa: 'En las líneas alternativas Betfair mueve poco dinero y su precio puede ser ruido: es el tipo con menos garantías.',
      futbol: `${futBasis(r)} ${futWhy(r)}: por eso se mide con el mínimo antes de recomendarla.`}[r.explorar_tipo] || ''} Se apuesta el mínimo (${eur(planInfo.min_stake)}) para medir sin arriesgar la banca, y la app apunta cada día todas estas señales con su CLV frente al cierre (tabla «Qué funciona», abajo). Cuando un tipo junta ${planInfo.graduar_n || 50} partidos con todo el intervalo del 95 % del CLV por encima de 0, se puede pasar a recomendada; si queda por debajo de 0, se deja.`,
    sin_validar: `La ventaja de Betfair solo se ha medido en el Ganador del partido. En hándicaps y totales Betfair mueve mucho menos dinero, y en las líneas alternativas casi nada: su precio puede ser ruido. Mientras no haya backtest de este mercado, no cuenta como recomendada.`,
    descartada: `Betfair ve ventaja, pero falla un filtro de seguridad. Cuando Betfair y ${BOOK} se separan mucho suele ser un precio erróneo o una noticia que ${BOOK} aún no ha recogido, y la cuota se corrige o se anula.`,
    poca_ventaja: `Con menos de un ${pctx(planInfo.min_ev)} de ventaja, el error al medir la probabilidad (el margen de Betfair, las cuotas que se mueven antes del partido) puede comérsela.`,
    solo_modelo: `El modelo propio acierta menos que el mercado: en el backtest, apostar con él contra ${BOOK} perdió al cierre entre un −2,5 % y un −9,5 %.`,
    sin_valor: `${BOOK} paga menos de lo que vale según el mercado de referencia: a la larga, pierde.`,
  }[r.veredicto] || '';
}// El cálculo, paso a paso: [concepto, valor, clase]
function calc(r) {
  if (r.p_ref == null) return '';
  const L = [], ref = refName(r) || 'Referencia', push = r.p_push || 0, extra = r.p_extra || 0;
  const three = r.suma_ref > 0;  // fútbol: 1, X y 2
  const s = three ? +r.suma_ref : r.cuota_ref > 1 && r.cuota_ref_otra > 1 ? 1 / r.cuota_ref + 1 / r.cuota_ref_otra : null;
  if (s && r.cuota_ref > 1 && Math.abs(1 / r.cuota_ref / s - r.p_ref) < 0.005) {
    L.push([three ? `${ref} paga ${dec(r.cuota_ref)} por esta; con el empate y el otro equipo` : `${ref} paga ${dec(r.cuota_ref)} por esta y ${dec(r.cuota_ref_otra)} por la contraria`, `margen ${dec((s - 1) * 100, 1)} %`]);
    L.push([`Sin margen: (1 / ${dec(r.cuota_ref)}) ÷ ${dec(s, 3)}`, pctx(r.p_ref, 1)]);
  } else L.push([`Probabilidad sin margen en ${ref}`, pctx(r.p_ref, 1)]);
  if (push) L.push(['Empate exacto con la línea (se devuelve)', pctx(push, 1)]);
  if (extra) L.push([isFut(r) ? `Pago anticipado de ${BOOK}: cobras si se pone dos goles por delante y no gana` : `Oferta +20 de ${BOOK}: cobras si llega a ir 20 arriba y pierde`, '+' + pctx(extra, 1)]);
  L.push([`${BOOK} paga`, dec(r.cuota) + (r.suma_casa > 0 ? ` (margen ${dec((r.suma_casa - 1) * 100, 1)} % en el 1X2)`
    : r.cuota_otra > 1 ? ` (margen ${dec((1 / r.cuota + 1 / r.cuota_otra - 1) * 100, 1)} %)` : '')]);
  const pw = r.p_ref * (1 - push) + extra;
  L.push([`Ventaja: ${pctx(pw, 2)} × ${dec(r.cuota)}${push ? ` + ${pctx(push, 2)}` : ''} − 1`, sgnp(pw * r.cuota + push - 1), 'tot']);
  if (r.veredicto === 'ganadora') {
    const f = kellyFrac(pPaid(r), push, r.cuota), [st, up] = stakeFor(r, BANK100);
    L.push(['Kelly completo: la parte de la banca que más la hace crecer', pctx(f, 1)]);
    L.push([`Stake: × ${dec(planInfo.kelly, 2)} (Kelly fraccionado)`, pctx(planInfo.kelly * f, 1)]);
    L.push([`Con una banca de ${BANK100}\u00a0€`, st == null ? 'no llega al mínimo' : eur(st) + (up ? ', el mínimo' : '')]);
    L.push([`Cuota mínima: por debajo, la ventaja baja del ${pctx(planInfo.min_ev)}`, dec(minOdds(r))]);
  } else if (r.veredicto === 'explorar') {
    L.push(['Apuesta de prueba: el mínimo de la casa, sin Kelly', eur(planInfo.min_stake)]);
    L.push([`Cuota mínima: por debajo, la ventaja baja del ${pctx(minEvOf(r))}`, dec(minOdds(r))]);
  }
  return `<dl class="calc">${L.map(([a, b, c]) => `<dt class="${c || ''}">${esc(a)}</dt><dd class="${c || ''}">${esc(b)}</dd>`).join('')}</dl>`;
}function bars(r) {
  const xs = [];
  if (refName(r) && r.p_ref != null) xs.push([refName(r), r.p_ref]);
  if (r.p_casa != null) xs.push([`${BOOK} sin margen`, r.p_casa]);
  if (r.p_modelo != null) xs.push(['Modelo propio', r.p_modelo]);
  xs.push(['La cuota paga', 1 / r.cuota, 'pay']);
  return `<div class="bars">${xs.map(([l, v, c]) => `<div class="bar ${c || ''}"><span>${esc(l)}</span><i><b style="width:${(v * 100).toFixed(1)}%"></b></i><em>${pctx(v, 1)}</em></div>`).join('')}</div>`;
}// El análisis completo: la regla punto por punto, el cálculo, la probabilidad, en qué se basa y el partido
function analysis(r, withGame = true) {
  const c = cardOf(r), ICN = {ok: ICON.ok, no: ICON.no, warn: ICON.aviso};
  const ck = checks(r).map(([s, t]) => `<li class="${s}">${ICN[s]}<span>${esc(t)}</span></li>`).join('');
  const rate = isFut(r) && r.p_extra > 0 && r.p_ref != null
    ? `Gana el partido un ${pctx(r.p_ref)} de las veces; contando el pago anticipado, cobras un ${pctx(r.p_ref + r.p_extra)}.`
    : `Acierta un ${pctx(r.p_ref ?? r.p)} de las veces.`;
  const odds = r.veredicto === 'ganadora' ? `<p>Repetida muchas veces, deja beneficio. ${rate} Esta, por separado, puede perder.</p>`
    : r.veredicto === 'explorar' ? `<p>Prueba: aún no se sabe si este tipo de apuesta gana a la larga; se apuesta el mínimo para medirlo. ${rate}</p>` : '';
  return `<div class="an">${odds}
    <h4>La regla, punto por punto</h4><ul class="check">${ck}</ul>
    ${r.p_ref != null ? `<h4>El cálculo</h4>${calc(r)}` : ''}
    <h4>Probabilidad de que ocurra</h4>${bars(r)}
    <h4>En qué se basa</h4><p>${esc(basis(r))}</p>
    ${withGame && c ? `<h4>El partido</h4>${ficha(c)}` : withGame && isFut(r) ? `<h4>El partido</h4>${futFicha(r)}` : ''}
    ${r.contexto ? `<h4>El jugador</h4><p>${esc(r.contexto)}</p>` : ''}</div>`;
}
// El porqué en dos niveles: la frase y los avisos; debajo, plegado, el análisis completo
function why(r, withGame = true) {
  const ICN = {no: ICON.no, warn: ICON.aviso}, warns = checks(r).filter(([s]) => s !== 'ok');
  return `<div class="an"><p>${esc(upper(motive(r)))}.</p>
    ${warns.length ? `<ul class="check">${warns.map(([s, t]) => `<li class="${s}">${ICN[s]}<span>${esc(t)}</span></li>`).join('')}</ul>` : ''}
    <details class="why deep" data-k="d-${esc(r.id)}"><summary>Análisis completo</summary>${analysis(r, withGame)}</details></div>`;
}

// ------------------------------------------------------------------ ficha del partido (contexto, no señal)
function split(s, label, mine) {
  if (!s) return '';
  const t = `${label} ${esc(s.balance)} (${sgn(s.margen)})`;
  return mine ? `<b>${t}</b>` : t;
}function teamBlock(t) {
  const x = t.contexto || {}, L = [], home = t.rol === 'Local';
  const rk = t.ORtg_rank ? ` · ataque ${t.ORtg_rank}º, defensa ${t.DRtg_rank}º` : '';
  L.push(`<h5>${esc(t.tri)} <span>${esc((t.rol || '').toLowerCase())} · ${esc(t.balance || '')}${t.ult10 ? ` · últimos 10: ${esc(t.ult10)}` : ''}${rk}</span></h5>`);
  const sp = [split(x.en_casa, 'En casa', home), split(x.fuera, 'Fuera', !home)].filter(Boolean);
  if (sp.length) L.push(`<p>${sp.join(' · ')} <span class="meta">(margen medio)</span></p>`);
  const d = x.descanso;
  if (d && d.dias != null) L.push(`<p>${d.dias === 0 ? '<span class="warnt">Back-to-back</span>' : `${d.dias} día${d.dias === 1 ? '' : 's'} de descanso`} · ${d.ult7} partido${d.ult7 === 1 ? '' : 's'} en los 7 días anteriores</p>`);
  else if (t.b2b) L.push('<p class="warnt">Back-to-back</p>');
  if (x.ultimos && x.ultimos.length) L.push(`<p class="form">${x.ultimos.map(g => `<span><i class="res ${g.res === 'G' ? 'g' : 'p'}">${g.res}</i>${g.casa ? 'vs' : '@'} ${esc(g.rival)} ${esc(g.marcador)}</span>`).join('')}</p>`);
  if (x.fichajes && x.fichajes.length) L.push(`<p><span class="meta">Llegadas:</span> ${x.fichajes.map(f => `${esc(f.jugador)} <span class="meta">(${esc(f.antes)}, ${dec(f.min, 0)} min)</span>`).join(', ')}</p>`);
  if (x.salidas && x.salidas.length) L.push(`<p><span class="meta">Salidas:</span> ${x.salidas.map(f => `${esc(f.jugador)} <span class="meta">(${esc(f.ahora)})</span>`).join(', ')}</p>`);
  if (x.continuidad != null) L.push(`<p class="meta">Continuidad: el ${pctx(x.continuidad)} de los minutos son de jugadores que ya estaban la temporada pasada.</p>`);
  const outs = (t.bajas || []).filter(b => b.impacto > 0);
  if (outs.length) L.push(`<p class="warnt">${outs.map(b => `${esc(b.estado)}: ${esc(b.jugador)} (−${dec(b.impacto, 1)} pts)`).join(' · ')}</p>`);
  return `<div class="team">${L.join('')}</div>`;
}function ficha(c) {
  const [a, h] = c.equipos, p = c.pred, fav = p.p_local >= 0.5 ? [h.tri, p.p_local] : [a.tri, 1 - p.p_local];
  const base = p.visit_base !== p.visit || p.local_base !== p.local ? ` Sin las bajas: ${dec(p.visit_base, 0)} – ${dec(p.local_base, 0)}.` : '';
  const hh = (h.contexto || {}).h2h || [];
  return `<div class="ficha"><p>Modelo propio: <b>${esc(a.tri)} ${dec(p.visit, 0)} – ${dec(p.local, 0)} ${esc(h.tri)}</b>, total ${dec(p.total, 1)}; gana ${esc(fav[0])} (${pctx(fav[1])}).${base}</p>
    ${teamBlock(a)}${teamBlock(h)}
    ${hh.length ? `<p style="margin-top:12px"><span class="meta">Esta temporada:</span> ${hh.map(g => `${esc(g.fecha)} en ${esc(g.local)}, ${esc(g.marcador)}: ganó ${esc(g.ganador)}`).join(' · ')}</p>` : ''}
    <p class="meta" style="margin-top:12px">Es contexto, no una señal: no entra en la decisión. En 3.783 partidos con línea de cierre, jugar en casa, el descanso y los enfrentamientos previos no ganaron a la línea. Ir contra las rachas de 5+ victorias y los equipos con muchos fichajes son pistas débiles, sin muestra suficiente para apostar por ellas. El precio ya tiene en cuenta casi todo esto.</p></div>`;
}
// Fútbol: las tres cuotas del 1X2 frente a Betfair, la forma de ESPN y la regla de la liga
const FORM = {W: ['G', 'g'], D: ['E', 'e'], L: ['P', 'p']};
function formLine(name, f) {
  if (!f) return '';
  const pts = [...f].reduce((s, x) => s + (x === 'W' ? 3 : x === 'D' ? 1 : 0), 0);
  return `<p class="form"><span><b>${esc(name)}</b></span><span>${[...f].map(x => `<i class="res ${FORM[x][1]}">${FORM[x][0]}</i>`).join('')}</span><span>${pts} de ${3 * f.length} puntos</span></p>`;
}function futFicha(r, mark = true) {
  const pos = {'1': 0, X: 1, '2': 2};
  const all = rows.filter(x => isFut(x) && x.game_id === r.game_id).sort((a, b) => pos[infoOf(a).outcome] - pos[infoOf(b).outcome]);
  const [home, away] = String(r.partido).split(' – '), lg = (planInfo.futbol_ligas || {})[r.liga];
  const cell = (x, v) => `<span${mark && x.id === r.id ? ' class="me"' : ''}>${v}</span>`;
  const grid = all.map(x => [x.seleccion, dec(x.cuota), x.cuota_ref == null ? '–' : dec(x.cuota_ref),
    x.p_ref == null ? '–' : pctx(x.p_ref + (x.p_extra || 0)), x.ev_mercado == null ? '–' : sgnp(x.ev_mercado)].map(v => cell(x, esc(v))).join('')).join('');
  const marg = [r.suma_casa ? `${BOOK} cobra un ${dec((r.suma_casa - 1) * 100, 1)} % de margen` : '',
    r.suma_ref ? `Betfair, un ${dec((r.suma_ref - 1) * 100, 1)} %` : ''].filter(Boolean).join('; ');
  const form = formLine(home, r.forma_local) + formLine(away, r.forma_visitante);
  const money = all.filter(x => x.bf_dinero > 0).map(x => `${infoOf(x).outcome} ${eur(x.bf_dinero)}`).join(' · ');
  return `<div class="ficha"><p>${esc(r.liga || 'Fútbol')} · resultado final (1X2) a 90 minutos · ${esc(r.inicio)}</p>
    <div class="mx"><span class="h"></span><span class="h">${esc(BOOK)}</span><span class="h">Betfair</span><span class="h">Cobras</span><span class="h">Ventaja</span>${grid}</div>
    <p class="meta">«Cobras»: probabilidad de Betfair sin margen, más el pago anticipado en el 1 y el 2 (en el empate no hay oferta). ${marg ? marg + '.' : ''}${money ? ` Dinero en Betfair a la mejor cuota: ${money}.` : ''}</p>
    ${form ? `<p style="margin-top:10px"><span class="meta">Forma en los últimos partidos (ESPN): G gana, E empata, P pierde.</span></p>${form}` : ''}
    ${lg ? `<p style="margin-top:10px">${esc(r.liga)}: en el backtest la regla con el pago anticipado batió al cierre un ${sgnp(lg.betfair)} con Betfair (2024-26) y un ${sgnp(lg.pinnacle)} con Pinnacle (2019-26)${lg.fuerte ? '.' : ', menos que en las otras grandes ligas y no todas las temporadas: aquí la recomendación baja a prueba.'}</p>` : ''}
    <p class="meta" style="margin-top:12px">Es contexto, no una señal: no entra en la decisión. En 21.000 partidos de 8 ligas, jugar en casa o fuera, la forma, el puesto en la tabla y el momento de la temporada salen en el resultado lo que ya decía la cuota de cierre (±1 punto). Las bajas y las alineaciones (se publican una hora antes) mueven Betfair antes que ${esc(BOOK)}: si hay una noticia y ${esc(BOOK)} no se ha movido, parece ventaja; el filtro de ${dec(planInfo.max_gap * 100, 0)} puntos descarta los precios que se separan demasiado. Antes de apostar, comprueba que la cuota sigue.</p></div>`;
}
// ------------------------------------------------------------------ filtros, tarjetas y listas
const TYPE = {recomendadas: r => nivelOf(r) === 'recomendada', prueba: r => nivelOf(r) === 'prueba',
              aceptables: r => nivelOf(r) === 'aceptable', todas: () => true};
const TYPES = [['recomendadas', 'Recomendadas'], ['prueba', 'De prueba'], ['aceptables', 'Aceptables'], ['todas', 'Todas']];
const SPORT = {todo: () => true, nba: r => !isFut(r), futbol: isFut};
const SPORTS = [['todo', 'Todo'], ['nba', 'NBA'], ['futbol', 'Fútbol']];
const LEAD = {
  recomendadas: 'Cumplen la regla validada de su deporte: a la larga dejan beneficio. Cada una, por separado, puede perder.',
  prueba: `La misma lógica donde aún no hay pruebas: se apuesta el mínimo (${eur(planInfo.min_stake)}) para medir si funciona.`,
  aceptables: 'Precio justo según Betfair, sin ventaja: si apuestas por gusto, es de lo menos malo.',
  todas: ''};
const EMPTY = {recomendadas: 'Ahora no hay ninguna recomendada', prueba: 'Ahora no hay apuestas de prueba',
               aceptables: 'Ahora no hay cuotas a precio justo', todas: 'No hay partidos en las próximas horas'};
// Filtro elegido, en la dirección (#prueba, #todas-futbol): se puede guardar o compartir y no se guarda nada más
const has = (o, k) => Object.prototype.hasOwnProperty.call(o, k);
function readHash() {
  const [t, d] = decodeURIComponent(location.hash.slice(1)).split('-');
  return {tipo: has(TYPE, t) ? t : 'recomendadas', deporte: has(SPORT, d) ? d : 'todo'};
}
let view = readHash();
function setView(v) {
  view = {...view, ...v};
  history.replaceState(null, '', '#' + view.tipo + (view.deporte === 'todo' ? '' : '-' + view.deporte));
  render();
  const top = $('top').getBoundingClientRect().top + scrollY;
  if (scrollY > top) scrollTo({top});
}
const head = r => `${r.liga || (isFut(r) ? 'Fútbol' : 'NBA')} · ${when(r.inicio_utc)}`;
function openLink(r) {
  return r.link ? `<a class="open" href="${esc(r.link)}" target="_blank" rel="noopener">Abrir ${esc(BOOK)}${ICON.fuera}</a>` : '';
}// Stake de las que propone la app: Kelly fraccionado en % de la banca (y en euros con BANK100), o el mínimo en las de prueba
function stakeCell(r) {
  if (r.en_plan) {
    const f = planInfo.kelly * kellyFrac(pPaid(r), r.p_push || 0, r.cuota), s = stakeFor(r, BANK100)[0];
    return `<div><span>Stake</span><b>${pctx(f, 1)}</b><small>${s == null ? 'de la banca' : `${eur(s)} con ${BANK100} €`}</small></div>`;
  }
  if (r.en_explorar) return `<div><span>Stake</span><b>Mínimo</b><small>${eur(planInfo.min_stake)}</small></div>`;
  return '<div><span>Stake</span><b>–</b><small>hoy no entra</small></div>';
}
function notToday(r) {
  if (r.en_plan || r.en_explorar) return '';
  return nivelOf(r) === 'recomendada' ? 'No entra en las de hoy: ya hay otra apuesta de este partido o se llegó al máximo del día.'
    : 'No entra en las pruebas de hoy: ya hay otra del mismo tipo en este partido o se llegó al máximo del día.';
}
// Tarjeta de una recomendada o de prueba
function betCard(r) {
  const em = r.ev_mercado, pc = pCobro(r), out = notToday(r);
  const cond = `Apuesta solo si ${esc(BOOK)} paga ${dec(minOdds(r))} o más${isFut(r) && r.p_extra ? ' y el partido muestra «Pago anticipado»' : ''}.`;
  return `<article class="bet ${nivelOf(r) === 'recomendada' ? 'win' : 'test'}">
    <div class="bet-h"><span>${esc(head(r))}</span>${chip(r)}</div>
    <div class="bet-main"><div><p class="sel">${esc(selLabel(r.seleccion))}</p><p class="mkt">${esc(r.partido)} · ${esc(mktLabel(r.mercado))}</p></div>
      <div class="odds"><b>${dec(r.cuota)}</b><span>mínima ${dec(minOdds(r))}</span></div></div>
    <div class="facts"><div><span>Ventaja</span><b class="${tone(em)}">${em == null ? '–' : sgnp(em)}</b></div>
      <div><span>Probabilidad</span><b>${pc == null ? '–' : pctx(pc)}</b></div>${stakeCell(r)}</div>
    <p class="cond">${out ? esc(out) : cond}</p>
    <div class="bet-f"><details class="why" data-k="w-${esc(r.id)}"><summary>Por qué</summary>${why(r)}</details>${openLink(r)}</div>
  </article>`;
}
// Fila compacta (aceptables y todas): se despliega con la ventaja, la probabilidad, la cuota justa y el porqué
function betRow(r, withGame, withChip = true) {
  const em = r.ev_mercado, pc = pCobro(r);
  return `<li class="opt ${nivelOf(r)}"><details data-k="o-${esc(r.id)}"><summary>
      <div class="l"><b>${esc(selLabel(r.seleccion))}</b><span class="meta">${withGame ? `${esc(r.partido)} · ${esc(when(r.inicio_utc))} · ` : ''}${esc(mktLabel(r.mercado))}</span></div>
      <div class="r"><b>${dec(r.cuota)}</b>${withChip ? chip(r) : ''}</div></summary>
    <div class="facts mini"><div><span>Ventaja</span><b class="${tone(em)}">${em == null ? '–' : sgnp(em)}</b></div>
      <div><span>Probabilidad</span><b>${pc == null ? '–' : pctx(pc)}</b></div>
      <div><span>Cuota justa</span><b>${pc > 0 ? dec(1 / pc) : '–'}</b></div></div>
    ${why(r, withGame)}${r.link ? `<div class="bet-f"><span></span>${openLink(r)}</div>` : ''}</details></li>`;
}
// Orden dentro del partido: recomendadas, pruebas, después ganador, hándicap y puntos (los dos lados de cada línea juntos)
const KORDER = {moneyline: 0, spread: 1, total: 2, team_total: 3};
const VRANK = r => r.veredicto === 'ganadora' ? 0 : r.veredicto === 'explorar' ? 1 : 2;
function rowOrder(a, b) {
  const ka = KORDER[infoOf(a).kind] ?? 9, kb = KORDER[infoOf(b).kind] ?? 9;
  return VRANK(a) - VRANK(b) || ka - kb
    || String(a.mercado).localeCompare(String(b.mercado)) || String(a.market_id).localeCompare(String(b.market_id))
    || String(a.outcome_id).localeCompare(String(b.outcome_id));
}// Un partido en «Todas»: plegado, con sus cuotas y la ficha
function gameBox(p, rs) {
  const r0 = rs[0], c = cardOf(r0), fb = c ? ficha(c) : isFut(r0) ? futFicha(r0, false) : '';
  const wins = rs.filter(r => nivelOf(r) === 'recomendada').length, tests = rs.filter(r => nivelOf(r) === 'prueba').length;
  const tags = (wins ? `<span class="chip win">${ICON.ok}${plural(wins, 'recomendada', 'recomendadas')}</span>` : '')
    + (tests ? `<span class="chip explore">${tests} de prueba</span>` : '');
  return `<details class="game" data-k="g-${esc(p)}"><summary><div><b>${esc(p)}</b><span class="meta">${esc(head(r0))} · ${plural(rs.length, 'cuota', 'cuotas')}</span></div><div class="r">${tags}</div></summary>
    <ul class="rows">${rs.map(r => betRow(r, false)).join('')}</ul>
    ${fb ? `<details class="why" data-k="f-${esc(p)}"><summary>Ficha del partido</summary>${fb}</details>` : ''}</details>`;
}
function filterBar(live) {
  const inSport = SPORT[view.deporte], n = k => live.filter(r => inSport(r) && TYPE[k](r)).length;
  const t = TYPES.map(([k, l]) => `<button type="button" data-tipo="${k}" aria-pressed="${view.tipo === k}">${l}<span class="n">${n(k)}</span></button>`).join('');
  const both = live.some(isFut) && live.some(r => !isFut(r));
  const s = SPORTS.map(([k, l]) => `<button type="button" data-deporte="${k}" aria-pressed="${view.deporte === k}">${l}</button>`).join('');
  return `<div class="seg tipo" role="group" aria-label="Tipo de apuesta">${t}</div>${both ? `<div class="seg small" role="group" aria-label="Deporte">${s}</div>` : ''}`;
}
function listView(live) {
  const inSport = SPORT[view.deporte], count = k => live.filter(r => inSport(r) && TYPE[k](r)).length;
  const xs = live.filter(r => inSport(r) && TYPE[view.tipo](r)).sort(byStart);
  const lead = `<p class="lead">${esc(LEAD[view.tipo])}</p>`;
  if (!xs.length) {
    const alt = TYPES.filter(([k]) => k !== view.tipo && k !== 'todas' && count(k))
      .map(([k, l]) => `<button type="button" data-tipo="${k}">${l}<span class="n">${count(k)}</span></button>`).join('');
    const gone = rows.filter(r => started(r) && inSport(r) && TYPE[view.tipo](r)).length;
    const reason = gone ? `<p class="meta">${gone === 1 ? 'La única de este informe ya ha empezado.' : `Las ${gone} de este informe ya han empezado.`}</p>`
      : view.tipo === 'recomendadas' && live.length ? `<p class="meta">Ninguna cuota de ${esc(BOOK)} paga al menos un ${pctx(planInfo.min_ev)} más de lo que vale en Betfair y pasa los filtros.</p>` : '';
    return `<div class="empty"><h3>${EMPTY[view.tipo]}</h3>${reason}<p class="meta">Próxima revisión ${nextRun()}.</p>${alt ? `<div class="seg">${alt}</div>` : ''}</div>`;
  }
  if (view.tipo === 'todas') {
    const g = new Map();
    for (const r of xs) { if (!g.has(r.partido)) g.set(r.partido, []); g.get(r.partido).push(r); }
    const gone = new Set(rows.filter(r => started(r) && inSport(r)).map(r => r.partido)).size;
    const top = `<p class="lead">${plural(xs.length, 'cuota', 'cuotas')} de ${plural(g.size, 'partido', 'partidos')}, cada una con su veredicto. Toca un partido para verlas.</p>`;
    return top + [...g].map(([p, rs]) => gameBox(p, rs.sort(rowOrder))).join('')
      + (gone ? `<p class="lead">${plural(gone, 'partido ya ha empezado y no sale', 'partidos ya han empezado y no salen')}.</p>` : '');
  }
  if (view.tipo === 'aceptables') return lead + `<div class="card list-card"><ul class="rows">${xs.map(r => betRow(r, true, false)).join('')}</ul></div>`;
  return lead + xs.map(betCard).join('');
}

// «Cómo va la app»: las apuestas que propone la página, apuntadas con su stake sobre 100 € y liquidadas solas (signals.bank)
function appBank() {
  const B = (signals || {}).banca, title = '<h2>Cómo va la app</h2>';
  if (!B || !B.total || !B.total.apuestas)
    return title + `<div class="card"><p class="meta">Aún no hay apuestas: aquí irán la banca, el yield y el CLV de lo que propone la app, con una banca de ${BANK100} €.</p></div>`;
  const T = B.total, pc = x => x == null ? '–' : sgnp(x, 1);
  const kpis = [['Banca', eur(B.banca), tone(B.banca - B.banca_inicial)], ['Yield', pc(T.yield), tone(T.yield || 0)],
    ['CLV', pc(T.clv), tone(T.clv || 0)]].map(([t, v, c]) => `<div><span>${t}</span><b class="${c}">${v}</b></div>`).join('');
  const done = T.liquidadas ? `${plural(T.liquidadas, 'terminada', 'terminadas')} (${plural(T.ganadas, 'ganada', 'ganadas')})` : 'Ninguna terminada aún';
  const since = B.desde ? ` · desde el ${new Date(B.desde).toLocaleDateString('es-ES', {day: 'numeric', month: 'long'})}` : '';
  const RES = {ganada: ['Ganada', 'pos'], perdida: ['Perdida', 'neg'], devuelta: ['Anulada', ''], pendiente: ['Pendiente', ''],
               sin_resultado: ['Sin resultado', '']};
  const last = (B.ultimas || []).map(b => {
    const [t, c] = RES[b.estado] || [b.estado, ''];
    return `<li><div>${esc(selLabel(b.seleccion))}<p class="meta">${esc(b.partido || '')} · ${esc(when(b.inicio))}${b.categoria === 'explorar' ? ' · de prueba' : ''}</p></div>
      <div class="r"><b class="${c}">${b.beneficio == null ? esc(t) : signedEur(b.beneficio)}</b><p class="meta">${eur(b.stake)} a ${dec(b.cuota)}</p></div></li>`;
  }).join('');
  const cats = [['recomendada', 'Recomendadas'], ['explorar', 'De prueba']].filter(([k]) => B[k] && B[k].liquidadas)
    .map(([k, t]) => `<li><div>${t}<p class="meta">${plural(B[k].liquidadas, 'terminada', 'terminadas')}${B[k].clv == null ? '' : ` · CLV ${pc(B[k].clv)}`}</p></div>
      <div class="r"><b class="${tone(B[k].beneficio)}">${signedEur(B[k].beneficio)}</b><p class="meta">yield ${pc(B[k].yield)}</p></div></li>`).join('');
  const luck = T.liquidadas && T.liquidadas < 100
    ? `<p class="meta" style="margin-top:6px">Con ${plural(T.liquidadas, 'apuesta terminada', 'apuestas terminadas')} el yield es sobre todo suerte: lo que dice si se apuesta bien es el CLV.</p>` : '';
  return title + `<div class="card"><div class="kpis">${kpis}</div>
    <p class="meta" style="margin-top:10px">${done}${T.pendientes ? ` · ${plural(T.pendientes, 'pendiente', 'pendientes')}` : ''}${esc(since)}.</p>${luck}
    <details class="why" data-k="appbank"><summary>Últimas apuestas</summary><ul class="list">${last}</ul>
      ${cats ? `<h4 class="mini">Por tipo</h4><ul class="list">${cats}</ul>` : ''}
      <p class="meta" style="margin-top:10px">La app apunta sola cada apuesta que propone, con la cuota de ese momento y el stake sobre ${BANK100} € (recomendadas, Kelly fraccionado; de prueba, el mínimo), y la liquida con el resultado. Yield = beneficio ÷ apostado. CLV = cuánto mejor fue la cuota que la de cierre${T.liquidadas ? `; beneficio esperado por el CLV hasta ahora: ${signedEur(T.esperado)}` : ''}.</p></details></div>`;
}
function method() {
  const P = planInfo, L = P.futbol_ligas || {}, minF = P.futbol_min_odds || 2.5;
  const ligas = Object.entries(L).map(([n, x]) => `<li><div>${esc(n)}<p class="meta">CLV con Betfair (2024-26) ${sgnp(x.betfair)} · con Pinnacle (2019-26) ${sgnp(x.pinnacle)}</p></div><div class="r">${chipOf(x.fuerte ? 'recomendada' : 'prueba')}</div></li>`).join('');
  return `<h4>La escala, igual en los dos deportes</h4><ul class="levels">
    <li>${chipOf('recomendada')} Cumple la regla validada de su deporte: a la larga deja beneficio. Entra en el plan con Kelly fraccionado.</li>
    <li>${chipOf('prueba')} La misma lógica donde aún no hay pruebas suficientes: se apuesta el mínimo (${eur(P.min_stake)}) para medirla.</li>
    <li>${chipOf('aceptable')} Precio justo según Betfair (se pierden como mucho ${pctx(-(P.fair_ev ?? -0.02))} por euro), sin ventaja demostrada. No entra en el plan: si apuestas por gusto, es de lo menos malo.</li>
    <li>${chipOf('no_apostar')} ${esc(BOOK)} cobra de más, no hay precio de Betfair o falla un filtro de seguridad.</li></ul>
  <h4>1. La probabilidad</h4><p class="meta">Se toma de Betfair Exchange quitando su margen: allí los apostadores juegan entre ellos y el precio lo mueve el dinero de los profesionales. ${P.peso_modelo ? `El modelo propio pesa un ${pctx(P.peso_modelo)} en la probabilidad (MODEL_WEIGHT), pero para ser recomendada la ventaja tiene que salir solo con Betfair.` : 'El modelo propio no cuenta (peso 0): en el backtest acierta menos que el mercado.'}</p>
  <h4>2. La ventaja</h4><p class="meta">Ventaja (EV) = probabilidad × cuota de ${esc(BOOK)} − 1, más la oferta +20 de ${esc(BOOK)} en el ganador del partido${P.futbol ? ' (en el fútbol, el pago anticipado en el resultado final)' : ''}. Es lo que se gana de media por cada euro apostado. Filtros de seguridad en los dos deportes: Betfair y ${esc(BOOK)} sin margen a menos de <b>${dec(P.max_gap * 100, 0)} puntos</b> (si se separan más, suele ser un error o una noticia) y cuota entre <b>${dec(P.min_odds)} y ${dec(P.max_odds, 0)}</b>.</p>
  <h4>3. Baloncesto (NBA)</h4><ul>
    <li><b>Recomendada</b>: solo el <b>Ganador del partido</b>, con al menos un <b>${pctx(P.min_ev)}</b> de ventaja según Betfair. Es el único mercado donde se ha medido que funciona.</li>
    <li><b>De prueba</b> (como mucho ${P.max_explore || 4} al día): el Ganador con entre un ${pctx(P.explore_min_ev ?? 0.01)} y un ${pctx(P.min_ev)}; la línea principal de hándicap y de puntos con al menos un ${pctx(P.min_ev)}; las líneas alternativas, igual, aunque en ellas Betfair mueve poco dinero.</li>
    <li><b>Lesiones</b>: el parte de ESPN ajusta el modelo y sale en la ficha del partido. Betfair descuenta las noticias en minutos y ${esc(BOOK)} tarda más: de ahí nace la ventaja de la regla, sobre todo en las 2 horas antes del partido. Por eso, apuesta solo si la cuota sigue igual o mejor que la mínima.</li>
    <li><b>Casa, fuera, descanso, viajes, rachas y fichajes</b>: en 3.783 partidos con línea de cierre (2021-23 y 2025-27) ninguno ganó a la línea de forma repetible; juntos explican el 0,45 % de lo que el resultado se aparta del hándicap. Salen en la ficha como contexto, no como señal.</li></ul>
  ${P.futbol ? `<h4>4. Fútbol</h4><ul>
    <li><b>Recomendada</b>: el 1 o el 2 del resultado final con al menos un <b>${pctx(P.min_ev)}</b> según Betfair contando el pago anticipado de ${esc(BOOK)} (si tu equipo se pone dos goles por delante, se cobra aunque luego no gane), con cuota de <b>${dec(minF)}</b> a ${dec(P.max_odds, 0)}, en las ligas donde la regla gana al cierre con claridad.</li>
    <li><b>De prueba</b> (como mucho ${P.max_explore_futbol || 4} al día): lo mismo en la Serie A o con cuota por debajo de ${dec(minF)}.</li>
    <li><b>El empate</b> no tiene oferta y ${esc(BOOK)} le cobra 5–6 puntos de margen: casi siempre «No apostar».</li>
    <li><b>La liga sí importa</b>. CLV al cierre de la regla con la oferta en el backtest:</li></ul>
    <ul class="list">${ligas}</ul>
    <ul><li><b>Casa o fuera, forma, puesto en la tabla y momento de la temporada</b>: en 21.000 partidos de 8 ligas el resultado sale lo que dice la cuota de cierre (±1 punto) y la regla gana igual en todos los grupos. Ya están en el precio: contexto, no filtro.</li>
    <li><b>Lesiones y alineaciones</b>: las alineaciones se conocen 1 hora antes y el mercado reacciona a las bajas. No hay una fuente gratuita y fiable de bajas de fútbol, y las cuotas de fútbol se piden una vez al día: comprueba la cuota antes de apostar y, si ha bajado de la mínima, no apuestes.</li></ul>` : ''}
  <h4>${P.futbol ? 5 : 4}. Otras casas, el dinero y cuántas apuestas</h4><ul>
    <li><b>El dinero en Betfair</b>: el margen de Betfair (suma de 1/cuota − 1) mide lo separados que están los precios de comprar y vender, y sube cuando hay poco dinero. En 4.370 partidos de fútbol, con menos de un ${pctx(P.bf_max_margin ?? 0.04)} Betfair acierta como Pinnacle; con más, acierta mucho menos y la regla casi no gana al cierre (+1,4 %, frente a +3,4–4,3 %). Con ese margen la apuesta no es recomendada: en el fútbol queda de prueba; en la NBA, por analogía, «No apostar», también en las de prueba. La ficha enseña el margen y cuánto dinero hay a la mejor cuota.</li>
    <li><b>Otras casas</b>: en el fútbol, cuando Pinnacle también ve ventaja, la regla gana +5,0 % al cierre; cuando no la ve, +1–2 %. Si ${esc(BOOK)} paga lo que más paga el mercado, +5,2 %, frente a +3,4 % cuando otra casa paga más. Que ${esc(BOOK)} pague mucho más que la media no es mala señal: el CLV sube con la diferencia. En la NBA, con 3 semanas de historial (126 partidos), Pinnacle y Betfair también aciertan algo más que ${esc(BOOK)}, aunque aún sin diferencia clara, y cuando ${esc(BOOK)} paga un 3 % más que Pinnacle sin margen su cuota suele bajar antes del partido (CLV +6 %; 37 apuestas de 17 partidos). No tenemos esas cuotas en directo (cada casa gasta peticiones del plan gratuito): míralo en un comparador antes de apostar.</li>
    <li><b>El porcentaje de apuestas del público</b> no sirve: las casas no equilibran sus libros, sino que ajustan el precio a los sesgos de los apostadores (Levitt, 2004), y en la NBA ir contra el público no gana más de lo normal (Paul y Weinbach, 2008).</li>
    <li><b>Cuántas apuestas hacen falta</b>: lo que dice pronto si una regla funciona es el CLV (ganar a la cuota de cierre); con 50–100 apuestas ya orienta. El beneficio necesita cientos o miles: con 30 apuestas lo decide casi todo la suerte.</li></ul>
  <h4>${P.futbol ? 6 : 5}. Qué funciona</h4>${signalTable()}
  <h4>${P.futbol ? 7 : 6}. El stake</h4><p class="meta">Kelly fraccionado (${dec(P.kelly, 2)}): la parte de la banca que la hace crecer más rápido, reducida para aguantar los errores de la probabilidad. La página lo da en % de la banca y en euros con una banca de ${BANK100}\u00a0€. Mínimo ${eur(P.min_stake)}; si el Kelly fraccionado no llega pero el completo sí, se apuesta el mínimo. Las de prueba, siempre el mínimo.</p>
  <h4>${P.futbol ? 8 : 7}. La evidencia</h4><ul>
    <li>En 5.478 partidos de fútbol europeo, Betfair predijo mejor que ocho casas tradicionales, y apostar en la casa cuando pagaba más que Betfair dio rentabilidad por encima de la media, a veces positiva (Franck, Verbeek y Nüesch, 2010, <i>International Journal of Forecasting</i>).</li>
    <li>Nuestro backtest de la NBA (nov–dic 2026, Ganador del partido): la regla batió a la cuota de cierre un +8,9 % de media en 19 apuestas (intervalo del 95 %: +3,7 % a +15,1 %). Poca muestra: el registro de señales la sigue midiendo.</li>
    ${P.futbol ? '<li>Nuestro backtest del fútbol: sin la oferta, la regla no gana al cierre; con el pago anticipado, sí, en las 8 ligas: +3,9 % de media en 700 apuestas con Betfair (2024-26) y +4,0 % en 3.696 con Pinnacle (2019-26). Toda la ventaja es la oferta: si bet365 la quita, no hay apuesta.</li>' : ''}
    <li>Las ineficiencias de las casas en fútbol aparecen en temporadas sueltas, pero no se repiten de forma sistemática por liga (Winkelmann et al., 2024, <i>Journal of Sports Economics</i>). Por eso cada regla se mide por temporada y con dos referencias antes de recomendarla.</li></ul>
  <h4>${P.futbol ? 9 : 8}. Los riesgos</h4><ul>
    <li>Ganar a la larga no es ganar cada día: con cuotas de 2 a 3 se pierde la mitad de las veces o más.</li>
    <li>Las cuotas cambian. Si ${esc(BOOK)} ya no paga la mínima, no apuestes; si paga bastante más que en el informe, desconfía: suele ser una noticia que Betfair ya ha descontado.</li>
    <li>Las casas limitan las cuentas que ganan de forma sistemática (Kaunitz, Zhong y Kreiner, 2017).</li></ul>`;
}// «Qué funciona»: CLV de cada tipo de señal en el registro diario (signals.summary)
const SIGNAL_STATE = {funciona: ['funciona', 'pos'], no_funciona: ['no funciona', 'neg'], midiendo: ['midiendo', '']};
function signalTable() {
  const S = signals || {}, rs = S.tipos || [];
  const about = `Cada señal es una cuota de ${esc(BOOK)} con ventaja según Betfair (Ganador, hándicap y puntos de la NBA${planInfo.futbol ? ' y resultado final del fútbol' : ''}), apuntada antes del partido, se apueste o no. Cuando el partido cierra se mide su CLV: esa cuota frente a la probabilidad de cierre sin margen de ${esc(BOOK)}.`;
  if (!rs.length) return `<p class="meta">${S.total ? `${S.total} señales apuntadas; aún ningún partido con cuota de cierre para medirlas.` : 'El registro de señales empieza con el próximo informe.'} ${about}</p>`;
  const li = t => {
    const [st, c] = SIGNAL_STATE[t.estado] || SIGNAL_STATE.midiendo;
    const ci = t.ic ? ` · intervalo ${sgnp(t.ic[0], 1)} a ${sgnp(t.ic[1], 1)}` : '';
    return `<li><div>${esc(t.nombre)}<p class="meta">${esc(upper(t.rango))}${t.nota ? ` · ${esc(t.nota)}` : ''}<br>${t.n} partido${t.n === 1 ? '' : 's'}${ci}</p></div>
      <div class="r"><b class="${tone(t.clv)}">${sgnp(t.clv, 1)}</b><p class="meta ${c}">${st}</p></div></li>`;
  };
  const since = S.desde ? `Desde el ${esc(new Date(S.desde).toLocaleDateString('es-ES', {day: 'numeric', month: 'long'}))}` : 'Hasta ahora';
  return `<p class="meta">CLV medio de cada tipo de señal (a la derecha) y si ya se puede decir que funciona.</p><ul class="list">${rs.map(li).join('')}</ul>
    <p class="meta" style="margin-top:8px">${since}: ${S.total || 0} señales${S.pendientes ? `, ${S.pendientes} esperando al cierre` : ''}. ${about} Cada partido y mercado cuenta una vez (sus líneas se mueven juntas). «Funciona» pide ${planInfo.graduar_n || 50} partidos o más y todo el intervalo del 95 % por encima de 0; entonces ese tipo se puede pasar a recomendada.</p>`;
}
function render() {
  const keep = openState(), live = rows.filter(r => !started(r));
  if (!(live.some(isFut) && live.some(r => !isFut(r)))) view.deporte = 'todo';
  $('when').textContent = `Actualizado ${UPDATED} · próxima revisión ${nextRun()}`;
  const age = planInfo.generado ? (Date.now() - Date.parse(planInfo.generado)) / 36e5 : 0;
  $('notice').innerHTML = age > STALE_H && live.length ? `<p class="warn">${ICON.aviso}<span>Las cuotas son de hace ${Math.floor(age)} h y pueden haber cambiado: antes de apostar, comprueba en ${esc(BOOK)} que siguen en la mínima o más.${planInfo.actualizar ? ` <a href="${esc(planInfo.actualizar)}" target="_blank" rel="noopener">Actualizar ahora</a>` : ''}</span></p>` : '';
  $('filters').innerHTML = filterBar(live);
  $('list').innerHTML = listView(live);
  $('appbank').innerHTML = appBank();
  if (!$('methodBody').innerHTML) $('methodBody').innerHTML = method();
  reopen(keep);
}
document.addEventListener('click', e => {
  const t = e.target.closest('[data-tipo]');
  if (t) { setView({tipo: t.dataset.tipo}); return; }
  const d = e.target.closest('[data-deporte]');
  if (d) setView({deporte: d.dataset.deporte});
});
addEventListener('hashchange', () => { view = readHash(); render(); });
document.addEventListener('visibilitychange', () => { if (!document.hidden) render(); });
render();
</script>
</body></html>
"""


_PAGE_COLS = ["id", "inicio", "inicio_utc", "partido", "mercado", "seleccion", "cuota", "cuota_otra", "cuota_ref",
              "cuota_ref_otra", "p", "p_modelo", "p_ref", "p_casa", "p_push", "p_extra", "EV", "ev_mercado",
              "ev_modelo", "veredicto", "categoria", "en_plan", "stake_plan", "en_explorar", "explorar_tipo",
              "linea_principal", "fuente", "casa_ref", "ref_fiable", "aviso", "contexto", "link", "nota", "score",
              "liquidacion", "fixture_id", "market_id", "outcome_id", "game_id", "deporte", "liga", "suma_ref",
              "suma_casa", "cuotas_de", "nivel", "nivel_motivo", "forma_local", "forma_visitante", "bf_dinero",
              "bf_venta", "bf_dinero_venta"]

# Lo que enseña la página: todas las cuotas que importan de cada partido, cada una con su veredicto. Del Ganador y de
# la línea principal de hándicap y de puntos, los dos lados; de las líneas alternativas y los demás mercados de
# partido completo, solo donde alguien ve valor (una por lado: «Over 220.5» y «Over 222.5» son la misma idea).
# Los cuartos y mitades no salen: su modelo es más flojo y ninguna de sus cuotas puede ser recomendada.
MAX_EXTRA_PER_GAME = 4
MODEL_MAX_GAP = 0.15  # «solo modelo» a más de 15 puntos del mercado: casi seguro le falta información
_VORDER = {v: i for i, v in enumerate(VERDICTS)}
# Veredicto -> categoría de la cuota (recomendada, de prueba, con algo de valor sin validar, solo del modelo, sin valor)
_CATEGORY = {"ganadora": "recomendada", "explorar": "explorar", "sin_validar": "mercado", "descartada": "mercado",
             "poca_ventaja": "mercado", "solo_modelo": "modelo", "sin_valor": "sin_valor"}


def candidates(df: pd.DataFrame, min_odds: float = 1.30, max_odds: float = 5.0) -> pd.DataFrame:
    """Cuotas que enseña la página con su veredicto (`selection.verdict`; «sin_valor» si no viene):
    - el Ganador del partido y la línea principal de hándicap y de puntos de cada partido, los dos lados;
    - las recomendadas, las del plan y las apuestas de prueba del día (`en_explorar`), siempre;
    - hasta MAX_EXTRA_PER_GAME más por partido (líneas alternativas, puntos de un equipo, props) donde alguien ve
      valor, una por lado, con la cuota entre `min_odds` y `max_odds`.
    `ev_mercado` y `ev_modelo` son el EV con cada probabilidad (incluida la oferta +20 si aplica) y `categoria` agrupa
    los veredictos para el registro de apuestas (recomendada = ganadora, explorar = prueba)."""
    types = {"categoria": object, "veredicto": object, "ev_mercado": float, "ev_modelo": float, "en_plan": bool,
             "en_explorar": bool}
    if df.empty:
        return df.assign(**{c: pd.Series(dtype=t) for c, t in types.items() if c not in df})
    d = df.copy()
    push = d["p_push"].fillna(0.0) if "p_push" in d else 0.0
    extra = d["p_extra"].fillna(0.0) if "p_extra" in d else 0.0
    if "ev_mercado" not in d:
        priced = d["fuente"].isin(["modelo+ref", "modelo+casa", "ref"])
        d["ev_mercado"] = (d["p_ref"] * (1 - push) + extra) * d["cuota"] + push - 1
        d.loc[~priced, "ev_mercado"] = float("nan")
    d["ev_modelo"] = (d["p_modelo"] + extra) * d["cuota"] + push - 1
    d["veredicto"] = d["veredicto"].fillna("sin_valor") if "veredicto" in d else "sin_valor"
    for col in ("en_plan", "en_explorar"):
        d[col] = d[col].fillna(False).astype(bool) if col in d else False
    info = d["liquidacion"].map(lambda s: json.loads(s) if isinstance(s, str) and s else {})
    whole = info.map(lambda i: i.get("period", "game") == "game" or str(i.get("kind", "")).startswith("player"))
    main = main_lines(d)
    d["linea_principal"] = main
    keep = d["veredicto"].eq("ganadora") | d["en_plan"] | d["en_explorar"]
    near = d["veredicto"].ne("solo_modelo") | ((d["p_modelo"] - d["p_ref"]).abs() <= MODEL_MAX_GAP)
    pool = d[~main & ~keep & whole & near & d["cuota"].between(min_odds, max_odds)
             & d["veredicto"].isin(["explorar", "sin_validar", "descartada", "poca_ventaja", "solo_modelo"])].copy()
    pool["_v"] = pool["veredicto"].map(_VORDER)
    pool["_ev"] = pool["ev_mercado"].where(pool["veredicto"] != "solo_modelo", pool["ev_modelo"])
    pool["_lado"] = pool["seleccion"].str.replace(r"[-+]?\d+(\.\d+)?", "", regex=True).str.strip()
    pool = pool.sort_values(["_v", "_ev"], ascending=[True, False]).drop_duplicates(["partido", "mercado", "_lado"])
    pool = pool.groupby("partido", sort=False).head(MAX_EXTRA_PER_GAME)
    out = d[main | keep | d.index.isin(pool.index)].copy()
    out["categoria"] = out["veredicto"].map(_CATEGORY).fillna("sin_valor")
    order = [c for c in ("inicio_utc", "partido") if c in out]
    return out.sort_values(order, kind="stable") if order else out


def _json(obj) -> str:
    """JSON seguro dentro de <script>."""
    return json.dumps(obj, ensure_ascii=False, default=float).replace("</", "<\\/")


def _page(template: str, title: str) -> str:
    return (template.replace("{title}", title).replace("{css}", _CSS)
            .replace("__UI__", _UI_JS.replace("__ICONS__", _json(_ICONS))))


def write_html(df: pd.DataFrame, path: Path, meta: str, book: str, cards: list[dict], state: dict,
               signals: dict | None = None) -> Path:
    """Página «Hoy»: las cuotas de `candidates` con su veredicto, filtradas por tipo (recomendadas, de prueba,
    aceptables, todas) y deporte, con su análisis y la ficha del partido (`cards`). `state` lleva las reglas (Kelly,
    mínimos, hora de generación y de las próximas ejecuciones); lo que propone la app lo marcan `en_plan` y
    `en_explorar`, y el stake sale en % de la banca y en euros con 100 €. `signals` es el resumen del registro de
    señales (`signals.summary`): la tabla «Qué funciona» y «Cómo va la app». `meta` empieza por la fecha y hora del
    informe."""
    web = candidates(df, max_odds=state.get("max_odds", 5.0)).reindex(columns=_PAGE_COLS)
    data = web.to_json(orient="records", force_ascii=False).replace("</", "<\\/")
    stamp = meta.split("|")[0].strip()
    html = (_page(_TEMPLATE, "Hoy · Valor NBA")
            .replace("__UPDATED__", _escape(stamp[:5] + stamp[10:] if len(stamp) >= 16 else stamp))
            .replace("__BOOK__", _escape(book.split(".")[0]))
            .replace("__CARDS__", _json(cards))
            .replace("__PLAN__", _json(state))
            .replace("__SIGNALS__", _json(signals or {}))
            .replace("__DATA__", data))
    path.write_text(html, encoding="utf-8")
    return path


def write_signals(path: Path, signals: dict) -> Path:
    """Pone en la página «Hoy» ya escrita otro resumen del registro de señales: la ejecución diaria lo hace después de
    apuntar las de este informe, para que la tabla «Qué funciona» y «Cómo va la app» salgan con ellas."""
    html = path.read_text(encoding="utf-8")
    tag = '<script id="signals" type="application/json">'
    i = html.index(tag) + len(tag)
    j = html.index("</script>", i)  # _json escribe «<\/»: el JSON no puede cerrar el script
    path.write_text(html[:i] + _json(signals) + html[j:], encoding="utf-8")
    return path


def _escape(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;").replace("'", "&#39;")


# «Mis apuestas» ya no existe: la dirección antigua lleva a «Hoy»
_REDIRECT = """<!doctype html>
<html lang="es"><head><meta charset="utf-8"><meta http-equiv="refresh" content="0; url=index.html">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Valor NBA</title></head>
<body style="margin:0;padding:24px;background:#0B0E13;color:#ECEFF4;font:15px/1.5 system-ui,sans-serif">
<p>Las apuestas del día están en <a href="index.html" style="color:inherit">Hoy</a>.</p>
<script>location.replace('index.html')</script></body></html>
"""

_MANIFEST = {
    "name": "Valor NBA", "short_name": "Valor NBA", "lang": "es",
    "description": "Apuestas de valor de la NBA y del fútbol: bet365 frente a Betfair.",
    "start_url": "./index.html", "scope": "./", "display": "standalone",
    "background_color": "#0B0E13", "theme_color": "#0B0E13",
    "icons": [
        {"src": "icons/icon-192.png", "sizes": "192x192", "type": "image/png"},
        {"src": "icons/icon-512.png", "sizes": "512x512", "type": "image/png"},
        {"src": "icons/maskable-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
    ],
}

# Primero la red (las cuotas cambian cada hora); la caché solo sirve sin conexión.
_SERVICE_WORKER = """const CACHE = 'valor-nba-v2';
const SHELL = ['./', 'index.html', 'manifest.webmanifest', 'icons/icon-192.png'];
self.addEventListener('install', e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(SHELL)).then(() => self.skipWaiting()));
});
self.addEventListener('activate', e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== CACHE).map(k => caches.delete(k))))
    .then(() => self.clients.claim()));
});
self.addEventListener('fetch', e => {
  const req = e.request;
  if (req.method !== 'GET' || new URL(req.url).origin !== location.origin) return;
  e.respondWith(fetch(req).then(res => {
    if (res.ok) { const copy = res.clone(); caches.open(CACHE).then(c => c.put(req, copy)); }
    return res;
  }).catch(() => caches.match(req, {ignoreSearch: true})));
});
"""


def write_app_files(site: Path) -> None:
    """Manifiesto, service worker (la web se instala en el móvil como una app; los iconos están en docs/icons) y
    apuestas.html, que lleva a «Hoy» a quien tenga guardada la dirección de «Mis apuestas»."""
    (site / "manifest.webmanifest").write_text(json.dumps(_MANIFEST, ensure_ascii=False, indent=1), encoding="utf-8")
    (site / "sw.js").write_text(_SERVICE_WORKER, encoding="utf-8")
    (site / "apuestas.html").write_text(_REDIRECT, encoding="utf-8")
