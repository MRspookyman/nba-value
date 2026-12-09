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
<link href="https://fonts.googleapis.com/css2?family=Barlow+Condensed:wght@500;700&family=Barlow:wght@400;600&display=swap" rel="stylesheet">
<style>
:root{--court:#E9EEF3;--ink:#13233F;--muted:#5A6B82;--line:#C8D2DE;--sheet:#FFFFFF;--edge:#167A55;--edge-soft:#D7EFE4;--short:#B4412F;--ball:#E36F26}
*{box-sizing:border-box}
body{margin:0;background:var(--court);color:var(--ink);font:15px/1.45 Barlow,system-ui,sans-serif}
.wrap{max-width:1100px;margin:0 auto;padding:28px 20px 60px}
h1{font:700 44px/1 "Barlow Condensed",sans-serif;margin:0;letter-spacing:.2px}
.sub{color:var(--muted);margin:6px 0 22px}
.controls{display:flex;flex-wrap:wrap;gap:14px 26px;align-items:center;background:var(--sheet);border:1px solid var(--line);border-radius:10px;padding:14px 18px;position:sticky;top:0;z-index:2}
.controls label{display:flex;gap:8px;align-items:center;color:var(--muted)}
.controls output{font:700 18px "Barlow Condensed",sans-serif;color:var(--ink);min-width:48px}
input[type=search]{border:1px solid var(--line);border-radius:6px;padding:6px 10px;font:inherit;min-width:220px}
input[type=range]{accent-color:var(--ball)}
.seg{display:inline-flex;border:1px solid var(--line);border-radius:6px;overflow:hidden}
.seg button{border:0;background:none;padding:6px 12px;font:inherit;color:var(--muted);cursor:pointer}
.seg button[aria-pressed=true]{background:var(--ink);color:#fff}
:focus-visible{outline:2px solid var(--ball);outline-offset:2px}
.game{margin-top:26px}
.game h2{display:flex;align-items:baseline;gap:12px;font:700 26px/1 "Barlow Condensed",sans-serif;margin:0 0 8px}
.game h2 small{font:400 15px Barlow,sans-serif;color:var(--muted)}
.game h2 a{margin-left:auto;font:400 14px Barlow,sans-serif;color:var(--muted)}
table{width:100%;border-collapse:collapse;background:var(--sheet);border:1px solid var(--line);border-radius:10px;overflow:hidden}
th{font-weight:600;color:var(--muted);text-align:left;padding:8px 12px;border-bottom:1px solid var(--line);font-size:13px}
td{padding:9px 12px;border-bottom:1px solid var(--court);vertical-align:middle}
tr:last-child td{border-bottom:0}
td.num{font:500 19px "Barlow Condensed",sans-serif;text-align:right;white-space:nowrap}
th.num{text-align:right}
.sel{font-weight:600}
.mkt{color:var(--muted);font-size:13px}
.ev{font:700 20px "Barlow Condensed",sans-serif;text-align:right}
.ev.pos{color:var(--edge)} .ev.neg{color:var(--short)}
.gap{position:relative;height:22px;min-width:160px}
.gap .track{position:absolute;left:0;right:0;top:10px;height:2px;background:var(--line)}
.gap .span{position:absolute;top:7px;height:8px;border-radius:4px;background:var(--edge-soft)}
.gap .span.neg{background:#F3DAD5}
.gap .fair,.gap .book{position:absolute;top:4px;width:14px;height:14px;margin-left:-7px;border-radius:50%}
.gap .fair{border:2px solid var(--ink);background:var(--sheet)}
.gap .book{background:var(--ball)}
.src{font-size:12px;color:var(--muted);white-space:nowrap}
.legend{display:flex;gap:18px;color:var(--muted);font-size:13px;margin-top:10px}
.legend i{display:inline-block;width:11px;height:11px;border-radius:50%;vertical-align:-1px;margin-right:6px}
.empty{background:var(--sheet);border:1px dashed var(--line);border-radius:10px;padding:28px;margin-top:26px;color:var(--muted)}
.empty.small{padding:12px 16px;margin-top:8px}
.warn{color:var(--short);font-size:13px;font-weight:600}
.ctx{color:var(--muted);font-size:12px}
details.card{background:var(--sheet);border:1px solid var(--line);border-radius:10px;margin:0 0 10px}
details.card summary{cursor:pointer;padding:10px 14px;color:var(--ink);font-weight:600}
details.card summary .pred{font-weight:400;color:var(--muted);margin-left:8px}
.cardbody{padding:4px 14px 14px;display:grid;grid-template-columns:minmax(0,1.3fr) minmax(0,1fr);gap:18px}
.cmp{border:0;border-radius:0}
.cmp th,.cmp td{padding:5px 8px;font-size:14px;border-bottom:1px solid var(--court)}
.cmp td.v{text-align:right;font:500 17px "Barlow Condensed",sans-serif;white-space:nowrap}
.cmp td.v small{font:400 12px Barlow,sans-serif;color:var(--muted)}
.inj h3{font:700 18px "Barlow Condensed",sans-serif;margin:6px 0 4px}
.inj ul{margin:0 0 8px;padding-left:18px}
.inj li{margin:2px 0}
.inj .st{font-weight:600}
.inj .st.out{color:var(--short)}
.inj .nota{color:var(--muted);font-size:12px}
.save{margin-top:4px;border:1px solid var(--line);background:var(--sheet);border-radius:5px;padding:2px 8px;font:12px Barlow,sans-serif;color:var(--muted);cursor:pointer}
.save:hover{border-color:var(--ink);color:var(--ink)}
.badge{display:inline-block;min-width:22px;text-align:center;border-radius:5px;padding:0 6px;font:700 14px/20px "Barlow Condensed",sans-serif;margin-right:6px}
.g-A{background:var(--edge);color:#fff}.g-B{background:var(--edge-soft);color:var(--edge)}.g-C{background:#FBE7D9;color:#9A4A15}.g-X{background:#F3DAD5;color:var(--short)}
.inplan{font-size:12px;font-weight:600;color:var(--ball);margin-left:6px}
.why summary{cursor:pointer;color:var(--muted);font-size:12px;margin-top:2px}
.why ul{margin:2px 0 0;padding-left:4px;list-style:none;font-size:12px;max-width:70ch}
.why .pro{color:var(--edge)} .why .con{color:var(--short)}
.plan{background:var(--sheet);border:2px solid var(--ink);border-radius:12px;padding:16px 18px;margin:0 0 18px}
.plan h2{font:700 30px/1 "Barlow Condensed",sans-serif;margin:0}
.planhead{display:flex;flex-wrap:wrap;gap:6px 18px;align-items:baseline;margin-bottom:8px}
.planhead span{color:var(--muted)}
.review{color:#9A4A15;font-size:14px;margin:4px 0}
.plan table{border:0}
.plantotal{margin-top:8px;font-weight:600}
@media (max-width:760px){h1{font-size:34px}.hide-sm{display:none}.gap{min-width:90px}input[type=search]{min-width:0;width:100%}.cardbody{grid-template-columns:1fr}}
</style>
</head>
<body>
<div class="wrap">
<h1>Apuestas con valor NBA</h1>
<p class="sub">__META__ · <a href="apuestas.html">Mis apuestas</a></p>
<section id="plan" class="plan" aria-label="Plan del día"></section>
<div class="controls" role="region" aria-label="Filtros">
  <label>EV mínimo <input id="ev" type="range" min="-10" max="20" step="0.5" value="__MINEV__"><output id="evOut"></output></label>
  <label>Cuota máxima <input id="odds" type="range" min="1.2" max="15" step="0.1" value="__MAXODDS__"><output id="oddsOut"></output></label>
  <span class="seg" role="group" aria-label="Nota" id="grade">
    <button type="button" data-g="A" aria-pressed="true">A</button>
    <button type="button" data-g="B" aria-pressed="true">B</button>
    <button type="button" data-g="C" aria-pressed="true">C</button>
    <button type="button" data-g="X" aria-pressed="false" title="Descartadas por alguna condición eliminatoria">Descartadas</button>
  </span>
  <span class="seg" role="group" aria-label="Origen de la probabilidad" id="src">
    <button type="button" data-src="modelo+ref" aria-pressed="true">Modelo + mercado sharp</button>
    <button type="button" data-src="modelo+casa" aria-pressed="true">Modelo + __BOOK__</button>
    <button type="button" data-src="ref" aria-pressed="true">Solo mercado sharp</button>
  </span>
  <input id="q" type="search" placeholder="Equipo, jugador o mercado" aria-label="Buscar">
  <span class="seg" role="group" aria-label="Vista" id="view">
    <button type="button" data-view="game" aria-pressed="true">Por partido</button>
    <button type="button" data-view="rank" aria-pressed="false">Ranking</button>
  </span>
</div>
<div class="legend"><span><i style="border:2px solid var(--ink)"></i>Cuota justa</span><span><i style="background:var(--ball)"></i>Cuota de la casa</span><span>Si el punto naranja queda a la derecha del blanco, la cuota paga más de lo que vale.</span></div>
<div id="out"></div>
</div>
<script id="data" type="application/json">__DATA__</script>
<script id="cards" type="application/json">__CARDS__</script>
<script id="planinfo" type="application/json">__PLAN__</script>
<script>
const rows = JSON.parse(document.getElementById('data').textContent);
const cards = JSON.parse(document.getElementById('cards').textContent);
const planInfo = JSON.parse(document.getElementById('planinfo').textContent);
const $ = id => document.getElementById(id);
const state = {view: 'game', src: new Set(['modelo+ref', 'modelo+casa', 'ref']), grades: new Set(['A', 'B', 'C'])};
const pct = x => x == null ? '–' : (x * 100).toFixed(1) + '%';
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const srcLabel = r => r.fuente === 'modelo' ? 'modelo' : (r.fuente.startsWith('modelo') ? 'modelo + ' : '') + r.casa_ref;

function gap(r) {
  const lo = Math.min(r.cuota, r.cuota_justa) * 0.97, hi = Math.max(r.cuota, r.cuota_justa) * 1.03;
  const x = v => ((v - lo) / (hi - lo) * 100).toFixed(1);
  const a = Math.min(x(r.cuota), x(r.cuota_justa)), b = Math.max(x(r.cuota), x(r.cuota_justa));
  return `<div class="gap" aria-label="Cuota justa ${r.cuota_justa.toFixed(2)}, casa ${r.cuota.toFixed(2)}">
    <div class="track"></div><div class="span ${r.EV < 0 ? 'neg' : ''}" style="left:${a}%;width:${b - a}%"></div>
    <div class="fair" style="left:${x(r.cuota_justa)}%"></div><div class="book" style="left:${x(r.cuota)}%"></div></div>`;
}

const stakeOf = r => r.stake_plan != null ? r.stake_plan : r.stake;

function whyHtml(r) {
  const pros = (r.a_favor || '').split(' | ').filter(Boolean), cons = (r.en_contra || '').split(' | ').filter(Boolean);
  return `<details class="why"><summary>Por qué nota ${esc(r.nota)} (${r.score}/100)</summary><ul>
    ${pros.map(t => `<li class="pro">✓ ${esc(t)}</li>`).join('')}${cons.map(t => `<li class="con">✗ ${esc(t)}</li>`).join('')}</ul></details>`;
}

function saveBtn(r) {
  const s = stakeOf(r);
  return `<button type="button" class="save" data-cmd="python -m nbavalue bet add ${esc(r.id)}${s > 0 ? ' --stake ' + s.toFixed(2) : ''}" title="Copia el comando para guardar esta apuesta; pégalo en la terminal">Guardar apuesta · ${esc(r.id)}</button>`;
}

function rowHtml(r, withGame) {
  return `<tr>
    <td>${withGame ? `<div class="mkt">${esc(r.partido)} · ${esc(r.inicio)}</div>` : ''}<div class="sel"><span class="badge g-${esc(r.nota)}">${esc(r.nota)}</span>${esc(r.seleccion)}${r.stake_plan != null ? '<span class="inplan">en el plan</span>' : ''}</div><div class="mkt">${esc(r.mercado)}</div>${r.contexto ? `<div class="ctx">${esc(r.contexto)}</div>` : ''}${r.aviso ? `<div class="warn">⚠ ${esc(r.aviso)}</div>` : ''}${whyHtml(r)}${saveBtn(r)}</td>
    <td class="num">${r.cuota.toFixed(2)}</td>
    <td class="num hide-sm">${r.cuota_justa.toFixed(2)}</td>
    <td class="hide-sm">${gap(r)}</td>
    <td class="num hide-sm" title="Modelo ${pct(r.p_modelo)} · mercado sin margen ${pct(r.p_ref)}">${pct(r.p)}</td>
    <td class="ev ${r.EV >= 0 ? 'pos' : 'neg'}">${(r.EV * 100).toFixed(1)}%</td>
    <td class="num">${stakeOf(r) > 0 ? stakeOf(r).toFixed(2) : '–'}</td>
    <td class="src hide-sm">${esc(srcLabel(r))}</td>
  </tr>`;
}

function renderPlan() {
  const b = planInfo.banca, f = planInfo.fase;
  const picks = rows.filter(r => r.stake_plan != null).sort((a, c) => c.score - a.score);
  const total = picks.reduce((s, r) => s + r.stake_plan, 0), gain = picks.reduce((s, r) => s + r.stake_plan * r.EV, 0);
  $('plan').innerHTML = `<div class="planhead"><h2>Plan del día</h2>
      <span>Banca ${b.actual.toFixed(2)} € · en juego ${b.en_juego.toFixed(2)} € · máximo ${b.maximo.toFixed(2)} € · Kelly ×${planInfo.kelly}</span>
      <span>${esc(f.fase)}</span></div>
    ${f.revisiones.map(t => `<p class="review">⚑ ${esc(t)}</p>`).join('')}
    ${picks.length ? `<table>${head}<tbody>${picks.map(r => rowHtml(r, true)).join('')}</tbody></table>
      <p class="plantotal">${picks.length} apuestas · ${total.toFixed(2)} € en total · ganancia esperada ${gain >= 0 ? '+' : ''}${gain.toFixed(2)} €</p>`
      : '<p>Hoy ninguna apuesta cumple los criterios del plan: no se apuesta.</p>'}`;
}

const head = `<thead><tr><th>Selección</th><th class="num">Cuota</th><th class="num hide-sm">Justa</th><th class="hide-sm">Diferencia</th><th class="num hide-sm">Prob.</th><th class="num">EV</th><th class="num">Stake</th><th class="hide-sm">Origen</th></tr></thead>`;

function rank(n) { return n ? ` <small>${n}º</small>` : ''; }

function cardHtml(c) {
  const [a, h] = c.equipos, p = c.pred;
  const line = (label, f) => `<tr><th>${label}</th><td class="v">${f(a)}</td><td class="v">${f(h)}</td></tr>`;
  const moved = p.visit_base !== p.visit || p.local_base !== p.local
    ? ` (sin bajas: ${p.visit_base}–${p.local_base})` : '';
  const injuries = t => {
    if (!t.bajas.length) return '<p class="nota">Sin bajas en el parte.</p>';
    return `<ul>${t.bajas.map(b => `<li><span class="st ${b.estado.toLowerCase() === 'out' ? 'out' : ''}">${esc(b.estado)}</span> ${esc(b.jugador)}
      ${b.impacto > 0 ? `<span class="nota">· −${b.impacto.toFixed(1)} pts de margen</span>` : `<span class="nota">· ${b.cuenta ? 'impacto bajo' : 'ya no jugaba: está en las medias'}</span>`}
      ${b.nota ? `<div class="nota">${esc(b.nota)}</div>` : ''}</li>`).join('')}</ul>`;
  };
  return `<details class="card"><summary>Ficha del partido<span class="pred">Modelo: ${esc(a.tri)} ${p.visit} – ${p.local} ${esc(h.tri)} · total ${p.total} · gana ${esc(h.tri)} ${(p.p_local * 100).toFixed(0)}%${moved}</span></summary>
    <div class="cardbody">
      <table class="cmp"><thead><tr><th></th><th class="num">${esc(a.tri)} (${a.rol})</th><th class="num">${esc(h.tri)} (${h.rol})</th></tr></thead><tbody>
        ${line('Balance · últimos 10', t => `${t.balance ?? '–'} <small>· ${t.ult10 ?? '–'}</small>`)}
        ${line('Puntos a favor · últ. 10', t => `${t.pts ?? '–'}${rank(t.pts_rank)} <small>· ${t.pts_l10 ?? '–'}</small>`)}
        ${line('Puntos en contra · últ. 10', t => `${t.pts_allowed ?? '–'}${rank(t.pts_allowed_rank)} <small>· ${t.pts_allowed_l10 ?? '–'}</small>`)}
        ${line('Ataque (pts/100 pos.)', t => `${t.ORtg ?? '–'}${rank(t.ORtg_rank)}`)}
        ${line('Defensa (pts/100 pos.)', t => `${t.DRtg ?? '–'}${rank(t.DRtg_rank)}`)}
        ${line('Ritmo (posesiones)', t => `${t.ritmo ?? '–'}${rank(t.ritmo_rank)}`)}
        ${line('Rebotes que concede', t => `${t.REB_allowed ?? '–'}${rank(t.REB_allowed_rank)}`)}
        ${line('Asistencias que concede', t => `${t.AST_allowed ?? '–'}${rank(t.AST_allowed_rank)}`)}
        ${line('Triples que concede', t => `${t.FG3M_allowed ?? '–'}${rank(t.FG3M_allowed_rank)}`)}
        ${line('Back-to-back', t => t.b2b ? 'sí' : 'no')}
        ${line('Ajuste por lesiones', t => t.ajuste_lesiones ? `−${t.ajuste_lesiones}` : '0')}
      </tbody></table>
      <div class="inj"><h3>Bajas ${esc(a.tri)}</h3>${injuries(a)}<h3>Bajas ${esc(h.tri)}</h3>${injuries(h)}</div>
    </div></details>`;
}

function render() {
  const minEv = +$('ev').value / 100, maxOdds = +$('odds').value, q = $('q').value.trim().toLowerCase();
  $('evOut').textContent = $('ev').value + '%';
  $('oddsOut').textContent = (+$('odds').value).toFixed(1);
  const vis = rows.filter(r => r.EV >= minEv && r.cuota <= maxOdds && state.src.has(r.fuente) && state.grades.has(r.nota)
    && (!q || `${r.partido} ${r.seleccion} ${r.mercado}`.toLowerCase().includes(q)))
    .sort((a, b) => b.score - a.score || b.EV - a.EV);
  if (state.view === 'rank') {
    $('out').innerHTML = vis.length
      ? `<section class="game"><table>${head}<tbody>${vis.map(r => rowHtml(r, true)).join('')}</tbody></table></section>`
      : `<div class="empty">Ninguna selección cumple los filtros. Baja el EV mínimo o activa más orígenes.</div>`;
    return;
  }
  const byGame = new Map(cards.map(c => [c.partido, []]));
  for (const r of vis) { if (!byGame.has(r.partido)) byGame.set(r.partido, []); byGame.get(r.partido).push(r); }
  const cardOf = new Map(cards.map(c => [c.partido, c]));
  const link = g => (rows.find(r => r.partido === g) || {}).link;
  $('out').innerHTML = [...byGame.entries()]
    .filter(([g, rs]) => rs.length || !q || g.toLowerCase().includes(q))
    .map(([g, rs]) => { const c = cardOf.get(g); return `<section class="game">
    <h2>${esc(g)} <small>${esc(c ? c.inicio : rs[0].inicio)} · ${rs.length} selecciones</small>${link(g) ? `<a href="${esc(link(g))}" target="_blank" rel="noopener">Abrir en la casa</a>` : ''}</h2>
    ${c ? cardHtml(c) : ''}
    ${rs.length ? `<table>${head}<tbody>${rs.map(r => rowHtml(r, false)).join('')}</tbody></table>`
      : '<div class="empty small">Sin apuestas con valor con estos filtros.</div>'}</section>`; }).join('');
}

for (const id of ['ev', 'odds', 'q']) $(id).addEventListener('input', render);
for (const zone of ['out', 'plan']) $(zone).addEventListener('click', async e => {
  const b = e.target.closest('button.save'); if (!b) return;
  try { await navigator.clipboard.writeText(b.dataset.cmd); b.textContent = 'Comando copiado: pégalo en la terminal'; }
  catch { b.textContent = b.dataset.cmd; }
});
$('grade').addEventListener('click', e => {
  const b = e.target.closest('button'); if (!b) return;
  const on = b.getAttribute('aria-pressed') !== 'true';
  b.setAttribute('aria-pressed', on); on ? state.grades.add(b.dataset.g) : state.grades.delete(b.dataset.g); render();
});
$('src').addEventListener('click', e => {
  const b = e.target.closest('button'); if (!b) return;
  const on = b.getAttribute('aria-pressed') !== 'true';
  b.setAttribute('aria-pressed', on); on ? state.src.add(b.dataset.src) : state.src.delete(b.dataset.src); render();
});
$('view').addEventListener('click', e => {
  const b = e.target.closest('button'); if (!b) return;
  state.view = b.dataset.view;
  for (const x of $('view').querySelectorAll('button')) x.setAttribute('aria-pressed', x === b);
  render();
});
renderPlan();
render();
</script>
</body>
</html>
"""


def write_html(df: pd.DataFrame, path: Path, meta: str, min_ev: float, max_odds: float, book: str,
               cards: list[dict], plan_info: dict) -> Path:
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
@media (max-width:760px){.hide-sm{display:none}h1{font-size:34px}}
</style></head><body><div class="wrap">
<h1>Mis apuestas NBA</h1>
<p class="sub">__META__ · <a href="index.html">Informe del día</a></p>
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

