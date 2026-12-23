// Changing this name clears everything the previous worker stored.
const CACHE_NAME = 'android-foss-v0.0.16-2';
const HOME = new URL('./', self.location).href;
const CORE_ASSETS = [
	'./',
	'assets/styles.css',
	'assets/i18n.js',
	'assets/app.js',
	'assets/saved-theme.js',
	'assets/brand/android-foss-mark-126.png',
	'assets/icons/favicon-32.png',
	'assets/icons/apple-touch-icon.png',
	'assets/icons/icon-192.png',
	'assets/icons/icon-512.png',
	'catalog.json',
	'catalog-trust.json',
	'catalog-popularity.json',
	'catalog.html',
];

// Searches and script versions live in the query string, so every address of a file shares one cached copy.
function cacheKey(request) {
	const url = new URL(request.url);
	url.search = '';
	url.pathname = url.pathname.replace(/\/index\.html$/, '/');
	return url.href;
}

async function networkFirst(request) {
	const key = cacheKey(request);
	try {
		// Ask the server every time. The browser's own copy can be older than the page that needs it.
		const response = await fetch(request, { cache: 'no-cache' });
		if (response.ok) {
			const copy = response.clone();
			caches.open(CACHE_NAME).then(cache => cache.put(key, copy));
		}
		return response;
	} catch (error) {
		const cached = await caches.match(key) || (request.mode === 'navigate' && await caches.match(HOME));
		if (cached) return cached;
		throw error;
	}
}

self.addEventListener('install', event => {
	event.waitUntil(caches.open(CACHE_NAME).then(cache => cache.addAll(CORE_ASSETS.map(path => new Request(path, { cache: 'reload' })))));
	self.skipWaiting();
});

self.addEventListener('activate', event => {
	event.waitUntil(
		caches.keys()
			.then(keys => Promise.all(keys.filter(key => key !== CACHE_NAME).map(key => caches.delete(key))))
			.then(() => self.clients.claim())
	);
});

self.addEventListener('fetch', event => {
	const { request } = event;
	if (request.method !== 'GET' || new URL(request.url).origin !== self.location.origin) return;
	event.respondWith(networkFirst(request));
});
