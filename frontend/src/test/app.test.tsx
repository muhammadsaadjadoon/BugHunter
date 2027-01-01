import { readFileSync } from 'node:fs'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, expect, test, vi } from 'vitest'
import App from '../App'
import { gap, pct, plural, type FullProject, type Result, type Trial, type User } from '../api'
import { advice, bugText, fixState, headline } from '../words'

const data = JSON.parse(readFileSync('src/test/project.json', 'utf8')) as { project: FullProject & { result: Result }; rows: { total: number; rows: { point: number; row: number }[] }; row: unknown }
const r = data.project.result, user: User = { id: 1, name: 'Saad Jadoon', email: 's@example.com', role: '', avatar: null, guest: false, key: null, since: '2027-01-01T10:00:00Z' }
const project = { ...data.project, id: 'p1', name: 'Parcels' }, { result: _, ...card } = project
const trial: Trial = { id: 7, recipe: { family: 'line', size: 'normal', codes: true, missing: false, clean: false, balance: false, pairs: false, cut: false, reviewed: false, focus: [] }, text: ['Logistic regression', 'codes read as missing'], status: 'done', result: { score: 0.8, gain: { value: 0.08, low: 0.06, high: 0.1 } }, sealed: null, created: '2027-01-01T10:00:00Z' }
let me: User | null, sent: [string, string, unknown][], full: FullProject, trials: Trial[]

beforeEach(() => {
  me = user; sent = []; full = structuredClone(project); trials = [trial]
  vi.stubGlobal('ResizeObserver', class { observe() {} disconnect() {} unobserve() {} }); window.scrollTo = () => undefined
  vi.stubGlobal('fetch', async (url: string, o: RequestInit = {}) => {
    const method = o.method ?? 'GET', body = typeof o.body === 'string' ? JSON.parse(o.body) : undefined, reply = (x: unknown, status = 200) => new Response(status === 204 ? null : JSON.stringify(x), { status })
    if (method !== 'GET') { sent.push([method, url, body]); expect((o.headers as Record<string, string>)['X-BugHunter']).toBe('1') }
    if (url === '/api/me') return reply({ user: me })
    if (url === '/api/auth/login') return reply({ detail: 'Email or password is not correct.' }, 401)
    if (url === '/api/auth/guest') { me = { ...user, guest: true }; return reply({ user: me }) }
    if (url.startsWith('/api/notices')) return method === 'POST' ? reply(null, 204) : reply([])
    if (url === '/api/samples') return reply([{ id: 'parcels', title: 'Parcels', about: 'Late?', text: 'Four bugs.', rows: 7000, source: 'Invented' }])
    if (url === '/api/datasets/sample/parcels') return reply({ id: 'd1', name: 'parcels.parquet', rows: 7000, columns: ['result', 'depot', 'stops'].map((name, i) => ({ name, kind: 'text', unique: 3, missing: 0, values: [], task: i < 2 ? 'classes' : null })), preview: [['late', 'Karachi', '3']], suggested: { target: 'result' } }, 201)
    if (url === '/api/projects') return method === 'POST' ? reply({ ...card, status: 'running' }, 201) : reply([card])
    if (url === '/api/projects/p1') return reply(full)
    if (url.startsWith('/api/projects/p1/live')) return reply({ status: 'running', progress: 40, step: 'Looking for weak spots', events: [{ kind: 'start', score: 0.7, guess: 0.5, rows: 100, sealed: 40, mistakes: 30 }] })
    if (url.startsWith('/api/projects/p1/rows')) return reply(data.rows)
    if (url.startsWith('/api/projects/p1/row/')) return reply(data.row)
    if (url.startsWith('/api/projects/p1/reviews/')) { full.reviews[url.split('/').pop()!] = body.answer; return reply(null, 204) }
    if (url.startsWith('/api/projects/p1/tickets/')) { full.tickets[url.split('/').pop()!] = { state: 'open', note: '', ...body }; return reply(null, 204) }
    if (url === '/api/projects/p1/trials') return reply(method === 'POST' ? trial : trials, method === 'POST' ? 201 : 200)
    if (url === '/api/projects/p1/trials/7/sealed') { trials = [{ ...trial, sealed: r.sealed }]; return reply(trials[0]) }
    if (url === '/api/projects/p1/batches') return reply([])
    if (url.startsWith('/api/projects/p1/')) return reply(null, 204)
    return reply({ detail: 'Not found' }, 404)
  })
})
const open = (path: string) => render(<MemoryRouter initialEntries={[path]}><App /></MemoryRouter>)

test('a wrong password shows the message, and a guest can enter', async () => {
  me = null; open('/')
  await userEvent.type(await screen.findByLabelText('Email'), 'a@b.com'); await userEvent.type(screen.getByLabelText('Password'), 'x'); await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))
  expect((await screen.findByRole('alert')).textContent).toBe('Email or password is not correct.')
  await userEvent.click(screen.getByRole('button', { name: 'Continue as a guest' })); expect(await screen.findByText('Start another example')).toBeTruthy()
})

