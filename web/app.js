// Everything from the records is put on the page as text, never as HTML.
const page = document.getElementById('page'), fresh = document.getElementById('fresh')
const el = (tag, props = {}, ...kids) => {
  const e = document.createElement(tag)
  for (const [k, v] of Object.entries(props)) if (v != null && v !== false) k === 'class' ? e.className = v : e.setAttribute(k, v)
  e.append(...kids.flat().filter(k => k != null && k !== false)); return e
}
const plural = (n, one, many = one + 's') => `${n} ${n === 1 ? one : many}`
const day = s => /^\d{4}-\d\d-\d\d$/.test(s) ? new Date(s + 'T12:00') : new Date(s)
const when = s => !s ? 'time not recorded' : day(s).toLocaleString(undefined, s.length === 10 ? { month: 'short', day: 'numeric' } : { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' })
const ago = s => { if (!s) return 'no activity recorded'; const m = Math.max(0, (Date.now() - day(s)) / 6e4)
  return m < 1 ? 'just now' : m < 60 ? plural(Math.floor(m), 'minute') + ' ago' : m < 1440 ? plural(Math.floor(m / 60), 'hour') + ' ago' : plural(Math.floor(m / 1440), 'day') + ' ago' }
const took = a => { if (!a.started_at || !a.ended_at || a.ended_at.length === 10) return ''; const m = Math.round((day(a.ended_at) - day(a.started_at)) / 6e4); return m > 0 && m < 1440 ? ` · took ${m} min` : '' }
const get = async path => { const r = await fetch(path); if (!r.ok) throw Error(r.status === 404 ? 'There is no such ticket.' : 'The dashboard could not read its database.'); return r.json() }
const tone = { 'needs you': 'you', 'sent back': 'bad', blocked: 'bad', approved: 'good', merged: 'good' }
const words = { 'needs you': 'Needs you', running: 'Running', 'sent back': 'Sent back', approved: 'Approved, not merged', 'waiting for review': 'Waiting for review', 'in progress': 'In progress', blocked: 'Blocked', quiet: 'Quiet', 'not started': 'Not started', merged: 'Done' }
const causes = { unclear_ticket: 'Unclear ticket', bug: 'Bug', missing_test: 'Missing test', regression: 'A fix broke it', environment: 'Test setup', scope: 'Outside the ticket' }

const row = t => el('li', {}, el('a', { href: '#/t/' + t.id }, el('b', {}, t.id),
  el('span', {}, t.title, t.disagrees && t.state !== 'merged' && t.state !== 'not started' && el('small', {}, `Its own branch says “${t.status.split(' (')[0]}”, main says “${t.main_status.split(' (')[0]}”`)),
  el('span', { class: 'state' }, el('span', { class: 'tag ' + (tone[t.state] || '') }, words[t.state]), t.reviews > 0 && el('small', {}, t.sent_back ? `sent back ${t.sent_back} of ${t.reviews}` : plural(t.reviews, 'review'))),
  el('span', { class: 'when' }, t.state === 'running' ? `${t.running_role} started ${ago(t.running_since)}` : ago(t.state === 'merged' ? t.merged_at || t.last_seen : t.last_seen))))
const group = (title, hint, list) => list.length ? [el('h2', {}, title + ' ', el('small', {}, hint)), el('ul', { class: 'rows' }, list.map(row))] : []

function now(d) {
  const by = (...s) => d.tickets.filter(t => s.includes(t.state)), week = Date.now() - 7 * 864e5
  const you = by('needs you', 'approved'), run = by('running'), work = by('sent back', 'in progress', 'waiting for review', 'blocked')
  const merged = by('merged').filter(t => day(t.merged_at || t.last_seen || 0) > week), waits = /\bowner\b/i.test(d.note.Blockers || '')
  return [el('h1', {}, run.length ? `${plural(run.length, 'ticket')} running now` : 'Nothing is running right now', work.length ? `, ${work.length} under way` : ''),
    el('p', { class: 'quiet' }, d.note.Wave),
    d.note.Blockers && el('section', { class: 'note' }, el('h2', {}, waits ? 'Codex may be waiting on you' : 'What Codex says is in the way'), el('p', { class: 'big' }, d.note.Blockers),
      el('p', {}, d.note.Status), el('p', { class: 'quiet' }, `From STATE.md, ${ago(d.note_at)}`)),
    group('Needs you or a merge', '', you), group('Running', 'an agent started and has not answered yet', run), group('Under way', 'active in the last three days', work),
    group('Quiet', 'not finished, and nothing has happened for more than three days', by('quiet')), group('Done this week', plural(merged.length, 'ticket'), merged),
    group('Not started', '', by('not started'))].flat()
}

function all(d) {
  const list = el('ul', { class: 'rows' }), count = el('p', { class: 'quiet', role: 'status' }), box = el('input', { id: 'find', type: 'search', autocomplete: 'off' })
  const show = () => { const q = box.value.trim().toLowerCase(), hit = d.tickets.filter(t => `${t.id} ${t.title} ${words[t.state]}`.toLowerCase().includes(q)); count.textContent = plural(hit.length, 'ticket'); list.replaceChildren(...hit.map(row)) }
  box.value = all.q || ''; box.addEventListener('input', () => { all.q = box.value; show() }); show()
  return [el('h1', {}, 'All tickets'), el('label', { for: 'find' }, 'Find by number, title or state'), box, count, list]
}

const finding = f => { const [first, ...rest] = f.summary.split(/(?<=\.)\s+(?=[A-Z`])/)
  return el('li', {}, el('span', { class: 'why' }, [f.cause && causes[f.cause], f.topic || (f.name || '').replaceAll('-', ' ')].filter(Boolean).join(' · ')), (f.cause || f.topic || f.name) && el('br'), first, rest.length > 0 && el('span', { class: 'quiet' }, ' ' + rest.join(' '))) }

function story({ ticket: t, attempts, commits, repeats, tokens }) {
  const reviews = attempts.filter(a => a.role === 'review' && ['approved', 'changes needed'].includes(a.outcome)), back = reviews.filter(a => a.outcome === 'changes needed').length
  const unknown = attempts.filter(a => !a.outcome && !(t.state === 'running' && a.started_at === t.running_since)).length
  const merges = commits.filter(c => c.is_merge), start = commits[0]
  const items = [...attempts.filter(a => a.outcome && a.outcome !== 'skipped' && !(a.role === 'check' && a.outcome === 'passed') && !(a.role === 'build' && a.outcome === 'handed over')).map(a => ({ at: a.ended_at || a.started_at, a })),
    ...(start ? [{ at: start.at, text: 'Work first recorded', by: start.subject }] : []), ...merges.map(c => ({ at: c.at, text: 'Merged', by: c.sha, cls: 'good' }))].sort((x, y) => day(x.at) - day(y.at))
  let n = 0
  const line = items.map(i => { if (!i.a) return el('li', { class: i.cls }, el('h3', {}, i.text), el('time', {}, when(i.at)), ' ', el('span', { class: 'by' }, i.by))
    const a = i.a, isReview = reviews.includes(a), bad = ['changes needed', 'failed', 'blocked'].includes(a.outcome); if (isReview) n++
    const title = isReview ? `Review ${n}: ${bad ? 'sent back' : 'approved'}` : a.role === 'check' ? 'Automatic checks failed' : a.role === 'build' ? 'The builder was blocked' : 'Review with no clear verdict'
    return el('li', { class: bad ? 'bad' : a.outcome === 'approved' ? 'good' : '', id: isReview ? 'review-' + n : null, tabindex: isReview ? -1 : null }, el('h3', {}, title), el('time', {}, when(i.at)), el('span', { class: 'by' }, ` · ${a.actor || 'unknown'}${a.round ? ', round ' + a.round : ''}${took(a)}`),
      (a.findings.length || a.failed.length) > 0 && el('ul', {}, a.findings.map(finding), a.failed.map(c => el('li', {}, c.suite.replace('tools/', ''), ': ', c.reason || 'failed')))) })
  const jump = (r, i) => { const a = el('a', { href: '#/t/' + t.id, class: r.outcome === 'approved' ? 'good' : 'bad', 'aria-label': `Review ${i + 1}, ${r.outcome === 'approved' ? 'approved' : 'sent back'}` }, `${i + 1} ${r.outcome === 'approved' ? '✓' : '↩'}`)
    a.addEventListener('click', e => { e.preventDefault(); const to = document.getElementById('review-' + (i + 1)); to.scrollIntoView({ block: 'center' }); to.focus({ preventScroll: true }) }); return el('li', {}, a) }
  const labelled = attempts.some(a => a.findings.some(f => f.cause))
  return [el('p', { class: 'quiet' }, `${t.id} · built by ${t.assigned || 'nobody yet'}, reviewed by ${t.reviewer || 'nobody yet'}`), el('h1', {}, t.title),
    el('p', { class: 'big' }, el('span', { class: 'tag ' + (tone[t.state] || '') }, words[t.state]), ' ',
      reviews.length ? `Reviewed ${plural(reviews.length, 'time')}, sent back ${back === 0 ? 'never' : plural(back, 'time')}.` : 'No review result is recorded.', merges.length && start ? ` First recorded ${when(start.at)}, merged ${when(merges.at(-1).at)}.` : ''),
    t.state === 'quiet' && el('p', { class: 'warn' }, `Nothing has happened here for ${ago(t.last_seen).replace(' ago', '')}. It may be forgotten.`),
    reviews.length > 0 && el('ol', { class: 'strip', 'aria-label': 'Reviews in order' }, reviews.map(jump)),
    repeats.length > 0 && el('section', { class: 'repeat' }, el('p', { class: 'why' }, 'The same problem came back'), repeats.map(r => el('p', {}, `${r.topic}: in ${r.reviews} of ${reviews.length} reviews`)), el('p', { class: 'quiet' }, 'When that happens, check whether the ticket asks for something impossible or too broad.')),
    el('h2', {}, 'What happened'), line.length ? el('ol', { class: 'line' }, line) : el('p', {}, 'Nothing is recorded yet.'),
    unknown > 0 && el('p', { class: 'quiet' }, `${plural(unknown, 'more turn')} started, but how ${unknown === 1 ? 'it' : 'they'} ended was not recorded.`),
    labelled && el('p', { class: 'quiet' }, 'The reasons (such as “Bug”) are suggestions by Claude, not checked by you yet.'),
    el('h2', {}, 'Codex tokens found for this ticket'), tokens.length ? el('div', { class: 'scroll' }, el('table', {}, el('tr', {}, ['Work', 'Sessions', 'New input', 'Reused input', 'Output'].map(h => el('th', { scope: 'col' }, h))),
      tokens.map(u => el('tr', {}, [u.role, u.sessions, u.uncached, u.cached, u.output].map(v => el('td', {}, typeof v === 'number' ? v.toLocaleString() : v)))))) : el('p', {}, 'None could be matched.'),
    el('p', { class: 'quiet' }, 'Claude’s tokens and shared coordination are not counted here.'),
    commits.length > 0 && el('details', {}, el('summary', {}, plural(commits.length, 'commit')), el('ul', {}, commits.map(c => el('li', {}, `${when(c.at)} · ${c.subject} `, el('span', { class: 'quiet' }, c.sha)))))]
}

let last = '', shown = null
async function draw(moved) {
  const hash = location.hash || '#/', tid = hash.match(/^#\/t\/([A-Z]+-\d+)$/)?.[1]
  for (const a of document.querySelectorAll('nav a')) a.getAttribute('href') === hash ? a.setAttribute('aria-current', 'page') : a.removeAttribute('aria-current')
  try {
    const d = await get('/api/tickets'), one = tid && await get('/api/tickets/' + tid)
    fresh.textContent = d.imported_at ? `Records read ${ago(d.imported_at)}` : 'Reading the records for the first time…'
    if ((location.hash || '#/') !== hash) return
    const data = JSON.stringify([hash, one || [d.tickets, d.note]]), minute = Math.floor(Date.now() / 6e4)
    if (!moved && data === last && (tid || hash === '#/all' || minute === shown)) return     // nothing new: leave the reader's place alone
    if (!moved && document.activeElement?.id === 'find') return
    last = data; shown = minute; const open = page.querySelector('details')?.open
    page.replaceChildren(...[d.problem && el('p', { class: 'warn' }, 'The last import failed, so this may be out of date. ' + d.problem), ...(tid ? story(one) : hash === '#/all' ? all(d) : now(d))].filter(Boolean))
    if (!moved && open) page.querySelector('details')?.setAttribute('open', '')
    document.title = (tid ? tid + ' · ' : '') + 'Agent factory'; if (moved && last) { scrollTo(0, 0); if (moved === 'link') page.focus({ preventScroll: true }) }
  } catch (e) { fresh.textContent = 'Not connected'; if (moved) page.replaceChildren(el('p', { class: 'warn' }, e instanceof TypeError ? 'The dashboard’s server is not running.' : e.message)) }
}
addEventListener('hashchange', () => draw('link')); draw('first'); setInterval(() => draw(), 15000)
