(() => {
	'use strict';

	const APP_VERSION = '0.0.16';
	const PAGE_SIZE = 24;
	const THEME_KEY = 'android-foss-theme';
	const requestedLocale = new URL(window.location.href).searchParams.get('lang') || navigator.language || 'en';
	const activeLocale = requestedLocale.toLowerCase().startsWith('es') ? 'es' : 'en';
	const text = window.androidFossText[activeLocale];
	const formatter = new Intl.NumberFormat(activeLocale);
	const compactFormatter = new Intl.NumberFormat(activeLocale, { notation: 'compact', maximumFractionDigits: 1 });
	const dateFormatter = new Intl.DateTimeFormat(activeLocale, { dateStyle: 'medium' });
	// The guides in doc/ are listed by path, and GitHub renders them.
	const REPOSITORY_FILES = 'https://github.com/SysAdminDoc/android-foss/blob/master/';
	const VERIFICATION_URL = 'https://verification.f-droid.org/packages/';
	// Android's version names by API level, down to the oldest one a listed app still asks for.
	const ANDROID_VERSIONS = {
		1: '1.0', 9: '2.3', 11: '3.0', 14: '4.0', 15: '4.0.3', 16: '4.1', 17: '4.2', 18: '4.3', 19: '4.4', 21: '5.0', 22: '5.1',
		23: '6.0', 24: '7.0', 25: '7.1', 26: '8.0', 27: '8.1', 28: '9', 29: '10', 30: '11', 31: '12', 32: '12L', 33: '13', 34: '14',
		35: '15', 36: '16', 37: '17',
	};
	const ANDROID_CHOICES = Object.keys(ANDROID_VERSIONS).filter(level => level >= 14).reverse();
	const LICENSE_FAMILIES = [
		['agpl', /^AGPL-/],
		['weak', /^(LGPL|MPL)-/],
		['gpl', /^GPL-/],
		['public', /^(Unlicense|CC0-1\.0|0BSD|WTFPL)$/],
		['permissive', /^(Apache-|MIT|BSD-|ISC$|Zlib$|CC-BY-\d)/],
	];

	const elements = {
		search: document.querySelector('#catalog-search'),
		category: document.querySelector('#filter-category'),
		store: document.querySelector('#filter-store'),
		trust: document.querySelector('#filter-trust'),
		recency: document.querySelector('#filter-recency'),
		host: document.querySelector('#filter-host'),
		discovery: document.querySelector('#filter-discovery'),
		license: document.querySelector('#filter-license'),
		licenseHint: document.querySelector('#license-hint'),
		android: document.querySelector('#filter-android'),
		exclude: document.querySelector('#filter-exclude'),
		advanced: document.querySelector('#advanced-filters'),
		sort: document.querySelector('#filter-sort'),
		clear: document.querySelector('#clear-filters'),
		emptyClear: document.querySelector('#empty-clear'),
		grid: document.querySelector('#catalog-grid'),
		empty: document.querySelector('#empty-state'),
		status: document.querySelector('#status'),
		dataNotice: document.querySelector('#data-notice'),
		resultCount: document.querySelector('#result-count'),
		resultsTitle: document.querySelector('#results-title'),
		resultSummary: document.querySelector('#result-summary'),
		dataDates: document.querySelector('#data-dates'),
		loadMore: document.querySelector('#load-more'),
		chips: document.querySelector('#active-filters'),
		theme: document.querySelector('#theme-select'),
		metaTheme: document.querySelector('meta[name="theme-color"]'),
		statApps: document.querySelector('#stat-apps'),
		statCategories: document.querySelector('#stat-categories'),
		statLinks: document.querySelector('#stat-links'),
	};

	const state = {
		items: [],
		matches: [],
		query: '',
		visibleLimit: PAGE_SIZE,
	};

	// Every select filter, in the order its chip appears. Each key is also its name in the page address.
	const filters = [
		{ key: 'category', control: elements.category, matches: (item, value) => item.category === value },
		{ key: 'store', control: elements.store, matches: (item, value) => (value === 'none' ? !item.stores.length : item.stores.includes(value)) },
		{ key: 'trust', control: elements.trust, matches: matchesTrust },
		{ key: 'updated', control: elements.recency, matches: matchesRecency },
		{ key: 'host', control: elements.host, matches: (item, value) => item.sourceHost === value },
		{ key: 'discovery', control: elements.discovery, matches: matchesDiscovery },
		{ key: 'license', control: elements.license, matches: (item, value) => item.licenseFamilies.includes(value) },
		{ key: 'android', control: elements.android, matches: (item, value) => item.minSdk === null || item.minSdk <= Number(value) },
	];

	function normalizeUrl(value) {
		return String(value || '').replace(/\/$/, '').toLowerCase();
	}

	// Lowercase without accents, so "camara" finds "Cámaras".
	function fold(value) {
		return value.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase();
	}

	function safeExternalUrl(value) {
		try {
			const url = new URL(value, REPOSITORY_FILES);
			return url.protocol === 'https:' || url.protocol === 'http:' ? url.href : '#';
		} catch {
			return '#';
		}
	}

	function unique(values) {
		return [...new Set(values.filter(Boolean))];
	}

	function maxDate(values) {
		const dates = values.filter(value => /^\d{4}-\d{2}-\d{2}$/.test(value || '')).sort();
		return dates.length ? dates.at(-1) : null;
	}

	function daysSince(value) {
		if (!value) return null;
		const parsed = Date.parse(`${String(value).slice(0, 10)}T00:00:00Z`);
		if (Number.isNaN(parsed)) return null;
		return Math.max(0, Math.floor((Date.now() - parsed) / 86400000));
	}

	function licenseFamily(license) {
		return LICENSE_FAMILIES.find(([, pattern]) => pattern.test(license))?.[0] || 'other';
	}

	function categoryLabel(category) {
		return text.categories?.[category] || category;
	}

	function permissionLabels(permissions) {
		const labels = permissions.map(permission => {
			if (permission.startsWith('android.permission.health.')) return text.healthData;
			// FOREGROUND_SERVICE_CAMERA and the like only say what the background work is for.
			return text.permissions[permission.split('.').at(-1).trim().replace(/^(FOREGROUND_SERVICE)_.+/, '$1')];
		});
		// The ones without a name are mostly for system apps, and their technical names help nobody.
		const unnamed = labels.filter(label => !label).length;
		return unique([...labels, unnamed ? text.rarePermissions(unnamed) : null]);
	}

	function antiFeatureLabel(name) {
		return text.antiFeatures[name] || name;
	}

	function buildIndexes(trustData, popularityData) {
		const packages = Object.values(trustData?.entries || {}).flatMap(entry => entry?.packages || []).filter(Boolean);
		return {
			packages: new Map(packages.map(item => [`${item.store} ${item.packageId}`, item])),
			sources: new Map(Object.entries(popularityData?.sources || {}).map(([url, source]) => [normalizeUrl(url), source])),
		};
	}

	function latestDate(packages, popularity) {
		const store = maxDate(packages.map(item => item.lastUpdated));
		if (store) return { date: store, label: text.storeUpdated };
		for (const [value, label] of [[popularity?.latestReleaseDate, text.sourceReleased], [popularity?.sourcePushed, text.sourceUpdated]]) {
			const date = maxDate([value]);
			if (date) return { date, label };
		}
		return { date: null, label: null };
	}

	function storeSummary(packages) {
		const summaries = packages.map(item => item.summary || {});
		for (const locale of [activeLocale, 'en']) {
			const found = summaries.find(summary => summary[locale]);
			if (found) return { text: found[locale], locale };
		}
		return null;
	}

	function prepareItem(entry, indexes, index) {
		const packages = (entry.storeLinks || [])
			.map(link => indexes.packages.get(`${link.store} ${link.packageId}`))
			.filter(Boolean);
		const popularity = indexes.sources.get(normalizeUrl(entry.sourceUrl)) || null;
		const stores = unique((entry.storeLinks || []).map(link => link.store));
		const packageIds = unique((entry.storeLinks || []).map(link => link.packageId));
		const updated = latestDate(packages, popularity);
		const age = daysSince(updated.date);
		const licenses = unique(packages.map(item => item.license));
		const minSdks = packages.map(item => item.minSdk).filter(Number.isInteger);
		const reproduciblePackage = packages.find(item => item.reproducible === true)?.packageId || null;
		const summary = storeSummary(packages);
		const score =
			(stores.length ? 16 : 0) +
			(packages.length ? 12 : 0) +
			(reproduciblePackage ? 8 : 0) +
			(updated.date ? Math.max(0, 8 - Math.floor((age || 0) / 180)) : 0) +
			(popularity && Number.isInteger(popularity.stars) ? Math.min(10, Math.log10(popularity.stars + 1) * 3) : 0);

		return {
			...entry,
			name: String(entry.name),
			category: String(entry.category),
			sourceHost: String(entry.sourceHost || ''),
			added: String(entry.added || ''),
			index,
			categoryLabel: String(categoryLabel(entry.category)),
			stores,
			packageIds,
			packages,
			popularity,
			updated,
			age,
			summary,
			licenses,
			licenseFamilies: licenses.length ? unique(licenses.map(licenseFamily)) : ['unknown'],
			minSdk: minSdks.length ? Math.min(...minSdks) : null,
			antiFeatures: unique(packages.flatMap(item => item.antiFeatures || [])),
			sensitivePermissions: unique(packages.flatMap(item => item.sensitivePermissions || [])).map(String),
			otherPermissions: unique(packages.flatMap(item => item.otherPermissions || [])).map(String),
			permissionCount: Math.max(0, ...packages.map(item => item.permissionCount || 0)),
			appPermissionCount: Math.max(0, ...packages.map(item =>
				(item.permissionCount || 0) - (item.sensitivePermissions || []).length - (item.otherPermissions || []).length)),
			reproduciblePackage,
			sourceArchive: packages.some(item => item.sourceArchive === true),
			noAntiFeatures: packages.length > 0 && packages.every(item => !item.antiFeatures || item.antiFeatures.length === 0),
			replaces: entry.replaces || [],
			foldedReplaces: (entry.replaces || []).map(fold),
			score,
			searchText: fold([
				entry.name,
				...(entry.replaces || []),
				entry.category,
				categoryLabel(entry.category),
				entry.sourceHost,
				entry.sourceUrl,
				...stores,
				...packageIds,
				...packages.flatMap(item => Object.values(item.summary || {})),
			].join(' ')),
		};
	}

	/** Leaves out a record this page can't read, so it doesn't cost the rest of the list. */
	function prepareItems(entries, indexes) {
		return entries.flatMap((entry, index) => {
			try {
				return [prepareItem(entry, indexes, index)];
			} catch (error) {
				console.error('Left out an entry:', entry, error);
				return [];
			}
		});
	}

	function fillSelect(select, choices) {
		const fragment = document.createDocumentFragment();
		for (const [value, label] of choices) {
			const option = document.createElement('option');
			option.value = value;
			option.textContent = label;
			fragment.append(option);
		}
		select.append(fragment);
	}

	function fillExcludeFilter() {
		// An anti-feature named in the address keeps its box even when no store details loaded, so the address survives a refresh.
		const requested = (new URL(window.location.href).searchParams.get('exclude') || '').split(',');
		const counts = new Map(requested.filter(name => Object.hasOwn(text.antiFeatures, name)).map(name => [name, 0]));
		for (const name of state.items.flatMap(item => item.antiFeatures)) counts.set(name, (counts.get(name) || 0) + 1);
		const names = [...counts.keys()].sort((left, right) => counts.get(right) - counts.get(left));
		for (const name of names) {
			const label = makeElement('label', 'exclude-option');
			const box = document.createElement('input');
			box.type = 'checkbox';
			box.value = name;
			label.append(box, makeElement('span', '', antiFeatureLabel(name)));
			elements.exclude.append(label);
		}
		elements.exclude.hidden = names.length === 0;
	}

	function fillFilters() {
		const byLabel = (left, right) => left[1].localeCompare(right[1], activeLocale);
		fillSelect(elements.category, unique(state.items.map(item => item.category)).map(name => [name, categoryLabel(name)]).sort(byLabel));
		fillSelect(elements.host, unique(state.items.map(item => item.sourceHost)).map(name => [name, name]).sort(byLabel));
		fillSelect(elements.license, Object.entries(text.licenses).map(([family, [label]]) => [family, label]));
		fillSelect(elements.android, ANDROID_CHOICES.map(level => [level, text.androidOption(ANDROID_VERSIONS[level])]));
		fillExcludeFilter();
		for (const { control } of filters) {
			for (const option of control.options) option.dataset.label = option.textContent;
		}
	}

	function excludeBoxes() {
		return [...elements.exclude.querySelectorAll('input')];
	}

	function applyLocale() {
		document.documentElement.lang = activeLocale;
		if (!text.page) return;
		for (const node of document.querySelectorAll('[data-i18n]')) node.textContent = text.page[node.dataset.i18n];
		for (const node of document.querySelectorAll('[data-i18n-label]')) node.setAttribute('aria-label', text.page[node.dataset.i18nLabel]);
		for (const node of document.querySelectorAll('[data-i18n-placeholder]')) node.placeholder = text.page[node.dataset.i18nPlaceholder];
	}

	function matchesTrust(item, value) {
		if (!value) return true;
		if (value === 'anti-features') return item.antiFeatures.length > 0;
		if (value === 'sensitive-permissions') return item.sensitivePermissions.length > 0;
		if (value === 'no-anti-features') return item.noAntiFeatures;
		if (value === 'source-archive') return item.sourceArchive;
		if (value === 'reproducible-verified') return Boolean(item.reproduciblePackage);
		return true;
	}

	function matchesRecency(item, value) {
		if (!value) return true;
		if (value === 'unknown') return item.age === null;
		if (value === 'stale') return item.age !== null && item.age > 730;
		return item.age !== null && item.age <= Number(value);
	}

	function matchesDiscovery(item, value) {
		if (!value) return true;
		const popularity = item.popularity;
		if (!popularity || popularity.available !== true) return false;
		if (value === 'stars100') return Number(popularity.stars) >= 100;
		if (value === 'stars1000') return Number(popularity.stars) >= 1000;
		if (value === 'has-release') return Boolean(popularity.latestReleaseDate);
		if (value === 'source-updated-365') {
			const age = daysSince(popularity.sourcePushed || popularity.sourceUpdated);
			return age !== null && age <= 365;
		}
		return true;
	}

	function compareItems(left, right) {
		const mode = elements.sort.value;
		if (mode === 'name') return left.name.localeCompare(right.name);
		if (mode === 'category') return left.categoryLabel.localeCompare(right.categoryLabel, activeLocale) || left.name.localeCompare(right.name);
		if (mode === 'updated') {
			return String(right.updated.date || '').localeCompare(String(left.updated.date || '')) || left.name.localeCompare(right.name);
		}
		if (mode === 'added') return String(right.added || '').localeCompare(String(left.added || '')) || left.index - right.index;
		if (mode === 'stars') {
			return Number(right.popularity?.stars || -1) - Number(left.popularity?.stars || -1) || left.name.localeCompare(right.name);
		}
		// Searching for "WhatsApp" puts its replacements ahead of apps that only mention it.
		return right.foldedReplaces.includes(state.query) - left.foldedReplaces.includes(state.query)
			|| right.score - left.score
			|| left.index - right.index;
	}

	function excludedNames() {
		return excludeBoxes().filter(box => box.checked).map(box => box.value);
	}

	function matchesAll(item, terms, excluded, skippedKey) {
		return terms.every(term => item.searchText.includes(term))
			&& filters.every(({ key, control, matches }) => key === skippedKey || !control.value || matches(item, control.value))
			&& (skippedKey === 'exclude' || !excluded.some(name => item.antiFeatures.includes(name)));
	}

	// Each option shows how many apps it would leave under the other active filters.
	function updateOptionCounts(terms, excluded) {
		for (const { key, control, matches } of filters) {
			const others = state.items.filter(item => matchesAll(item, terms, excluded, key));
			for (const option of control.options) {
				if (!option.value) continue;
				const count = others.filter(item => matches(item, option.value)).length;
				option.textContent = `${option.dataset.label} (${formatter.format(count)})`;
				option.disabled = count === 0 && !option.selected;
			}
		}
		const others = state.items.filter(item => matchesAll(item, terms, excluded, 'exclude'));
		for (const box of excludeBoxes()) {
			const count = others.filter(item => item.antiFeatures.includes(box.value)).length;
			box.nextElementSibling.textContent = `${antiFeatureLabel(box.value)} (${formatter.format(count)})`;
			box.disabled = count === 0 && !box.checked;
		}
	}

	function writeAddress() {
		const url = new URL(window.location.href);
		const values = {
			q: elements.search.value.trim(),
			...Object.fromEntries(filters.map(({ key, control }) => [key, control.value])),
			exclude: excludedNames().join(','),
			sort: elements.sort.value === 'recommended' ? '' : elements.sort.value,
		};
		for (const [key, value] of Object.entries(values)) {
			if (value) url.searchParams.set(key, value);
			else url.searchParams.delete(key);
		}
		if (url.href !== window.location.href) window.history.replaceState({}, '', url);
	}

	function readAddress() {
		const params = new URL(window.location.href).searchParams;
		if (params.has('q')) elements.search.value = params.get('q');
		for (const { key, control } of [...filters, { key: 'sort', control: elements.sort }]) {
			const value = params.get(key);
			if ([...control.options].some(option => option.value === value)) control.value = value;
		}
		const excluded = (params.get('exclude') || '').split(',');
		for (const box of excludeBoxes()) box.checked = excluded.includes(box.value);
		if (excludedNames().length || filters.some(({ control }) => control.value && elements.advanced.contains(control))) {
			elements.advanced.open = true;
		}
	}

	function applyFilters({ resetLimit = true } = {}) {
		if (resetLimit) state.visibleLimit = PAGE_SIZE;
		state.query = fold(elements.search.value.trim());
		const terms = state.query.split(/\s+/).filter(Boolean);
		const excluded = excludedNames();
		state.matches = state.items.filter(item => matchesAll(item, terms, excluded)).sort(compareItems);

		const family = text.licenses[elements.license.value];
		elements.licenseHint.hidden = !family;
		elements.licenseHint.textContent = family ? family[1] : '';
		updateOptionCounts(terms, excluded);
		writeAddress();
		renderResults();
	}

	// One removable chip for the search, each filter and each hidden anti-feature.
	function activeChips() {
		const chips = [];
		const query = elements.search.value.trim();
		if (query) chips.push({ label: `${text.searchChip}: ${query}`, clear: () => { elements.search.value = ''; } });
		for (const { control } of filters) {
			if (!control.value) continue;
			const name = control.closest('label').querySelector('span').textContent;
			chips.push({ label: `${name}: ${control.selectedOptions[0].dataset.label}`, clear: () => { control.value = ''; } });
		}
		for (const box of excludeBoxes().filter(candidate => candidate.checked)) {
			chips.push({ label: `${text.hideChip}: ${antiFeatureLabel(box.value)}`, clear: () => { box.checked = false; } });
		}
		return chips;
	}

	function renderChips() {
		const chips = activeChips();
		elements.chips.hidden = chips.length === 0;
		elements.chips.replaceChildren(...chips.map(({ label, clear }, index) => {
			const button = makeElement('button', 'chip');
			button.type = 'button';
			button.append(makeElement('span', 'sr-only', `${text.remove} `), makeElement('span', '', label));
			const cross = makeElement('span', 'chip-cross', '\u00d7');
			cross.setAttribute('aria-hidden', 'true');
			button.append(cross);
			button.addEventListener('click', () => {
				clear();
				applyFilters();
				// The chip is gone, so move focus to its neighbor or the heading instead of losing it.
				const left = elements.chips.querySelectorAll('button');
				(left[index] || left[index - 1] || elements.resultsTitle).focus();
			});
			const chip = document.createElement('li');
			chip.append(button);
			return chip;
		}));
		return chips.length;
	}

	function makeElement(tagName, className, text) {
		const node = document.createElement(tagName);
		if (className) node.className = className;
		if (text !== undefined) node.textContent = text;
		return node;
	}

	function makeSignal(text, className = '') {
		return makeElement('span', `signal ${className}`.trim(), text);
	}

	function makeCardLink(className, label, url, item) {
		const link = makeElement('a', className, label);
		link.append(makeElement('span', 'sr-only', text.forApp(item.name)));
		link.href = url;
		link.rel = 'noreferrer';
		if (/^https?:/.test(url)) link.target = '_blank';
		return link;
	}

	function makeSignalDetails(className, label, item, content) {
		const details = makeElement('details', 'signal-details');
		const summary = makeElement('summary', `signal ${className}`.trim(), label);
		summary.append(makeElement('span', 'sr-only', text.forApp(item.name)));
		details.append(summary, ...content);
		return details;
	}

	function makeDescription(item) {
		if (item.summary) {
			const summary = makeElement('p', 'card-description', item.summary.text);
			if (item.summary.locale !== activeLocale) summary.lang = item.summary.locale;
			return summary;
		}
		return makeElement('p', 'card-description', item.stores.length
			? text.storeFiller(item.categoryLabel, item.stores)
			: text.sourceFiller(item.categoryLabel));
	}

	function permissionSignal(item) {
		if (!item.permissionCount) return null;
		const { sensitivePermissions: sensitive, otherPermissions: other, appPermissionCount } = item;
		const content = [[text.sensitiveList, sensitive], [text.otherList, other]]
			.filter(([, names]) => names.length)
			.map(([title, names]) => {
				const line = makeElement('p');
				if (sensitive.length) line.append(makeElement('strong', '', `${title}: `));
				line.append(permissionLabels(names).join(', '));
				return line;
			});
		if (appPermissionCount) content.push(makeElement('p', '', text.appPermissions(appPermissionCount)));
		return sensitive.length
			? makeSignalDetails('warning', text.sensitivePermissions(sensitive.length), item, content)
			: makeSignalDetails('', text.permissionCount(item.permissionCount), item, content);
	}

	function cardSignals(item) {
		const signals = item.antiFeatures.map(name => makeSignal(antiFeatureLabel(name), 'warning'));
		if (elements.sort.value === 'added' && item.added) signals.unshift(makeSignal(text.addedToList(item.added), 'info'));
		if (item.noAntiFeatures) signals.push(makeSignal(text.noAntiFeatures, 'good'));
		const permissions = permissionSignal(item);
		if (permissions) signals.push(permissions);
		if (item.reproduciblePackage) {
			signals.push(makeCardLink('signal good', text.reproducible, `${VERIFICATION_URL}${encodeURIComponent(item.reproduciblePackage)}/`, item));
		}
		if (item.updated.date) signals.push(makeSignal(item.updated.label(item.updated.date), 'info'));
		for (const license of item.licenses) {
			signals.push(makeSignalDetails('', license, item, [makeElement('p', '', text.licenses[licenseFamily(license)][1])]));
		}
		if (item.minSdk !== null) signals.push(makeSignal(text.requiresAndroid(ANDROID_VERSIONS[item.minSdk] || `API ${item.minSdk}`)));
		if (item.popularity && Number.isInteger(item.popularity.stars)) {
			signals.push(makeSignal(text.stars(compactFormatter.format(item.popularity.stars))));
		}
		return signals;
	}

	function createCard(item) {
		const card = makeElement('article', 'catalog-card');
		card.dataset.name = item.name;
		card.dataset.category = item.category;

		card.append(makeElement('p', 'card-category', item.categoryLabel));
		card.append(makeElement('h3', '', item.name));
		card.append(makeDescription(item));
		if (item.replaces.length) {
			const replaces = makeElement('p', 'card-replaces');
			replaces.append(makeElement('strong', '', text.alternativeTo), ` ${item.replaces.join(', ')}`);
			card.append(replaces);
		}

		const source = makeElement('p', 'card-source');
		source.append(makeElement('strong', '', text.source));
		source.append(document.createTextNode(item.sourceHost || text.thisProject));
		card.append(source);

		const signals = cardSignals(item);
		if (signals.length) {
			const row = makeElement('div', 'card-signals');
			row.append(...signals);
			card.append(row);
		}

		const actions = makeElement('div', 'card-actions');
		actions.append(makeCardLink('button source-button', text.viewSource, safeExternalUrl(item.sourceUrl), item));
		for (const storeLink of item.storeLinks || []) {
			actions.append(makeCardLink('button store-button', storeLink.store, safeExternalUrl(storeLink.url), item));
		}
		if (!item.stores.length && item.popularity?.releaseHasApk) {
			actions.append(makeCardLink('button store-button', text.addToObtainium, `obtainium://add/${item.sourceUrl}`, item));
			actions.append(makeElement('p', 'card-note', text.obtainiumNote));
		}
		if (actions.childElementCount === 1) actions.firstElementChild.classList.add('single-action');
		card.append(actions);
		return card;
	}

	function renderResults() {
		const total = state.matches.length;
		const visible = state.matches.slice(0, state.visibleLimit);
		const fragment = document.createDocumentFragment();
		for (const item of visible) fragment.append(createCard(item));

		elements.grid.replaceChildren(fragment);
		elements.grid.setAttribute('aria-busy', 'false');
		elements.resultCount.textContent = formatter.format(total);
		elements.empty.hidden = total !== 0;
		elements.grid.hidden = total === 0;
		elements.loadMore.hidden = visible.length >= total;
		elements.loadMore.textContent = text.showMore(formatter.format(total - visible.length));

		const active = renderChips();
		const summary = active ? text.activeFilters(active) : text.noFilters;
		elements.resultSummary.textContent = total
			? text.showing(formatter.format(visible.length), formatter.format(total), summary)
			: text.noResults(summary);
	}

	function clearFilters() {
		elements.search.value = '';
		for (const { control } of filters) control.value = '';
		for (const box of excludeBoxes()) box.checked = false;
		elements.sort.value = 'recommended';
		applyFilters();
		elements.search.focus({ preventScroll: true });
	}

	function showError(message) {
		elements.status.textContent = message;
		elements.status.hidden = false;
		elements.grid.hidden = true;
		elements.grid.setAttribute('aria-busy', 'false');
		elements.resultSummary.textContent = text.catalogUnavailable;
	}

	function optionalData(result) {
		if (result.status === 'fulfilled') return result.value;
		console.warn('Optional data did not load:', result.reason);
		return null;
	}

	function showMissingData(trustData, popularityData) {
		const missing = [];
		if (!trustData) missing.push(text.missingTrust);
		if (!popularityData) missing.push(text.missingPopularity);
		elements.dataNotice.hidden = missing.length === 0;
		elements.dataNotice.textContent = missing.length ? text.missingData(missing) : '';
	}

	function showDataDates(trustData, popularityData) {
		const lines = [[trustData, text.storeDate], [popularityData, text.sourceDate]]
			.filter(([data]) => Date.parse(data?.generatedAt))
			.map(([data, line]) => line(dateFormatter.format(new Date(data.generatedAt))));
		elements.dataDates.hidden = lines.length === 0;
		elements.dataDates.textContent = lines.join(' ');
	}

	async function fetchJson(path) {
		const response = await fetch(path, { cache: 'no-store' });
		if (!response.ok) throw new Error(`${path}: HTTP ${response.status}`);
		return response.json();
	}

	function resolvedTheme(value) {
		if (value !== 'system') return value;
		return window.matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark';
	}

	function applyTheme(value) {
		const selection = ['dark', 'light', 'system'].includes(value) ? value : 'dark';
		const theme = resolvedTheme(selection);
		document.documentElement.dataset.theme = theme;
		elements.theme.value = selection;
		elements.metaTheme.content = theme === 'light' ? '#f3f8f5' : '#07110f';
		try {
			window.localStorage.setItem(THEME_KEY, selection);
		} catch {
			// Storage is blocked. The choice still holds for this visit.
		}
	}

	function savedTheme() {
		try {
			return window.localStorage.getItem(THEME_KEY);
		} catch {
			return null;
		}
	}

	function registerEvents() {
		for (const { control } of [...filters, { control: elements.sort }]) {
			control.addEventListener('change', () => applyFilters());
		}
		elements.exclude.addEventListener('change', () => applyFilters());
		elements.search.addEventListener('input', () => applyFilters());
		elements.search.addEventListener('keydown', event => {
			if (event.key !== 'Enter') return;
			event.preventDefault();
			document.querySelector('#results').scrollIntoView({ behavior: 'smooth' });
		});
		elements.clear.addEventListener('click', clearFilters);
		elements.emptyClear.addEventListener('click', clearFilters);
		elements.loadMore.addEventListener('click', () => {
			state.visibleLimit += PAGE_SIZE;
			renderResults();
		});
		elements.theme.addEventListener('change', event => applyTheme(event.target.value));
		window.matchMedia('(prefers-color-scheme: light)').addEventListener('change', () => {
			if (elements.theme.value === 'system') applyTheme('system');
		});
	}

	async function loadCatalog() {
		try {
			const [catalogResult, trustResult, popularityResult] = await Promise.allSettled([
				fetchJson('catalog.json'),
				fetchJson('catalog-trust.json'),
				fetchJson('catalog-popularity.json'),
			]);
			if (catalogResult.status === 'rejected') throw catalogResult.reason;
			const catalogData = catalogResult.value;
			const trustData = optionalData(trustResult);
			const popularityData = optionalData(popularityResult);
			showMissingData(trustData, popularityData);
			const entries = Array.isArray(catalogData.entries) ? catalogData.entries.filter(entry => entry?.name && entry.category) : [];
			const indexes = buildIndexes(trustData, popularityData);
			state.items = prepareItems(entries, indexes);
			fillFilters();
			showDataDates(trustData, popularityData);

			elements.statApps.textContent = formatter.format(state.items.length);
			elements.statCategories.textContent = formatter.format(unique(state.items.map(item => item.category)).length);
			elements.statLinks.textContent = formatter.format(state.items.reduce((count, item) => count + (item.storeLinks || []).length, 0));

			readAddress();
			applyFilters();
			window.__androidFossCatalog = {
				version: APP_VERSION,
				state,
				applyFilters,
				clearFilters,
			};
		} catch (error) {
			console.error('Catalog load failed:', error);
			showError(text.catalogError);
		}
	}

	applyLocale();
	applyTheme(savedTheme());
	registerEvents();
	loadCatalog();

	if ('serviceWorker' in navigator && (window.location.protocol === 'https:' || window.location.hostname === 'localhost')) {
		window.addEventListener('load', () => navigator.serviceWorker.register('sw.js').catch(error => {
			console.warn('Offline support could not be registered:', error);
		}));
	}
})();
