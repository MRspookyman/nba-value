"""Páginas HTML estáticas (GitHub Pages): «Hoy» con el plan del día y «Mis apuestas».

Diseño para el móvil y de noche (cuando se apuesta): oscuro, una columna, la acción principal al alcance del pulgar y
navegación fija abajo. El registro de apuestas vive solo en el navegador del usuario (localStorage); Python no escribe
datos personales."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from .selection import VERDICTS, main_lines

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
.done a{margin-left:auto;color:var(--muted);font-weight:400;font-size:14px;padding:12px 0 12px 16px}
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
.an .list{padding-left:0;color:var(--text)}
.an .list>li{margin:0}
.an .levels{list-style:none;padding-left:0;color:var(--text)}.an .levels li{margin:8px 0}
.meta.pos{color:var(--good)}
.warnt{color:var(--warn)}
.meta.neg{color:var(--bad)}
.chip{display:inline-flex;align-items:center;gap:4px;font-size:12px;font-weight:700;line-height:1;padding:5px 9px;
  border-radius:999px;background:var(--raised);color:var(--muted);white-space:nowrap}
.chip svg{width:14px;height:14px;stroke-width:2.4}
.chip.win{background:var(--good);color:var(--good-ink)}
.chip.caution{color:var(--warn)}.chip.neg{color:var(--bad)}
.why1{display:flex;flex-wrap:wrap;align-items:center;gap:6px 8px;margin-top:8px}
.chip.explore{background:rgba(125,211,252,.14);color:var(--focus)}
.chip.fair{background:rgba(148,163,184,.16)}
.card.win{box-shadow:inset 0 0 0 1.5px var(--good)}
.card.explore{box-shadow:inset 0 0 0 1.5px var(--focus)}
.list>li.opt.win{box-shadow:inset 3px 0 0 var(--good);padding-left:12px}
.list>li.opt.explore{box-shadow:inset 3px 0 0 var(--focus);padding-left:12px}
.check{list-style:none;margin:0;padding:0!important}
.check li{display:flex;gap:8px;align-items:flex-start;margin:6px 0;color:var(--text)}
.check li svg{flex:none;margin-top:1px}
.check li.ok svg{color:var(--good)}.check li.no svg{color:var(--bad)}.check li.warn svg{color:var(--warn)}
.calc{margin:0;display:grid;grid-template-columns:1fr auto;gap:6px 12px}
.calc dt{color:var(--muted)}.calc dd{margin:0;text-align:right;color:var(--text);font-weight:600;white-space:nowrap}
.calc .tot{border-top:1px solid var(--line);padding-top:6px;color:var(--text)}
.game{border-top:1px solid var(--line)}
.game>summary{display:flex;justify-content:space-between;align-items:center;gap:12px;min-height:60px;padding:8px 0}
.game>summary .r{text-align:right}
.game>.why{margin:0 0 4px}
.league{font-size:13px;font-weight:600;color:var(--muted);margin:24px 0 0;text-transform:uppercase;letter-spacing:.04em}
.ficha{font-size:14px}
.ficha p+p,.team p{margin-top:4px}
.team{margin-top:14px}
.team h5{font-size:15px;margin:0 0 4px}
.team h5 span{font-size:13px;font-weight:400;color:var(--muted)}
.form{display:flex;flex-wrap:wrap;gap:4px 12px;font-size:13px;color:var(--muted)}
.res{display:inline-block;width:18px;text-align:center;border-radius:4px;font-style:normal;font-weight:700;font-size:12px;margin-right:4px}
.res.g{background:rgba(74,222,128,.15);color:var(--good)}.res.p{background:rgba(248,113,113,.15);color:var(--bad)}
.res.e{background:var(--raised);color:var(--muted)}
.mx{display:grid;grid-template-columns:minmax(0,1fr) repeat(4,auto);gap:6px 12px;font-size:13px;margin:4px 0 8px}
.mx span{text-align:right;white-space:nowrap}.mx span:nth-child(5n+1){text-align:left;white-space:normal}
.mx .h{color:var(--muted);font-size:12px}.mx .me{color:var(--text);font-weight:700}
.warn a{color:var(--text)}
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
html{scroll-padding-bottom:calc(84px + env(safe-area-inset-bottom))}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
[hidden]{display:none!important}
.toast{position:fixed;left:50%;transform:translateX(-50%);bottom:calc(76px + env(safe-area-inset-bottom));z-index:6;width:max-content;
  max-width:calc(100% - 32px);display:flex;align-items:center;gap:12px;background:var(--raised);color:var(--text);border-radius:12px;
  padding:6px 6px 6px 16px;box-shadow:0 6px 20px rgba(0,0,0,.45);font-size:14px}
.toast button{min-height:40px;border:0;background:none;color:var(--good);font:600 14px system-ui,sans-serif;padding:0 12px;cursor:pointer}
.nav{position:fixed;left:0;right:0;bottom:0;z-index:5;display:flex;justify-content:center;background:var(--bg);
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
    "no": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6.5 6.5l11 11M17.5 6.5l-11 11"/></svg>',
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
<link rel="manifest" href="manifest.webmanifest">
<link rel="icon" href="icons/icon-192.png">
<link rel="apple-touch-icon" href="icons/apple-touch-icon.png">
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<meta name="apple-mobile-web-app-title" content="Valor NBA">
<title>{title}</title>
<style>{css}</style></head><body>"""

# Funciones de presentación compartidas por las dos páginas
_UI_JS = r"""
const $ = id => document.getElementById(id);
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const num = s => {  // «10», «12,5», «1.000», «1.000,50», «10 €»; NaN si no es un número
  s = String(s ?? '').trim().replace(/[\s€]/g, '');
  if (/^\d{1,3}(\.\d{3})+(,\d+)?$/.test(s)) s = s.replace(/\./g, '');
  return /^\d+([.,]\d+)?$/.test(s) ? parseFloat(s.replace(',', '.')) : NaN;
};
const dec = (x, d = 2) => (+x).toLocaleString('es-ES', {minimumFractionDigits: d, maximumFractionDigits: d});
const pctx = (x, d = 0) => dec(x * 100, d) + '\u00a0%';
const signedEur = x => (x > 0 ? '+' : x < 0 ? '−' : '') + eur(Math.abs(x));
const tone = x => x > 0 ? 'pos' : x < 0 ? 'neg' : '';
const when = iso => {
  if (!iso) return '';
  const d = new Date(iso), far = Math.abs(d - Date.now()) > 6 * 864e5;
  return d.toLocaleString('es-ES', {weekday: 'short', day: 'numeric', ...(far ? {month: 'short'} : {}), hour: '2-digit', minute: '2-digit'});
};
const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;
// Aviso breve abajo, con «Deshacer» opcional
function toast(msg, undo) {
  document.querySelector('.toast')?.remove();
  const t = document.createElement('div');
  t.className = 'toast'; t.setAttribute('role', 'status');
  t.innerHTML = `<span>${esc(msg)}</span>${undo ? '<button type="button">Deshacer</button>' : ''}`;
  if (undo) t.querySelector('button').onclick = () => { t.remove(); undo(); };
  document.body.append(t);
  setTimeout(() => t.remove(), 6000);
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
    box.innerHTML = '<p class="meta">Para tenerla como app en el iPhone: botón Compartir de Safari → «Añadir a pantalla de inicio».</p>';
  addEventListener('beforeinstallprompt', e => {
    e.preventDefault();
    box.innerHTML = '<button type="button" class="btn quiet">Instalar en el móvil</button>';
    box.querySelector('button').onclick = async () => { e.prompt(); await e.userChoice; box.innerHTML = ''; };
  });
});
"""

