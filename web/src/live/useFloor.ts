import { useEffect, useRef, useState } from 'react'
import { useData } from '../data'
import type { Floor } from '../types'

const SPEED = 60 // replay: a minute each second for an hour, faster for more

/** The hours shown and the moment in them. Without an end they last until now; without a moment it is their end. */
export function useFloor() {
  const [hours, setHours] = useState(2),
    [until, setUntil] = useState<number | null>(null),
    [at, setAt] = useState<number | null>(null),
    [playing, setPlaying] = useState(false),
    held = useRef<Floor | null>(null)
  const { data, error } = useData<Floor>(
    `/api/live?hours=${hours}${until ? '&end=' + until : ''}`,
    until ? 60000 : 2000,
  )
  if (at === null && data) held.current = data // while looking back, the picture stands still
  const floor = held.current ?? data

  useEffect(() => {
    if (!playing || !floor) return
    let frame = 0,
      before = performance.now(),
      moment = at ?? floor.start
    const step = (now: number) => {
      moment += ((now - before) / 1000) * SPEED * Math.max(2, hours) * 2
      before = now
      if (moment >= floor.end) {
        setPlaying(false)
        setAt(null)
      } else {
        setAt(moment)
        frame = requestAnimationFrame(step)
      }
    }
    frame = requestAnimationFrame(step)
    return () => cancelAnimationFrame(frame)
  }, [playing])

  const go = (moment: number | null) => {
    setPlaying(false)
    setAt(moment)
  }
  return {
    floor,
    error,
    hours,
    until,
    playing,
    live: at === null && !until,
    at: at ?? floor?.end ?? 0,
    back: at !== null,
    go,
    /** Other hours: how many, and until when. */
    choose(length: number, end: number | null) {
      go(null)
      setHours(length)
      setUntil(end)
    },
    play() {
      if (!playing && at === null && floor) setAt(floor.start)
      setPlaying(!playing)
    },
  }
}
export type Shown = ReturnType<typeof useFloor>
