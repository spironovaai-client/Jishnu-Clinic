(() => {
  const intro = document.querySelector('[data-home-intro]');
  const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
  if (!intro?.showModal || reduceMotion.matches || window.location.hash) return;

  const seenKey = 'jishnu-home-intro';
  try {
    if (sessionStorage.getItem(seenKey)) return;
    sessionStorage.setItem(seenKey, '1');
  } catch {
    // The intro also works when browser storage is unavailable.
  }

  const finish = (skipped = false) => {
    if (!intro.open) return;
    window.clearTimeout(fallback);
    reduceMotion.removeEventListener('change', motionChanged);
    intro.close();
    if (skipped) document.getElementById('main')?.focus({ preventScroll: true });
  };
  const motionChanged = event => {
    if (event.matches) finish();
  };

  intro.addEventListener('animationend', event => {
    if (event.target === intro && event.animationName === 'home-intro-reveal') finish();
  });
  intro.querySelector('.home-intro-skip').addEventListener('click', () => finish(true));
  intro.addEventListener('cancel', event => {
    event.preventDefault();
    finish(true);
  });
  reduceMotion.addEventListener('change', motionChanged);
  intro.showModal();
  const fallback = window.setTimeout(finish, 2100);
})();