_TEMPLATE = _HEAD + r"""
<main>
<header class="head"><div><h1>Hoy</h1><p class="sub" id="when"></p></div><p class="bank" id="bank"></p></header>
<div id="notice"></div>
<section id="plan" aria-label="Apuestas recomendadas"></section>
<section id="explore" aria-label="Apuestas de prueba"></section>
<section id="appbank" aria-label="La app con 100 € de banca"></section>
<p id="status" class="sr" role="status"></p>
<section id="all" aria-label="Todas las cuotas, por partido"></section>
<details class="more" id="method"><summary>Cómo se decide: recomendada, de prueba, aceptable o no apostar</summary><div class="an" id="methodBody"></div></details>
<p class="foot">«Recomendada» quiere decir que cumple la regla validada: deja beneficio a la larga, no que gane siempre.
«De prueba» es una apuesta con el mínimo para medir: aún no se sabe si gana a la larga. «Aceptable»: precio justo, sin ventaja. Lo que guardas se queda en este dispositivo.</p>
<div id="install"></div>
</main>
__NAV__
<script id="data" type="application/json">__DATA__</script>
<script id="cards" type="application/json">__CARDS__</script>
<script id="planinfo" type="application/json">__PLAN__</script>
<script id="signals" type="application/json">__SIGNALS__</script>
<script>__LEDGER__</script>
<script>__UI__</script>
<script>
const rows = JSON.parse($('data').textContent);
const cards = JSON.parse($('cards').textContent);
const planInfo = JSON.parse($('planinfo').textContent);
const signals = JSON.parse($('signals').textContent);
const UPDATED = '__UPDATED__', BOOK = '__BOOK__';
for (const r of rows) r.veredicto = r.veredicto || (r.categoria === 'recomendada' ? 'ganadora' : 'sin_valor');
const byId = new Map(rows.map(r => [r.id, r]));
try { localStorage.setItem(RULES_KEY, JSON.stringify(planInfo)); } catch {}  // reglas para «Mis apuestas»
const STALE_H = 3;       // horas a partir de las que las cuotas del informe se consideran viejas
const GAP_ALARM = 0.10;  // modelo y mercado separados más de 10 puntos: aviso
const UP_ALARM = 1.05;   // cuota apuntada > 5 % por encima de la del informe: aviso de noticia

const sgn = (x, d = 1) => (x > 0 ? '+' : x < 0 ? '−' : '') + dec(Math.abs(x), d);
const sgnp = (x, d = 1) => sgn(x * 100, d) + '\u00a0%';
const refName = r => String(r.casa_ref || '').split('+')[0] === 'betfair-ex' ? 'Betfair'
  : r.casa_ref && !String(r.casa_ref).startsWith('bet365') ? r.casa_ref : '';
const started = r => Date.parse(r.inicio_utc) <= Date.now();
const isFut = r => r.deporte === 'futbol';
const enLiga = l => !l ? 'una liga' : /^La/.test(l) ? l : 'la ' + l;  // «la Premier League», «LaLiga»
const infoOf = r => parseInfo(r.liquidacion) || {};
const pPaid = r => r.p + (r.p_extra || 0);
const evAt = (r, price) => pPaid(r) * price + (r.p_push || 0) - 1;
// EV mínimo de cada cuota: el de las recomendadas; las pruebas del Ganador, desde explore_min_ev
const minEvOf = r => r.veredicto === 'explorar' && r.explorar_tipo === 'ganador' ? (planInfo.explore_min_ev ?? planInfo.min_ev) : planInfo.min_ev;
// Cuota mínima: la que aún deja ese EV mínimo
const minOdds = r => Math.ceil((1 + minEvOf(r) - (r.p_push || 0)) / pPaid(r) * 100) / 100;
const cardOf = r => cards.find(c => c.partido === r.partido);

// Banca, fase y plan según TU registro en este navegador (si aún no hay, la banca nominal del informe).
let led;
function refreshLedger() {
  const saved = loadStore();
  const store = saved || {banca_inicial: planInfo.banca_nominal, apuestas: []};
  const bank = bankState(store), ph = phaseOf(store.apuestas, bank, planInfo);
  led = {saved: !!saved, store, bank, ph, plan: localPlan(store, bank, ph), explore: localExplore(bank, ph)};
}
// Importe con Kelly fraccionado sobre tu banca. Si no llega al mínimo de la casa pero el Kelly completo sí, se
// apuesta el mínimo (como selection.stake_to_bet). [importe o null, redondeado al mínimo]
function stakeFor(r, bank) {
  const full = kellyFrac(pPaid(r), r.p_push || 0, r.cuota) * bank, s = planInfo.kelly * full;
  if (!(s > 0)) return [null, false];
  if (s >= planInfo.min_stake) return [round2(s), false];
  return full >= planInfo.min_stake ? [planInfo.min_stake, true] : [null, false];
}
// El plan lo elige el informe (en_plan: una por familia y partido, con tope); el importe se calcula con tu banca y el
// total no pasa de max_exposure × banca. Los partidos que ya han empezado no se proponen.
function localPlan(store, bank, ph) {
  const plan = new Map();
  if (!ph.notas.length || !(bank.actual > 0)) return plan;
  let picks = rows.filter(r => r.en_plan && ph.notas.includes(r.nota) && !started(r))
    .map(r => [r, stakeFor(r, bank.actual)[0]]).filter(([, s]) => s != null);
  // Lo que ya has guardado de este mismo plan no cuenta contra su propio tope, ni las pruebas (céntimos que no
  // deben quitar sitio a las recomendadas)
  const ids = new Set(picks.map(([r]) => r.id));
  const other = store.apuestas.filter(b => b.estado === 'pendiente' && !ids.has(b.id) && b.categoria !== 'explorar')
    .reduce((s, b) => s + +b.stake, 0);
  const budget = Math.max(0, bank.actual * planInfo.max_exposure - other);
  const total = picks.reduce((s, [, x]) => s + x, 0);
  if (budget <= 0) picks = [];
  else if (total > budget) picks = picks.map(([r, s]) => [r, round2(s * budget / total)]).filter(([, s]) => s >= planInfo.min_stake);
  for (const [r, s] of picks) plan.set(r.id, s);
  return plan;
}
// Apuestas de prueba (en_explorar, las elige el informe): siempre el importe mínimo, sin Kelly. Es el precio de medir
// si un tipo de apuesta funciona. No salen con el plan en pausa ni si la banca no llega.
function localExplore(bank, ph) {
  const out = new Map();
  if (ph.pausa || !(bank.actual >= planInfo.min_stake)) return out;
  for (const r of rows) if (r.en_explorar && !started(r)) out.set(r.id, planInfo.min_stake);
  return out;
}
// Próxima ejecución programada (planInfo.revisiones_utc, las del workflow), en tu hora local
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

function newBet(r, cuota, stake) {
  return {uid: Date.now().toString(36) + Math.random().toString(36).slice(2, 8), id: r.id, partido: r.partido,
          mercado: r.mercado, seleccion: r.seleccion, cuota, cuota_informe: r.cuota, stake, p: r.p,
          p_extra: r.p_extra || 0, p_push: r.p_push || 0, ev: evAt(r, cuota), nota: r.nota, score: r.score,
          fuente: r.fuente, liquidacion: r.liquidacion, fixture_id: r.fixture_id, market_id: r.market_id,
          outcome_id: r.outcome_id, game_id: r.game_id, inicio_utc: r.inicio_utc, categoria: r.categoria || 'recomendada',
          veredicto: r.veredicto, tipo: r.explorar_tipo || null, casa_ref: r.casa_ref || null, deporte: r.deporte || null,
          liga: r.liga || null, creada: new Date().toISOString(),
          estado: 'pendiente', beneficio: null, cuota_cierre: null, p_cierre: null, detalle: ''};
}
function persist(store) {
  try { saveStore(store); return true; }
  catch { alert('No se pudo guardar en este navegador (¿modo privado o almacenamiento lleno?).'); return false; }
}

// ------------------------------------------------------------------ veredicto y análisis
const TIPO = {ganador: 'Ganador con poca ventaja', principal: 'Línea principal de hándicap o puntos',
              alternativa: 'Línea alternativa de hándicap o puntos', futbol: 'Fútbol: resultado final con el pago anticipado'};
// Nivel que ve el usuario (selection.level): la misma escala en la NBA y en el fútbol
const NIVEL = {recomendada: ['Recomendada', 'win'], prueba: ['De prueba', 'explore'], aceptable: ['Aceptable', 'fair'],
               no_apostar: ['No apostar', 'neg']};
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
}
const lower = t => t.charAt(0).toLowerCase() + t.slice(1);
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
}
// Margen de Betfair en el mercado (selection.bf_margin): el 1X2 del fútbol o un mercado de dos resultados
function bfMargin(r) {
  if (r.suma_ref > 0) return r.suma_ref - 1;
  return r.cuota_ref > 1 && r.cuota_ref_otra > 1 ? 1 / r.cuota_ref + 1 / r.cuota_ref_otra - 1 : null;
}
// Dinero del libro de órdenes de Betfair a la mejor cuota (a favor y en contra), si OddsPapi lo da
function bfMoney(r) {
  if (!(r.bf_dinero > 0) || !(r.cuota_ref > 1)) return '';
  return ` A ${dec(r.cuota_ref)} se pueden apostar ${eur(r.bf_dinero)}${r.bf_venta > 1 ? `; en contra, ${eur(r.bf_dinero_venta || 0)} a ${dec(r.bf_venta)}` : ''}.`;
}
// En qué se basa el veredicto
// Por qué una prueba de fútbol no es recomendada (selection.football_rule)
function futWhy(r) {
  const lg = (planInfo.futbol_ligas || {})[r.liga];
  const bm = bfMargin(r);
  if (lg && lg.fuerte && r.cuota >= (planInfo.futbol_min_odds || 2.5) && bm != null && bm >= (planInfo.bf_max_margin ?? 0.04) - 1e-9) return `Betfair tiene poco dinero en este partido (margen del ${dec(bm * 100, 1)} %): su precio es menos fiable`;
  if (lg && !lg.fuerte) return `En ${enLiga(r.liga)} la regla gana menos al cierre que en las otras ligas (${sgnp(lg.betfair)} con Betfair, ${sgnp(lg.pinnacle)} con Pinnacle)`;
  if (r.cuota < (planInfo.futbol_min_odds || 2.5)) return `Con cuota por debajo de ${dec(planInfo.futbol_min_odds || 2.5)} el backtest casi no tiene casos`;
  return 'Aún sin apuestas reales';
}
function futBasis(r) {
  const lg = (planInfo.futbol_ligas || {})[r.liga];
  return `En el backtest de fútbol (8 ligas europeas; cuotas de bet365, Betfair y Pinnacle de football-data.co.uk y goles de ESPN), apostar al 1 o al 2 con al menos un ${pctx(planInfo.min_ev)} contando el pago anticipado batió al cierre en todas las ligas.${lg ? ` En ${enLiga(r.liga)}: ${sgnp(lg.betfair)} con Betfair (2024-26) y ${sgnp(lg.pinnacle)} con Pinnacle (2019-26).` : ''} Jugar en casa o fuera, la forma, el puesto en la tabla y el momento de la temporada ya están en la cuota de cierre y no cambian el resultado de la regla. Sin la oferta, el precio pierde un 4 % frente al cierre: toda la ventaja es la oferta, y ${BOOK} puede cambiarla o quitarla.`;
}
function basis(r) {
  if (isFut(r) && r.veredicto === 'ganadora') return futBasis(r);
  if (nivelOf(r) === 'aceptable') return `Según Betfair, ${BOOK} paga casi lo que vale: a la larga se pierde poco (${sgnp(r.ev_mercado)} por euro), pero no hay ventaja que lo compense. No entra en el plan ni en las pruebas. Las lesiones, el descanso o jugar en casa ya están en el precio de Betfair: no la convierten en buena.`;
  return {
    ganadora: `En Betfair los apostadores juegan entre ellos y el precio lo mueve el dinero de los profesionales. En 5.478 partidos de fútbol europeo, Betfair predijo mejor que las casas tradicionales, y apostar en la casa cuando pagaba más que Betfair dio rentabilidad por encima de la media, a veces positiva (Franck, Verbeek y Nüesch, 2010). En nuestro backtest de la NBA (nov–dic 2026), esta regla batió a la cuota de cierre un +8,9 % de media: 19 apuestas, intervalo del 95 % de +3,7 % a +15,1 %. Es poca muestra: tu registro de apuestas la sigue validando.`,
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
}
// El cálculo, paso a paso: [concepto, valor, clase]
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
    const bank = Math.max(led.bank.actual, 0), f = kellyFrac(pPaid(r), push, r.cuota), [st, up] = stakeFor(r, bank);
    L.push(['Kelly completo: la parte de la banca que más la hace crecer', pctx(f, 1)]);
    L.push([`× ${dec(planInfo.kelly, 2)} (Kelly fraccionado) × tu banca de ${eur(bank)}`, st == null ? 'no llega al mínimo' : eur(st) + (up ? ', el mínimo' : '')]);
    if (led.plan.has(r.id) && st != null && Math.abs(led.plan.get(r.id) - st) >= 0.01) L.push(['Ajustado al dinero disponible hoy', eur(led.plan.get(r.id))]);
    L.push([`Cuota mínima: por debajo, la ventaja baja del ${pctx(planInfo.min_ev)}`, dec(minOdds(r))]);
  } else if (r.veredicto === 'explorar') {
    L.push(['Apuesta de prueba: el mínimo de la casa, sin Kelly', eur(planInfo.min_stake)]);
    L.push([`Cuota mínima: por debajo, la ventaja baja del ${pctx(minEvOf(r))}`, dec(minOdds(r))]);
  }
  return `<dl class="calc">${L.map(([a, b, c]) => `<dt class="${c || ''}">${esc(a)}</dt><dd class="${c || ''}">${esc(b)}</dd>`).join('')}</dl>`;
}
function bars(r) {
  const xs = [];
  if (refName(r) && r.p_ref != null) xs.push([refName(r), r.p_ref]);
  if (r.p_casa != null) xs.push([`${BOOK} sin margen`, r.p_casa]);
  if (r.p_modelo != null) xs.push(['Modelo propio', r.p_modelo]);
  xs.push(['La cuota paga', 1 / r.cuota, 'pay']);
  return `<div class="bars">${xs.map(([l, v, c]) => `<div class="bar ${c || ''}"><span>${esc(l)}</span><i><b style="width:${(v * 100).toFixed(1)}%"></b></i><em>${pctx(v, 1)}</em></div>`).join('')}</div>`;
}
const CATN = {recomendada: 'recomendadas', explorar: 'de prueba', mercado: 'con algo de valor sin validar', modelo: 'solo del modelo', sin_valor: 'sin valor'};
function track(r) {
  const cat = r.categoria || 'sin_valor';
  const mine = led.store.apuestas.filter(b => SETTLED.includes(b.estado) && (b.categoria || 'recomendada') === cat
    && (cat !== 'explorar' || !b.tipo || b.tipo === r.explorar_tipo));
  if (!mine.length) return `Aún no tienes apuestas terminadas de este tipo (${CATN[cat] || cat}${cat === 'explorar' && TIPO[r.explorar_tipo] ? ': ' + lower(TIPO[r.explorar_tipo]) : ''}).`;
  const s = summarize(mine), w = mine.filter(b => b.estado === 'ganada').length, n = mine.filter(b => b.estado !== 'devuelta').length;
  return `Tus apuestas ${CATN[cat] || cat}: ${w} de ${n} ganadas · yield ${pctx(s.roi, 1)} · CLV ${s.clv == null ? '–' : pctx(s.clv, 1)}.`;
}
function analysis(r, withGame) {
  const c = cardOf(r), ICN = {ok: ICON.ok, no: ICON.no, warn: ICON.aviso};
  const ck = checks(r).map(([s, t]) => `<li class="${s}">${ICN[s]}<span>${esc(t)}</span></li>`).join('');
  const rate = isFut(r) && r.p_extra > 0 && r.p_ref != null
    ? `Gana el partido un ${pctx(r.p_ref)} de las veces; contando el pago anticipado, cobras un ${pctx(r.p_ref + r.p_extra)}.`
    : `Acierta un ${pctx(r.p_ref ?? r.p)} de las veces.`;
  const odds = r.veredicto === 'ganadora' ? `<p class="meta">Repetida muchas veces, deja beneficio. ${rate} Esta, por separado, puede perder.</p>`
    : r.veredicto === 'explorar' ? `<p class="meta">Prueba: aún no se sabe si este tipo de apuesta gana a la larga; se apuesta el mínimo para medirlo. ${rate}</p>` : '';
  return `<div class="an">${odds}
    <h4>La regla, punto por punto</h4><ul class="check">${ck}</ul>
    ${r.p_ref != null ? `<h4>El cálculo</h4>${calc(r)}` : ''}
    <h4>Probabilidad de que ocurra</h4>${bars(r)}
    <h4>En qué se basa</h4><p class="meta">${esc(basis(r))}</p>
    ${withGame && c ? `<h4>El partido</h4>${ficha(c)}` : withGame && isFut(r) ? `<h4>El partido</h4>${futFicha(r)}` : ''}
    ${r.contexto ? `<h4>El jugador</h4><p class="meta">${esc(r.contexto)}</p>` : ''}
    <h4>Tu historial</h4><p class="meta">${esc(track(r))}</p></div>`;
}

// ------------------------------------------------------------------ ficha del partido (contexto, no señal)
function split(s, label, mine) {
  if (!s) return '';
  const t = `${label} ${esc(s.balance)} (${sgn(s.margen)})`;
  return mine ? `<b>${t}</b>` : t;
}
function teamBlock(t) {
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
}
function ficha(c) {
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
}
function futFicha(r, mark = true) {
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

// ------------------------------------------------------------------ tarjetas y listas
function action(r) {
  const mine = led.store.apuestas.find(b => b.id === r.id);
  return mine ? `<p class="done">${ICON.ok}Apostada a ${dec(mine.cuota)} · ${eur(mine.stake)}<a href="apuestas.html">Ver</a></p>`
    : `<button type="button" class="btn${led.plan.has(r.id) || led.explore.has(r.id) ? '' : ' quiet'}" data-save="${esc(r.id)}">Ya la he apostado</button>`;
}
function openLink(r) {
  return r.link ? `<a class="link" href="${esc(r.link)}" target="_blank" rel="noopener">Abrir ${esc(BOOK)}${ICON.fuera}</a>` : '';
}
function pickCard(r) {
  const stake = led.plan.get(r.id) ?? led.explore.get(r.id), win = r.veredicto === 'ganadora';
  return `<article class="card ${win ? 'win' : 'explore'}" id="p-${esc(r.id)}">
    <p class="meta">${r.liga ? esc(r.liga) + ' · ' : ''}${esc(r.partido)} · ${esc(when(r.inicio_utc))}</p>
    <p class="sel">${esc(selLabel(r.seleccion))}</p>
    <p class="meta">${esc(mktLabel(r.mercado))}</p>
    <p class="why1">${chip(r)}<span class="meta">${esc(upper(motive(r)))}</span></p>
    <div class="stats"><div><span>Cuota</span><b>${dec(r.cuota)}</b><span>mínima ${dec(minOdds(r))}</span></div>
      <div><span>Apuesta</span><b>${eur(stake)}</b></div>
      <div><span>Si gana</span><b class="pos">+${eur(stake * (r.cuota - 1))}</b></div></div>
    <p class="meta" style="margin:-4px 0 12px">Apuesta solo si ${esc(BOOK)} sigue pagando ${dec(minOdds(r))} o más${isFut(r) && r.p_extra ? ' y el partido muestra «Pago anticipado»' : ''}.</p>
    <p class="meta" style="margin:-8px 0 12px">${stake100(r)}</p>
    <div class="act">${action(r)}</div>
    <div class="links"><details class="why" data-k="w-${esc(r.id)}"><summary class="link">Cómo se ha analizado</summary>${analysis(r, true)}</details>${openLink(r)}</div>
  </article>`;
}
// Stake sobre una banca de 100 € (la de «La app con 100 €»): las recomendadas (en_plan), Kelly fraccionado; las de prueba, el mínimo
const BANK100 = 100, B100 = '100\u00a0€';
function stake100(r) {
  if (!r.en_plan) return `Stake con ${B100} de banca: ${eur(planInfo.min_stake)}, el mínimo (las de prueba no usan Kelly).`;
  const s = stakeFor(r, BANK100)[0];
  return s == null ? '' : `Stake con ${B100} de banca: ${eur(s)} (${pctx(s / BANK100, 1)}).`;
}
// «La app con 100 €»: las apuestas que ha propuesto la app, apuntadas con su stake sobre 100 € y liquidadas solas (signals.bank)
function appBank() {
  const B = (signals || {}).banca;
  const how = `Cada apuesta que propone la app se apunta al salir en el informe, con la cuota de ese momento y su stake sobre ${B100}: las recomendadas, ${planInfo.kelly === 0.5 ? 'medio Kelly' : `Kelly × ${dec(planInfo.kelly)}`} (como la app hace con tu banca); las de prueba, el mínimo (${eur(planInfo.min_stake)}). Se liquida sola con el resultado. Yield = beneficio / apostado.`;
  const head = `<h2>La app con ${B100} de banca</h2>`;
  if (!B || !B.total || !B.total.apuestas)
    return head + `<div class="card"><p class="meta">Empieza con las apuestas de hoy: aquí irán la banca, el beneficio, el yield y el acierto de todo lo que propone la app. ${how}</p></div>`;
  const T = B.total, n = T.liquidadas, pc = x => x == null ? '–' : sgnp(x, 1);
  const kpis = [[eur(B.banca), 'Banca', tone(B.banca - B.banca_inicial)], [signedEur(T.beneficio), 'Beneficio', tone(T.beneficio)],
    [pc(T.yield), 'Yield', tone(T.yield || 0)]].map(([v, t, c]) => `<div><span>${t}</span><b class="${c}">${v}</b></div>`).join('');
  const line = n ? `${n} terminada${n === 1 ? '' : 's'}: ${T.ganadas} ganada${T.ganadas === 1 ? '' : 's'} · ${T.perdidas} perdida${T.perdidas === 1 ? '' : 's'}${T.devueltas ? ` · ${T.devueltas} anulada${T.devueltas === 1 ? '' : 's'}` : ''}`
    + (T.acierto == null ? '' : ` · acierto ${pctx(T.acierto)}`) + (T.cuota_media ? ` · cuota media ${dec(T.cuota_media)}` : '')
    + ` · apostado ${eur(T.apostado)}` + (T.clv == null ? '' : ` · CLV ${pc(T.clv)}`) + ` · caída máx. ${pctx(T.caida, 1)}`
    : 'Aún no ha terminado ninguna.';
  const open = T.pendientes ? ` ${T.pendientes} pendiente${T.pendientes === 1 ? '' : 's'} (${eur(T.en_juego)} en juego).` : '';
  const CAT = [['recomendada', 'Recomendadas'], ['explorar', 'De prueba']];
  const cats = CAT.filter(([k]) => B[k] && B[k].apuestas).map(([k, t]) => {
    const c = B[k];
    return `<li><div>${t}<p class="meta">${c.liquidadas} terminada${c.liquidadas === 1 ? '' : 's'} de ${c.apuestas} · apostado ${eur(c.apostado)}${c.acierto == null ? '' : ` · acierto ${pctx(c.acierto)}`}${c.clv == null ? '' : ` · CLV ${pc(c.clv)}`}</p></div>
      <div class="r"><b class="${tone(c.beneficio)}">${signedEur(c.beneficio)}</b><p class="meta">yield ${pc(c.yield)}</p></div></li>`;
  }).join('');
  const RES = {ganada: 'Ganada', perdida: 'Perdida', devuelta: 'Anulada', pendiente: 'Pendiente', sin_resultado: 'Sin resultado'};
  const last = (B.ultimas || []).map(b => `<li><div>${esc(selLabel(b.seleccion))}<p class="meta">${esc(b.partido || '')} · ${esc(when(b.inicio))} · ${b.categoria === 'explorar' ? 'de prueba' : 'recomendada'}</p></div>
      <div class="r"><b class="${tone(b.beneficio || 0)}">${b.beneficio == null ? eur(b.stake) : signedEur(b.beneficio)}</b><p class="meta">${b.beneficio == null ? `a ${dec(b.cuota)} · ${RES[b.estado] || esc(b.estado)}` : `${eur(b.stake)} a ${dec(b.cuota)}`}</p></div></li>`).join('');
  const since = B.desde ? `Desde el ${esc(new Date(B.desde).toLocaleDateString('es-ES', {day: 'numeric', month: 'long'}))}. ` : '';
  const exp = T.liquidadas ? ` Beneficio esperado con la ventaja de cada apuesta: ${signedEur(T.esperado)}; lo que se separe de él es suerte, que con pocas apuestas manda.` : '';
  return head + `<div class="card"><div class="stats" style="margin:0">${kpis}</div>
    <p class="meta" style="margin-top:12px">${line}.${open}</p>
    <details class="why" data-k="appbank"><summary class="link">Por tipo y últimas apuestas</summary>
      <ul class="list">${cats}</ul>${last ? `<h4>Últimas apuestas</h4><ul class="list">${last}</ul>` : ''}
      <p class="meta" style="margin-top:8px">${since}${how}${exp}</p></details></div>`;
}
// Qué haría la app con esta cuota
function stakeNote(r) {
  if (led.plan.has(r.id)) return `<p class="meta pos" style="margin:12px 0">Está en el plan de hoy: ${eur(led.plan.get(r.id))} (arriba, en Recomendadas).</p>`;
  if (led.explore.has(r.id)) return `<p class="meta" style="margin:12px 0">Está en las pruebas de hoy: ${eur(led.explore.get(r.id))} (arriba, en De prueba).</p>`;
  if (r.veredicto === 'explorar') {
    const why = started(r) ? 'el partido ya ha empezado' : led.ph.pausa ? 'el plan está en pausa'
      : !r.en_explorar ? 'ya hay otra apuesta de este partido del mismo tipo o se llegó al máximo de pruebas del día'
      : 'tu banca no llega al mínimo';
    return `<p class="meta" style="margin:12px 0">De prueba, pero no entra en las pruebas de hoy: ${why}. Queda apuntada en el registro de señales.</p>`;
  }
  if (r.veredicto === 'ganadora') {
    const why = started(r) ? 'el partido ya ha empezado' : led.ph.pausa ? 'el plan está en pausa'
      : !r.en_plan ? 'ya hay otra apuesta de este partido o se llegó al máximo de apuestas del día'
      : `con tu banca el importe no llega al mínimo de ${eur(planInfo.min_stake)} o ya tienes bastante en juego`;
    return `<p class="meta" style="margin:12px 0">Recomendada, pero no entra en el plan: ${why}.</p>`;
  }
  return '<p class="meta" style="margin:12px 0">La app no la apostaría. Si la apuestas, es decisión tuya y se cuenta aparte en Mis apuestas.</p>';
}
function optionRow(r) {
  const cls = {ganadora: ' win', explorar: ' explore'}[r.veredicto] || '';
  return `<li class="opt${cls}" id="o-${esc(r.id)}"><details data-k="o-${esc(r.id)}"><summary>
      <div><b>${esc(selLabel(r.seleccion))}</b><p class="meta">${esc(mktLabel(r.mercado))}</p>
        <p class="why1">${chip(r)}<span class="meta">${esc(upper(motive(r)))}</span></p></div>
      <div class="r"><b>${dec(r.cuota)}</b><p class="meta">${r.ev_mercado == null ? '–' : sgnp(r.ev_mercado, 1)}</p></div></summary>
    ${analysis(r, false)}${stakeNote(r)}
    <div class="act">${action(r)}</div><div class="links"><span></span>${openLink(r)}</div></details></li>`;
}
// Orden dentro del partido: recomendadas, pruebas, después ganador, hándicap y puntos (los dos lados de cada línea juntos)
const KORDER = {moneyline: 0, spread: 1, total: 2, team_total: 3};
const VRANK = r => r.veredicto === 'ganadora' ? 0 : r.veredicto === 'explorar' ? 1 : 2;
function rowOrder(a, b) {
  const ka = KORDER[infoOf(a).kind] ?? 9, kb = KORDER[infoOf(b).kind] ?? 9;
  return VRANK(a) - VRANK(b) || ka - kb
    || String(a.mercado).localeCompare(String(b.mercado)) || String(a.market_id).localeCompare(String(b.market_id))
    || String(a.outcome_id).localeCompare(String(b.outcome_id));
}
function games() {
  const g = new Map();
  for (const r of rows) { if (!g.has(r.partido)) g.set(r.partido, []); g.get(r.partido).push(r); }
  for (const c of cards) if (!g.has(c.partido)) g.set(c.partido, []);
  const start = p => { const rs = g.get(p); return rs.length ? Math.min(...rs.map(r => Date.parse(r.inicio_utc))) : Infinity; };
  return [...g.keys()].sort((a, b) => start(a) - start(b)).map(p => [p, g.get(p).sort(rowOrder), cards.find(c => c.partido === p)]);
}
function gameBox([p, rs, c]) {
  const wins = rs.filter(r => r.veredicto === 'ganadora').length, live = rs.length && rs.every(started);
  const tests = rs.filter(r => r.veredicto === 'explorar').length;
  const time = rs.length ? when(rs[0].inicio_utc) : c ? c.inicio : '';
  const top = c ? null : rs.filter(r => r.p_ref != null).sort((a, b) => b.p_ref - a.p_ref)[0];
  const fav = c ? (c.pred.p_local >= 0.5 ? [c.equipos[1].tri, c.pred.p_local] : [c.equipos[0].tri, 1 - c.pred.p_local])
    : top ? [selLabel(top.seleccion), top.p_ref] : null;
  const right = wins || tests ? (wins ? `<span class="chip win">${ICON.ok}${wins} recomendada${wins > 1 ? 's' : ''}</span>` : '')
      + (tests ? `${wins ? ' ' : ''}<span class="chip explore">${tests} de prueba</span>` : '')
    : live ? '<span class="meta">Empezado</span>' : fav ? `<span class="meta">${esc(fav[0])} ${pctx(fav[1])}</span>` : '';
  return `<details class="game" data-k="g-${esc(p)}"${(wins || tests) && !live ? ' open' : ''}><summary><div><b>${esc(p)}</b><p class="meta">${esc(time)}${live ? ' · ya ha empezado' : ''} · ${rs.length} cuota${rs.length === 1 ? '' : 's'}</p></div>
      <div class="r">${right}</div></summary>
    ${c ? `<details class="why" data-k="f-${esc(p)}"><summary class="link">Ficha del partido</summary>${ficha(c)}</details>`
      : rs.some(isFut) ? `<details class="why" data-k="f-${esc(p)}"><summary class="link">Ficha del partido</summary>${futFicha(rs.find(isFut), false)}</details>` : ''}
    ${rs.length ? `<ul class="list">${rs.map(optionRow).join('')}</ul>` : '<p class="meta">Sin cuotas de este partido.</p>'}</details>`;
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
  <h4>${P.futbol ? 7 : 6}. El importe</h4><p class="meta">Kelly fraccionado (${dec(P.kelly, 2)}) sobre tu banca: la parte que la hace crecer más rápido, reducida para aguantar los errores de la probabilidad. Mínimo ${eur(P.min_stake)}; si el Kelly fraccionado no llega pero el completo sí, se apuesta el mínimo.</p>
  <h4>${P.futbol ? 8 : 7}. La evidencia</h4><ul>
    <li>En 5.478 partidos de fútbol europeo, Betfair predijo mejor que ocho casas tradicionales, y apostar en la casa cuando pagaba más que Betfair dio rentabilidad por encima de la media, a veces positiva (Franck, Verbeek y Nüesch, 2010, <i>International Journal of Forecasting</i>).</li>
    <li>Nuestro backtest de la NBA (nov–dic 2026, Ganador del partido): la regla batió a la cuota de cierre un +8,9 % de media en 19 apuestas (intervalo del 95 %: +3,7 % a +15,1 %). Poca muestra: tu registro la sigue validando.</li>
    ${P.futbol ? '<li>Nuestro backtest del fútbol: sin la oferta, la regla no gana al cierre; con el pago anticipado, sí, en las 8 ligas: +3,9 % de media en 700 apuestas con Betfair (2024-26) y +4,0 % en 3.696 con Pinnacle (2019-26). Toda la ventaja es la oferta: si bet365 la quita, no hay apuesta.</li>' : ''}
    <li>Las ineficiencias de las casas en fútbol aparecen en temporadas sueltas, pero no se repiten de forma sistemática por liga (Winkelmann et al., 2024, <i>Journal of Sports Economics</i>). Por eso cada regla se mide por temporada y con dos referencias antes de recomendarla.</li></ul>
  <h4>${P.futbol ? 9 : 8}. Los riesgos</h4><ul>
    <li>Ganar a la larga no es ganar cada día: con cuotas de 2 a 3 se pierde la mitad de las veces o más.</li>
    <li>Las cuotas cambian. Si ${esc(BOOK)} ya no paga la mínima, no apuestes; si paga bastante más que en el informe, desconfía: suele ser una noticia que Betfair ya ha descontado.</li>
    <li>Las casas limitan las cuentas que ganan de forma sistemática (Kaunitz, Zhong y Kreiner, 2017).</li></ul>`;
}

function saveForm(r) {
  const s = led.plan.get(r.id) || stakeFor(r, Math.max(led.bank.actual, 0))[0];
  return `<form class="save" data-id="${esc(r.id)}" aria-label="Guardar apuesta">
    <div class="fields"><label class="f">Cuota que te dan<input name="cuota" inputmode="decimal" autocomplete="off" value="${dec(r.cuota)}"></label>
      <label class="f">Apuesta (€)<input name="stake" inputmode="decimal" autocomplete="off" value="${dec(r.veredicto === 'ganadora' && s ? s : planInfo.min_stake)}"></label></div>
    <p class="hint" aria-live="polite"></p>
    <div class="row"><button type="button" class="btn quiet" data-cancel>Cancelar</button><button type="submit" class="btn">Guardar</button></div></form>`;
}
function hint(f) {
  const r = byId.get(f.dataset.id), c = num(f.elements.cuota.value), s = num(f.elements.stake.value), out = f.querySelector('.hint');
  if (!(c > 1)) { out.textContent = 'Escribe la cuota que te ofrece la casa (mayor que 1).'; out.className = 'hint bad'; return; }
  if (!(s > 0)) { out.textContent = 'Escribe cuánto has apostado, en euros.'; out.className = 'hint bad'; return; }
  const ev = evAt(r, c), msgs = [], up = c > r.cuota * UP_ALARM, over = led.saved && s > led.bank.disponible + 0.005;
  if (over) msgs.push(`Es más de lo que tienes libre (${eur(Math.max(led.bank.disponible, 0))}).`);
  if (started(r)) msgs.push('El partido ya ha empezado: la ventaja se calculó para antes del inicio.');
  if (up) msgs.push(`La cuota ha subido desde el informe (${dec(r.cuota)}). Suele ser una noticia, como una baja, que Betfair ya ha descontado: la ventaja puede no existir.`);
  const lo = minEvOf(r);
  msgs.push(ev < lo ? `Con esta cuota, la ventaja según el mercado es ${sgnp(ev)}: por debajo del mínimo.`
    : `Ventaja según el mercado con esta cuota: ${sgnp(ev)}.`);
  out.className = 'hint' + (ev < lo || up || over || started(r) ? ' bad' : '');
  out.textContent = msgs.join(' ');
}

// Pruebas del día: misma tarjeta que las recomendadas, con el importe mínimo
function exploreSection() {
  if (!led.saved || led.ph.pausa) return '';
  const picks = rows.filter(r => led.explore.has(r.id)).sort((a, b) => Date.parse(a.inicio_utc) - Date.parse(b.inicio_utc));
  const head = `<h2>De prueba</h2><p class="meta">Apuestas de prueba con el mínimo (${eur(planInfo.min_stake)}): la lógica de las recomendadas donde aún no hay pruebas (el Ganador con poca ventaja y las líneas de hándicap y puntos${planInfo.futbol ? ' de la NBA y, en fútbol, el resultado final con el pago anticipado' : ''}). Sirven para medir qué funciona; no cuentan en la validación de las recomendadas.</p>`;
  if (picks.length) return head + picks.map(pickCard).join('');
  const left = rows.filter(r => r.veredicto === 'explorar' && !started(r)).length;
  return head + `<p class="meta" style="margin-top:12px">${left ? `Hay ${left} cuota${left > 1 ? 's' : ''} de prueba, pero ya hay otra apuesta del mismo tipo en su partido o se llegó al máximo de pruebas del día.` : 'Hoy ninguna cuota pasa los filtros de prueba.'}</p>`;
}
// Fútbol: los partidos de las cinco grandes ligas por liga, con el resultado final (1, X, 2) de cada uno
function footballSection(gs) {
  if (!planInfo.futbol) return '';
  const head = `<h2>Fútbol</h2><p class="meta">Resultado final de las cinco grandes ligas, con el pago anticipado de ${esc(BOOK)}: si tu equipo se pone dos goles por delante, la apuesta se cobra como ganada aunque luego no gane.`;
  if (!gs.length) return head + ' Hoy no hay partidos en las próximas horas con cuotas del día (se piden una vez al día, si hay partidos).</p>';
  const at = gs[0][1][0].cuotas_de, leagues = new Map();
  for (const g of gs) { const l = g[1][0].liga || 'Otras ligas'; if (!leagues.has(l)) leagues.set(l, []); leagues.get(l).push(g); }
  return head + ` Las cuotas se piden una vez al día${at ? ` (estas, ${esc(when(at))})` : ''}: antes de apostar, comprueba que ${esc(BOOK)} sigue pagando la mínima y que el partido muestra «Pago anticipado».</p>`
    + [...leagues].map(([l, xs]) => `<h3 class="league">${esc(l)}</h3>${xs.map(gameBox).join('')}`).join('');
}
// «Qué funciona»: CLV de cada tipo de señal en el registro diario (signals.summary)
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
  refreshLedger();
  const keep = openState();
  const {bank, ph, plan} = led;
  $('when').textContent = `Actualizado ${UPDATED}`;
  $('bank').innerHTML = `Banca<b>${eur(bank.actual)}</b>`;
  const notes = [], age = planInfo.generado ? (Date.now() - Date.parse(planInfo.generado)) / 36e5 : 0;
  if (age > STALE_H && rows.some(r => !started(r)))
    notes.push(`Las cuotas son de hace ${Math.floor(age)} h y pueden haber cambiado: antes de apostar, comprueba en ${esc(BOOK)} que siguen en la mínima o más.${planInfo.actualizar ? ` <a href="${esc(planInfo.actualizar)}" target="_blank" rel="noopener">Actualizar ahora</a>` : ''}`);
  notes.push(...ph.revisiones.map(esc));
  $('notice').innerHTML = notes.map(t => `<p class="warn">${ICON.aviso}<span>${t}</span></p>`).join('');
  const wins = rows.filter(r => r.veredicto === 'ganadora');
  let head = `<h2>Recomendadas</h2><p class="meta">Cumplen la regla validada: a la larga dejan beneficio. Cada una, por separado, puede perder.</p>`;
  if (!led.saved) {
    $('plan').innerHTML = head + `<form class="card" id="setup" novalidate><h3>¿Con cuánto empiezas?</h3>
      <p class="meta">Los importes se calculan sobre tu banca. Se guarda solo en este dispositivo.</p>
      <div class="fields" style="grid-template-columns:1fr"><label class="f">Banca inicial (€)<input name="banca" inputmode="decimal" autocomplete="off" value="${dec(planInfo.banca_nominal)}"></label></div>
      <p class="hint bad" aria-live="polite"></p>
      <button type="submit" class="btn">Empezar</button></form>`;
  } else if (ph.pausa) {
    $('plan').innerHTML = head + `<div class="card"><h3>En pausa</h3><p class="meta">${esc(ph.fase)}.</p></div>`;
  } else {
    const picks = rows.filter(r => plan.has(r.id)).sort((a, b) => Date.parse(a.inicio_utc) - Date.parse(b.inicio_utc) || b.score - a.score);
    const late = wins.filter(started).length, small = wins.filter(r => r.en_plan && !started(r) && !plan.has(r.id)).length;
    const why = small ? `Hay ${small} recomendada${small > 1 ? 's' : ''}, pero con tu banca el importe no llega al mínimo de ${eur(planInfo.min_stake)} o ya tienes bastante en juego.`
      : late && late === wins.length ? `${late > 1 ? 'Las recomendadas de hoy ya han' : 'La recomendada de hoy ya ha'} empezado.`
      : `Ninguna cuota de ${esc(BOOK)} del Ganador del partido paga al menos un ${pctx(planInfo.min_ev)} más de lo que vale en Betfair.`;
    $('plan').innerHTML = head + (picks.length ? picks.map(pickCard).join('')
      : `<div class="card"><h3>Hoy no hay apuesta recomendada</h3><p class="meta">${why}</p><p class="meta">Próxima revisión ${nextRun()}. Abajo tienes todas las cuotas con su análisis.</p></div>`);
  }
  $('explore').innerHTML = exploreSection();
  $('appbank').innerHTML = appBank();
  const gs = games(), futGame = g => g[1].length > 0 && isFut(g[1][0]);
  const nba = gs.filter(g => !futGame(g)), fut = gs.filter(futGame);
  $('all').innerHTML = (nba.length ? `<h2>Todas las cuotas${fut.length ? ' de la NBA' : ''}</h2><p class="meta">Por partido: el Ganador y la línea principal de hándicap y de puntos, y las líneas alternativas donde alguien ve valor. Cada una lleva su veredicto; toca para ver el análisis.</p>${nba.map(gameBox).join('')}`
    : `<div class="card"><h3>No hay partidos ${fut.length ? 'de la NBA ' : ''}en las próximas horas</h3></div>`) + footballSection(fut);
  $('methodBody').innerHTML = method();
  reopen(keep);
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
    if (!(v > 0)) { f.querySelector('.hint').textContent = 'Escribe una cantidad en euros, por ejemplo 10 o 12,50.'; f.elements.banca.focus(); return; }
    if (persist({banca_inicial: round2(v), apuestas: []})) render();
    return;
  }
  if (!f.classList.contains('save')) return;
  const r = byId.get(f.dataset.id), c = num(f.elements.cuota.value), s = num(f.elements.stake.value);
  if (!(c > 1)) { f.elements.cuota.focus(); return; }
  if (!(s > 0)) { f.elements.stake.focus(); return; }
  const store = loadStore() || {banca_inicial: planInfo.banca_nominal, apuestas: []};
  store.apuestas.push(newBet(r, round2(c), round2(s)));
  if (!persist(store)) return;
  render();
  const done = document.querySelector(`#p-${CSS.escape(r.id)} .done, #o-${CSS.escape(r.id)} .done`);
  if (done) { done.scrollIntoView({block: 'nearest'}); done.querySelector('a')?.focus({preventScroll: true}); }
  $('status').textContent = `Guardada: ${selLabel(r.seleccion)}, ${eur(round2(s))} a ${dec(round2(c))}.`;
});
window.addEventListener('storage', e => { if (e.key === STORE_KEY) render(); });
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
# Veredicto -> categoría del registro de apuestas (para comparar en «Mis apuestas» cómo le va a cada tipo)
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


def _page(template: str, title: str, nav: str) -> str:
    return (template.replace("{title}", title).replace("{css}", _CSS).replace("__NAV__", _nav(nav))
            .replace("__LEDGER__", _LEDGER_JS).replace("__UI__", _UI_JS.replace("__ICONS__", _json(_ICONS))))


def write_html(df: pd.DataFrame, path: Path, meta: str, book: str, cards: list[dict], state: dict,
               signals: dict | None = None) -> Path:
    """Página «Hoy»: las recomendadas del plan y las apuestas de prueba arriba y, por partido, todas las cuotas de
    `candidates` con su veredicto, su análisis y la ficha del partido (`cards`). `state` lleva las reglas (banca
    nominal, Kelly, mínimos, hora de generación y de las próximas ejecuciones); el plan lo marcan `en_plan` y
    `en_explorar` y la página calcula el importe con la banca que el usuario tiene en su navegador. `signals` es el
    resumen del registro de señales (`signals.summary`) para la tabla «Qué funciona». `meta` empieza por la fecha y
    hora del informe."""
    web = candidates(df, max_odds=state.get("max_odds", 5.0)).reindex(columns=_PAGE_COLS)
    data = web.to_json(orient="records", force_ascii=False).replace("</", "<\\/")
    stamp = meta.split("|")[0].strip()
    html = (_page(_TEMPLATE, "Hoy · Valor NBA", "hoy")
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
    apuntar las de este informe, para que la tabla «Qué funciona» y «La app con 100 €» salgan con ellas."""
    html = path.read_text(encoding="utf-8")
    tag = '<script id="signals" type="application/json">'
    i = html.index(tag) + len(tag)
    j = html.index("</script>", i)  # _json escribe «<\/»: el JSON no puede cerrar el script
    path.write_text(html[:i] + _json(signals) + html[j:], encoding="utf-8")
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
// Fútbol: el resultado final (1X2) se liquida solo con los goles y, con el pago anticipado, con la máxima ventaja
const isFootball = info => !!info && info.deporte === 'futbol' && info.kind === '1x2';
const autoSettles = info => !!info && (isFootball(info) || (AUTO_KINDS.includes(info.kind) && info.period === 'game'));
function gradeFootball(info, game) {
  const k1 = String(info.home), k2 = String(info.away), pts = game.pts || {};
  if (pts[k1] == null || pts[k2] == null) return null;
  const g1 = +pts[k1], g2 = +pts[k2], detail = `${g1}-${g2} (local-visitante)`;
  if (info.outcome === 'X') return [g1 === g2 ? 'ganada' : 'perdida', detail];
  const home = String(info.team) === k1, mine = home ? g1 : g2, theirs = home ? g2 : g1;
  if (mine > theirs) return ['ganada', detail];
  if (!info.early2) return ['perdida', detail];
  // Pago anticipado: no ganó, pero se cobra si llegó a ir dos goles por delante
  const lead = game.max_lead ? game.max_lead[String(info.team)] : null;
  if (lead == null) return null;
  return lead >= 2 ? ['ganada', `${detail} · pago anticipado (llegó a ir ${lead} goles arriba)`]
    : ['perdida', `${detail} · ventaja máxima de ${lead}`];
}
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
  if (!game || !autoSettles(info)) return null;
  if (isFootball(info)) return gradeFootball(info, game);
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
// Probabilidad de cierre sin margen: la cuota de cierre de la selección frente a las del resto de su mercado
// (multiplicativo, como en el backtest). null si falta alguna.
function closingProb(cierre, b) {
  const pre = `${b.fixture_id}|${b.market_id}|`, mine = +cierre[pre + b.outcome_id];
  if (!(mine > 1)) return null;
  let inv = 0, n = 0;
  for (const k in cierre) if (k.startsWith(pre) && +cierre[k] > 1) { inv += 1 / cierre[k]; n++; }
  return n >= 2 ? (1 / mine) / inv : null;
}
// CLV: lo que valía tu cuota con la probabilidad de cierre sin margen (más la oferta +20 o el pago anticipado, que
// también cobran).
// Comparar con la cuota de cierre tal cual (cuota / cierre − 1) lo infla con todo el margen de la casa.
const clvOf = b => b.p_cierre > 0 ? (+b.p_cierre + (+b.p_extra || 0)) * b.cuota - 1 : null;
// Liquida las pendientes con resultados.json y completa la cuota y la probabilidad de cierre. Devuelve cuántas
// apuestas cambió.
function applyResults(store, res) {
  let n = 0;
  for (const b of store.apuestas) {
    let changed = false;
    const close = res.cierre ? res.cierre[`${b.fixture_id}|${b.market_id}|${b.outcome_id}`] : null;
    if (b.cuota_cierre == null && close > 0) { b.cuota_cierre = +close; changed = true; }
    if (b.p_cierre == null && b.cuota_cierre > 0 && res.cierre) {
      const p = closingProb(res.cierre, b);
      if (p != null) { b.p_cierre = Math.round(p * 1e4) / 1e4; changed = true; }
    }
    if (b.estado === 'pendiente') {
      const g = gradeBet(parseInfo(b.liquidacion), res.partidos ? res.partidos[b.game_id] : null);
      if (g) { setResult(b, g[0], g[1]); changed = true; }
    }
    n += changed;
  }
  return n;
}
/* grading:end */
// Apuesta de fútbol: la guardada con su deporte o, en las antiguas, la que se liquida como resultado final de fútbol
const isFutBet = b => b.deporte === 'futbol' || (!b.deporte && isFootball(parseInfo(b.liquidacion)));
function loadStore() {
  try { const s = JSON.parse(localStorage.getItem(STORE_KEY)); return s && Array.isArray(s.apuestas) ? s : null; }
  catch { return null; }
}
const saveStore = s => localStorage.setItem(STORE_KEY, JSON.stringify(s));
const eur = x => (+x).toFixed(2).replace('.', ',') + ' €';
const fmtPct = (x, d = 1) => (x >= 0 ? '+' : '−') + Math.abs(x * 100).toFixed(d).replace('.', ',') + '\u00a0%';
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
  const clvs = st.map(clvOf).filter(x => x != null);
  return {apuestas: bets.length, liquidadas: st.length, pendientes: bets.length - st.length,
          apostado: round2(staked), beneficio: round2(profit), roi: staked ? profit / staked : 0,
          acierto: dec.length ? dec.filter(b => b.estado === 'ganada').length / dec.length : 0,
          beneficio_esperado: round2(sum(st, b => (+b.ev || 0) * b.stake)),
          clv: clvs.length ? clvs.reduce((s, x) => s + x, 0) / clvs.length : null};
}
// Notas permitidas según la experiencia acumulada y avisos de revisión. La validación, la pausa por CLV y las revisiones
// miran solo las recomendadas (lo que propone la app): las pruebas y las que eliges tú se miden aparte. La pausa por banca
// mira todo el dinero.
const isPlanBet = b => (b.categoria || 'recomendada') === 'recomendada';
function phaseOf(bets, bank, rules) {
  const s = summarize(bets.filter(isPlanBet)), n = s.liquidadas, v = rules.validation_bets ?? 50, reviews = [];
  let notas = ['A', 'B'], fase, validacion = null;
  if (bank.actual <= 0.5 * bank.inicial) {
    notas = [];
    fase = `Pausa: la banca (${eur(bank.actual)}) ha caído a la mitad de la inicial. Antes de seguir, mira en Mis apuestas qué tipo de apuesta está perdiendo`;
  } else if (n < v) {
    fase = `Validación: ${n}/${v} recomendadas terminadas`;
    validacion = [n, v];
  } else if (s.clv != null && s.clv < 0) {
    notas = [];
    fase = `Pausa: tras ${n} apuestas, tus cuotas valen de media ${fmtPct(s.clv)} frente a la de cierre; la ventaja no se confirma`;
  } else fase = 'Crecimiento: tus cuotas baten de media a la de cierre';
  if (bank.caida >= 0.30)
    reviews.push(`La banca está un ${Math.round(bank.caida * 100)} % por debajo de su máximo (${eur(bank.maximo)}). Mira en «Tu criterio frente al de la app» qué tipo de apuesta está perdiendo.`);
  if (n && n % 50 === 0)
    reviews.push(`Revisión de ${n} recomendadas: rentabilidad ${fmtPct(s.roi)}, frente al cierre ${s.clv == null ? '–' : fmtPct(s.clv)}. Compárala con el beneficio esperado (la línea discontinua del gráfico).`);
  if (n >= 30 && s.clv != null && s.clv < -0.02)
    reviews.push(`Tus cuotas quedan un ${(Math.abs(s.clv) * 100).toFixed(1).replace('.', ',')} % por debajo de la de cierre: apuesta antes, en cuanto sale el informe.`);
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
<h2 id="histH">Historial</h2><ul class="list" id="hist"></ul><button type="button" class="btn quiet" id="more" hidden></button>
<details class="more" id="breakBox" open><summary>Tu criterio frente al de la app</summary><div id="breaks"></div></details>
<details class="more"><summary>Banca y copia de seguridad</summary>
  <form id="bankForm"><div class="fields" style="grid-template-columns:1fr;margin-top:4px"><label class="f">Banca inicial (€)<input id="banca" name="banca" inputmode="decimal" autocomplete="off"></label></div>
    <button type="submit" class="btn quiet">Guardar banca</button></form>
  <div class="row" style="margin-top:12px"><button type="button" class="btn quiet" id="export">Exportar copia</button>
    <button type="button" class="btn quiet" id="importBtn">Importar copia</button><input type="file" id="import" accept="application/json,.json" hidden></div>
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
let results = null, resultsNote = 'cargando resultados…', showAll = false;
const ESTADO = {ganada: 'Ganada', perdida: 'Perdida', devuelta: 'Anulada', pendiente: 'Pendiente'};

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
  const fin = real.at(-1), c = fin >= 0 ? 'var(--good)' : 'var(--bad)';
  return `<div class="card"><p class="meta">Beneficio acumulado · línea discontinua: el esperado</p>
    <svg viewBox="0 0 ${w} ${h}" style="width:100%;height:auto;margin-top:8px" role="img" aria-label="Beneficio acumulado: ${signedEur(fin)}; esperado ${signedEur(exp.at(-1))}">
    <line x1="0" x2="${w}" y1="${y(0).toFixed(1)}" y2="${y(0).toFixed(1)}" stroke="var(--line)" stroke-width="1"/>
    <text x="${pad}" y="${Math.max(y(0) - 6, 24).toFixed(1)}" fill="var(--muted)" font-size="24">0 €</text>
    <polyline points="${pts(exp)}" fill="none" stroke="var(--muted)" stroke-width="1.5" stroke-dasharray="5 5"/>
    <polyline points="${pts(real)}" fill="none" stroke="${c}" stroke-width="2.5" stroke-linejoin="round"/>
    <text x="${w - pad}" y="${Math.min(Math.max(y(fin) - 10, 26), h - 4).toFixed(1)}" fill="${c}" font-size="26" font-weight="600" text-anchor="end">${signedEur(fin)}</text></svg></div>`;
}

