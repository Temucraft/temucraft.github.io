/* The module map: reads data/modules.json (from tools/gen_modules.py) and data/modules-extra.json (by hand),
   draws the groups and boxes, the links between them as SVG, a tooltip, a search box and the plain list. */
(function () {
  'use strict';
  var NS = 'http://www.w3.org/2000/svg';
  var nodes = {}, order = [], edges = [], groups = [], kinds = {}, rel = {};
  var mapEl = document.getElementById('map'), svg = document.getElementById('links');
  var tip = document.getElementById('tip'), listEl = document.getElementById('list');
  var q = document.getElementById('q'), countEl = document.getElementById('count');
  var selected = null, hovered = null, drawn = [];

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function slug(id) { return String(id).replace(/[^A-Za-z0-9_-]+/g, '-'); }
  function label(id) { return nodes[id] ? nodes[id].name || id : id; }

  function merge(scan, extra) {
    (scan.nodes || []).forEach(function (n) { nodes[n.id] = n; });
    var en = extra.nodes || {};
    Object.keys(en).forEach(function (id) {
      if (!nodes[id]) nodes[id] = { id: id, kind: 'client' };
      var n = nodes[id], e = en[id];
      Object.keys(e).forEach(function (k) { n[k] = e[k]; });
    });
    groups = (extra.groups || []).slice();
    kinds = extra.kinds || {};
    var known = {};
    groups.forEach(function (g) { known[g.id] = true; });
    Object.keys(nodes).forEach(function (id) {
      var n = nodes[id];
      if (!n.name) n.name = id;
      // the box shows the short name ("shop" for mod-temucraft-shop); the tooltip and the list the whole one
      n.short = n.short || (n.name.indexOf('mod-temucraft-') === 0 ? n.name.slice(14) : n.name === 'mod-temucraft' ? 'mod-temucraft (base)' : n.name);
      if (!n.text) n.text = n.summary || '';
      if (!n.group || !known[n.group]) {
        n.group = 'other';
        if (!known.other) { groups.push({ id: 'other', name: 'Other' }); known.other = true; }
      }
    });
    var byPair = {};
    function pair(a, b) { return a < b ? a + '|' + b : b + '|' + a; }
    (scan.edges || []).forEach(function (e) {
      // two found links between the same pair: "needs" wins over "works with"
      var k = pair(e.from, e.to), old = byPair[k];
      if (!old || (old.type !== 'needs' && e.type === 'needs')) byPair[k] = { from: e.from, to: e.to, type: e.type, why: e.why || '' };
    });
    (extra.removeEdges || []).forEach(function (r) { delete byPair[pair(r[0], r[1])]; });
    (extra.edges || []).forEach(function (e) { byPair[pair(e.from, e.to)] = { from: e.from, to: e.to, type: e.type, why: e.why || '' }; });
    edges = Object.keys(byPair).map(function (k) { return byPair[k]; })
      .filter(function (e) { return nodes[e.from] && nodes[e.to] && e.from !== e.to; });
    order = Object.keys(nodes).sort(function (a, b) { return label(a).toLowerCase().localeCompare(label(b).toLowerCase()); });
    order.forEach(function (id) { rel[id] = { needs: [], neededBy: [], works: [] }; });
    edges.forEach(function (e) {
      if (e.type === 'needs') {
        rel[e.from].needs.push({ id: e.to, why: e.why });
        rel[e.to].neededBy.push({ id: e.from, why: e.why });
      } else {
        rel[e.from].works.push({ id: e.to, why: e.why });
        rel[e.to].works.push({ id: e.from, why: e.why });
      }
    });
  }

  function inGroup(gid) { return order.filter(function (id) { return nodes[id].group === gid; }); }

  function buildMap() {
    var html = '';
    groups.forEach(function (g) {
      var ids = inGroup(g.id);
      if (!ids.length) return;
      html += '<section class="mgroup" data-group="' + esc(g.id) + '"><h3>' + esc(g.name) + '</h3><div class="mnodes">';
      ids.forEach(function (id) {
        var n = nodes[id];
        html += '<button type="button" class="mnode k-' + esc(n.kind || 'temucraft') + '" id="n-' + slug(id) +
          '" data-id="' + esc(id) + '" aria-describedby="tip" aria-label="' + esc(n.name) + '">' + esc(n.short) + '</button>';
      });
      html += '</div></section>';
    });
    mapEl.insertAdjacentHTML('beforeend', html);
    mapEl.addEventListener('mouseover', function (ev) {
      var b = ev.target.closest('.mnode');
      if (b) { hovered = b.getAttribute('data-id'); if (!selected) { showTip(hovered, b); paint(); } }
    });
    mapEl.addEventListener('mouseout', function (ev) {
      var b = ev.target.closest('.mnode');
      if (b && !(ev.relatedTarget && b.contains(ev.relatedTarget))) {
        hovered = null;
        if (!selected) { hideTip(); paint(); }
      }
    });
    mapEl.addEventListener('focusin', function (ev) {
      var b = ev.target.closest('.mnode');
      if (b && !selected) { hovered = b.getAttribute('data-id'); showTip(hovered, b); paint(); }
    });
    mapEl.addEventListener('click', function (ev) {
      var b = ev.target.closest('.mnode');
      if (!b) { if (!ev.target.closest('#tip')) select(null); return; }
      var id = b.getAttribute('data-id');
      select(selected === id ? null : id);
    });
    document.addEventListener('keydown', function (ev) { if (ev.key === 'Escape') { select(null); hideTip(); } });
  }

  function select(id) {
    selected = id;
    hovered = null;
    if (id) showTip(id, document.getElementById('n-' + slug(id)), true); else hideTip();
    paint();
  }

  function linkList(items, cls) {
    if (!items.length) return '';
    var seen = {};
    return items.filter(function (x) { if (seen[x.id]) return false; seen[x.id] = true; return true; })
      .map(function (x) {
        return '<a href="#m-' + slug(x.id) + '" class="' + cls + '" title="' + esc(x.why) + '">' + esc(label(x.id)) + '</a>';
      }).join(', ');
  }

  function details(id, inList) {
    var n = nodes[id], r = rel[id], h = '';
    h += '<p>' + esc(n.text || 'No description yet.') + '</p>';
    if (n.version) h += '<p class="meta">Version ' + esc(n.version) + '</p>';
    if (r.needs.length) h += '<p class="meta"><b>Needs:</b> ' + linkList(r.needs, 'needs') + '</p>';
    if (r.neededBy.length) h += '<p class="meta"><b>Needed by:</b> ' + linkList(r.neededBy, 'needs') + '</p>';
    if (r.works.length) h += '<p class="meta"><b>Works with:</b> ' + linkList(r.works, 'works') + '</p>';
    if (!r.needs.length && !r.neededBy.length && !r.works.length) h += '<p class="meta">Works on its own.</p>';
    if (n.url) h += '<p class="meta"><a href="' + esc(n.url) + '">' + (inList ? 'Code on GitHub' : 'Open its repository') + '</a></p>';
    else h += '<p class="meta">Not on GitHub yet.</p>';
    return h;
  }

  function showTip(id, el, pinned) {
    if (!el) return;
    var n = nodes[id];
    tip.innerHTML = '<div class="tiphead"><b>' + esc(n.name) + '</b><span class="tag">' + esc(kinds[n.kind] || n.kind || '') + '</span>' +
      (pinned ? '<button type="button" class="tipclose" aria-label="Close">&times;</button>' : '') + '</div>' + details(id) +
      (pinned ? '' : '<p class="hint">Click to keep this open and see only its links.</p>');
    tip.hidden = false;
    tip.classList.toggle('pinned', !!pinned);
    var close = tip.querySelector('.tipclose');
    if (close) close.addEventListener('click', function (ev) { ev.stopPropagation(); select(null); });
    var m = mapEl.getBoundingClientRect(), b = el.getBoundingClientRect();
    var w = tip.offsetWidth, h = tip.offsetHeight;
    var left = b.left - m.left + b.width / 2 - w / 2;
    left = Math.max(4, Math.min(left, m.width - w - 4));
    var top = b.bottom - m.top + 8;
    if (b.bottom + h + 16 > window.innerHeight && b.top - h - 8 > 0) top = b.top - m.top - h - 8;
    tip.style.left = left + 'px';
    tip.style.top = top + 'px';
  }
  function hideTip() { tip.hidden = true; tip.classList.remove('pinned'); }

  function matches(id, term) {
    if (!term) return true;
    var n = nodes[id];
    return (n.name + ' ' + n.id + ' ' + (n.text || '')).toLowerCase().indexOf(term) >= 0;
  }

  function paint() {
    var focus = selected || hovered, term = q.value.trim().toLowerCase(), near = {};
    if (focus) {
      near[focus] = true;
      edges.forEach(function (e) { if (e.from === focus) near[e.to] = true; if (e.to === focus) near[e.from] = true; });
    }
    var shown = 0;
    order.forEach(function (id) {
      var b = document.getElementById('n-' + slug(id)), hit = matches(id, term);
      if (hit) shown++;
      if (!b) return;
      b.classList.toggle('dim', (focus && !near[id]) || (!focus && !hit));
      b.classList.toggle('on', id === focus);
      b.classList.toggle('hit', !!term && hit && !focus);
      var item = document.getElementById('m-' + slug(id));
      if (item) item.hidden = !hit;
    });
    countEl.textContent = term ? shown + ' of ' + order.length + ' match' : order.length + ' pieces, ' + edges.length + ' links';
    drawn.forEach(function (d) {
      var e = d.edge, lit = focus && (e.from === focus || e.to === focus);
      var cls = 'ln ' + (e.type === 'needs' ? 'needs' : 'works');
      if (focus) cls += lit ? ' lit' : ' off';
      else if (term && !(matches(e.from, term) && matches(e.to, term))) cls += ' off';
      d.path.setAttribute('class', cls);
    });
    document.querySelectorAll('.mgroup').forEach(function (s) {
      var any = Array.prototype.some.call(s.querySelectorAll('.mnode'), function (b) { return !b.classList.contains('dim'); });
      s.classList.toggle('dim', !any);
    });
    document.querySelectorAll('.lgroup').forEach(function (s) {
      s.hidden = !s.querySelector('.card:not([hidden])');
    });
  }

  function side(r, toward) {
    var cx = r.left + r.width / 2, cy = r.top + r.height / 2;
    var dx = toward.x - cx, dy = toward.y - cy;
    if (Math.abs(dx) * r.height > Math.abs(dy) * r.width) {
      return { x: dx > 0 ? r.right : r.left, y: cy, nx: dx > 0 ? 1 : -1, ny: 0 };
    }
    return { x: cx, y: dy > 0 ? r.bottom : r.top, nx: 0, ny: dy > 0 ? 1 : -1 };
  }

  function draw() {
    var m = mapEl.getBoundingClientRect();
    svg.setAttribute('width', m.width);
    svg.setAttribute('height', m.height);
    svg.setAttribute('viewBox', '0 0 ' + m.width + ' ' + m.height);
    while (svg.lastChild && svg.lastChild.nodeName !== 'defs') svg.removeChild(svg.lastChild);
    drawn = [];
    // works-with first, so the needs lines sit on top
    edges.slice().sort(function (a, b) { return (a.type === 'needs') - (b.type === 'needs'); }).forEach(function (e) {
      var a = document.getElementById('n-' + slug(e.from)), b = document.getElementById('n-' + slug(e.to));
      if (!a || !b) return;
      var ra = rect(a, m), rb = rect(b, m);
      var p = side(ra, { x: rb.left + rb.width / 2, y: rb.top + rb.height / 2 });
      var t = side(rb, { x: ra.left + ra.width / 2, y: ra.top + ra.height / 2 });
      var d = Math.max(30, Math.min(160, Math.hypot(t.x - p.x, t.y - p.y) * 0.4));
      var path = document.createElementNS(NS, 'path');
      path.setAttribute('d', 'M' + p.x.toFixed(1) + ',' + p.y.toFixed(1) + ' C' + (p.x + p.nx * d).toFixed(1) + ',' +
        (p.y + p.ny * d).toFixed(1) + ' ' + (t.x + t.nx * d).toFixed(1) + ',' + (t.y + t.ny * d).toFixed(1) + ' ' +
        t.x.toFixed(1) + ',' + t.y.toFixed(1));
      if (e.type === 'needs') path.setAttribute('marker-end', 'url(#arrow)');
      svg.appendChild(path);
      drawn.push({ edge: e, path: path });
    });
    paint();
  }
  function rect(el, m) {
    var r = el.getBoundingClientRect();
    return { left: r.left - m.left, top: r.top - m.top, right: r.right - m.left, bottom: r.bottom - m.top, width: r.width, height: r.height };
  }

  function buildList() {
    var html = '';
    groups.forEach(function (g) {
      var ids = inGroup(g.id);
      if (!ids.length) return;
      html += '<section class="lgroup"><h3 class="group">' + esc(g.name) + '</h3><div class="grid">';
      ids.forEach(function (id) {
        var n = nodes[id];
        html += '<div class="card" id="m-' + slug(id) + '"><h3>' + (n.url ? '<a href="' + esc(n.url) + '">' + esc(n.name) + '</a>' : esc(n.name)) +
          '</h3><span class="tag k-' + esc(n.kind || '') + '">' + esc(kinds[n.kind] || n.kind || '') + '</span>' + details(id, true) + '</div>';
      });
      html += '</div></section>';
    });
    listEl.innerHTML = html;
  }

  function fail(msg) {
    document.getElementById('status').textContent = msg;
    document.getElementById('status').hidden = false;
  }

  function get(url) {
    return fetch(url, { cache: 'no-cache' }).then(function (r) {
      if (!r.ok) throw new Error(url + ': ' + r.status);
      return r.json();
    });
  }

  Promise.all([get('data/modules.json'), get('data/modules-extra.json').catch(function () { return {}; })])
    .then(function (d) {
      merge(d[0], d[1]);
      buildMap();
      buildList();
      if (d[0].generated) document.getElementById('generated').textContent = d[0].generated;
      draw();
      if (window.ResizeObserver) new ResizeObserver(function () { draw(); }).observe(mapEl);
      else window.addEventListener('resize', draw);
      q.addEventListener('input', paint);
      if (location.hash.indexOf('#m-') === 0) {
        var t = document.getElementById(location.hash.slice(1));
        if (t) t.scrollIntoView();
      }
    })
    .catch(function (err) {
      fail('The module list could not be loaded (' + err.message + '). Open the page from the website, not from a file.');
    });
})();
