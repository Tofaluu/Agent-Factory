import { useRef, useState } from 'react'
import { load, recent } from '../data'
import { CODE, ONLINE } from '../online'
import { chooseDays, chosenDays } from './days'
import { Reviews } from './Reviews'
import { Time } from './Time'
import { Tokens } from './Tokens'

const tabs = [
    ['/time', 'Time'],
    ['/tokens', 'Cost'],
    ['/reviews', 'Reviews'],
  ] as const,
  ranges = [
    [1, 'Today'],
    [7, '7 days'],
    [30, '30 days'],
    [3650, 'All'],
  ] as const

export function BottlenecksPage({ tab, bare }: { tab: string; bare: boolean }) {
  const [days, setDays] = useState(chosenDays),
    last = useRef(days)
  const paths = (n: number) =>
      (tab === '/tokens' ? ['costs'] : tab === '/reviews' ? ['patterns'] : ['time', 'conclusions'])
        .map((name) => `/api/${name}?days=${n}`)
        .filter((path) => !recent(path)),
    ahead = (n: number) => Promise.all(paths(n).map((path) => load(path))).catch(() => {}),
    /** The numbers change when the new ones are there. */
    choose = (n: number) => {
      last.current = n
      ahead(n).then(() => last.current === n && setDays(chooseDays(n)))
    }
  return (
    <>
      <div className="bar tabs">
        <nav className="pick" aria-label="Kind of bottleneck">
          {tabs
            .filter(([to]) => !bare || to !== '/reviews')
            .map(([to, name]) => (
              <a key={to} href={'#' + to} aria-current={tab === to ? 'page' : undefined}>
                {name}
              </a>
            ))}
        </nav>
        <div className="pick" role="group" aria-label="How much time to show">
          {ranges.map(([n, name]) => (
            <button
              key={n}
              type="button"
              aria-pressed={days === n}
              onClick={() => choose(n)}
              onPointerEnter={() => ahead(n)}
            >
              {name}
            </button>
          ))}
        </div>
      </div>
      {tab === '/tokens' ? (
        <Tokens days={days} bare={bare} />
      ) : tab === '/reviews' ? (
        <Reviews days={days} />
      ) : (
        <Time days={days} bare={bare} />
      )}
      {bare && !ONLINE && (
        <p className="quiet">
          To see reviews and pull requests too, follow one project and turn GitHub on:{' '}
          <a href={CODE + '#pages'}>how</a>
        </p>
      )}
    </>
  )
}
