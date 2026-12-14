"""Página HTML estática (GitHub Pages): «Qué apostar», las apuestas que propone la app, por días.

Lo más sencillo, para crecer desde ahí: cada recomendada o apuesta de prueba dicha en palabras (qué se apuesta y qué
tiene que pasar para cobrar), con su cuota, la cuota mínima, el importe con la banca de referencia (signals.BANK) y el
enlace a bet365, agrupadas por día y hora de los partidos que caben en el alcance del informe. Para el móvil y de noche
(cuando se apuesta): oscuro y una columna. Lleva los datos del informe (todas las cuotas analizadas con su veredicto,
las fichas de los partidos, las reglas y el resumen del registro de señales) aunque solo enseñe las apuestas. El botón
«Actualizar» lanza la actualización en GitHub Actions con un token que el usuario guarda solo en su navegador; nada
más se guarda del usuario."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from .selection import VERDICTS, main_lines

_CSS = """
:root{color-scheme:dark;--bg:#0B0E13;--card:#141922;--raised:#1D232E;--line:#262D39;--text:#ECEFF4;--muted:#95A1B3;
  --dim:#6F7B8D;--good:#3FD98A;--good-soft:rgba(63,217,138,.13);--blue:#74B8FF;--blue-soft:rgba(116,184,255,.13);
  --warn:#F2B84B;--focus:#93C5FD}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--text);font:15px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;
  font-variant-numeric:tabular-nums;-webkit-tap-highlight-color:transparent;padding-bottom:env(safe-area-inset-bottom)}
body::before{content:"";position:fixed;left:0;right:0;top:0;height:env(safe-area-inset-top);background:var(--bg);z-index:9}
::selection{background:rgba(63,217,138,.3)}
main{max-width:600px;margin:0 auto;padding:calc(22px + env(safe-area-inset-top)) 16px 40px}
h1{font-size:30px;line-height:1.1;margin:0;font-weight:700;letter-spacing:-.02em}
h3{font-size:17px;margin:0 0 6px}
p{margin:0}
a{color:inherit}
.sub,.meta{color:var(--muted);font-size:13px}
.sub{margin-top:6px}
svg{width:18px;height:18px;fill:none;stroke:currentColor;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round;flex:none}
.warn{display:flex;gap:8px;align-items:flex-start;color:var(--warn);font-size:13px;margin-top:14px}
.warn a{color:var(--text);font-weight:600}
/* cada día: «Hoy», «Mañana» o el día de la semana; debajo, la fecha, cuántas apuestas y cuánto dinero */
.day-h{margin:30px 0 0}
.day-h h2{font-size:21px;font-weight:700;margin:0;letter-spacing:-.01em}
.day-h p{font-size:13px;color:var(--muted);margin-top:2px}
/* una apuesta */
.bet{background:var(--card);border:1px solid var(--line);border-radius:18px;padding:16px;margin-top:12px}
.bet.win{border-color:rgba(63,217,138,.5)}
.bet.test{border-color:rgba(116,184,255,.45)}
.bet-h{display:flex;justify-content:space-between;align-items:center;gap:8px;font-size:13px;color:var(--muted)}
.bet-main{display:flex;justify-content:space-between;align-items:flex-end;gap:16px;margin-top:10px}
.sel{font-size:21px;font-weight:700;line-height:1.2;letter-spacing:-.01em}
.mkt{font-size:13px;color:var(--muted);margin-top:3px}
.how{font-size:14px;margin-top:10px}
.odds{font-size:28px;line-height:1;font-weight:700;letter-spacing:-.02em;flex:none}
.bet-f{display:flex;justify-content:space-between;align-items:center;gap:12px;margin-top:14px;padding-top:12px;
  border-top:1px solid var(--line)}
.stake{font-size:16px}
.cond{margin-top:2px}
.bet .warn{margin-top:10px}
.stake b{font-weight:700}
.open{display:inline-flex;align-items:center;gap:6px;min-height:44px;font-size:14px;font-weight:600;text-decoration:none;
  white-space:nowrap;flex:none}
.open svg{width:16px;height:16px}
.chip{display:inline-flex;align-items:center;gap:4px;font-size:12px;font-weight:600;line-height:1;padding:5px 9px;
  border-radius:999px;white-space:nowrap}
.chip svg{width:13px;height:13px;stroke-width:2.6}
.chip.win{background:var(--good-soft);color:var(--good)}
.chip.test{background:var(--blue-soft);color:var(--blue)}
.empty{border:1px dashed var(--line);border-radius:18px;padding:22px 18px;margin-top:24px;text-align:center}
/* «Actualizar»: botón de la cabecera, estado (role=status) y el formulario del token */
.top{display:flex;justify-content:space-between;align-items:center;gap:12px}
.upd{display:inline-flex;align-items:center;gap:6px;min-height:44px;padding:0 16px;border:1px solid var(--line);
  border-radius:999px;background:var(--raised);color:var(--text);font:600 14px/1 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;
  cursor:pointer;flex:none}