test('the summary shows the proof, and the side has all tabs', async () => {
  open('/projects/p1'); expect(await screen.findByText(headline(r))).toBeTruthy(); expect(screen.getAllByText(pct(r.sealed.after, 1)).length).toBeGreaterThan(0)
  const side = within(screen.getByRole('complementary', { name: 'Sidebar' })); for (const t of ['Summary', 'Why is it stuck?', 'Bugs', 'Mistakes', 'Check answers', 'Fixes', 'Your own fix', 'New rows']) expect(side.getByRole('link', { name: new RegExp(`^${t.replace('?', '\\?')}`) })).toBeTruthy()
})

test('a running hunt shows its steps and can be stopped', async () => {
  full = { ...full, status: 'running', result: null }; open('/projects/p1'); expect(await screen.findByText('Looking for weak spots')).toBeTruthy(); expect(screen.getByText('70.0%')).toBeTruthy()
  await userEvent.click(screen.getByRole('button', { name: 'Stop' })); expect(sent[0][1]).toBe('/api/projects/p1/stop')
})

test('bugs can be decided and get a note', async () => {
  open('/projects/p1/bugs'); const b = r.bugs[0]; expect((await screen.findAllByText(b.title)).length).toBe(2); expect(screen.getByText(bugText(b, r))).toBeTruthy()
  await userEvent.click(screen.getByRole('button', { name: 'Accepted' })); expect(sent[0]).toEqual(['PUT', `/api/projects/p1/tickets/${b.id}`, { state: 'accepted' }])
  await userEvent.type(screen.getByLabelText('Note'), 'scale is broken'); await userEvent.click(screen.getByRole('button', { name: 'Save note' })); expect(sent[1][2]).toEqual({ note: 'scale is broken' })
})

test('suspicious answers are kept or corrected one after the other', async () => {
  open('/projects/p1/answers'); const q = r.points, first = q.row.map((row, i) => ({ row, i })).filter((x) => q.doubt[x.i] > 0.6).sort((a, b) => q.doubt[b.i] - q.doubt[a.i])[0], truth = r.classes[q.y[first.i]], n = q.doubt.filter((d) => d > 0.6).length
  expect(await screen.findByText(`${plural(n, 'answer')} to check`)).toBeTruthy(); await userEvent.click(screen.getByRole('button', { name: `Yes, keep “${truth}”` }))
  expect(sent[0]).toEqual(['PUT', `/api/projects/p1/reviews/${first.row}`, { answer: truth }]); await waitFor(() => expect(screen.getByText(`${plural(n - 1, 'answer')} to check`)).toBeTruthy())
})

test('mistakes can be filtered by cause and by what is mixed up', async () => {
  open('/projects/p1/mistakes'); expect(await screen.findByText(`${data.rows.total.toLocaleString('en-US')} mistakes`)).toBeTruthy(); expect(await screen.findByText(/most similar rows/)).toBeTruthy()
  await userEvent.click(screen.getAllByRole('button', { name: /^Truth / })[0]); expect(await screen.findByRole('button', { name: /^Says: / })).toBeTruthy()
})

test('the seal is opened only after a question, and then the model can be used', async () => {
  open('/projects/p1/lab'); await userEvent.click(await screen.findByRole('button', { name: 'Open the seal' })); expect(sent).toEqual([])
  await userEvent.click(screen.getByRole('button', { name: 'Open them', hidden: true })); expect(sent[0][1]).toBe('/api/projects/p1/trials/7/sealed')
  await userEvent.click(await screen.findByRole('button', { name: 'Use this model' })); expect(sent[1][1]).toBe('/api/projects/p1/trials/7/use')
  await userEvent.click(screen.getByRole('button', { name: 'Random forest' })); await userEvent.click(screen.getByRole('button', { name: 'Try it' })); expect(sent[2][2]).toMatchObject({ family: 'forest', codes: !!r.recipe.codes })
})

test('a new project is sent with its settings', async () => {
  open('/new?sample=parcels'); await userEvent.click(await screen.findByLabelText(/^Boosted trees/)); await userEvent.click(screen.getByLabelText(/^Quick/)); await userEvent.click(screen.getByRole('button', { name: 'stops' })); await userEvent.click(screen.getByRole('button', { name: 'Start the hunt' }))
  await waitFor(() => expect(sent.find((x) => x[1] === '/api/projects')?.[2]).toMatchObject({ target: 'result', family: 'boost', size: 'quick', leave: ['stops'], score: 'right' }))
})

test('all other pages open', async () => {
  for (const [path, text] of [['/projects/p1/stuck', 'Would more rows help'], ['/projects/p1/fixes', 'Every fix, tried alone'], ['/projects/p1/use', 'How many cases should a person decide'], ['/projects', 'Open bugs'], ['/guide', 'Why are rows sealed'], ['/projects/p1/report', 'Where the mistakes come from']] as const) { const x = open(path); expect((await screen.findAllByText(new RegExp(text))).length).toBeGreaterThan(0); x.unmount() }
})

test('texts follow the numbers', () => {
  for (const b of r.bugs) { expect(bugText(b, r)).not.toMatch(/undefined|NaN/); expect(fixState(b, r)[0]).toBeTruthy() }
  expect(advice(r).join(' ')).not.toMatch(/undefined|NaN/)
  expect(headline({ ...r, sealed: { ...r.sealed, same: true } })).toContain('No fix helps'); expect(headline({ ...r, sealed: { ...r.sealed, gain: { value: 0.01, low: -0.01, high: 0.03 } } })).toContain('little')
  expect(gap(-0.0001)).toBe('0.0'); expect(gap(0.05)).toBe('+5.0')
})
