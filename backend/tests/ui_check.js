(lang) => {
  const out = [], vw = document.documentElement.clientWidth;
  const add = (kind, el, note) => out.push({kind, note: String(note).slice(0, 160),
    el: el ? (el.tagName.toLowerCase() + '.' + String(el.className.baseVal ?? el.className)).slice(0, 110) : ''});
  const seen = (el) => { const r = el.getBoundingClientRect(), s = getComputedStyle(el);
    return r.width > 1 && r.height > 1 && s.visibility !== 'hidden' && +s.opacity > 0.05; };
  const up = (el, f) => { for (let e = el; e && e !== document.documentElement; e = e.parentElement) if (f(e)) return e; };
  const scrolls = (el) => up(el.parentElement, (e) => /auto|scroll|hidden/.test(getComputedStyle(e).overflowX));
  const name = (el) => (el.innerText || el.value || el.getAttribute('aria-label') || '').trim().replace(/\s+/g, ' ').slice(0, 50);
  const all = [...document.body.querySelectorAll('*')].filter(seen);
  if (document.documentElement.scrollWidth > vw + 1) {
    add('page-too-wide', null, document.documentElement.scrollWidth + ' > ' + vw);
  }
  for (const el of all) {
    const r = el.getBoundingClientRect();
    if (getComputedStyle(el).pointerEvents !== 'none' && (r.right > vw + 2 || r.left < -2) && !scrolls(el) && !up(el, (e) => getComputedStyle(e).position === 'fixed')) add('outside', el, name(el));
  }
  const ctl = all.filter((e) => e.matches('button,a,input,select,textarea') && !up(e, (x) => ['fixed', 'sticky'].includes(getComputedStyle(x).position)));
  for (let i = 0; i < ctl.length; i++) for (let j = i + 1; j < ctl.length; j++) {
    if (ctl[i].contains(ctl[j]) || ctl[j].contains(ctl[i])) continue;
    const a = ctl[i].getBoundingClientRect(), b = ctl[j].getBoundingClientRect();
    const w = Math.min(a.right, b.right) - Math.max(a.left, b.left), h = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
    if (w > 3 && h > 3 && !scrolls(ctl[i])) add('overlap', ctl[i], name(ctl[i]) + ' / ' + name(ctl[j]));
  }
  for (const el of all) {
    if (el.matches('input,select,textarea,svg,svg *,canvas,pre')) continue;
    const s = getComputedStyle(el), own = [...el.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim());
    if (!own || s.display === 'inline' || el.classList.contains('sr-only')) continue;
    if (el.scrollWidth > el.clientWidth + 2 && !el.title && !/auto|scroll/.test(s.overflowX)) add('cut-text', el, name(el));
  }
  for (const el of all) if (el.matches('button,a,input:not([type=hidden]),select,textarea')) {
    const id = el.id && document.querySelector(`label[for="${CSS.escape(el.id)}"]`);
    if (!((el.innerText || '').trim() || el.getAttribute('aria-label') || el.getAttribute('aria-labelledby') || el.title || id || el.closest('label') || el.querySelector('title,img[alt]')))
      add('no-name', el, el.outerHTML.slice(0, 150));
  }
  const rgb = (c) => { const m = c.match(/[\d.]+/g); return m ? [+m[0], +m[1], +m[2], m[3] === undefined ? 1 : +m[3]] : [0, 0, 0, 0]; };
  const lum = (c) => { const f = c.slice(0, 3).map((v) => { v /= 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }); return .2126 * f[0] + .7152 * f[1] + .0722 * f[2]; };
  const over = (t, u) => [0, 1, 2].map((i) => t[i] * t[3] + u[i] * (1 - t[3])).concat(1);
  const ground = (el) => { const st = []; let e = el;
    for (; e; e = e.parentElement) { const s = getComputedStyle(e); if (s.backgroundImage !== 'none' && e !== document.body) return null;
      const c = rgb(s.backgroundColor); if (c[3] > 0) { st.push(c); if (c[3] === 1) break; } }
    return st.reverse().reduce((u, c) => over(c, u), [255, 255, 255, 1]); };
  // Names written in Latin letters in every language: products, networks, formats.
  const KNOWN = /AynPulse|Pulse|Ayn|ADMIN|Scanner|Admin|Facebook|Instagram|TikTok|LinkedIn|Reddit|YouTube|Twitter|WhatsApp|JavaScript|Webhooks?|PDF|CSV|RSS|Atom|Excel|HTML|URL|CCP|NIF|NIS|DZD|EUR|USD|macro-F1|Djezzy( Max)?|Ooredoo|Chrome|Linux|testclient|Test User|Français|English|One-Page|robots\.txt|Arabizi/g;
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (w.nextNode()) {
    const txt = w.currentNode.textContent.trim(), el = w.currentNode.parentElement;
    if (!txt || !el || !seen(el) || el.closest('script,style,noscript,svg,.sr-only')) continue;
    if (/^[a-z]+[A-Za-z0-9_]*(\.[A-Za-z0-9_]+)+$/.test(txt) && !el.closest('code,body [dir],.font-mono') && !/\.(dz|com|fr|net|org)$/.test(txt)) add('raw-key', el, txt);
    const foreign = !el.closest('code,body [dir=ltr],body [dir=auto],bdi,.font-mono,select,textarea');
    if (foreign && lang === 'ar' && /[A-Za-zÀ-ÿ]{3,}/.test(txt.replace(KNOWN, ''))) add('latin-in-arabic', el, txt);
    if (foreign && lang === 'fr' && /\b(the|and|with|your|this|from|for|are|not)\b/i.test(txt)) add('english-in-french', el, txt);
    if (foreign && lang === 'en' && /\b(les|des|une|pour|avec|votre|vos|dans|est|sur)\b/i.test(txt)) add('french-in-english', el, txt);
    const bg = ground(el); if (!bg || el.closest('[disabled],[aria-disabled=true]')) continue;
    const s = getComputedStyle(el), fg = over(rgb(s.color), bg), a = lum(fg), b = lum(bg);
    const ratio = (Math.max(a, b) + .05) / (Math.min(a, b) + .05), big = parseFloat(s.fontSize) >= 18.6 && +s.fontWeight >= 600 || parseFloat(s.fontSize) >= 24;
    if (ratio < (big ? 3 : 4.5)) add('contrast', el, ratio.toFixed(2) + ' ' + txt.slice(0, 40));
  }
  return out;
}
