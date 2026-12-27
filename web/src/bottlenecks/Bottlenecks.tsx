import { useState } from 'react'
import { CODE, ONLINE } from '../online'
import { chooseDays, chosenDays } from './days'
import { Reviews } from './Reviews'
import { Time } from './Time'
import { Tokens } from './Tokens'

const tabs = [
    ['/time', 'Time'],
    ['/tokens', 'Tokens'],
    ['/reviews', 'Reviews'],
  ] as const,
  ranges = [
    [1, 'Today'],
    [7, '7 days'],
    [30, '30 days'],
    [3650, 'All'],
  ] as const

export function BottlenecksPage({ tab, bare }: { tab: string; bare: boolean }) {
  const [days, setDays] = useState(chosenDays)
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
        {tab !== '/reviews' && (
          <div className="pick" role="group" aria-label="How much time to show">
            {ranges.map(([n, name]) => (
              <button key={n} type="button" aria-pressed={days === n} onClick={() => setDays(chooseDays(n))}>
                {name}
              </button>
            ))}
          </div>
        )}
      </div>
      {tab === '/tokens' ? (
        <Tokens days={days} bare={bare} />
      ) : tab === '/reviews' ? (
        <Reviews />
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
