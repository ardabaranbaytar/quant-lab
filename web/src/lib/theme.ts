/**
 * Earlier versions saved `theme` on every visit, so a stored "dark" did not mean anybody had asked for it. It is
 * forgotten once; from then on the key is only written by the toggle. (The inline script in index.html stays as it
 * is: the server's Content-Security-Policy allows exactly that script.)
 */
export function forgetUnchosenTheme() {
  try {
    if (localStorage.getItem('theme-reset')) return
    localStorage.removeItem('theme')
    localStorage.setItem('theme-reset', '1')
    delete document.documentElement.dataset.theme
  } catch {
    /* storage unavailable */
  }
}
