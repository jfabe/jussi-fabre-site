// Scroll reveal, staggered groups and count-up numbers
(function () {
  const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  if (reduce || !('IntersectionObserver' in window)) {
    document.querySelectorAll('.section-head').forEach((h) => h.classList.add('in'));
    return;
  }
  const groups = [
    ['.section-head', 0], ['.about-body', 0], ['.about-flags', 0], ['.noon', 0], ['.lead-in', 0], ['.dc-intro', 0],
    ['.mx-figure', 0], ['.mx-stat', 0.08], ['.exp-cell', 0.08], ['.sx-card', 0.1], ['.phase', 0.08], ['.role-box', 0],
    ['.split-card', 0.1], ['.cred-list li', 0.05], ['.stop', 0], ['.lang-row', 0.04], ['.proto', 0], ['footer .wrap > *', 0.08]
  ];
  const io = new IntersectionObserver((entries) => {
    entries.forEach((e) => {
      if (!e.isIntersecting) return;
      e.target.classList.add('in');
      e.target.querySelectorAll('[data-count]').forEach(countUp);
      io.unobserve(e.target);
    });
  }, { threshold: 0.15, rootMargin: '0px 0px -40px 0px' });

  groups.forEach(([sel, step]) => {
    const parents = new Map();
    document.querySelectorAll(sel).forEach((el) => {
      if (el.closest('.hero')) return;
      const i = parents.get(el.parentNode) || 0;
      parents.set(el.parentNode, i + 1);
      if (!el.classList.contains('section-head')) el.classList.add('mx-reveal');
      el.style.setProperty('--d', (i * step).toFixed(2) + 's');
      io.observe(el);
    });
  });

  // diagrams: lines draw in, nodes pop in, loop keeps flowing
  const vio = new IntersectionObserver((entries) => {
    entries.forEach((e) => {
      if (!e.isIntersecting) return;
      e.target.classList.add('in');
      vio.unobserve(e.target);
    });
  }, { threshold: 0.35 });
  document.querySelectorAll('.viz').forEach((v) => { v.classList.add('anim'); vio.observe(v); });

  // deck-log track draws as you scroll through the voyage
  const voyage = document.querySelector('.voyage');
  if (voyage) {
    const tick = () => {
      const r = voyage.getBoundingClientRect(), vh = window.innerHeight;
      const p = Math.min(1, Math.max(0, (vh * 0.75 - r.top) / r.height));
      voyage.style.setProperty('--vp', p.toFixed(3));
    };
    tick(); window.addEventListener('scroll', tick, { passive: true });
  }

  function countUp(el) {
    const end = parseInt(el.dataset.count, 10);
    const t0 = performance.now(), dur = 1400;
    function tick(t) {
      const p = Math.min(1, (t - t0) / dur);
      el.textContent = Math.round(end * (1 - Math.pow(1 - p, 3)));
      if (p < 1) requestAnimationFrame(tick);
    }
    el.textContent = '0';
    requestAnimationFrame(tick);
  }
})();