.upd svg{width:16px;height:16px}
.upd:disabled,.link:disabled{cursor:default;color:var(--muted)}
.upd[aria-busy="true"] svg{animation:spin 1.2s linear infinite}
@keyframes spin{to{transform:rotate(360deg)}}
@media (prefers-reduced-motion:reduce){.upd[aria-busy="true"] svg{animation:none}}
.status{font-size:13px;margin-top:10px}
.status:empty{display:none}
.status a{font-weight:600}
.link{display:block;min-height:44px;padding:0;border:0;background:none;color:var(--text);font:inherit;font-weight:600;
  text-decoration:underline;text-align:left;cursor:pointer}
.form{background:var(--card);border:1px solid var(--line);border-radius:18px;padding:16px;margin-top:14px}
.form label{display:block;font-weight:600;font-size:14px}
.form input{display:block;width:100%;min-height:44px;margin-top:8px;padding:0 12px;border:1px solid var(--line);
  border-radius:12px;background:var(--bg);color:var(--text);font:16px/1.2 ui-monospace,SFMono-Regular,Menlo,monospace}
.form .meta{margin-top:8px}
.form .meta a{font-weight:600}
.form .row{display:flex;gap:10px;margin-top:14px}
.form .btn{margin-top:0}
.empty .meta+.meta{margin-top:6px}
.btn{display:flex;align-items:center;justify-content:center;width:100%;min-height:46px;border:1px solid var(--line);border-radius:12px;
  background:var(--raised);color:var(--text);font:600 15px/1 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;cursor:pointer;margin-top:20px}
