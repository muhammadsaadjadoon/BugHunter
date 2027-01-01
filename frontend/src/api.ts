export type Family = 'line' | 'forest' | 'boost'
export type Size = 'quick' | 'normal' | 'thorough'
export type Cause = 'label' | 'twin' | 'code' | 'class' | 'odd' | 'close' | 'segment' | 'other'
export type State = 'open' | 'working' | 'fixed' | 'accepted'
export interface User { id: number; name: string; email: string | null; role: string; avatar: string | null; guest: boolean; key: string | null; since: string }
export interface Span { value: number; low: number; high: number; sure?: number }
export interface Setup { target: string; leave: string[]; family: Family; score: 'right' | 'fair'; size: Size }
export interface Summary { target: string; rows: number; bugs: number; before: number; after: number; gain: Span; wall: Wall['kind']; guess: number; recipe: string[] }
export interface Project { id: string; name: string; file: string; status: 'running' | 'done' | 'failed'; progress: number; step: string; summary: Summary | null; target: string; closed: number; created: string }
export interface Numbers { rows: number; share: number; wrong: number; extra: number; error?: number; rest?: number; expected?: number }
export interface Bug {
  id: string; kind: 'segment' | 'label' | 'twin' | 'code' | 'gap' | 'class' | 'odd' | 'close' | 'model'; title: string; numbers: Numbers; worth: number; fixes: string[]; best_fix: string | null; blind?: boolean; where?: (Numbers & { text: string }) | null; codes?: { column: string; value: string; rows: number }[]; gaps?: { column: string; rows: number }[]; instead?: string; class?: number; better?: string
}
export interface Recipe { family: Family | 'joint'; size: 'simple' | 'normal' | 'deep'; codes: boolean; missing: boolean; clean: boolean; balance: boolean; pairs: boolean; cut: boolean; reviewed: boolean; focus: string[] }
export interface Fix { id: string; name: string; text: string; change: Partial<Recipe>; gain: Span; repaired: number; broken: number; helps: 'yes' | 'no' | 'open' }
export interface Step { id: string; name: string; gain: Span; taken: boolean; score: number }
export interface Wall { kind: 'code' | 'model' | 'rows' | 'columns'; shared: number; spread: number; kinds: { id: Family; name: string; score: number }[]; sizes: { id: string; name: string; score: number }[]; curve: { rows: number; seen: number; new: number }[]; double: Span }
export interface Sealed { rows: number; before: number; after: number; gain: Span; repaired: number; broken: number; p: number; same: boolean; groups: Record<string, { rows: number; before: number; after: number; rest: number; confirmed: boolean }>; each_before: number[]; each_after: number[]; keep: { share: number; right: number }[] }
export interface Result {
  target: string; classes: string[]; counts: number[]; rows: number; work: number; sealed_rows: number; columns: string[]; fair: boolean; family: Family; guess: number; score: number; mistakes: number; each: number[]; confusion: number[]; wall: Wall; causes: { id: Cause; name: string; text: string; count: number }[]; bugs: Bug[]; fixes: Fix[]; steps: Step[]
  recipe: Partial<Recipe> & { family: Recipe['family'] }; recipe_text: string[]; left: { title: string; numbers: Required<Numbers>; blind: boolean }[]; sealed: Sealed; points: { x: number[]; row: number[]; y: number[]; guess: number[]; cause: string[]; doubt: number[] }; notes: string[]; codes: Record<string, number>; opened: number; own?: boolean
}
export interface FullProject extends Project { setup: Setup; result: Result | null; tickets: Record<string, { state: State; note: string }>; reviews: Record<string, string> }
export type LiveEvent = { kind: 'start'; score: number; guess: number; rows: number; sealed: number; mistakes: number } | { kind: 'curve'; point: Wall['curve'][0] } | { kind: 'causes'; causes: Result['causes'] } | { kind: 'bugs'; bugs: { title: string; extra: number }[] } | { kind: 'fix'; fix: { name: string; gain: Span; helps: Fix['helps'] } }
export type Value = string | number | null
export interface Miss { point: number; row: number; truth: string; guess: string; sure: number; cause: Cause; doubt: number; values: Record<string, Value> }
export interface Why { row: number; chances: number[]; guess: number; truth: number; push: { name: string; value: Value; push: number }[]; like: { row: number; answer: string; distance: number; values: Record<string, Value> }[]; rules: string[]; cause: Cause | ''; doubt: number; values: Record<string, Value> }
export interface Trial { id: number; recipe: Recipe; text: string[]; status: 'running' | 'done' | 'failed'; result: { score: number; gain: Span } | null; sealed: Sealed | null; created: string }
export interface Batch { id: number; project_id: string; source: string; name: string; rows: number; info: { warned: number; counts: Record<string, number> }; created: string }
export interface FullBatch extends Batch { columns: string[]; total: number; shown: Value[][] }
export interface Column { name: string; kind: 'date' | 'text' | 'number'; unique: number; missing: number; values: { value: string; count: number; share: number }[]; task: 'binary' | 'classes' | 'number' | null }
export interface Dataset { id: string; name: string; rows: number; columns: Column[]; preview: (string | null)[][]; suggested: { target: string | null } }
export interface Sample { id: string; title: string; about: string; text: string; rows: number; source: string }
export interface Notice { id: number; project_id: string | null; project: string | null; kind: 'done' | 'failed'; text: string; seen: boolean; created: string }

