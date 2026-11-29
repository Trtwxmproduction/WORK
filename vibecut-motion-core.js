/* ============================================================
   VibeCut Motion Core — motor de animação partilhado (puro, sem DOM)
   Usado pelas variantes web e desktop. Determinístico: pré-visualização
   e exportação avaliam exatamente as mesmas funções.
   ============================================================ */
'use strict';
var VC = (function () {
  /* ---------- easing ---------- */
  function bezierCP(cp) { return (cp && cp.length === 4) ? cp : [0.4, 0, 0.6, 1]; }
  function cubicBezier(cp, t) {
    var x1 = cp[0], y1 = cp[1], x2 = cp[2], y2 = cp[3];
    if (t <= 0) return 0; if (t >= 1) return 1;
    function f(a, b, u) { return 3 * a * (1 - u) * (1 - u) * u + 3 * b * (1 - u) * u * u + u * u * u; }
    var lo = 0, hi = 1, u = t, i;
    for (i = 0; i < 24; i++) { // resolve x(u)=t por bisseção (determinístico)
      u = (lo + hi) / 2;
      if (f(x1, x2, u) < t) lo = u; else hi = u;
    }
    return f(y1, y2, u);
  }
  /* p em [0,1]; e = nome do easing ou {e:'bez',cp:[x1,y1,x2,y2]} */
  function easeVal(e, p) {
    p = Math.max(0, Math.min(1, p || 0));
    var k = (e && typeof e === 'object') ? e.e : e;
    if (k === 'bez') return cubicBezier(bezierCP(e && e.cp), p);
    if (k === 'in') return p * p;
    if (k === 'out') return 1 - (1 - p) * (1 - p);
    if (k === 'io') return p < .5 ? 2 * p * p : 1 - 2 * (1 - p) * (1 - p);
    return p; // linear (default)
  }
  var EASES = [['linear', 'Linear'], ['in', 'Ease-in'], ['out', 'Ease-out'], ['io', 'Ease-in-out'], ['bez', 'Cubic Bézier']];
  /* ---------- keyframes ---------- */
  /* track: [{t,v,e,cp}] ordenado por t. Antes do 1.º kf e depois do último = valor constante (hold). */
  function evalKF(track, t) {
    if (!track || !track.length) return null;
    if (t <= track[0].t) return track[0].v;
    var n = track.length;
    if (t >= track[n - 1].t) return track[n - 1].v;
    for (var i = 1; i < n; i++) {
      if (t < track[i].t) {
        var a = track[i - 1], b = track[i];
        var span = b.t - a.t;
        if (span <= 0) return b.v;
        var e = (b.e && b.e !== 'linear') ? b : 'linear';
        return a.v + (b.v - a.v) * easeVal(e, (t - a.t) / span);
      }
    }
    return track[n - 1].v;
  }
  function sortKF(track) { return (track || []).sort(function (a, b) { return a.t - b.t; }); }
  function setKF(track, t, v, e, cp) {
    track = track || [];
    for (var i = 0; i < track.length; i++) {
      if (Math.abs(track[i].t - t) < 1e-4) { track[i].v = v; if (e) track[i].e = e; if (cp) track[i].cp = cp; return track; }
    }
    track.push({ t: Math.round(t * 1000) / 1000, v: v, e: e || 'io' }); return sortKF(track);
  }
  function removeKF(track, t) {
    return (track || []).filter(function (k) { return Math.abs(k.t - t) > 1e-4; });
  }
  function hasKF(c) { return !!(c && c.kf && Object.keys(c.kf).some(function (k) { return c.kf[k] && c.kf[k].length; })); }
  /* ---------- caminhos de movimento ---------- */
  /* points: [{x,y}] em % do ecrã. p em [0,1]; devolve {x,y,ang} */
  function evalPath(points, p, closed) {
    if (!points || !points.length) return null;
    if (points.length === 1) return { x: points[0].x, y: points[0].y, ang: 0 };
    var pts = points.slice();
    if (closed && pts.length > 2) pts = pts.concat([pts[0]]);
    var lens = [], total = 0, i;
    for (i = 0; i < pts.length - 1; i++) {
      var dx = pts[i + 1].x - pts[i].x, dy = pts[i + 1].y - pts[i].y;
      var l = Math.sqrt(dx * dx + dy * dy); lens.push(l); total += l;
    }
    if (total <= 0) return { x: pts[0].x, y: pts[0].y, ang: 0 };
    var d = Math.max(0, Math.min(1, p)) * total, acc = 0;
    for (i = 0; i < lens.length; i++) {
      if (d <= acc + lens[i] || i === lens.length - 1) {
        var f = lens[i] > 0 ? (d - acc) / lens[i] : 0;
        var ang = Math.atan2(pts[i + 1].y - pts[i].y, pts[i + 1].x - pts[i].x) * 180 / Math.PI;
        return { x: pts[i].x + (pts[i + 1].x - pts[i].x) * f, y: pts[i].y + (pts[i + 1].y - pts[i].y) * f, ang: ang };
      }
      acc += lens[i];
    }
    return { x: pts[0].x, y: pts[0].y, ang: 0 };
  }
  /* ---------- migração de projetos legados ---------- */
  var CLIP_DEFAULTS = {
    v: { kf: {}, crop: null, mask: null, path: null, blend: 'normal' },
    a: { kf: {}, beats: null },
    t: { kf: {}, animMode: 'none', stagger: 0.06, blend: 'normal', outline: '', tracking: 0, lineSpacing: 1.25 }
  };
  function migrateClip(kind, c) {
    if (!c || typeof c !== 'object') return c;
    var d = CLIP_DEFAULTS[kind] || {};
    for (var k in d) if (c[k] === undefined) c[k] = (d[k] && typeof d[k] === 'object') ? JSON.parse(JSON.stringify(d[k])) : d[k];
    if (c.kf && typeof c.kf !== 'object') c.kf = {};
    for (var p in c.kf) if (!Array.isArray(c.kf[p])) delete c.kf[p];
    return c;
  }
  function migrateProject(d) {
    if (!d || typeof d !== 'object') return d;
    var i;
    var kinds = { video: 'v', audio: 'a', text: 't' };
    for (var key in kinds) {
      if (Array.isArray(d[key])) for (i = 0; i < d[key].length; i++) migrateClip(kinds[key], d[key][i]);
    }
    if (!Array.isArray(d.graphics)) d.graphics = [];
    for (i = 0; i < d.graphics.length; i++) migrateClip('t', d.graphics[i]);
    return d;
  }
  /* ---------- avisos para exportação ---------- */
  function exportWarnings(d) {
    var warns = [];
    function checkClip(c, label) {
      if (!c || !c.kf) return;
      if (Array.isArray(c.kf.volume) && c.kf.volume.length && label === 'texto')
        warns.push('Volume animado em texto não tem efeito (texto não tem som).');
    }
    var i;
    if (Array.isArray(d.video)) for (i = 0; i < d.video.length; i++) checkClip(d.video[i], 'vídeo');
    if (Array.isArray(d.audio)) for (i = 0; i < d.audio.length; i++) checkClip(d.audio[i], 'áudio');
    if (Array.isArray(d.text)) for (i = 0; i < d.text.length; i++) checkClip(d.text[i], 'texto');
    if (Array.isArray(d.graphics)) for (i = 0; i < d.graphics.length; i++) checkClip(d.graphics[i], 'gráfico');
    return warns;
  }
  return {
    easeVal: easeVal, cubicBezier: cubicBezier, EASES: EASES,
    evalKF: evalKF, setKF: setKF, removeKF: removeKF, sortKF: sortKF, hasKF: hasKF,
    evalPath: evalPath, migrateClip: migrateClip, migrateProject: migrateProject, exportWarnings: exportWarnings
  };
})();
if (typeof module !== 'undefined' && module.exports) module.exports = VC;