function breakdown(st, keyOf, label) {
  const groups = new Map();
  for (const b of st) { const k = keyOf(b) || 'sin dato'; if (!groups.has(k)) groups.set(k, []); groups.get(k).push(b); }
  const rows = [...groups].map(([k, bs]) => [k, summarize(bs)]).sort((a, b) => b[1].apostado - a[1].apostado);
  return `<h2>${label}</h2><ul class="list">${rows.map(([k, s]) => `<li><div>${esc(k)}<p class="meta">${plural(s.liquidadas, 'apuesta', 'apuestas')} · CLV ${s.clv == null ? '–' : pctx(s.clv, 1)}</p></div>
    <div class="r"><b class="${tone(s.beneficio)}">${signedEur(s.beneficio)}</b><p class="meta">yield ${pctx(s.roi, 1)}</p></div></li>`).join('')}</ul>`;
}

const withCatOf = bs => bs.map(b => ({...b, categoria: b.categoria || 'recomendada'}));
const isAuto = b => autoSettles(parseInfo(b.liquidacion));
// Marcar a mano solo cuando el partido ya ha podido acabar; las que se liquidan solas, si los resultados tardan
const HOUR = 36e5;
function canMark(b) {
  if (b.estado !== 'pendiente') return false;
  const t = Date.parse(b.inicio_utc), now = Date.now();
  if (!isAuto(b)) return !(t > now - 2.5 * HOUR);
  return !(t > now - 4 * HOUR) || (!results && !(t > now - 2.5 * HOUR));
}
function betRow(b) {
  const right = b.estado === 'pendiente' ? `<b>${eur(b.stake)}</b><p class="meta">a ${dec(b.cuota)}</p>`
    : `<b class="${tone(b.beneficio)}">${b.estado === 'devuelta' ? '0,00 €' : signedEur(+b.beneficio)}</b><p class="meta">${ESTADO[b.estado] || esc(b.estado)}</p>`;
  const c = clvOf(b), clv = b.cuota_cierre > 0 ? ` · cierre ${dec(b.cuota_cierre)}${c == null ? '' : ` (CLV ${pctx(c, 1)})`}` : '';
  const mark = canMark(b), note = b.estado !== 'pendiente' ? ''
    : mark ? (isAuto(b) ? 'El resultado tarda en llegar: puedes marcarla tú.' : 'Este mercado no se liquida solo: márcala según el resultado.')
    : isAuto(b) ? '' : 'Este mercado no se liquida solo: podrás marcarla cuando acabe el partido.';
  const acts = mark
    ? `<div class="row" style="margin-top:10px"><button type="button" class="btn quiet" data-act="ganada">Ganada</button>
       <button type="button" class="btn quiet" data-act="perdida">Perdida</button><button type="button" class="btn quiet" data-act="devuelta">Anulada</button></div>` : '';
  return `<li style="display:block" data-uid="${esc(b.uid)}"><details data-k="b-${esc(b.uid)}"><summary style="display:flex;justify-content:space-between;gap:12px">
      <div><b>${esc(selLabel(b.seleccion))}</b><p class="meta">${esc(b.partido)} · ${esc(when(b.inicio_utc))}</p></div><div class="r">${right}</div></summary>
      <p class="meta" style="margin-top:8px">${esc(mktLabel(b.mercado))} · cuota ${dec(b.cuota)} · ${eur(b.stake)} · ventaja ${pctx(+b.ev || 0, 1)}${clv}</p>
      ${b.detalle && b.detalle !== 'manual' ? `<p class="meta">Resultado: ${esc(b.detalle)}</p>` : ''}
      <div class="links">${b.detalle === 'manual' ? '<button type="button" class="link" data-act="reabrir">Deshacer resultado</button>' : '<span></span>'}
        <button type="button" class="link" data-act="borrar" style="color:var(--bad)">Borrar</button></div></details>
    ${note ? `<p class="meta" style="margin-top:8px">${note}</p>` : ''}${acts}</li>`;
}

