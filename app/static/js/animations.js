(() => {
  if (!window.gsap || !window.matchMedia || navigator.connection?.saveData) return;
  const gsap = window.gsap;
  const ScrollTrigger = window.ScrollTrigger;
  if (ScrollTrigger) gsap.registerPlugin(ScrollTrigger);
  if (window.SplitText) gsap.registerPlugin(window.SplitText);
  const motion = gsap.matchMedia();

  motion.add('(prefers-reduced-motion: no-preference)', () => {
    const timeline = gsap.timeline({ defaults: { ease: 'power3.out', duration: .65 } });
    timeline.from('.site-header .nav-shell', { opacity: .65, y: -6, duration: .35 })
      .from('.hero [data-hero]', { opacity: .2, y: 12, stagger: .07 }, .09)
      .from('.hero-line > span', { opacity: .3, yPercent: 35, stagger: .12, duration: .82 }, .18)
      .from('[data-hero-image]', { clipPath: 'inset(4% 6% 4% 6% round 38px)', opacity: .75, duration: 1.08 }, .15)
      .from('[data-hero-note]', { opacity: .5, y: 15 }, .59);

    if (!ScrollTrigger) return;
    gsap.fromTo('[data-timeline]', { '--progress': 0 }, {
      '--progress': 1, ease: 'none',
      scrollTrigger: { trigger: '[data-timeline]', start: 'top 90%', end: 'bottom 47%', scrub: .38 },
    });
  });

  motion.add('(min-width: 1050px) and (pointer: fine) and (prefers-reduced-motion: no-preference)', () => {
    if (!ScrollTrigger || (navigator.hardwareConcurrency && navigator.hardwareConcurrency < 4)) return;
    const headline = document.querySelector('#diagnostic-heading');
    let split;
    if (headline && window.SplitText) {
      split = window.SplitText.create(headline, {
        type: 'lines', autoSplit: true,
        onSplit(instance) {
          return gsap.from(instance.lines, {
            y: 14, opacity: .4, stagger: .085,
            scrollTrigger: { trigger: headline, start: 'top 88%', once: true },
          });
        },
      });
    }
    gsap.utils.toArray('[data-diagnostic]').forEach(card => {
      gsap.fromTo(card.querySelector('img'), { scale: 1.1 }, {
        scale: 1, ease: 'none',
        scrollTrigger: { trigger: card, start: 'top 93%', end: 'center 52%', scrub: .42 },
      });
      gsap.from(card.querySelector('div'), {
        opacity: .5, y: 18, duration: .65,
        scrollTrigger: { trigger: card, start: 'top 83%', once: true },
      });
    });

    const lenis = window.Lenis ? new window.Lenis({
      duration: .85, smoothWheel: true, syncTouch: false,
      prevent: node => Boolean(node.closest?.('dialog, form, .table-scroll, .services-menu, .mobile-nav')),
    }) : null;
    let frame;
    let open;
    let close;
    if (lenis) {
      lenis.on('scroll', ScrollTrigger.update);
      frame = time => lenis.raf(time * 1000);
      gsap.ticker.add(frame);
      open = () => lenis.stop();
      close = () => lenis.start();
      document.addEventListener('gallery:open', open);
      document.addEventListener('gallery:close', close);
    }
    return () => {
      split?.revert();
      if (!lenis) return;
      gsap.ticker.remove(frame);
      document.removeEventListener('gallery:open', open);
      document.removeEventListener('gallery:close', close);
      lenis.destroy();
    };
  });
})();
