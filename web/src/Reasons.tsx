import { useData } from './data'
import { Problem, Waiting } from './parts'
import type { Open } from './types'
import { plural, shortDay } from './words'

export function ReasonsPage() {
  const { data, error, again } = useData<Open[]>('/api/reasons')
  if (!data) return <Waiting error={error} />
  return (
    <>
      {error && <Waiting error={error} />}
      <h1>
        {data.length ? `${plural(data.length, 'finding')} without a reason` : 'Every finding has a reason'}
      </h1>
      <p className="big">Choose why each was sent back. The same name gets the same reason.</p>
      <ul className="open">
        {data.map((f) => (
          <Problem key={f.id} finding={f} changed={again}>
            <p className="by">
              <a href={'#/t/' + f.ticket_id}>{f.ticket_id}</a> {f.title}, {shortDay(f.day)}
            </p>
          </Problem>
        ))}
      </ul>
    </>
  )
}
