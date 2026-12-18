// frontend/public/sw.js
const CACHE_NAME_STATIC = 'textora-static-v3';
const CACHE_NAME_FONTS = 'textora-fonts-v2';
const CACHE_NAME_WASM = 'textora-wasm-v2';

const STATIC_PRECACHE = [
  '/',
  '/favicon.ico',
];

// Install Event - Pre-cache core application shell
//
// `cache.addAll` is all-or-nothing: ONE entry that is not ok (this app serves no
// /favicon.ico, so it 404s) rejects the whole install, the worker never activates,
// and every cache tier below — WASM, fonts, chunks, the offline shell — silently
// never exists. The offline promise is the shell, not the icon, so each entry is
// cached on its own and a missing optional asset is logged instead of fatal.
self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME_STATIC).then((cache) =>
      Promise.all(
        STATIC_PRECACHE.map((url) =>
          cache.add(url).catch((error) => {
            console.warn('[Textora SW] precache skipped for', url, error);
          })
        )
      )
    )
  );
  self.skipWaiting();
});

// Activate Event - Claim clients and clean obsolete caches
self.addEventListener('activate', (event) => {
  const currentCaches = [CACHE_NAME_STATIC, CACHE_NAME_FONTS, CACHE_NAME_WASM];
  event.waitUntil(
    caches.keys().then((cacheNames) => {
      return Promise.all(
        cacheNames
          .filter((name) => !currentCaches.includes(name))
          .map((name) => caches.delete(name))
      );
    })
  );
  self.clients.claim();
});

// Fetch Event - Tiered caching strategy
self.addEventListener('fetch', (event) => {
  const { request } = event;
  const url = new URL(request.url);

  // 1. WASM & OpenCV.js (8.3MB) - Cache First with long-term retention
  if (
    url.pathname.includes('opencv.js') ||
    url.pathname.endsWith('.wasm') ||
    url.hostname.includes('docs.opencv.org')
  ) {
    event.respondWith(
      caches.open(CACHE_NAME_WASM).then(async (cache) => {
        const cached = await cache.match(request);
        if (cached) return cached;

        try {
          const networkResponse = await fetch(request);
          if (networkResponse && networkResponse.status === 200) {
            cache.put(request, networkResponse.clone());
          }
          return networkResponse;
        } catch (err) {
          return cached || new Response('WASM offline unavailable', { status: 503 });
        }
      })
    );
    return;
  }

  // 2. Font Files (Google Fonts, opentype.js font buffers, .woff2, .ttf, .otf)
  if (
    url.origin === 'https://fonts.googleapis.com' ||
    url.origin === 'https://fonts.gstatic.com' ||
    url.pathname.match(/\.(woff|woff2|ttf|otf|eot)$/)
  ) {
    event.respondWith(
      caches.open(CACHE_NAME_FONTS).then(async (cache) => {
        const cached = await cache.match(request);
        const fetchPromise = fetch(request)
          .then((networkResponse) => {
            if (networkResponse && networkResponse.status === 200) {
              cache.put(request, networkResponse.clone());
            }
            return networkResponse;
          })
          .catch(() => cached);

        return cached || fetchPromise;
      })
    );
    return;
  }

  // 3. Same-origin React bundle chunks & Next.js static assets ONLY.
  // Never intercept cross-origin scripts/styles (e.g. checkout.razorpay.com,
  // plausible.io, googletagmanager.com) — SW fetch on cross-origin scripts
  // breaks Razorpay Checkout script loading.
  if (
    url.origin === self.location.origin &&
    (url.pathname.startsWith('/_next/static/') ||
      request.destination === 'script' ||
      request.destination === 'style')
  ) {
    event.respondWith(
      caches.open(CACHE_NAME_STATIC).then(async (cache) => {
        const cached = await cache.match(request);
        if (cached) return cached;

        const networkResponse = await fetch(request);
        if (networkResponse && networkResponse.status === 200) {
          cache.put(request, networkResponse.clone());
        }
        return networkResponse;
      })
    );
    return;
  }

  // 4. HTML Navigation (Single-Page App shell with offline fallback)
  if (request.mode === 'navigate') {
    event.respondWith(
      fetch(request)
        .then((networkResponse) => {
          const resClone = networkResponse.clone();
          caches.open(CACHE_NAME_STATIC).then((cache) => cache.put('/', resClone));
          return networkResponse;
        })
        .catch(async () => {
          const cachedShell = await caches.match('/');
          return cachedShell || new Response('Textora Offline', { status: 200, headers: { 'Content-Type': 'text/html' } });
        })
    );
  }
});