function render() {
  const keep = openState();
  const bets = store.apuestas, bank = bankState(store), s = summarize(bets), ph = phaseOf(bets, bank, RULES);
  const st = bets.filter(b => SETTLED.includes(b.estado)).sort(bySettleOrder);
  const won = st.filter(b => b.estado === 'ganada').length, lost = st.filter(b => b.estado === 'perdida').length;
  $('sub').textContent = resultsNote;
  $('kpis').innerHTML = [[eur(bank.actual), 'Banca', ''], [signedEur(s.beneficio), 'Beneficio', tone(s.beneficio)],
    [s.clv == null ? '–' : pctx(s.clv, 1), 'CLV medio', tone(s.clv || 0)]]
    .map(([v, t, c]) => `<div><span>${t}</span><b class="${c}">${v}</b></div>`).join('');
  $('record').textContent = (st.length ? `${won} ganadas · ${lost} perdidas · yield ${pctx(s.roi, 1)} (beneficio / apostado)` : 'Aún no hay apuestas terminadas')
    + (bank.en_juego ? ` · ${eur(bank.en_juego)} en juego` : '');
  $('phase').textContent = ph.validacion ? `Validación de las recomendadas: ${ph.validacion[0]} de ${ph.validacion[1]}` : ph.fase;
  $('notice').innerHTML = ph.revisiones.map(t => `<p class="warn">${ICON.aviso}${esc(t)}</p>`).join('');
  $('chart').innerHTML = chart(st);
  const pend = bets.filter(b => b.estado === 'pendiente').sort(bySettleOrder), hist = [...st].reverse();
  $('pendH').hidden = $('pend').hidden = !pend.length;
  $('pend').innerHTML = pend.map(betRow).join('');
  $('histH').hidden = !hist.length && !pend.length ? false : !hist.length;
  $('hist').innerHTML = (showAll ? hist : hist.slice(0, 10)).map(betRow).join('')
    || (pend.length ? '' : '<li class="meta" style="display:block">Aún no has guardado apuestas. En <a href="index.html">Hoy</a>, pulsa «Ya la he apostado» después de apostar.</li>');
  $('more').hidden = showAll || hist.length <= 10;
  $('more').textContent = `Ver todas (${hist.length})`;
  // Validación: cómo van las recomendadas frente a las que eliges tú
  const CATN = {recomendada: 'Recomendadas (las que propone la app)', explorar: 'De prueba (con el mínimo)',
                mercado: 'Con algo de valor, sin validar', modelo: 'Solo el modelo', sin_valor: 'Sin valor según el mercado'};
  const TIPO = {ganador: 'Ganador con poca ventaja', principal: 'Línea principal de hándicap o puntos',
                alternativa: 'Línea alternativa de hándicap o puntos', futbol: 'Fútbol: resultado final con el pago anticipado'};
  const tests = withCatOf(st).filter(b => b.categoria === 'explorar');
  const LUZ = {buena: 'Semáforo verde (buenas)', dudas: 'Semáforo amarillo (con dudas)', evitar: 'Semáforo rojo (evitar)'};
  const withCat = withCatOf(st);
  $('breakBox').hidden = !st.length;
  $('breaks').innerHTML = !st.length ? '' : breakdown(withCat, b => CATN[b.categoria] || b.categoria, 'Por tipo')
    + (tests.length ? breakdown(tests, b => TIPO[b.tipo] || 'Sin tipo', 'Pruebas, por tipo') : '')
    + (st.some(isFutBet) ? breakdown(st, b => isFutBet(b) ? 'Fútbol' : 'NBA', 'Por deporte') : '')
    + (st.some(b => b.semaforo) ? breakdown(st.filter(b => b.semaforo), b => LUZ[b.semaforo] || b.semaforo, 'Por semáforo') : '')
    + (st.length >= 5 ? breakdown(st, b => mktLabel(b.mercado), 'Por mercado') : '');
  if (document.activeElement !== $('banca')) $('banca').value = dec(store.banca_inicial);
  reopen(keep);
}

