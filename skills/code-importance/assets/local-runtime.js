/*
 * Local runtime for the change-impact screen.
 *
 * Renders the Design-canvas template (<x-dc> markup with <sc-if>, <sc-for>, <x-import>
 * and {{path}} bindings) in a plain browser, without the canvas and without network.
 * The SAP Fiori components the template imports are replaced by lightweight look-alikes.
 * build_site.py inlines this file into the generated page; it is never loaded on its own.
 */
(function () {
  'use strict';

  // ------------------------------------------------------------------ icons (24×24, stroke)
  var ICONS = {
    'decline': 'M6 6l12 12M18 6L6 18',
    'navigation-left-arrow': 'M20 12H5M11 6l-6 6 6 6',
    'slim-arrow-right': 'M9 5l7 7-7 7',
    'product': 'M3 7.5L12 3l9 4.5v9L12 21l-9-4.5zM3 7.5l9 4.5 9-4.5M12 12v9',
    'bar-chart': 'M4 20h16M7 20v-7M12 20V5M17 20v-10',
    'list': 'M9 6h11M9 12h11M9 18h11M4 6h.01M4 12h.01M4 18h.01',
    'document': 'M6 3h8l4 4v14H6zM14 3v4h4M9 12h6M9 16h6',
    'grid': 'M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z',
    'information': 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 11v6M12 7.5v.01',
    'alert': 'M12 3l10 18H2zM12 10v5M12 18v.01',
    'error': 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM9 9l6 6M15 9l-6 6',
    'sys-enter': 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM8 12l3 3 5-6'
  };
  var SVG_NS = 'http://www.w3.org/2000/svg';
  var focusAfterDraw = null;   // selector to focus after the next render, e.g. the newly selected tab

  function icon(name, size, color) {
    var svg = document.createElementNS(SVG_NS, 'svg');
    svg.setAttribute('viewBox', '0 0 24 24');
    svg.setAttribute('aria-hidden', 'true');
    svg.setAttribute('focusable', 'false');
    svg.setAttribute('class', 'lr-icon');
    var s = size || '1rem';
    svg.style.width = s; svg.style.height = s;
    if (color) svg.style.color = color;
    var p = document.createElementNS(SVG_NS, 'path');
    p.setAttribute('d', ICONS[name] || ICONS['information']);
    svg.appendChild(p);
    return svg;
  }

  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = String(text);
    return e;
  }
  function append(parent, nodes) { nodes.forEach(function (n) { parent.appendChild(n); }); return parent; }
  function call(fn, arg) { if (typeof fn === 'function') fn(arg); }

  // ------------------------------------------------------------------ Fiori look-alikes
  var COMPONENTS = {
    ShellBar: function (p) {
      var bar = el('header', 'lr-shellbar');
      var titles = el('div', 'lr-shellbar-titles');
      titles.appendChild(el('span', 'lr-shellbar-primary', p.primaryTitle || ''));
      if (p.secondaryTitle) titles.appendChild(el('span', 'lr-shellbar-secondary', p.secondaryTitle));
      bar.appendChild(titles);
      if (p.profileInitials) {
        var av = el('span', 'lr-avatar', p.profileInitials);
        av.setAttribute('aria-hidden', 'true');
        bar.appendChild(av);
      }
      return bar;
    },

    TabContainer: function (p) {
      var bar = el('div', 'lr-tabs');
      bar.setAttribute('role', 'tablist');
      var tabs = p.tabs || [];
      tabs.forEach(function (t, i) {
        var on = t.key === p.selected;
        var b = el('button', 'lr-tab' + (on ? ' lr-tab-on' : ''));
        b.type = 'button';
        b.setAttribute('role', 'tab');
        b.setAttribute('aria-selected', String(on));
        b.tabIndex = on ? 0 : -1;
        if (t.icon) b.appendChild(icon(t.icon, '1rem'));
        b.appendChild(el('span', null, t.text));
        b.addEventListener('click', function () { call(p.onChange, t.key); });
        b.addEventListener('keydown', function (ev) {
          var d = ev.key === 'ArrowRight' ? 1 : ev.key === 'ArrowLeft' ? -1 : 0;
          if (!d) return;
          ev.preventDefault();
          focusAfterDraw = '.lr-tab-on';
          call(p.onChange, tabs[(i + d + tabs.length) % tabs.length].key);
        });
        bar.appendChild(b);
      });
      return bar;
    },

    Button: function (p, children) {
      var b = el('button', 'lr-btn lr-btn-' + String(p.design || 'Default').toLowerCase() + (p.pressed ? ' lr-btn-pressed' : ''));
      b.type = 'button';
      if (p.ariaPressed !== undefined) b.setAttribute('aria-pressed', String(!!p.ariaPressed));
      if (p.icon) b.appendChild(icon(p.icon, '1rem'));
      append(b, children);
      b.addEventListener('click', function () { call(p.onClick); });
      return b;
    },

    Icon: function (p) { return icon(p.name, p.size, p.color); },

    Card: function (p, children) {
      var card = el('section', 'lr-card');
      var head = el('div', 'lr-card-head');
      if (p.avatar) { var a = el('span', 'lr-card-avatar'); a.appendChild(icon(p.avatar, '1.125rem')); head.appendChild(a); }
      var t = el('div', 'lr-card-titles');
      t.appendChild(el('span', 'lr-card-title', p.title || ''));
      if (p.subtitle) t.appendChild(el('span', 'lr-card-subtitle', p.subtitle));
      head.appendChild(t);
      card.appendChild(head);
      if (p.title) card.setAttribute('aria-label', p.title);
      return append(card, children);
    },

    MessageStrip: function (p, children) {
      var design = String(p.design || 'Information');
      var box = el('div', 'lr-strip lr-strip-' + design.toLowerCase());
      box.setAttribute('role', 'note');
      var ic = { Negative: 'error', Critical: 'alert', Positive: 'sys-enter' }[design] || 'information';
      box.appendChild(icon(ic, '1rem'));
      return append(box, [append(el('span'), children)]);
    },

    SegmentedButton: function (p) {
      var g = el('div', 'lr-seg');
      g.setAttribute('role', 'group');
      (p.items || []).forEach(function (it) {
        var on = it.key === p.selected;
        var b = el('button', 'lr-seg-item' + (on ? ' lr-seg-on' : ''), it.text);
        b.type = 'button';
        b.setAttribute('aria-pressed', String(on));
        b.addEventListener('click', function () { call(p.onChange, it.key); });
        g.appendChild(b);
      });
      return g;
    },

    Switch: function (p) {
      var on = !!p.checked;
      var b = el('button', 'lr-switch' + (on ? ' lr-switch-on' : ''));
      b.type = 'button';
      b.setAttribute('role', 'switch');
      b.setAttribute('aria-checked', String(on));
      b.appendChild(el('span', 'lr-switch-knob'));
      b.addEventListener('click', function (ev) { ev.preventDefault(); call(p.onChange, !on); });
      return b;
    }
  };

  // ------------------------------------------------------------------ bindings
  var WHOLE = /^\s*\{\{\s*([^{}]+?)\s*\}\}\s*$/;
  var ANY = /\{\{\s*([^{}]+?)\s*\}\}/g;

  function lookup(expr, scope) {
    if (expr === 'true') return true;
    if (expr === 'false') return false;
    var parts = expr.split('.');
    var v = scope[parts[0]];
    for (var i = 1; i < parts.length && v != null; i++) v = v[parts[i]];
    return v;
  }
  function interpolate(text, scope) {
    return text.replace(ANY, function (_, expr) { var v = lookup(expr, scope); return v == null ? '' : String(v); });
  }
  function bound(value, scope) {
    var m = WHOLE.exec(value);
    return m ? lookup(m[1], scope) : interpolate(value, scope);
  }
  function camel(name) { return name.replace(/-([a-z])/g, function (_, c) { return c.toUpperCase(); }); }

  // ------------------------------------------------------------------ renderer
  function renderChildren(node, scope) {
    var out = [];
    node.childNodes.forEach(function (c) { out.push.apply(out, render(c, scope)); });
    return out;
  }

  function render(node, scope) {
    if (node.nodeType === 3) {
      return node.nodeValue.indexOf('{{') < 0 ? [document.createTextNode(node.nodeValue)]
        : [document.createTextNode(interpolate(node.nodeValue, scope))];
    }
    if (node.nodeType !== 1) return [];
    var tag = node.localName;

    if (tag === 'helmet') return [];
    if (tag === 'sc-if') return bound(node.getAttribute('value') || '', scope) ? renderChildren(node, scope) : [];
    if (tag === 'sc-for') {
      var list = bound(node.getAttribute('list') || '', scope) || [];
      var as = node.getAttribute('as') || 'item';
      var out = [];
      list.forEach(function (item) {
        var inner = Object.create(scope);
        inner[as] = item;
        out.push.apply(out, renderChildren(node, inner));
      });
      return out;
    }
    if (tag === 'x-import') {
      var ref = node.getAttribute('component-from-global-scope') || '';
      var name = ref.split('.').pop();
      var props = {};
      Array.prototype.forEach.call(node.attributes, function (a) {
        if (a.name === 'component-from-global-scope' || a.name.indexOf('hint-') === 0) return;
        props[camel(a.name)] = bound(a.value, scope);
      });
      var make = COMPONENTS[name];
      if (!make) { console.warn('Unknown component: ' + ref); return renderChildren(node, scope); }
      return [make(props, renderChildren(node, scope))];
    }

    var e = document.createElement(tag);
    Array.prototype.forEach.call(node.attributes, function (a) {
      var n = a.name;
      if (n.indexOf('hint-') === 0) return;
      if (n === 'onclick' || n === 'on-click') {
        var fn = bound(a.value, scope);
        if (typeof fn === 'function') e.addEventListener('click', function () { fn(); });
        return;
      }
      var v = bound(a.value, scope);
      if (v === false || v == null) return;
      e.setAttribute(n, v === true ? '' : String(v));
    });
    return [append(e, renderChildren(node, scope))];
  }

  // keep keyboard focus on the "same" element across re-renders
  function pathOf(node, root) {
    var path = [];
    while (node && node !== root) {
      var p = node.parentNode;
      if (!p) return null;
      path.unshift(Array.prototype.indexOf.call(p.children, node));
      node = p;
    }
    return node === root ? path : null;
  }
  function nodeAt(path, root) {
    var n = root;
    for (var i = 0; n && i < path.length; i++) n = n.children[path[i]];
    return n;
  }

  // ------------------------------------------------------------------ logic base class
  // The page's logic script declares `class Component extends DCLogic`; build_site.py turns it
  // into a classic script that runs after this one and sets window.DCComponent.
  function DCLogic(p) { this.props = p || {}; this.state = {}; }
  DCLogic.prototype.setState = function (patch) { Object.assign(this.state, patch); DCLogic.onChange(); };
  DCLogic.onChange = function () {};
  window.DCLogic = DCLogic;

  // ------------------------------------------------------------------ boot
  function boot() {
    var tpl = document.getElementById('dc-template');
    var root = document.getElementById('dc-root');
    var script = document.querySelector('script[data-dc-script]');
    if (!tpl || !root || !script) { console.error('Change impact: template, root or logic missing'); return; }
    var dc = tpl.content.querySelector('x-dc') || tpl.content;

    // styles from <helmet> go to <head>
    dc.querySelectorAll('helmet style').forEach(function (s) { document.head.appendChild(s.cloneNode(true)); });

    var props = {};
    try {
      var decl = JSON.parse(script.getAttribute('data-props') || '{}');
      Object.keys(decl).forEach(function (k) { if (k.charAt(0) !== '$' && decl[k] && 'default' in decl[k]) props[k] = decl[k]['default']; });
    } catch (err) { console.error('Change impact: data-props is not valid JSON', err); }

    var Component = window.DCComponent;
    if (typeof Component !== 'function') { console.error('Change impact: logic (DCComponent) missing'); return; }
    DCLogic.onChange = function () { schedule(); };
    var comp = new Component(props);

    var pending = false;
    function schedule() {
      if (pending) return;
      pending = true;
      Promise.resolve().then(function () { pending = false; draw(); });
    }
    function draw() {
      var focus = pathOf(document.activeElement, root);
      var nodes = renderChildren(dc, comp.renderVals());
      root.replaceChildren.apply(root, nodes);
      var f = focusAfterDraw ? root.querySelector(focusAfterDraw) : focus && nodeAt(focus, root);
      focusAfterDraw = null;
      if (f && f.focus) f.focus({ preventScroll: true });
    }
    draw();
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
})();
