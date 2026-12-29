import { useLayoutEffect, useRef, type RefObject } from 'react'
import type { Lane } from '../types'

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

/** Working by itself: not done, and not waiting for the person's answer or permission. */
const works = (lane: Lane) => !!lane.now && lane.now[0] !== 'yours' && lane.now[0] !== 'you'

/**
 * Shows what just changed. A row glows once when its agent starts or stops working, not at every step, and rows
 * slide to their new place when an agent joins or leaves. What changed comes from the agents, not from the rows on
 * the page: showing more helpers with a click is no news. Nothing happens on the first look, in a replay or in the past.
 */
export function useMotion(floor: RefObject<HTMLElement | null>, lanes: Lane[] | undefined, live: boolean) {
  const seen = useRef<{ works: Map<string, boolean>; tops: Map<string, number> } | null>(null)
  useLayoutEffect(() => {
    if (!floor.current || !lanes || !live) {
      seen.current = null
      return
    }
    const rows = [...floor.current.querySelectorAll<HTMLElement>('[data-row]')],
      before = seen.current,
      now = {
        works: new Map(lanes.map((lane) => [lane.id, works(lane)])),
        tops: new Map(rows.map((row) => [row.dataset.row!, topIn(row, floor.current!)])),
      }
    seen.current = now
    if (!before) return
    const moved =
        now.works.size !== before.works.size || [...now.works.keys()].some((id) => !before.works.has(id)),
      still = matchMedia('(prefers-reduced-motion: reduce)').matches
    for (const row of rows) {
      const id = row.dataset.row!,
        was = before.tops.get(id),
        is = now.tops.get(id)!
      if ((before.works.get(id) ?? false) !== now.works.get(id))
        row.animate([{ backgroundColor: 'var(--glow)' }, { backgroundColor: 'transparent' }], {
          duration: 1400,
          easing: 'ease-out',
        })
      if (moved && !still && was !== undefined && was !== is)
        row.animate([{ transform: `translateY(${was - is}px)` }, { transform: 'none' }], {
          duration: 240,
          easing: EASE,
        })
    }
  })
}
