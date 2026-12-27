import type { Lane } from '../types'
import { troubleWords } from '../words'
import { doing, working } from './time'

const MOST = 8

/** One sentence for each agent at work, in its own words, for a reader who does not know the project. */
export function RightNow({ lanes }: { lanes: Lane[] }) {
  const busy = lanes
      .filter((lane) => working(lane, 0, true))
      .sort((a, b) => Number(!!b.trouble) - Number(!!a.trouble)),
    rest = busy.length - MOST
  if (!busy.length) return null
  return (
    <ul className="right-now">
      {busy.slice(0, MOST).map((lane) => (
        <li key={lane.id}>
          <b title={lane.name}>{lane.name}</b>
          <span>
            {aim(lane)}
            {lane.trouble && (
              <strong>
                {lane.trouble.kind === 'slow' ? '' : 'May be stuck: '}
                {troubleWords(lane.trouble, true)}
              </strong>
            )}
          </span>
        </li>
      ))}
      {rest > 0 && <li className="quiet">and {rest} more</li>}
    </ul>
  )
}

const aim = ({ note, step, goal, now }: Lane) => note ?? step?.[0] ?? goal ?? doing(now!)
