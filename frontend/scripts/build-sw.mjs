import { createHash } from 'node:crypto'
import { readdir, readFile, writeFile } from 'node:fs/promises'

const files = (await readdir(new URL('../dist/assets/', import.meta.url))).filter((name) =>
  /\.(js|css|svg|woff2?)$/.test(name),
)
const html = await readFile(new URL('../dist/index.html', import.meta.url), 'utf8')
const version = createHash('sha256')
  .update(html + files.join('\n'))
  .digest('hex')
  .slice(0, 12)
const urls = [
  '/',
  '/index.html',
  '/manifest.webmanifest',
  '/easyschool.svg',
  ...files.map((name) => '/assets/' + name),
]
const source = `/* Generated from this build. API responses and private data are never cached. */
const CACHE = 'easyschool-ui-${version}';
const PRECACHE = ${JSON.stringify(urls)};
self.addEventListener('install', event => { event.waitUntil(caches.open(CACHE).then(cache => cache.addAll(PRECACHE)).then(() => self.skipWaiting())); });
self.addEventListener('activate', event => { event.waitUntil(caches.keys().then(keys => Promise.all(keys.filter(key => key.startsWith('easyschool-ui-') && key !== CACHE).map(key => caches.delete(key)))).then(() => self.clients.claim())); });
self.addEventListener('fetch', event => {
  const request = event.request;
  const url = new URL(request.url);
  if (request.method !== 'GET' || url.origin !== self.location.origin || url.pathname === '/api' || url.pathname.startsWith('/api/')) return;
  if (request.mode === 'navigate') {
    event.respondWith(fetch(request).catch(() => caches.match('/index.html')));
    return;
  }
  if (PRECACHE.includes(url.pathname)) event.respondWith(caches.match(request).then(cached => cached || fetch(request)));
});
`
await writeFile(new URL('../dist/sw.js', import.meta.url), source)
console.log(`Service worker: ${urls.length} static files. API caching disabled.`)
