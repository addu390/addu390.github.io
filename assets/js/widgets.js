(function () {
  function stack() {
    let s = document.querySelector('.np-side-stack');
    if (s) return s;
    const bar = document.querySelector('.posts-right-bar');
    if (!bar) return null;
    s = document.createElement('div');
    s.className = 'np-side-stack';
    while (bar.firstChild) s.appendChild(bar.firstChild);
    bar.appendChild(s);
    return s;
  }

  function add(panel) {
    const s = stack();
    if (!s) return;
    panel.classList.add('np-side-panel');
    s.appendChild(panel);
  }

  window.npSidePanel = { add: add };

  document.addEventListener('DOMContentLoaded', () => {
    document.querySelectorAll('.np-article-body .np-side-panel').forEach(add);
  });
})();

(function () {
  document.documentElement.classList.add('np-choice-js');

  const choices = {};
  const storeKey = 'choice:' + location.pathname;

  function loadSaved() {
    try { return JSON.parse(localStorage.getItem(storeKey) || '{}') || {}; } catch (e) { return {}; }
  }

  function save() {
    try {
      const out = {};
      Object.keys(choices).forEach(k => { if (choices[k].carry) out[k] = choices[k].value; });
      localStorage.setItem(storeKey, JSON.stringify(out));
    } catch (e) { }
  }

  function test(expr) {
    return expr.split(';').every(raw => {
      const clause = raw.trim();
      if (!clause) return true;
      const negate = clause.includes('!=');
      const [key, values] = clause.split(negate ? '!=' : '=');
      const c = choices[key.trim()];
      const hit = values.split('|').map(v => v.trim()).includes(c ? c.value : undefined);
      return negate ? !hit : hit;
    });
  }

  function apply() {
    Object.keys(choices).forEach(name => {
      const c = choices[name];
      c.el.querySelectorAll('[data-value]').forEach(b => {
        b.setAttribute('aria-pressed', String(b.dataset.value === c.value));
      });
      if (c.select) c.select.value = c.value;
    });
    document.querySelectorAll('[data-when]').forEach(el => {
      el.hidden = !test(el.dataset.when);
    });
  }

  function choose(name, value) {
    choices[name].value = value;
    if (choices[name].carry) save();
    apply();
  }

  function buildSummary() {
    const names = Object.keys(choices);
    if (!names.length || !window.npSidePanel) return;
    const panel = document.createElement('section');
    panel.setAttribute('aria-label', 'Choices');
    const body = document.createElement('div');
    body.className = 'np-choice-summary';
    names.forEach(name => {
      const c = choices[name];
      const id = 'np-choice-summary-' + name;
      const label = document.createElement('label');
      label.htmlFor = id;
      label.textContent = c.label;
      const select = document.createElement('select');
      select.id = id;
      c.el.querySelectorAll('[data-value]').forEach(b => {
        const opt = document.createElement('option');
        opt.value = b.dataset.value;
        opt.textContent = b.textContent;
        select.appendChild(opt);
      });
      select.addEventListener('change', () => choose(name, select.value));
      c.select = select;
      body.appendChild(label);
      body.appendChild(select);
    });
    panel.appendChild(body);
    window.npSidePanel.add(panel);
  }

  document.addEventListener('DOMContentLoaded', () => {
    const saved = loadSaved();
    document.querySelectorAll('.np-choice').forEach(el => {
      const name = el.dataset.choice;
      const buttons = el.querySelectorAll('[data-value]');
      const values = Array.from(buttons).map(b => b.dataset.value);
      const pressed = el.querySelector('[data-value][aria-pressed="true"]');
      const def = pressed ? pressed.dataset.value : values[0];
      const carry = el.hasAttribute('data-carry');
      const stored = carry ? saved[name] : undefined;
      const labelEl = el.querySelector('.np-choice-label');
      choices[name] = {
        el: el,
        carry: carry,
        label: labelEl ? labelEl.textContent : name,
        value: values.includes(stored) ? stored : def
      };
      buttons.forEach(b => {
        b.type = 'button';
        b.addEventListener('click', () => choose(name, b.dataset.value));
      });
    });
    buildSummary();
    apply();
  });
})();

/* Image zoom: any image in an article body opens in a panel over the dimmed page,
   at the largest size that fits whole, with no scrolling. The close button, a click on the
   backdrop, or Esc closes it. Images inside links keep their link behaviour. */
(function () {
  let overlay = null;

  function close() {
    if (!overlay) return;
    overlay.remove();
    overlay = null;
    document.documentElement.classList.remove('np-zoom-open');
  }

  function open(src, alt, from) {
    close();
    overlay = document.createElement('div');
    overlay.className = 'np-zoom';
    overlay.setAttribute('role', 'dialog');
    overlay.setAttribute('aria-modal', 'true');
    overlay.setAttribute('aria-label', alt || 'Image');

    const panel = document.createElement('div');
    panel.className = 'np-zoom-panel';

    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'np-zoom-close black-button';
    btn.setAttribute('aria-label', 'Close');
    btn.textContent = 'Close';
    btn.addEventListener('click', close);
    const bar = document.createElement('div');
    bar.className = 'np-zoom-bar';
    bar.appendChild(btn);

    const img = document.createElement('img');
    img.alt = alt || '';
    // The largest size that shows the whole image inside the panel, measured from the
    // overlay's free space, so the panel never scrolls.
    function size() {
      if (!overlay) return;
      const o = getComputedStyle(overlay);
      const p = getComputedStyle(panel);
      const freeW = overlay.clientWidth - parseFloat(o.paddingLeft) - parseFloat(o.paddingRight)
        - parseFloat(p.paddingLeft) - parseFloat(p.paddingRight);
      const freeH = overlay.clientHeight - parseFloat(o.paddingTop) - parseFloat(o.paddingBottom)
        - parseFloat(p.paddingBottom) - bar.offsetHeight;
      const ratio = (img.naturalWidth && img.naturalHeight) ? img.naturalWidth / img.naturalHeight : 1;
      img.style.width = Math.max(80, Math.min(freeW, freeH * ratio)) + 'px';
    }
    img.addEventListener('load', size);
    window.addEventListener('resize', size);
    img.src = src;

    panel.appendChild(bar);
    panel.appendChild(img);
    overlay.appendChild(panel);
    overlay.addEventListener('click', (e) => { if (e.target === overlay) close(); });
    (from.closest('.newspaper') || document.body).appendChild(overlay);
    document.documentElement.classList.add('np-zoom-open');
  }

  document.addEventListener('keydown', (e) => { if (e.key === 'Escape') close(); });

  document.addEventListener('click', (e) => {
    const img = e.target.closest('.np-article-body img');
    if (!img || img.closest('a')) return;
    e.preventDefault();
    open(img.currentSrc || img.src, img.alt, img);
  });
})();
