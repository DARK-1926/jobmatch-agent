// Cinematic building blocks (mechanism only - design your own scene, type and palette).
// FilmScrub: scroll scrubs a frame sequence made by `hackkit film <video.mp4>`.
import { gsap } from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
gsap.registerPlugin(ScrollTrigger);

const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;
const phone = matchMedia('(max-width: 767px)').matches;

export class FilmScrub {
  // section: the element that gets pinned; it holds a <canvas> and optional [data-at] captions.
  constructor({ base, section, length = 3, onProgress, scrub = 0.4 }) {
    this.base = base; this.section = section; this.length = length; this.onProgress = onProgress;
    this.scrub = scrub;  // JobMatch change: configurable catch-up (true = follow the scroll exactly)
    this.canvas = section.querySelector('canvas'); this.ctx = this.canvas.getContext('2d');
    this.frames = []; this.state = { f: 0, p: 0 }; this.loaded = 0; this.count = 0;
    window.__film = this; // test hook: demo-steps can assert __film.state.f
  }

  async init() {
    const m = await (await fetch(`${this.base}/manifest.json`)).json();
    const v = phone && m.variants.m ? 'm' : 'd';
    this.count = m.variants[v].count;
    const src = (i) => `${this.base}/${v}/f_${String(i + 1).padStart(4, '0')}.webp`;
    await this.load(0, src); // poster first
    this.resize();
    addEventListener('resize', () => this.resize());
    if (reduced) return this.stills(src); // no scrubbing: a few stills instead
    for (let i = 1; i < this.count; i++) this.load(i, src); // in order: early scroll positions load first
    const captions = [...this.section.querySelectorAll('[data-at]')];
    gsap.to(this.state, {
      f: this.count - 1,
      ease: 'none',
      scrollTrigger: {
        trigger: this.section, start: 'top top', end: `+=${this.length * 100}%`, scrub: this.scrub, pin: true,
        onUpdate: (st) => {
          this.state.p = st.progress;
          captions.forEach((c) => c.classList.toggle('on', Math.abs(st.progress - +c.dataset.at) < (+c.dataset.span || 0.12)));
          this.onProgress?.(st.progress);
        },
      },
      onUpdate: () => this.draw(),
    });
  }

  load(i, src) {
    return new Promise((res) => {
      const img = new Image();
      img.decoding = 'async';
      img.onload = () => { this.loaded++; res(); };
      img.onerror = res;
      img.src = src(i);
      this.frames[i] = img;
    });
  }

  // If a frame is not loaded yet, draw the closest one that is (never a blank canvas).
  nearestReady(i) {
    for (let d = 0; d < this.count; d++) {
      for (const j of [i - d, i + d]) if (this.frames[j]?.naturalWidth) return this.frames[j];
    }
  }

  draw() {
    const img = this.nearestReady(Math.round(this.state.f));
    if (!img) return;
    const W = this.canvas.width, H = this.canvas.height;
    this.ctx.imageSmoothingQuality = 'high';  // JobMatch change: 720p sources are upscaled, so use the best filter
    const s = Math.max(W / img.naturalWidth, H / img.naturalHeight); // cover
    this.ctx.drawImage(img, (W - img.naturalWidth * s) / 2, (H - img.naturalHeight * s) / 2, img.naturalWidth * s, img.naturalHeight * s);
  }

  resize() {
    const r = Math.min(devicePixelRatio, 1.5);
    this.canvas.width = innerWidth * r;
    this.canvas.height = innerHeight * r;
    this.draw();
  }

  stills(src) {
    const wrap = document.createElement('div');
    wrap.className = 'film-stills';
    [0, 0.33, 0.66, 1].forEach((p) => {
      const im = new Image();
      im.src = src(Math.round(p * (this.count - 1)));
      im.alt = '';
      wrap.append(im);
    });
    this.section.append(wrap);
    this.canvas.hidden = true;
  }
}

// Subject sandwich: layers with data-speed move at different rates (1 = with the page).
export function parallax(root = document) {
  if (reduced) return;
  root.querySelectorAll('[data-speed]').forEach((el) => {
    const speed = parseFloat(el.dataset.speed);
    gsap.to(el, {
      yPercent: (1 - speed) * 60,
      ease: 'none',
      scrollTrigger: { trigger: el.closest('section'), start: 'top bottom', end: 'bottom top', scrub: true },
    });
  });
}

// Mask reveal: a clip-path grows on scroll to uncover the next scene (swap for a tear/ink mask-image).
export function maskReveal(el, { from = '0%', to = '150%' } = {}) {
  if (reduced) { el.style.clipPath = 'none'; return; }
  gsap.fromTo(el, { clipPath: `circle(${from} at 50% 55%)` }, {
    clipPath: `circle(${to} at 50% 55%)`,
    ease: 'none',
    scrollTrigger: { trigger: el, start: 'top bottom', end: 'top top', scrub: true },
  });
}

// Product swap: the big word, background colour and product image change together.
export function productSwap(root, items, { interval = 3500 } = {}) {
  const word = root.querySelector('[data-word]');
  const img = root.querySelector('[data-product]');
  let i = 0;
  const show = (k) => {
    const it = items[k];
    gsap.timeline()
      .to([word, img], { autoAlpha: 0, y: -30, duration: 0.35, ease: 'power2.in' })
      .add(() => { word.textContent = it.word; img.src = it.src; root.style.setProperty('--bg', it.bg); })
      .fromTo([word, img], { y: 40 }, { autoAlpha: 1, y: 0, duration: 0.6, ease: 'power3.out', stagger: 0.08 });
  };
  root.querySelectorAll('[data-go]').forEach((b) =>
    b.addEventListener('click', () => { i = (i + +b.dataset.go + items.length) % items.length; show(i); }));
  if (!reduced && interval) setInterval(() => { i = (i + 1) % items.length; show(i); }, interval);
  show(0);
}