.btn.primary{background:var(--good);border-color:transparent;color:#06140C}
.foot{color:var(--dim);font-size:12px;margin-top:24px}
:focus-visible{outline:2px solid var(--focus);outline-offset:2px;border-radius:8px}
@media (min-width:700px){main{padding-top:48px}}
"""

# Iconos dibujados con el mismo trazo (24×24, línea 1.8)
_ICONS = {
    "ok": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4.5 12.5l5 5 10-11"/></svg>',
    "aviso": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 4l9 16H3z"/><path d="M12 10v4M12 17h.01"/></svg>',
    "fuera": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/></svg>',
    "actualizar": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20 12a8 8 0 1 1-2.34-5.66"/><path d="M20 4v5h-5"/></svg>',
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
const eur = x => dec(x) + '\u00a0€';  // con espacio que no se parte: el € no se queda solo en otra línea
const round2 = x => Math.round(x * 100) / 100;
const when = iso => {
  if (!iso) return '';
  const d = new Date(iso), far = Math.abs(d - Date.now()) > 6 * 864e5;
  return d.toLocaleString('es-ES', {weekday: 'short', day: 'numeric', ...(far ? {month: 'short'} : {}), hour: '2-digit', minute: '2-digit'});
};
// Kelly completo con push (stake devuelto), como probability.kelly
function kellyFrac(pWin, pPush, price) {
  const b = price - 1, pLose = 1 - pWin - pPush;
  if (b <= 0 || pWin + pLose <= 0) return 0;
  return Math.max(0, (pWin * b - pLose) / (b * (pWin + pLose)));
}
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
<header><div class="top"><h1>Qué apostar</h1><button type="button" class="upd" id="upd">Actualizar</button></div>
<p class="sub" id="when"></p><p class="sub" id="reach"></p>
<div id="updform"></div><p class="status" id="updstatus" role="status"></p></header>
<div id="notice"></div>
<section id="list"></section>
<p class="foot" id="rules"></p>
<div class="foot" id="tokenfoot"></div>
<div id="install"></div>
</main>
<script id="data" type="application/json">__DATA__</script>
<script id="planinfo" type="application/json">__PLAN__</script>
<script id="signals" type="application/json">__SIGNALS__</script>
<script>__UI__</script>
<script>
const rows = JSON.parse($('data').textContent);
const planInfo = JSON.parse($('planinfo').textContent);
const UPDATED = __UPDATED__, BOOK = __BOOK__;
const STALE_H = 3;  // horas a partir de las que las cuotas del informe se consideran viejas
const BANK = planInfo.banca;  // banca de referencia de los importes, en euros (signals.BANK)

const started = r => Date.parse(r.inicio_utc) <= Date.now();
const isFut = r => r.deporte === 'futbol';
// Lo que propone la app: el plan del día (recomendadas) y las apuestas de prueba
const proposed = r => r.en_plan || r.en_explorar;
const byStart = (a, b) => Date.parse(a.inicio_utc) - Date.parse(b.inicio_utc) || (b.en_plan ? 1 : 0) - (a.en_plan ? 1 : 0);
const pPaid = r => r.p + (r.p_extra || 0);
// EV mínimo de cada apuesta: el de las recomendadas; las pruebas del Ganador, desde explore_min_ev
const minEvOf = r => r.veredicto === 'explorar' && r.explorar_tipo === 'ganador' ? (planInfo.explore_min_ev ?? planInfo.min_ev) : planInfo.min_ev;
// Cuota mínima: la que aún deja ese EV mínimo, nunca por debajo de la mínima de las reglas (y en las recomendadas del
// fútbol, de la de selection.football_rule: por debajo solo serían de prueba)
const minOdds = r => Math.max(Math.ceil((1 + minEvOf(r) - (r.p_push || 0)) / pPaid(r) * 100) / 100, planInfo.min_odds,
  r.en_plan && isFut(r) ? planInfo.futbol_min_odds : 0);
// Importe con una banca de BANK: Kelly fraccionado en las recomendadas y, si no llega al mínimo de la casa, el mínimo
// (signals no apunta la apuesta si ni el Kelly completo llega, como selection.stake_to_bet; con EV ≥ min_ev y cuota ≤
// max_odds no ocurre); el mínimo en las de prueba
const stake = r => r.en_plan
  ? Math.max(planInfo.min_stake, round2(planInfo.kelly * kellyFrac(pPaid(r), r.p_push || 0, r.cuota) * BANK)) : planInfo.min_stake;
const cap = s => s.charAt(0).toUpperCase() + s.slice(1);
const clock = iso => new Date(iso).toLocaleTimeString('es-ES', {hour: '2-digit', minute: '2-digit'});
// Cuánto falta, si es menos de un día: «en 40 min», «en 5 h»
function soon(iso) {
  const h = (Date.parse(iso) - Date.now()) / 36e5;
  return h >= 24 ? '' : h < 1 ? `en ${Math.max(1, Math.round(h * 60))} min` : `en ${Math.round(h)} h`;
}
const head = r => [clock(r.inicio_utc), r.liga || (isFut(r) ? 'Fútbol' : 'NBA'), soon(r.inicio_utc)].filter(Boolean).join(' · ');
// «hoy», «mañana» o nada, en tu hora
function relDay(d) {
  const today = new Date(), next = new Date();
  next.setDate(next.getDate() + 1);
  return d.toDateString() === today.toDateString() ? 'hoy' : d.toDateString() === next.toDateString() ? 'mañana' : '';
}
// El día de cada partido: [«Hoy», «domingo, 13 de diciembre»], [«Mañana», …] o [«Martes», «15 de diciembre»]
function dayName(iso) {
  const d = new Date(iso), rel = relDay(d), long = {weekday: 'long', day: 'numeric', month: 'long'};
  return rel ? [cap(rel), d.toLocaleDateString('es-ES', long)]
    : [cap(d.toLocaleDateString('es-ES', {weekday: 'long'})), d.toLocaleDateString('es-ES', {day: 'numeric', month: 'long'})];
}
// Hasta dónde mira este informe: los partidos que empiezan antes de planInfo.hasta_utc (la ejecución + HOURS_AHEAD)
function reach() {
  if (!planInfo.hasta_utc) return '';
  const d = new Date(planInfo.hasta_utc);
  return `Alcance: partidos hasta ${relDay(d) || `el ${d.toLocaleDateString('es-ES', {weekday: 'long'})} ${d.getDate()}`} a las ${clock(d)}.`;
}
const infoOf = r => { try { return (typeof r.liquidacion === 'string' ? JSON.parse(r.liquidacion) : r.liquidacion) || {}; } catch { return {}; } };
const num = x => dec(x, Number.isInteger(x) ? 0 : 1);
const signed = x => (x > 0 ? '+' : x < 0 ? '−' : '') + num(Math.abs(x));
// El equipo de la selección, sin la línea del hándicap ni el «Over/Under» de sus puntos
function teamOf(r, i) {
  const s = String(r.seleccion || '');
  return i.kind === 'spread' ? s.replace(/\s+[-+]?\d+(\.\d+)?$/, '') : i.kind === 'team_total' ? s.replace(/\s+(Over|Under)\b.*$/, '') : s;
}
// La apuesta en palabras: «Gana X», «Empate», «X −9,5», «Más de 215,5 puntos», «X: más de 116,5 puntos»
function betTitle(r) {
  const i = infoOf(r), t = teamOf(r, i), more = i.outcome === 'Over';
  switch (i.kind) {
    case '1x2': return i.outcome === 'X' ? 'Empate' : `Gana ${t}`;
    case 'moneyline': return `Gana ${t}`;
    case 'spread': return `${t} ${signed(i.line)}`;
    case 'total': return `${more ? 'Más' : 'Menos'} de ${num(i.line)} puntos`;
    case 'team_total': return `${t}: ${more ? 'más' : 'menos'} de ${num(i.line)} puntos`;
    default: return selLabel(r.seleccion);
  }
}
// Qué tiene que pasar para cobrar, con las reglas de bets.grade: prórroga, devolución en las líneas enteras y ofertas.
// Solo del partido completo (lo único que propone la app); de otra cosa, nada antes que una frase equivocada.
function howToWin(r) {
  const i = infoOf(r), t = teamOf(r, i), L = Math.abs(+i.line || 0), whole = Number.isInteger(L), n = x => dec(x, 0);
  if ((i.period || 'game') !== 'game') return '';
  const ot = i.ot ? ', prórroga incluida' : ', sin contar la prórroga', tie = i.ot ? '' : '; si empatan, se devuelve';
  const more = i.outcome === 'Over', lose = k => k >= 1 ? ` o pierde por ${n(k)} o menos` : i.ot ? '' : ' o empata';
  switch (i.kind) {
    case '1x2':
      return i.outcome === 'X' ? 'Ganas si el partido acaba en empate.'
        : `Ganas si gana ${t}${i.early2 ? ' o, con el pago anticipado, si llega a ir 2 goles por delante' : ''}.`;
    case 'moneyline':
      return `Ganas si gana ${t}${ot}${i.early20 ? ', o si llega a ir 20 puntos por delante (oferta +20)' : ''}${tie}.`;
    case 'spread':
      if (i.line < 0) return whole ? `Ganas si ${t} gana por ${n(L + 1)} o más${ot}; si gana por ${n(L)}, se devuelve.`
        : `Ganas si ${t} gana por ${n(Math.ceil(L))} o más${ot}.`;
      if (i.line > 0) return whole ? `Ganas si ${t} gana${lose(L - 1)}${ot}; si pierde por ${n(L)}, se devuelve.`
        : `Ganas si ${t} gana${lose(Math.floor(L))}${ot}.`;
      return `Ganas si ${t} gana${ot}${tie}.`;
    case 'total': case 'team_total': {
      const who = i.kind === 'total' ? 'entre los dos equipos anotan' : `${t} anota`;
      return whole ? `Ganas si ${who} ${n(more ? L + 1 : L - 1)} puntos o ${more ? 'más' : 'menos'}${ot}; con ${n(L)}, se devuelve.`
        : `Ganas si ${who} ${n(more ? Math.ceil(L) : Math.floor(L))} puntos o ${more ? 'más' : 'menos'}${ot}.`;
    }
    default: return '';
  }
}
// Cuándo se vuelven a mirar las cuotas: entre planInfo.consulta_antes_h horas antes de cada partido
const refresh = () => `entre ${planInfo.consulta_antes_h[0]} y ${planInfo.consulta_antes_h[1]} h antes de cada partido`;
// Las cuotas del fútbol se piden una vez al día (cuotas_de) y pueden ser mucho más viejas que la página: cada apuesta
// avisa con la hora de las suyas. Las de la NBA son las de la página, y de esas avisa el aviso general.
function oldOdds(r) {
  const h = r.cuotas_de ? (Date.now() - Date.parse(r.cuotas_de)) / 36e5 : 0;
  return h > STALE_H ? `<p class="warn">${ICON.aviso}<span>Cuota vista hace ${Math.floor(h)} h (${esc(when(r.cuotas_de))}): puede haber cambiado.</span></p>` : '';
}
function card(r) {
  const win = Boolean(r.en_plan), how = howToWin(r);
  const cond = `Solo si ${BOOK} paga ${dec(minOdds(r))} o más${isFut(r) && r.p_extra ? ' y el partido muestra «Pago anticipado»' : ''}.`;
  const link = r.link ? `<a class="open" href="${esc(r.link)}" target="_blank" rel="noopener">Abrir ${esc(BOOK)}${ICON.fuera}</a>` : '';
  return `<article class="bet ${win ? 'win' : 'test'}">
    <div class="bet-h"><span>${esc(head(r))}</span><span class="chip ${win ? 'win' : 'test'}">${win ? ICON.ok + 'Recomendada' : 'De prueba'}</span></div>
    <div class="bet-main"><div><p class="sel">${esc(betTitle(r))}</p><p class="mkt">${esc(r.partido)} · ${esc(mktLabel(r.mercado))}</p></div>
      <b class="odds">${dec(r.cuota)}</b></div>
    ${how ? `<p class="how">${esc(how)}</p>` : ''}${oldOdds(r)}
    <div class="bet-f"><p class="stake">Apuesta <b>${eur(stake(r))}</b></p>${link}</div>
    <p class="meta cond">${esc(cond)}</p>
  </article>`;
}
// Las apuestas de un día: el día, la fecha, cuántas son y cuánto suman con la banca de BANK
function daySection(rs) {
  const [day, date] = dayName(rs[0].inicio_utc), total = rs.reduce((a, r) => a + stake(r), 0);
  return `<section class="day"><div class="day-h"><h2>${esc(day)}</h2><p>${esc(date)} · ${rs.length} ${rs.length === 1 ? 'apuesta' : 'apuestas'} · ${eur(total)}</p></div>
    ${rs.map(card).join('')}</section>`;
}
// Solo se reescribe lo que cambia: al volver a la pestaña no se pierde el foco ni se relee la lista entera
const shown = {};
function put(id, html) { if (shown[id] !== html) $(id).innerHTML = shown[id] = html; }
function render() {
  $('when').textContent = `Actualizado ${UPDATED} · las cuotas se miran ${refresh()}`;
  $('reach').textContent = reach();
  const mine = rows.filter(proposed), live = mine.filter(r => !started(r)).sort(byStart), gone = mine.length - live.length;
  const days = new Map();
  for (const r of live) { const k = new Date(r.inicio_utc).toDateString(); if (!days.has(k)) days.set(k, []); days.get(k).push(r); }
  const age = planInfo.generado ? (Date.now() - Date.parse(planInfo.generado)) / 36e5 : 0, stale = age > STALE_H;
  put('notice', stale ? `<p class="warn">${ICON.aviso}<span>Las cuotas son de hace ${Math.floor(age)} h y pueden haber cambiado${live.length ? `: antes de apostar, comprueba en ${esc(BOOK)} que siguen en la mínima o más` : ''}.
    <button type="button" class="link" data-upd${job() ? ' disabled' : ''}>Actualizar ahora</button></span></p>` : '');
  const html = live.length ? [...days.values()].map(daySection).join('') : `<div class="empty"><h3>Ahora no hay ninguna apuesta</h3>
    <p class="meta">${gone ? (gone === 1 ? 'La única de este informe ya ha empezado.' : `Las ${gone} de este informe ya han empezado.`) : stale ? 'Ninguna cuota de este informe cumple las reglas.' : 'Ninguna cuota cumple las reglas ahora mismo.'}</p>
    <p class="meta">Las cuotas se vuelven a mirar ${refresh()}.</p></div>`;
  put('list', html);
  $('rules').textContent = `Importes para una banca de ${BANK} €: Kelly fraccionado (×${dec(planInfo.kelly)}) en las recomendadas y el mínimo (${eur(planInfo.min_stake)}) en las de prueba, que miden si la regla también funciona donde aún no hay pruebas. Si ${BOOK} paga menos que la mínima, no apuestes.`;
}

// Botón «Actualizar»: lanza el workflow planInfo.workflow de planInfo.repo en GitHub Actions (POST …/dispatches) y
// espera a que GitHub Pages publique la página nueva para recargarla. Hace falta un token de GitHub de grano fino
// con solo «Actions: Read and write» en ese repositorio; se guarda solo en este navegador (localStorage). La
// actualización en curso va en sessionStorage: recargando o saliendo y volviendo, se sigue esperando.
const GH_KEY = 'nbavalue.gh', RUN_KEY = 'nbavalue.upd', POLL_S = 15, RUN_MAX_MIN = 30, PAGE_MAX_MIN = 15;
const API = `https://api.github.com/repos/${planInfo.repo}/actions/workflows/${planInfo.workflow}`;
const CONCLUSION = {failure: 'ha fallado', cancelled: 'se ha cancelado', timed_out: 'ha tardado demasiado',
  skipped: 'no se ha ejecutado'};
// Lee la clave (sin value), la guarda o la borra (null); sin almacenamiento (bloqueado por el navegador), nada
function kept(area, key, value) {
  try {
    const s = globalThis[area];
    if (value === undefined) return s.getItem(key);
    if (value === null) s.removeItem(key); else s.setItem(key, value);
  } catch { return null; }
}
const token = value => kept('localStorage', GH_KEY, value);
function job(value) {  // {fase: 'run' | 'page', prev: id de la última ejecución anterior, desde: ms, gen: planInfo.generado}
  if (value !== undefined) return kept('sessionStorage', RUN_KEY, value && JSON.stringify(value));
  try { return JSON.parse(kept('sessionStorage', RUN_KEY)); } catch { return null; }
}
const gh = (path, opt = {}) => fetch(API + path, {...opt, cache: 'no-store', headers: {Accept: 'application/vnd.github+json',
  ...(token() ? {Authorization: `Bearer ${token()}`} : {}), ...opt.headers}});
const BAD_TOKEN = [401, 403, 404];
const aLink = (href, text) => `<a href="${esc(href)}" target="_blank" rel="noopener">${text}</a>`;
const fallback = () => planInfo.actualizar ? ` ${aLink(planInfo.actualizar, 'Actualizar desde GitHub')}` : '';
function busy(on) {
  for (const b of [$('upd'), ...document.querySelectorAll('[data-upd]')]) { b.disabled = on; b.setAttribute('aria-busy', String(on)); }
}
const say = (html, running = false) => { busy(running); $('updstatus').innerHTML = html; };
function finish(html) { job(null); say(html); }
function badToken(status) {
  token(null); tokenFoot();
  finish(`GitHub no acepta el token (error ${status}): puede haber caducado o no tener el permiso «Actions: Read and write» en ${esc(planInfo.repo)}. Se ha borrado de este navegador: pulsa «Actualizar» para poner otro.`);
}
// La primera vez: el token, en un formulario de la página
function askToken() {
  $('updform').innerHTML = `<form class="form" id="tokenform"><label for="tok">Token de GitHub</label>
    <input id="tok" type="password" autocomplete="off" autocapitalize="off" spellcheck="false" required placeholder="github_pat_…">
    <p class="meta">Crea en GitHub un token de grano fino («Fine-grained») con acceso solo al repositorio ${esc(planInfo.repo)} y el permiso «Actions: Read and write», y pégalo aquí. Se guarda solo en este navegador. ${aLink('https://github.com/settings/personal-access-tokens/new', 'Crear el token')}</p>
    <div class="row"><button type="button" class="btn" id="tokcancel">Cancelar</button><button type="submit" class="btn primary">Guardar y actualizar</button></div></form>`;
  $('tokcancel').onclick = () => { $('updform').innerHTML = ''; $('upd').focus(); };
  $('tokenform').onsubmit = e => {
    e.preventDefault();
    const t = $('tok').value.trim();
    if (!t) return;
    token(t); $('updform').innerHTML = ''; tokenFoot(); update();
  };
  $('tok').focus();
}
function tokenFoot() {
  $('tokenfoot').innerHTML = token() ? 'Este navegador guarda tu token de GitHub para «Actualizar». <button type="button" class="link" id="forget">Olvidar el token</button>' : '';
  if (token()) $('forget').onclick = () => { token(null); tokenFoot(); say('Token borrado de este navegador.', Boolean(job())); };
}
async function update() {
  if (job()) return;
  if (!token()) return askToken();
  say('Pidiendo la actualización a GitHub…', true);
  try {
    // La última ejecución manual de antes: la nueva es la primera con un id mayor (la API no da el id al lanzarla)
    const last = await gh('/runs?event=workflow_dispatch&per_page=1');
    if (BAD_TOKEN.includes(last.status)) return badToken(last.status);
    const prev = last.ok ? (await last.json()).workflow_runs?.[0]?.id ?? 0 : 0;
    const res = await gh('/dispatches', {method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({ref: 'main'})});
    if (BAD_TOKEN.includes(res.status)) return badToken(res.status);
    if (res.status !== 204) return finish(`GitHub no ha lanzado la actualización (error ${res.status}).${fallback()}`);
    job({fase: 'run', prev, desde: Date.now(), gen: planInfo.generado});
  } catch {
    return finish(`No se ha podido contactar con GitHub (¿sin conexión?): prueba otra vez en un rato.${fallback()}`);
  }
  return follow();
}
let following = false;
async function follow() {
  if (following) return;
  following = true;
  try { while (await step()) await new Promise(ok => setTimeout(ok, POLL_S * 1e3)); } finally { following = false; }
}
const mins = j => Math.max(1, Math.round((Date.now() - j.desde) / 6e4));
// Un paso de la espera: primero a que termine la ejecución, luego a que esté publicada la página nueva (con un
// planInfo.generado más reciente). true si hay que seguir esperando.
async function step() {
  const j = job();
  if (!j) return false;
  try {
    if (j.fase === 'run') {
      const res = await gh('/runs?event=workflow_dispatch&per_page=1');
      if (BAD_TOKEN.includes(res.status)) { badToken(res.status); return false; }
      const run = res.ok ? (await res.json()).workflow_runs?.[0] : null, mine = run && run.id > j.prev;
      if (mine && run.status === 'completed') {
        if (run.conclusion !== 'success') {
          finish(`La actualización ${CONCLUSION[run.conclusion] || `ha terminado mal (${esc(run.conclusion)})`} en GitHub. ${aLink(run.html_url, 'Ver qué ha pasado')}`);
          return false;
        }
        job({...j, fase: 'page'});
        say('Actualizado: esperando a que se publique la página nueva…', true);
        return true;
      }
      if (Date.now() - j.desde > RUN_MAX_MIN * 6e4) {
        finish(`La actualización lleva más de ${RUN_MAX_MIN} min sin terminar.${mine ? ` ${aLink(run.html_url, 'Verla en GitHub')}` : fallback()}`);
        return false;
      }
      say(`${mine && run.status === 'in_progress' ? 'Actualizando' : 'En cola en GitHub'}… tarda unos 3 min (va ${mins(j)} min).`, true);
      return true;
    }
    const html = await (await fetch('index.html', {cache: 'no-store'})).text();
    const m = html.match(/<script id="planinfo" type="application\/json">([\s\S]*?)<\/script>/);
    const gen = m && JSON.parse(m[1]).generado;
    if (gen && Date.parse(gen) > Date.parse(j.gen)) {
      job(null);
      say('Página nueva publicada: recargando…', true);
      location.reload();
      return false;
    }
    if (Date.now() - j.desde > (RUN_MAX_MIN + PAGE_MAX_MIN) * 6e4) {
      finish('Ya está actualizado, pero GitHub aún no ha publicado la página nueva: recarga en unos minutos.');
      return false;
    }
    say(`Publicando la página nueva… (va ${mins(j)} min).`, true);
    return true;
  } catch {
    say(`Sin conexión con GitHub: se vuelve a intentar en ${POLL_S} s.`, true);
    return true;
  }
}

$('upd').innerHTML = `${ICON.actualizar}Actualizar`;
$('upd').onclick = update;
document.addEventListener('click', e => { if (e.target.closest?.('[data-upd]')) update(); });
document.addEventListener('visibilitychange', () => { if (!document.hidden) render(); });
tokenFoot();
render();
const pending = job();
if (pending && Date.parse(planInfo.generado) > Date.parse(pending.gen)) finish('Página actualizada.');
else if (pending) follow();
</script>
</body></html>
"""

_PAGE_COLS = ["id", "inicio", "inicio_utc", "partido", "mercado", "seleccion", "cuota", "cuota_otra", "cuota_ref",
              "cuota_ref_otra", "p", "p_ref", "p_casa", "p_push", "p_extra", "EV", "ev_mercado", "veredicto",
              "categoria", "en_plan", "stake_plan", "en_explorar", "explorar_tipo", "linea_principal",
              "casa_ref", "ref_fiable", "aviso", "link", "nota", "score", "liquidacion", "fixture_id",
              "market_id", "outcome_id", "game_id", "deporte", "liga", "suma_ref", "suma_casa", "cuotas_de", "nivel",
              "nivel_motivo", "forma_local", "forma_visitante", "bf_dinero", "bf_venta", "bf_dinero_venta"]

# Lo que lleva la página en sus datos: todas las cuotas que importan de cada partido, cada una con su veredicto. Del
# Ganador y de la línea principal de hándicap y de puntos, los dos lados; de las líneas alternativas y los demás
# mercados de partido completo, solo donde alguien ve valor (una por lado: «Over 220.5» y «Over 222.5» son la misma
# idea). Los cuartos y mitades no salen: Betfair apenas mueve dinero en ellos y ninguna de sus cuotas puede ser
# recomendada.
MAX_EXTRA_PER_GAME = 4
_VORDER = {v: i for i, v in enumerate(VERDICTS)}
# Veredicto -> categoría de la cuota (recomendada, de prueba, con algo de valor sin validar, sin valor)
_CATEGORY = {"ganadora": "recomendada", "explorar": "explorar", "sin_validar": "mercado", "descartada": "mercado",
             "poca_ventaja": "mercado", "sin_valor": "sin_valor"}


def candidates(df: pd.DataFrame, min_odds: float = 1.30, max_odds: float = 5.0) -> pd.DataFrame:
    """Cuotas que lleva la página en sus datos, con su veredicto (`selection.verdict`; «sin_valor» si no viene):
    - el Ganador del partido y la línea principal de hándicap y de puntos de cada partido, los dos lados;
    - las recomendadas, las del plan y las apuestas de prueba del día (`en_explorar`), siempre;
    - hasta MAX_EXTRA_PER_GAME más por partido (líneas alternativas, puntos de un equipo) donde alguien ve
      valor, una por lado, con la cuota entre `min_odds` y `max_odds`.
    `ev_mercado` es el EV con la probabilidad de la referencia (incluida la oferta +20 si aplica) y `categoria` agrupa
    los veredictos (recomendada = ganadora, explorar = prueba)."""
    types = {"categoria": object, "veredicto": object, "ev_mercado": float, "en_plan": bool, "en_explorar": bool}
    if df.empty:
        return df.assign(**{c: pd.Series(dtype=t) for c, t in types.items() if c not in df})
    d = df.copy()
    push = d["p_push"].fillna(0.0) if "p_push" in d else 0.0
    extra = d["p_extra"].fillna(0.0) if "p_extra" in d else 0.0
    if "ev_mercado" not in d:
        d["ev_mercado"] = (d["p_ref"] * (1 - push) + extra) * d["cuota"] + push - 1
    d["veredicto"] = d["veredicto"].fillna("sin_valor") if "veredicto" in d else "sin_valor"
    for col in ("en_plan", "en_explorar"):
        d[col] = d[col].fillna(False).astype(bool) if col in d else False
    info = d["liquidacion"].map(lambda s: json.loads(s) if isinstance(s, str) and s else {})
    whole = info.map(lambda i: i.get("period", "game") == "game")
    main = main_lines(d)
    d["linea_principal"] = main
    keep = d["veredicto"].eq("ganadora") | d["en_plan"] | d["en_explorar"]
    pool = d[~main & ~keep & whole & d["cuota"].between(min_odds, max_odds)
             & d["veredicto"].isin(["explorar", "sin_validar", "descartada", "poca_ventaja"])].copy()
    pool["_v"] = pool["veredicto"].map(_VORDER)
    pool["_ev"] = pool["ev_mercado"]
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


def write_html(df: pd.DataFrame, path: Path, meta: str, book: str, state: dict, signals: dict | None = None) -> Path:
    """Página «Qué apostar»: las apuestas que propone la app (`en_plan`, las recomendadas, y `en_explorar`, las de
    prueba) de los partidos que aún no han empezado, por días y horas, con la cuota mínima y el importe con la banca
    `state["banca"]` (Kelly fraccionado; en las de prueba, el mínimo), y el botón «Actualizar». Lleva además los
    datos del informe: las cuotas de `candidates` con su veredicto, las reglas, cuándo se miran las cuotas y el
    repositorio y workflow que lanza el botón (`state`) y el resumen del registro de señales (`signals`, de
    `signals.summary`). `meta` empieza por la fecha y hora del informe."""
    web = candidates(df, max_odds=state.get("max_odds", 5.0)).reindex(columns=_PAGE_COLS)
    data = web.to_json(orient="records", force_ascii=False).replace("</", "<\\/")
    stamp = meta.split("|")[0].strip()
    html = (_page(_TEMPLATE, "Qué apostar · Valor NBA")
            .replace("__UPDATED__", _json(stamp[:5] + stamp[10:] if len(stamp) >= 16 else stamp))
            .replace("__BOOK__", _json(book.split(".")[0]))
            .replace("__PLAN__", _json(state))
            .replace("__SIGNALS__", _json(signals or {}))
            .replace("__DATA__", data))
    path.write_text(html, encoding="utf-8")
    return path


def write_signals(path: Path, signals: dict) -> Path:
    """Pone en la página ya escrita otro resumen del registro de señales: la ejecución diaria lo hace después de
    apuntar las de este informe, para que los datos de la página vayan con ellas."""
    html = path.read_text(encoding="utf-8")
    tag = '<script id="signals" type="application/json">'
    i = html.index(tag) + len(tag)
    j = html.index("</script>", i)  # _json escribe «<\/»: el JSON no puede cerrar el script
    path.write_text(html[:i] + _json(signals) + html[j:], encoding="utf-8")
    return path


# «Mis apuestas» ya no existe: la dirección antigua lleva a la página principal
_REDIRECT = """<!doctype html>
<html lang="es"><head><meta charset="utf-8"><meta http-equiv="refresh" content="0; url=index.html">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Valor NBA</title></head>
<body style="margin:0;padding:24px;background:#0B0E13;color:#ECEFF4;font:15px/1.5 system-ui,sans-serif">
<p>Las apuestas están en <a href="index.html" style="color:inherit">Qué apostar</a>.</p>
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
    apuestas.html, que lleva a la página principal a quien tenga guardada la dirección de «Mis apuestas»."""
    (site / "manifest.webmanifest").write_text(json.dumps(_MANIFEST, ensure_ascii=False, indent=1), encoding="utf-8")
    (site / "sw.js").write_text(_SERVICE_WORKER, encoding="utf-8")
    (site / "apuestas.html").write_text(_REDIRECT, encoding="utf-8")
