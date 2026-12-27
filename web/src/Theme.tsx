import { useState } from 'react'

const isLight = () => document.documentElement.dataset.theme === 'light'

/** Dark is the default. The choice stays in this browser; public/theme.js applies it before the page is drawn. */
export function Theme() {
  const [light, setLight] = useState(isLight)
  const change = () => {
    if (light) delete document.documentElement.dataset.theme
    else document.documentElement.dataset.theme = 'light'
    try {
      localStorage.setItem('theme', light ? 'dark' : 'light')
    } catch {
      // It then lasts until the page is closed
    }
    setLight(!light)
  }
  return (
    <button type="button" className="theme" onClick={change}>
      <svg viewBox="0 0 20 20" aria-hidden="true">
        {light ? (
          <path d="M16.5 12.2A7 7 0 0 1 7.8 3.5a7 7 0 1 0 8.7 8.7Z" />
        ) : (
          <>
            <circle cx="10" cy="10" r="3.4" />
            <path d="M10 2v1.6M10 16.4V18M2 10h1.6M16.4 10H18M4.3 4.3l1.2 1.2M14.5 14.5l1.2 1.2M4.3 15.7l1.2-1.2M14.5 5.5l1.2-1.2" />
          </>
        )}
      </svg>
      {light ? 'Dark mode' : 'Light mode'}
    </button>
  )
}
