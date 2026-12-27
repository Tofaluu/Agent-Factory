// Runs before the first paint, so that the page never flashes in the other colours. Dark unless light was chosen.
try {
  if (localStorage.getItem('theme') === 'light') document.documentElement.dataset.theme = 'light'
} catch {
  // Without storage the page stays dark
}
