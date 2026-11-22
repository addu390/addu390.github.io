// Light/dark theme switching. The initial theme is set in <head> by
// _includes/theme-init.html; this file handles the toggle and keeps diagrams,
// comments and canvas demos in step with the theme.
(function () {
  'use strict';

  var root = document.documentElement;
  var DARK_HASH = '#dark';

  function current() {
    return root.getAttribute('data-theme') === 'dark' ? 'dark' : 'light';
  }

  // SVG diagrams carry their own dark palette, switched on by the #dark fragment.
  function themeImage(img, theme) {
    var src = img.getAttribute('src');
    if (!src) return;
    var base = src.replace(/#dark$/, '');
    if (!/\.svg$/i.test(base)) return;
    var next = theme === 'dark' ? base + DARK_HASH : base;
    if (next !== src) img.setAttribute('src', next);
  }

  function themeImages(theme) {
    document.querySelectorAll('img[src*=".svg"]').forEach(function (img) {
      themeImage(img, theme);
    });
  }

  function themeComments(theme) {
    var frame = document.querySelector('iframe.giscus-frame');
    if (!frame) return;
    frame.contentWindow.postMessage(
      { giscus: { setConfig: { theme: window.npTheme.comments(theme) } } },
      'https://giscus.app'
    );
  }

  function updateToggles(theme) {
    var label = theme === 'dark' ? 'Switch to light theme' : 'Switch to dark theme';
    document.querySelectorAll('[data-theme-toggle]').forEach(function (btn) {
      btn.setAttribute('aria-label', label);
      btn.setAttribute('title', label);
    });
  }

  function apply(theme, save) {
    root.setAttribute('data-theme', theme);
    if (save) {
      try { localStorage.setItem('theme', theme); } catch (e) {}
    }
    themeImages(theme);
    themeComments(theme);
    updateToggles(theme);
    document.dispatchEvent(new CustomEvent('themechange', { detail: { theme: theme } }));
  }

  document.addEventListener('click', function (event) {
    if (!event.target.closest('[data-theme-toggle]')) return;
    apply(current() === 'dark' ? 'light' : 'dark', true);
  });

  // Follow OS changes until the reader picks a theme.
  if (window.matchMedia) {
    var query = matchMedia('(prefers-color-scheme: dark)');
    var onChange = function (e) {
      var saved = null;
      try { saved = localStorage.getItem('theme'); } catch (err) {}
      if (!saved) apply(e.matches ? 'dark' : 'light', false);
    };
    if (query.addEventListener) query.addEventListener('change', onChange);
  }

  // Images added later (sliders, zoom overlay) and src swaps.
  new MutationObserver(function (records) {
    var theme = current();
    records.forEach(function (r) {
      if (r.type === 'attributes' && r.target.tagName === 'IMG') themeImage(r.target, theme);
      r.addedNodes.forEach(function (n) {
        if (n.nodeType !== 1) return;
        if (n.tagName === 'IMG') themeImage(n, theme);
        else if (n.querySelectorAll) n.querySelectorAll('img').forEach(function (i) { themeImage(i, theme); });
        if (n.tagName === 'IFRAME' && n.classList.contains('giscus-frame')) {
          n.addEventListener('load', function () { themeComments(current()); });
        }
      });
    });
  }).observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ['src'] });

  // Giscus loads with the theme from its <script> tag; once its first message
  // arrives (it is ready), send the current theme a single time.
  var commentsReady = false;
  window.addEventListener('message', function (event) {
    if (commentsReady || event.origin !== 'https://giscus.app') return;
    commentsReady = true;
    themeComments(current());
  });

  themeImages(current());
  updateToggles(current());
})();
