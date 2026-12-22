/* Small replacements for what WordPress did with its own scripts. */
(function () {
	// Facebook feed: refresh "2 Monate zuvor" from the post time, as the page may be days old.
	var units = [
		[31536000, 'Jahr', 'Jahre'], [2592000, 'Monat', 'Monate'], [604800, 'Woche', 'Wochen'],
		[86400, 'Tag', 'Tage'], [3600, 'Stunde', 'Stunden'], [60, 'Minute', 'Minuten'], [1, 'Sekunde', 'Sekunden']
	];
	document.querySelectorAll('.fts-jal-fb-post-time[data-time]').forEach(function (el) {
		var t = Date.parse(el.getAttribute('data-time').replace(/([+-]\d\d)(\d\d)$/, '$1:$2'));
		if (isNaN(t)) { return; }
		var s = Math.floor((Date.now() - t) / 1000);
		for (var i = 0; i < units.length; i++) {
			if (s >= units[i][0]) {
				var n = Math.floor(s / units[i][0]);
				el.textContent = n + ' ' + (n === 1 ? units[i][1] : units[i][2]) + ' zuvor';
				return;
			}
		}
		el.textContent = 'gerade eben';
	});

	// File block: show the inline PDF preview where the browser can display PDFs
	// (what the WordPress "core/file" view script does).
	if (navigator.pdfViewerEnabled) {
		document.querySelectorAll('.wp-block-file__embed[hidden]').forEach(function (el) {
			el.removeAttribute('hidden');
		});
	}
})();
