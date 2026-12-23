// Changing this name clears everything the previous worker stored, old script versions included.
const CACHE_NAME = 'android-foss-v0.0.16-3';
const CACHE_PREFIX = 'android-foss-';
const HOME = new URL('./', self.location).href;
const CORE_ASSETS = [
	'./',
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

// Every search shares one cached copy of the page. Scripts and styles keep their version, so a page never gets one that
// was made for another version of it.
function cacheKey(request) {
	const url = new URL(request.url);
	if (!url.pathname.includes('/assets/')) url.search = '';
	url.pathname = url.pathname.replace(/\/index\.html$/, '/');
	return url.href;
}

// The pages say which version of each script and style they need.
async function storeCoreAssets() {
	const cache = await caches.open(CACHE_NAME);
	const store = paths => cache.addAll(paths.map(path => new Request(path, { cache: 'reload' })));
	await store(CORE_ASSETS);
	const pages = await Promise.all(['./', 'catalog.html'].map(async path => (await cache.match(path)).text()));
	await store([...new Set(pages.join().match(/assets\/[\w/-]+\.(?:js|css)\?v=\w+/g))]);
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
	event.waitUntil(storeCoreAssets());
	self.skipWaiting();
});

self.addEventListener('activate', event => {
	event.waitUntil(
		caches.keys()
			// Other sites on this address keep their copies in the same place.
			.then(keys => Promise.all(keys.filter(key => key.startsWith(CACHE_PREFIX) && key !== CACHE_NAME).map(key => caches.delete(key))))
			.then(() => self.clients.claim())
	);
});

self.addEventListener('fetch', event => {
	const { request } = event;
	if (request.method !== 'GET' || new URL(request.url).origin !== self.location.origin) return;
	event.respondWith(networkFirst(request));
});
