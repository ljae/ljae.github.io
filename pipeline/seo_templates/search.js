/* 학원실록 검색 — 정적 색인(/search-index.json) 하나로 도는 즉석 검색.
 * 헤더 검색창(모든 페이지)과 /explore/ 표가 같은 색인·같은 순서를 쓴다.
 * 단축키: "/" 또는 ⌘K·Ctrl+K 로 검색창, ↑↓ 로 고르고 Enter 로 연다. */
(function () {
  'use strict';
  var INDEX_URL = '/search-index.json';
  var CHO = 'ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ';
  var loading = null, data = null;

  function norm(s) { return String(s || '').normalize('NFC').toLowerCase().replace(/[\s·,.()\[\]\-_/]+/g, ''); }
  function chosung(s) {
    var out = '';
    for (var i = 0; i < s.length; i++) {
      var c = s.charCodeAt(i) - 0xAC00;
      out += (c >= 0 && c < 11172) ? CHO[Math.floor(c / 588)] : s[i];
    }
    return out;
  }
  function isCho(s) { return /^[ㄱ-ㅎ]+$/.test(s); }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return '&#' + c.charCodeAt(0) + ';'; }); }

  function load() {
    if (!loading) {
      loading = fetch(INDEX_URL, { credentials: 'same-origin' }).then(function (r) {
        if (!r.ok) throw new Error('index ' + r.status);
        return r.json();
      }).then(function (d) { prepare(d); data = d; return d; });
    }
    return loading;
  }

  function prepare(d) {
    d.academies.forEach(function (a) {
      var names = [a.name, a.registeredName].concat(a.aka || []).filter(Boolean);
      a._names = names.map(norm);
      a._cho = names.map(function (n) { return chosung(norm(n)); });
      a._addr = norm(a.address);
      var labels = (a.subjects || []).map(function (s) { return d.subjects[s] || ''; });
      a._meta = norm((d.regions[a.region] || '') + labels.join(''));
      var best = null;
      Object.keys(a.ranks || {}).forEach(function (k) {
        var r = a.ranks[k];
        if (!best || r.rank < best.rank) best = { subject: k, rank: r.rank, of: r.of, sample: r.sample, thinSample: r.thinSample };
      });
      a._best = best;
    });
  }

  // 낱말마다 이름 > 초성 > 동네·과목 > 주소 순으로 점수. 모든 낱말이 어디엔가 맞아야 한다.
  // 학군·과목 이름('대치', '수학')은 필터처럼 읽는다 — 이름에 그 말이 든 학원을 앞세우면
  // '대치필' 이 대치 수학 1위보다 위에 선다. 맞기만 하면 같은 점수, 순서는 순위가 정한다.
  function scoreOf(a, tokens, facets) {
    var total = 0;
    for (var i = 0; i < tokens.length; i++) {
      var t = tokens[i], s = 0;
      if (facets[t]) {
        if (a._meta.indexOf(t) >= 0 || a._names.some(function (n) { return n.indexOf(t) >= 0; }) || a._addr.indexOf(t) >= 0) { total += 30; continue; }
        return 0;
      }
      for (var j = 0; j < a._names.length; j++) {
        var n = a._names[j];
        if (n === t) s = Math.max(s, 120);
        else if (n.indexOf(t) === 0) s = Math.max(s, 100);
        else if (n.indexOf(t) > 0) s = Math.max(s, 70);
        if (isCho(t) && a._cho[j].indexOf(t) >= 0) s = Math.max(s, 60);
      }
      if (!s && a._meta.indexOf(t) >= 0) s = 30;
      if (!s && a._addr.indexOf(t) >= 0) s = 20;
      if (!s) return 0;
      total += s;
    }
    return total;
  }

  function tokens(q) { return String(q || '').trim().split(/\s+/).map(norm).filter(Boolean); }

  function facetWords(d) {
    if (!d._facets) {
      d._facets = {};
      Object.keys(d.regions).forEach(function (k) { d._facets[norm(d.regions[k])] = 1; });
      Object.keys(d.subjects).forEach(function (k) {
        if (k === 'general') return;
        String(d.subjects[k]).split('·').map(norm).forEach(function (w) { if (w) d._facets[w] = k; });
      });
    }
    return d._facets;
  }

  function search(d, opt) {
    var ts = tokens(opt.q), out = [], facets = facetWords(d);
    // '대치 수학' 이면 수학 순위로 줄 세운다(필터에 과목이 없을 때).
    var subj = opt.subject || ts.map(function (t) { return facets[t]; }).filter(function (v) { return typeof v === 'string'; })[0] || '';
    d.academies.forEach(function (a) {
      if (opt.region && a.region !== opt.region) return;
      if (opt.subject && (a.subjects || []).indexOf(opt.subject) < 0) return;
      if (opt.band) {
        var g = a.grades || {}, keys = opt.subject ? [opt.subject] : Object.keys(g);
        if (!keys.some(function (k) { return (g[k] || []).indexOf(opt.band) >= 0; })) return;
      }
      var rank = subj ? (a.ranks || {})[subj] : a._best;
      if (opt.ranked && !rank) return;
      var s = ts.length ? scoreOf(a, ts, facets) : 1;
      if (!s) return;
      out.push({ a: a, s: s, rank: rank, subject: subj || (a._best && a._best.subject) });
    });
    var byRank = function (x, y) {
      // 순위 있는 곳 먼저, 표본 충분한 곳 먼저 — 표본 부족을 위로 올리지 않는다.
      var rx = x.rank ? (x.rank.thinSample ? 1 : 0) : 2, ry = y.rank ? (y.rank.thinSample ? 1 : 0) : 2;
      if (rx !== ry) return rx - ry;
      if (x.rank && y.rank && x.rank.rank !== y.rank.rank) return x.rank.rank - y.rank.rank;
      return (y.a.sample || 0) - (x.a.sample || 0);
    };
    out.sort(function (x, y) {
      if (opt.sort === 'name') return x.a.name.localeCompare(y.a.name, 'ko');
      if (opt.sort === 'sample') return (y.a.sample || 0) - (x.a.sample || 0) || byRank(x, y);
      return (y.s - x.s) || byRank(x, y) || x.a.name.localeCompare(y.a.name, 'ko');
    });
    return out;
  }

  function mark(name, q) {
    var ts = String(q || '').trim().split(/\s+/).filter(Boolean), lower = name.toLowerCase();
    for (var i = 0; i < ts.length; i++) {
      var at = lower.indexOf(ts[i].toLowerCase());
      if (at >= 0) return esc(name.slice(0, at)) + '<mark>' + esc(name.slice(at, at + ts[i].length)) + '</mark>' + esc(name.slice(at + ts[i].length));
    }
    return esc(name);
  }

  function rankLabel(d, r, subject) {
    if (!r) return '';
    return esc(d.subjects[subject || r.subject] || '') + ' ' + r.rank + '위';
  }

  // ---------- 헤더 빠른 검색 ----------
  function quick(form) {
    var input = form.querySelector('input[name=q]'), box = form.querySelector('.quick');
    if (!input || !box) return;
    var items = [], active = -1;
    function close() { box.hidden = true; input.setAttribute('aria-expanded', 'false'); active = -1; }
    function setActive(i) {
      active = i;
      items.forEach(function (el, k) { el.setAttribute('aria-selected', k === i ? 'true' : 'false'); });
      if (items[i]) { input.setAttribute('aria-activedescendant', items[i].id); items[i].scrollIntoView({ block: 'nearest' }); }
    }
    function render() {
      var q = input.value;
      if (!tokens(q).length) { close(); return; }
      load().then(function (d) {
        if (input.value !== q) return;
        var res = search(d, { q: q }).slice(0, 8);
        box.innerHTML = res.length ? res.map(function (x, i) {
          var a = x.a;
          return '<a role="option" id="sq-' + i + '" href="' + esc(a.url) + '"><b>' + mark(a.name, q) + '</b>'
            + '<span>' + esc(d.regions[a.region] || '') + (x.rank ? ' · ' + rankLabel(d, x.rank, x.subject) : '') + (a.sample ? ' · 후기 ' + a.sample : '') + '</span></a>';
        }).join('') + '<a role="option" id="sq-all" class="all" href="/explore/?q=' + encodeURIComponent(q) + '">“' + esc(q) + '” 전체 결과 보기 →</a>'
          : '<p class="empty">맞는 학원이 없습니다. 초성(ㄷㅊ)이나 동네 이름으로도 찾을 수 있습니다.</p>';
        items = Array.prototype.slice.call(box.querySelectorAll('a'));
        box.hidden = false; input.setAttribute('aria-expanded', 'true'); setActive(-1);
      }).catch(close);
    }
    input.addEventListener('focus', function () { load().catch(function () {}); });
    input.addEventListener('input', render);
    input.addEventListener('keydown', function (e) {
      if (e.key === 'ArrowDown' && items.length) { e.preventDefault(); setActive(Math.min(active + 1, items.length - 1)); }
      else if (e.key === 'ArrowUp' && items.length) { e.preventDefault(); setActive(Math.max(active - 1, 0)); }
      else if (e.key === 'Enter' && active >= 0 && items[active]) { e.preventDefault(); location.href = items[active].href; }
      else if (e.key === 'Escape') { close(); input.blur(); }
    });
    document.addEventListener('click', function (e) { if (!form.contains(e.target)) close(); });
  }

  // ---------- /explore/ ----------
  function explore(form) {
    var tbody = document.getElementById('explore-rows'), status = document.getElementById('explore-status');
    if (!tbody) return;
    var fields = ['q', 'region', 'subject', 'band', 'sort', 'ranked'], timer = null, LIMIT = 300;
    var initialRows = tbody.innerHTML, initialStatus = status.textContent;
    var params = new URLSearchParams(location.search);
    fields.forEach(function (f) {
      var el = form.elements[f]; if (!el || !params.has(f)) return;
      if (el.type === 'checkbox') el.checked = params.get(f) === '1'; else el.value = params.get(f);
    });
    var header = document.getElementById('site-q');
    if (header && params.get('q')) header.value = params.get('q');
    function opts() {
      var o = {};
      fields.forEach(function (f) { var el = form.elements[f]; o[f] = el.type === 'checkbox' ? el.checked : el.value; });
      return o;
    }
    function sync(o) {
      var p = new URLSearchParams();
      fields.forEach(function (f) { if (o[f]) p.set(f, o[f] === true ? '1' : o[f]); });
      var qs = p.toString();
      history.replaceState(null, '', location.pathname + (qs ? '?' + qs : ''));
    }
    function run() {
      var o = opts();
      sync(o);
      var any = o.q || o.region || o.subject || o.band || o.ranked || o.sort;
      if (!any) { tbody.innerHTML = initialRows; status.textContent = initialStatus; return; } // 처음 화면은 HTML 의 순위표.
      load().then(function (d) {
        var t0 = performance.now(), res = search(d, o), ms = Math.max(1, Math.round(performance.now() - t0));
        tbody.innerHTML = res.slice(0, LIMIT).map(function (x) {
          var a = x.a, g = a.grades || {}, bands = [];
          (o.subject ? [o.subject] : Object.keys(g)).forEach(function (k) {
            (g[k] || []).forEach(function (b) { if (bands.indexOf(b) < 0) bands.push(b); });
          });
          bands.sort(function (p, q2) { return Object.keys(d.bands).indexOf(p) - Object.keys(d.bands).indexOf(q2); });
          var r = x.rank, subj = (a.subjects || []).map(function (s) { return d.subjects[s]; }).filter(Boolean).join(', ');
          return '<tr><td><a href="' + esc(a.url) + '">' + mark(a.name, o.q) + '</a><small>' + esc(a.address || '') + '</small></td>'
            + '<td>' + esc(d.regions[a.region] || '') + '</td>'
            + '<td>' + (r ? '<span class="rank' + (r.rank === 1 ? ' top' : '') + '">' + rankLabel(d, r, x.subject) + '</span><small>/' + (r.of || '?') + '곳</small>'
              + (r.thinSample ? ' <span class="tag">표본 부족</span>' : '') : '<span class="muted">' + esc(subj || '과목 미확인') + '</span>') + '</td>'
            + '<td class="num">' + (a.sample || '—') + '</td>'
            + '<td>' + (esc(bands.map(function (b) { return d.bands[b]; }).join(', ')) || '<span class="muted">미확인</span>') + '</td></tr>';
        }).join('') || '<tr><td colspan="5" class="empty">맞는 학원이 없습니다. 필터를 풀거나 초성·동네 이름으로 찾아 보세요.</td></tr>';
        status.textContent = res.length.toLocaleString('ko-KR') + '곳 · ' + ms + 'ms'
          + (res.length > LIMIT ? ' · 위 ' + LIMIT + '곳만 표시' : '')
          + ' · 순위는 추정 지표이며 추천이 아닙니다.';
      }).catch(function () { status.textContent = '검색 색인을 불러오지 못했습니다. 학군·과목별 목록(/browse/)을 이용해 주세요.'; });
    }
    form.addEventListener('submit', function (e) { e.preventDefault(); run(); });
    form.addEventListener('change', run);
    form.addEventListener('input', function () { clearTimeout(timer); timer = setTimeout(run, 60); });
    if (header) {
      // 이 페이지에서는 헤더 검색창이 표를 직접 거른다.
      var hq = header.closest('form');
      hq.addEventListener('submit', function (e) { e.preventDefault(); form.elements.q.value = header.value; run(); });
    }
    run();
  }

  function shortcuts() {
    document.addEventListener('keydown', function (e) {
      var tag = (e.target.tagName || '').toLowerCase(), typing = tag === 'input' || tag === 'select' || tag === 'textarea' || e.target.isContentEditable;
      var k = (e.key === '/' && !typing) || ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k');
      if (!k) return;
      var target = document.querySelector('#explore input[name=q]') || document.getElementById('site-q');
      if (target) { e.preventDefault(); target.focus(); target.select(); }
    });
  }

  function init() {
    var head = document.querySelector('form.site-search');
    var ex = document.getElementById('explore');
    if (head && !ex) quick(head);
    if (ex) explore(ex);
    shortcuts();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
  window.HakwonSearch = { load: load, search: search, norm: norm, chosung: chosung };
})();