export class ApiError extends Error {
  readonly status: number
  constructor(message: string, status: number) { super(message); this.status = status }
}

async function call<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  let r: Response
  const form = body instanceof FormData
  try {
    r = await fetch(path, { method, credentials: 'same-origin', headers: { 'X-BugHunter': '1', ...(body && !form ? { 'Content-Type': 'application/json' } : {}) }, body: form ? body : body ? JSON.stringify(body) : undefined })
  } catch { throw new ApiError('BugHunter is not answering. Check that the program is still running.', 0) }
  if (r.status === 204) return undefined as T
  const data = await r.json().catch(() => null)
  if (!r.ok) {
    if (r.status === 401 && !path.startsWith('/api/auth')) window.dispatchEvent(new Event('bughunter-signed-out'))
    const d = data?.detail
    throw new ApiError(typeof d === 'string' ? d : Array.isArray(d) ? String(d[0]?.msg ?? '').replace(/^Value error, /, '') || 'Check your entries.' : 'Something went wrong. Try again.', r.status)
  }
  return data as T
}
const file = (f: File) => { const d = new FormData(); d.append('file', f); return d }

export const api = {
  me: () => call<{ user: User | null }>('/api/me'),
  register: (b: { name: string; email: string; password: string }) => call<{ user: User }>('/api/auth/register', 'POST', b),
  login: (b: { email: string; password: string }) => call<{ user: User }>('/api/auth/login', 'POST', b),
  guest: () => call<{ user: User }>('/api/auth/guest', 'POST'),
  logout: () => call<void>('/api/auth/logout', 'POST'),
  profile: (b: { name?: string; role?: string; avatar?: string }) => call<{ user: User }>('/api/me', 'PATCH', b),
  password: (b: { current: string; new: string }) => call<void>('/api/me/password', 'POST', b),
  remove: (password: string) => call<void>('/api/me/delete', 'POST', { password }),
  key: () => call<{ key: string; user: User }>('/api/me/key', 'POST'),
  dropKey: () => call<{ user: User }>('/api/me/key', 'DELETE'),
  samples: () => call<Sample[]>('/api/samples'),
  sample: (id: string) => call<Dataset>(`/api/datasets/sample/${id}`, 'POST'),
  upload: (f: File) => call<Dataset>('/api/datasets', 'POST', file(f)),
  projects: () => call<Project[]>('/api/projects'),
  project: (id: string) => call<FullProject>(`/api/projects/${id}`),
  live: (id: string, after: number) => call<{ status: Project['status']; progress: number; step: string; events: LiveEvent[] }>(`/api/projects/${id}/live?after=${after}`),
  create: (b: Setup & { dataset_id: string; name: string }) => call<Project>('/api/projects', 'POST', b),
  rename: (id: string, name: string) => call<Project>(`/api/projects/${id}`, 'PATCH', { name }),
  stop: (id: string) => call<void>(`/api/projects/${id}/stop`, 'POST'),
  rerun: (id: string) => call<Project>(`/api/projects/${id}/rerun`, 'POST'),
  drop: (id: string) => call<void>(`/api/projects/${id}`, 'DELETE'),
  ticket: (id: string, bug: string, b: { state?: State; note?: string }) => call<void>(`/api/projects/${id}/tickets/${bug}`, 'PUT', b),
  rows: (id: string, q: Record<string, string | number>) => call<{ total: number; rows: Miss[] }>(`/api/projects/${id}/rows?${new URLSearchParams(Object.entries(q).map(([k, v]) => [k, String(v)]))}`),
  row: (id: string, point: number) => call<Why>(`/api/projects/${id}/row/${point}`),
  review: (id: string, row: number, answer: string | null) => call<void>(`/api/projects/${id}/reviews/${row}`, 'PUT', { answer }),
  trials: (id: string) => call<Trial[]>(`/api/projects/${id}/trials`),
  trial: (id: string, r: Recipe) => call<Trial>(`/api/projects/${id}/trials`, 'POST', r),
  dropTrial: (id: string, t: number) => call<void>(`/api/projects/${id}/trials/${t}`, 'DELETE'),
  openSealed: (id: string, t: number) => call<Trial>(`/api/projects/${id}/trials/${t}/sealed`, 'POST'),
  useTrial: (id: string, t: number) => call<void>(`/api/projects/${id}/trials/${t}/use`, 'POST'),
  batches: (id: string) => call<Batch[]>(`/api/projects/${id}/batches`),
  predict: (id: string, f: File) => call<Batch>(`/api/projects/${id}/batches`, 'POST', file(f)),
  batch: (id: number, skip: number, warned: boolean) => call<FullBatch>(`/api/batches/${id}?skip=${skip}&warned=${warned}`),
  dropBatch: (id: number) => call<void>(`/api/batches/${id}`, 'DELETE'),
  notices: () => call<Notice[]>('/api/notices'),
  seen: () => call<void>('/api/notices/seen', 'POST'),
}

