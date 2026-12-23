// Gives the full list the theme picked on the search page. Without JavaScript the list stays dark.
(() => {
	let choice = null;
	try {
		choice = localStorage.getItem('android-foss-theme');
	} catch {
		// Site storage is blocked, so there's no saved choice.
	}
	const light = choice === 'light' || (choice === 'system' && matchMedia('(prefers-color-scheme: light)').matches);
	if (light) document.documentElement.dataset.theme = 'light';
})();
