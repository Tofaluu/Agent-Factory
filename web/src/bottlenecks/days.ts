import type { Column } from '../parts'
import { shortDay } from '../words'

/** Every day between the first and the last, empty ones too. */
export function byDay(days: string[], parts: (day: string) => Column['parts']): Column[] {
  const first = days[0],
    last = days[days.length - 1],
    out: Column[] = []
  if (!first || !last) return out
  for (
    const d = new Date(first + 'T12:00Z');
    d.toISOString().slice(0, 10) <= last;
    d.setUTCDate(d.getUTCDate() + 1)
  ) {
    const day = d.toISOString().slice(0, 10)
    out.push({ key: day, label: shortDay(day), parts: parts(day) })
  }
  return out
}

let kept = 7
/** How much time the pages show: the same after a look at one command. */
export const chosenDays = () => kept
export const chooseDays = (days: number) => (kept = days)
