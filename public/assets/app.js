(() => {
  'use strict';
  const config = window.MASAR_CONFIG || {};
  const number = String(config.whatsappNumber || '').replace(/[\s+()-]/g, '');
  const ready = /^9665\d{8}$/.test(number);
  const unavailable = 'Online enquiries are not open yet. Please check back shortly. No request has been sent.';
  const toast = document.querySelector('#contact-status');
  function status(message) {
    if (!toast) return;
    toast.textContent = message;
    toast.hidden = false;
  }
  function link(message) { return 'https://wa.me/' + number + '?text=' + encodeURIComponent(message); }
  const menu = document.querySelector('.menu-toggle');
  const nav = document.querySelector('#main-nav');
  menu?.addEventListener('click', () => {
    const open = menu.getAttribute('aria-expanded') !== 'true';
    menu.setAttribute('aria-expanded', String(open));
    menu.textContent = open ? 'Close' : 'Menu';
    nav.classList.toggle('is-open', open);
  });
  nav?.addEventListener('click', e => {
    if (e.target.closest('a')) {
      menu.setAttribute('aria-expanded', 'false'); menu.textContent = 'Menu'; nav.classList.remove('is-open');
    }
  });
  document.addEventListener('keydown', e => {
    if (e.key === 'Escape') {
      if (toast) toast.hidden = true;
      if (menu && nav.classList.contains('is-open')) { menu.click(); menu.focus(); }
    }
  });
  document.querySelectorAll('.submenu-toggle').forEach(button => button.addEventListener('click', () => {
    const open = button.parentElement.classList.toggle('open');
    button.setAttribute('aria-expanded', String(open));
  }));
  document.querySelectorAll('[data-whatsapp]').forEach(a => {
    const message = a.dataset.message || 'Hello ' + (config.businessName || 'Masar Makkah Taxi') + ', I would like a quote for a private transfer.';
    if (ready) { a.href = link(message); a.target = '_blank'; a.rel = 'noopener noreferrer'; }
    a.addEventListener('click', e => { if (!ready) { e.preventDefault(); status(unavailable); } });
  });
  document.querySelectorAll('[data-contact-number]').forEach(el => { el.textContent = ready ? '+' + number : 'WhatsApp booking opens soon'; });
  // Free automatic translation menu (GTranslate). Loaded only when the editor setting is on.
  if (document.querySelector('.gtranslate_wrapper')) {
    window.gtranslateSettings = {
      default_language: 'en',
      languages: ['en', 'ar', 'ur', 'id', 'ms', 'tr', 'bn', 'fr'],
      native_language_names: true,
      wrapper_selector: '.gtranslate_wrapper'
    };
    const widget = document.createElement('script');
    widget.src = 'https://cdn.gtranslate.net/widgets/latest/dropdown.js';
    widget.defer = true;
    document.body.appendChild(widget);
  }
  // Cookie choice. Analytics and other added codes wait until the visitor accepts.
  const consent = document.querySelector('#consent');
  if (consent) {
    const key = 'masar-cookie-choice';
    let started = false;
    const saved = () => { try { return localStorage.getItem(key); } catch { return null; } };
    const save = value => { try { localStorage.setItem(key, value); } catch {} };
    const show = open => { consent.hidden = !open; };
    // Scripts copied from a <template> are rebuilt so that they run, one after another in their written order.
    const place = (node, target) => {
      if (node.nodeName !== 'SCRIPT') { target.appendChild(document.importNode(node, true)); return null; }
      const script = document.createElement('script');
      [...node.attributes].forEach(a => script.setAttribute(a.name, a.value));
      script.textContent = node.textContent;
      if (!node.hasAttribute('src') || node.hasAttribute('async')) { target.appendChild(script); return null; }
      return new Promise(done => { script.async = false; script.onload = script.onerror = done; target.appendChild(script); });
    };
    const start = async () => {
      if (started) return;
      started = true;
      const id = consent.dataset.ga;
      if (id) {
        window.dataLayer = window.dataLayer || [];
        window.gtag = function () { window.dataLayer.push(arguments); };
        window.gtag('js', new Date());
        window.gtag('config', id);
        const tag = document.createElement('script');
        tag.async = true;
        tag.src = 'https://www.googletagmanager.com/gtag/js?id=' + id;
        document.head.appendChild(tag);
      }
      for (const holder of document.querySelectorAll('template[data-after-consent]')) {
        const target = holder.dataset.afterConsent === 'head' ? document.head : document.body;
        for (const node of [...holder.content.childNodes]) await place(node, target);
      }
    };
    const removeCookies = () => {
      const site = location.hostname.replace(/^www\./, '');
      document.cookie.split(';').map(c => c.split('=')[0].trim())
        .filter(name => /^_(ga|gid|gat|gcl|fbp|clck|clsk)/.test(name))
        .forEach(name => ['', '; domain=' + site, '; domain=.' + site].forEach(domain => {
          document.cookie = name + '=; Max-Age=0; path=/' + domain;
        }));
    };
    consent.addEventListener('click', e => {
      const button = e.target.closest('[data-consent]');
      if (!button) return;
      const choice = button.dataset.consent;
      save(choice);
      show(false);
      if (choice === 'yes') start();
      else if (started) { removeCookies(); location.reload(); }
    });
    document.querySelectorAll('[data-consent-open]').forEach(button => {
      button.hidden = false;
      button.addEventListener('click', () => show(true));
    });
    if (saved() === 'yes') start(); else if (saved() !== 'no') show(true);
  }
  // SAR / USD switch on the fare table. The riyal is pegged at 3.75 to the dollar.
  const currency = document.querySelector('.currency');
  if (currency) {
    currency.hidden = false;
    currency.addEventListener('click', e => {
      const choice = e.target.closest('[data-currency]');
      if (!choice) return;
      const usd = choice.dataset.currency === 'USD';
      currency.querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', String(b === choice)));
      document.querySelectorAll('[data-sar]').forEach(el => {
        el.textContent = usd ? 'USD ' + Math.round(el.dataset.sar / 3.75) : 'SAR ' + el.dataset.sar;
      });
    });
  }
  const form = document.querySelector('#quote-form');
  if (!form) return;
  form.querySelector('fieldset').disabled = false;
  const feedback = document.querySelector('#form-feedback');
  const pickup = form.elements.pickup;
  const destination = form.elements.destination;
  const travelDate = form.elements.date;
  const travelTime = form.elements.time;
  const localParts = new Intl.DateTimeFormat('en-CA', {timeZone:'Asia/Riyadh',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hourCycle:'h23'});
  function saudiNow() {
    const values = Object.fromEntries(localParts.formatToParts(new Date()).map(p => [p.type,p.value]));
    return {date:`${values.year}-${values.month}-${values.day}`,time:`${values.hour}:${values.minute}`};
  }
  travelDate.min = saudiNow().date;
  function validateJourney() {
    const same = pickup.value === destination.value && pickup.value !== 'Other location';
    destination.setCustomValidity(same ? 'Please choose different pickup and destination locations.' : '');
    const now = saudiNow();
    travelDate.min = now.date;
    travelTime.setCustomValidity(travelDate.value === now.date && travelTime.value && travelTime.value <= now.time ? 'Please choose a future pickup time in Saudi Arabia.' : '');
  }
  form.addEventListener('input', validateJourney);
  form.addEventListener('change', validateJourney);
  const params = new URLSearchParams(location.search);
  ['pickup','destination','vehicle'].forEach(name => {
    const value = params.get(name);
    if ([...form.elements[name].options].some(o => o.value === value)) form.elements[name].value = value;
  });
  validateJourney();
  form.addEventListener('submit', e => {
    e.preventDefault(); validateJourney();
    if (!form.reportValidity()) return;
    feedback.hidden = false;
    if (!ready) { feedback.textContent = unavailable; feedback.focus(); return; }
    const data = new FormData(form);
    const message = [
      'Hello ' + (config.businessName || 'Masar Makkah Taxi') + ', I would like a transfer quote.',
      '', 'Pickup: ' + data.get('pickup'), 'Destination: ' + data.get('destination'),
      'Date: ' + data.get('date'), 'Time: ' + data.get('time') + ' (Saudi Arabia time, UTC+3)',
      'Passengers: ' + data.get('passengers'), 'Large bags: ' + data.get('bags'),
      'Vehicle: ' + data.get('vehicle'),
      'Flight number: ' + (String(data.get('flight') || '').trim() || 'Not provided'),
      '', 'Please confirm availability, vehicle, total fare and pickup details.'
    ].join('\n');
    feedback.replaceChildren();
    const text = document.createElement('p'); text.textContent = 'Your enquiry is ready. Open WhatsApp and press Send. Your booking is confirmed only after we agree the fare and pickup details.';
    const next = document.createElement('a'); next.className = 'button'; next.textContent = 'Continue to WhatsApp'; next.href = link(message); next.target = '_blank'; next.rel = 'noopener noreferrer';
    feedback.append(text,next); next.style.marginTop = '12px'; next.focus();
  });
})();