export const FAMILY: Record<Recipe['family'], string> = { line: 'Logistic regression', forest: 'Random forest', boost: 'Boosted trees', joint: 'All three together' }
export const STATE: Record<State, string> = { open: 'Open', working: 'In work', fixed: 'Fixed', accepted: 'Accepted' }
export const CAUSES: Record<Cause, string> = { label: 'Suspicious answer', twin: 'Same inputs, other answer', code: 'Hidden or missing value', class: 'Rare outcome missed', odd: 'Unusual row', close: 'Close call', segment: 'Weak spot', other: 'Sure and wrong' }
export const num = (v: number, d = 0) => v.toLocaleString('en-US', { minimumFractionDigits: d, maximumFractionDigits: d })
export const pct = (v: number, d = 0) => `${num(Math.abs(v) < 1e-9 ? 0 : v * 100, d)}%`
/** A difference of two shares, in points. */
export const gap = (v: number, d = 1) => { const t = num(Math.abs(v * 100), d); return Number(t) === 0 ? t : `${v > 0 ? '+' : '−'}${t}` }
export const show = (v: number | string | null | undefined) => (v === null || v === undefined || v === '' ? '' : typeof v === 'string' ? v : v.toLocaleString('en-US', { maximumFractionDigits: 4, useGrouping: Math.abs(v) >= 10000 }))
export const day = (s: string) => new Date(s).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })
export function ago(s: string) {
  const m = (Date.now() - new Date(s).getTime()) / 60000
  return m < 1 ? 'just now' : m < 60 ? `${Math.floor(m)} min ago` : m < 1440 ? `${Math.floor(m / 60)} h ago` : day(s)
}
export const low = (s: string) => s[0].toLowerCase() + s.slice(1)
export const plural = (n: number, one: string, many = `${one}s`) => `${num(n)} ${n === 1 ? one : many}`
export const nice = (s: string) => s.replaceAll('_', ' ')
export const list = (v: string[]) => (v.length < 2 ? v.join('') : `${v.slice(0, -1).join(', ')} and ${v[v.length - 1]}`)
export const clearly = (s: Span) => (s.low > 0 ? 1 : s.high < 0 ? -1 : 0)
