const header = document.querySelector('[data-header]');
if (header) {
  const updateHeader = () => header.classList.toggle('scrolled', window.scrollY > 25);
  updateHeader();
  window.addEventListener('scroll', updateHeader, { passive: true });
}
const menus = [...document.querySelectorAll('.services-menu, .mobile-nav')];
for (const menu of menus) {
  menu.addEventListener('keydown', event => {
    if (event.key === 'Escape' && menu.open) {
      event.preventDefault();
      menu.open = false;
      menu.querySelector('summary').focus();
    }
  });
}
document.addEventListener('click', event => {
  for (const menu of menus) if (menu.open && !menu.contains(event.target)) menu.open = false;
});

const gallery = [...document.querySelectorAll('[data-gallery]')];
const lightbox = document.querySelector('[data-lightbox]');
if (gallery.length && lightbox?.showModal) {
  const image = lightbox.querySelector('[data-lightbox-image]');
  const caption = lightbox.querySelector('[data-caption-text]');
  let active = 0;
  let opener;
  let touchX;
  const show = index => {
    active = (index + gallery.length) % gallery.length;
    const link = gallery[active];
    image.src = link.href;
    image.alt = link.querySelector('img').alt;
    caption.textContent = link.dataset.caption + ' · ' + (active + 1) + ' / ' + gallery.length;
  };
  gallery.forEach((link, index) => link.addEventListener('click', event => {
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    opener = link;
    show(index);
    lightbox.showModal();
    lightbox.querySelector('[data-close]').focus();
    document.dispatchEvent(new Event('gallery:open'));
  }));
  lightbox.querySelector('[data-close]').addEventListener('click', () => lightbox.close());
  lightbox.querySelector('[data-prev]').addEventListener('click', () => show(active - 1));
  lightbox.querySelector('[data-next]').addEventListener('click', () => show(active + 1));
  lightbox.addEventListener('close', () => {
    document.dispatchEvent(new Event('gallery:close'));
    opener?.focus();
  });
  lightbox.addEventListener('click', event => { if (event.target === lightbox) lightbox.close(); });
  lightbox.addEventListener('keydown', event => {
    if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
      event.preventDefault();
      show(active + (event.key === 'ArrowLeft' ? -1 : 1));
    }
  });
  image.addEventListener('touchstart', event => { touchX = event.changedTouches[0]?.clientX; }, { passive: true });
  image.addEventListener('touchend', event => {
    if (touchX === undefined) return;
    const distance = event.changedTouches[0].clientX - touchX;
    if (Math.abs(distance) > 48) show(active + (distance > 0 ? -1 : 1));
    touchX = undefined;
  }, { passive: true });
}

const consultation = document.querySelector('[data-consultation]');
if (consultation) {
  const date = consultation.elements.preferred_date;
  const session = consultation.elements.preferred_session;
  const time = consultation.elements.preferred_time;
  const placeholder = time.options[0].cloneNode(true);
  const groups = [...time.querySelectorAll('optgroup')];
  const clinicClock = new Intl.DateTimeFormat('en-GB', {
    timeZone: 'Asia/Kolkata', year: 'numeric', month: '2-digit', day: '2-digit',
    hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
  });

  const updateTimes = () => {
    const selectedTime = time.value;
    const now = Object.fromEntries(clinicClock.formatToParts(new Date()).map(({type, value}) => [type, value]));
    const dateIsToday = date.value === [now.year, now.month, now.day].join('-');
    const selectedGroups = groups.filter(group => session.value === 'any' || group.dataset.session === session.value);
    const availableGroups = selectedGroups.map(group => {
      const copy = group.cloneNode(true);
      if (dateIsToday) {
        const minute = now.hour + ':' + now.minute;
        for (const option of [...copy.children]) {
          if (option.value <= minute) option.remove();
        }
      }
      return copy;
    }).filter(group => group.children.length > 0);
    const firstOption = placeholder.cloneNode(true);
    if (!session.value) firstOption.textContent = 'Select a session first';
    time.replaceChildren(firstOption, ...availableGroups);
    time.value = [...time.options].some(option => option.value === selectedTime) ? selectedTime : '';
    time.disabled = !session.value;
  };

  date.addEventListener('change', updateTimes);
  session.addEventListener('change', updateTimes);
  window.addEventListener('pageshow', updateTimes);
  updateTimes();
}

const prefersMotion = window.matchMedia('(prefers-reduced-motion: no-preference)');
if (prefersMotion.matches && 'IntersectionObserver' in window) {
  const reveal = new IntersectionObserver(entries => {
    for (const entry of entries) {
      if (!entry.isIntersecting) continue;
      reveal.unobserve(entry.target);
      if (!prefersMotion.matches) continue;
      const isImage = entry.target.dataset.reveal === 'image';
      entry.target.animate(isImage
        ? [{ clipPath: 'inset(5% 0% 5% 0% round 20px)', opacity: .65 }, { clipPath: 'inset(0%)', opacity: 1 }]
        : [{ opacity: .72, transform: 'translateY(11px)' }, { opacity: 1, transform: 'none' }],
      { duration: 550, easing: 'cubic-bezier(.2,.72,.2,1)' });
    }
  }, { threshold: .12 });
  document.querySelectorAll('[data-reveal]').forEach(element => reveal.observe(element));
}