document.querySelector('main').addEventListener('click', e => {
  const btn = e.target.closest('button[data-act]'); if (!btn) return;
  const uid = btn.closest('li[data-uid]').dataset.uid, b = store.apuestas.find(x => x.uid === uid), act = btn.dataset.act;
  if (!b) return;
  const before = JSON.stringify(store);
  const undo = () => { store = JSON.parse(before); if (persist()) render(); };
  let msg;
  if (act === 'borrar') {
    const effect = b.estado === 'pendiente' ? '' : ` Tu banca cambiará en ${signedEur(-(+b.beneficio || 0))}.`;
    if (!confirm(`¿Borrar «${selLabel(b.seleccion)}» (${b.partido})?${effect}`)) return;
    store.apuestas = store.apuestas.filter(x => x !== b);
    store.borradas = [...new Set([...(store.borradas || []), b.uid])];
    msg = 'Apuesta borrada';
  } else if (act === 'reabrir') { setResult(b, 'pendiente', ''); msg = 'Vuelve a estar pendiente'; }
  else { setResult(b, act, 'manual'); msg = `Marcada como ${ESTADO[act].toLowerCase()}`; }
  if (persist()) { render(); toast(msg, undo); }
});
$('more').addEventListener('click', () => { showAll = true; render(); });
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
// Importar combina por uid: no duplica, una liquidada sustituye a su copia pendiente y no revive las borradas.
$('importBtn').addEventListener('click', () => $('import').click());
const validBet = b => b && typeof b.uid === 'string' && b.uid && +b.stake > 0 && +b.cuota > 1 && Object.hasOwn(ESTADO, b.estado);
$('import').addEventListener('change', async e => {
  const file = e.target.files[0]; e.target.value = '';
  if (!file) return;
  let data;
  try { data = JSON.parse(await file.text()); } catch { data = null; }
  if (!data || !Array.isArray(data.apuestas)) { alert('Ese archivo no es una copia de Mis apuestas.'); return; }
  if (!loadStore() && data.banca_inicial > 0) store.banca_inicial = +data.banca_inicial;
  const gone = new Set(store.borradas || []), idx = new Map(store.apuestas.map((b, i) => [b.uid, i]));
  let added = 0, updated = 0, bad = 0;
  for (const raw of data.apuestas) {
    if (!validBet(raw)) { bad++; continue; }
    if (gone.has(raw.uid)) continue;
    const b = {...raw, stake: +raw.stake, cuota: +raw.cuota};
    if (b.estado !== 'pendiente') setResult(b, b.estado, b.detalle);
    if (!idx.has(b.uid)) { idx.set(b.uid, store.apuestas.push(b) - 1); added++; }
    else {
      const cur = store.apuestas[idx.get(b.uid)];
      if (cur.estado === 'pendiente' && b.estado !== 'pendiente') { store.apuestas[idx.get(b.uid)] = {...cur, ...b}; updated++; }
    }
  }
  if (results) applyResults(store, results);
  if (persist()) {
    render();
    toast(`Copia importada: ${plural(added, 'nueva', 'nuevas')}, ${plural(updated, 'actualizada', 'actualizadas')}${bad ? `, ${plural(bad, 'descartada por datos incompletos', 'descartadas por datos incompletos')}` : ''}.`);
  }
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


_MANIFEST = {
    "name": "Valor NBA", "short_name": "Valor NBA", "lang": "es",
    "description": "Apuestas de valor de la NBA: bet365 frente a Betfair, y tu registro.",
    "start_url": "./index.html", "scope": "./", "display": "standalone",
    "background_color": "#0D1014", "theme_color": "#0D1014",
    "icons": [
        {"src": "icons/icon-192.png", "sizes": "192x192", "type": "image/png"},
        {"src": "icons/icon-512.png", "sizes": "512x512", "type": "image/png"},
        {"src": "icons/maskable-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
    ],
}

# Primero la red (las cuotas cambian cada hora); la caché solo sirve sin conexión.
_SERVICE_WORKER = """const CACHE = 'valor-nba-v1';
const SHELL = ['./', 'index.html', 'apuestas.html', 'manifest.webmanifest', 'icons/icon-192.png'];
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
    """Manifiesto y service worker: la web se instala en el móvil como una app (los iconos están en docs/icons)."""
    (site / "manifest.webmanifest").write_text(json.dumps(_MANIFEST, ensure_ascii=False, indent=1), encoding="utf-8")
    (site / "sw.js").write_text(_SERVICE_WORKER, encoding="utf-8")
