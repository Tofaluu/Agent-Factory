import { useLayoutEffect, useRef, type RefObject } from 'react'

const EASE = 'cubic-bezier(0.23, 1, 0.32, 1)' // --ease-out in style.css

/** Where a row stands on the floor, whatever is moving on the screen just now. */
function topIn(row: HTMLElement, floor: HTMLElement) {
  let top = 0
  for (
    let at: HTMLElement | null = row;
    at && at !== floor && floor.contains(at);
    at = at.offsetParent as HTMLElement | null
  )
    top += at.offsetTop
  return top
}

/**
 * Shows what just changed. A row glows once when its agent starts or finishes work, not at every step, and rows
 * slide to their new place when one joins or leaves. Nothing happens on the first look, in a replay or in the past.
 */
export function useMotion(floor: RefObject<HTMLElement | null>, live: boolean) {
  const seen = useRef<Map<string, { top: number; works: boolean }> | null>(null)
  useLayoutEffect(() => {
    if (!floor.current || !live) {
      seen.current = null
      return
    }
    const rows = [...floor.current.querySelectorAll<HTMLElement>('[data-row]')],
      before = seen.current,
      now = new Map(
        rows.map((row) => [
          row.dataset.row!,
          { top: topIn(row, floor.current!), works: row.dataset.works === 'yes' },
        ]),
      )
    seen.current = now
    if (!before) return
    const moved = now.size !== before.size || [...now.keys()].some((id) => !before.has(id)),
      still = matchMedia('(prefers-reduced-motion: reduce)').matches
    for (const row of rows) {
      const was = before.get(row.dataset.row!),
        is = now.get(row.dataset.row!)!
      if (was ? was.works !== is.works : is.works)
        row.animate([{ backgroundColor: 'var(--glow)' }, { backgroundColor: 'transparent' }], {
          duration: 1400,
          easing: 'ease-out',
        })
      if (was && moved && !still && was.top !== is.top)
        row.animate([{ transform: `translateY(${was.top - is.top}px)` }, { transform: 'none' }], {
          duration: 240,
          easing: EASE,
        })
    }
  })
}
