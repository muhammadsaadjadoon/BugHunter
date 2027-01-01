import { useCallback, useEffect, useMemo, useState, type ComponentType } from 'react'
import { CircleAlert } from 'lucide-react'
import { useNavigate, useParams } from 'react-router-dom'
import { api, num, pct, type FullProject, type LiveEvent, type Result, type Wall } from '../api'
import { DeskContext, useSession } from '../session'
import { Causes, Curve, Gains } from '../parts/charts'
import { SECTIONS } from '../parts/Shell'
import { Card, Empty, Loading } from '../parts/ui'
import { fixWord } from '../words'
import Summary from './Summary'
import Stuck from './Stuck'
import Bugs from './Bugs'
import Mistakes from './Mistakes'
import Answers from './Answers'
import Fixes from './Fixes'
import Lab from './Lab'
import Use from './Use'

const PAGES: Record<string, ComponentType> = { '': Summary, stuck: Stuck, bugs: Bugs, mistakes: Mistakes, answers: Answers, fixes: Fixes, lab: Lab, use: Use }

function Running({ id, onDone }: { id: string; onDone: () => void }) {
  const { toast } = useSession(), [e, setE] = useState<LiveEvent[]>([]), [now, setNow] = useState({ progress: 0, step: 'Waiting to start' })
  useEffect(() => {
    let on = true, n = 0
    const turn = async () => { try { const x = await api.live(id, n); if (!on) return; if (x.status !== 'running') return onDone(); n += x.events.length; if (x.events.length) setE((o) => [...o, ...x.events]); setNow({ progress: x.progress, step: x.step }) } catch { /* the next turn tries again */ } if (on) timer = setTimeout(turn, 900) }
    let timer = setTimeout(turn, 100)
    return () => { on = false; clearTimeout(timer) }
  }, [id, onDone])
  const first = e.find((x) => x.kind === 'start'), curve = e.filter((x) => x.kind === 'curve').map((x) => (x as { point: Wall['curve'][0] }).point), causes = e.find((x) => x.kind === 'causes') as { causes: Result['causes'] } | undefined, bugs = e.find((x) => x.kind === 'bugs') as { bugs: { title: string }[] } | undefined, fixes = e.filter((x) => x.kind === 'fix').map((x) => (x as Extract<LiveEvent, { kind: 'fix' }>).fix)
  return (
    <>
      <Card className="progress"><div className="toolbar"><div><p className="huge" role="status">{now.step}</p><p className="muted">You can leave this page. A message appears when the hunt is over.</p></div><button type="button" className="btn" onClick={() => api.stop(id).then(() => toast('Stopping'), (x: Error) => toast(x.message, true))}>Stop</button></div><progress max={100} value={now.progress} aria-label="Progress" /></Card>
      {first?.kind === 'start' && <div className="numbers"><div><small>Right now</small><strong>{pct(first.score, 1)}</strong></div><div><small>Guessing</small><strong>{pct(first.guess, 1)}</strong></div><div><small>Mistakes to study</small><strong>{num(first.mistakes)}</strong></div><div><small>Rows under seal</small><strong>{num(first.sealed)}</strong></div></div>}
      <div className="two">{curve.length > 1 && <Card title="Do more rows help?"><Curve name="Learning curve" x={(v) => num(v)} xName="Rows to learn from" lines={[{ key: 'new', name: 'New rows', points: curve.map((c) => [c.rows, c.new]) }]} height={220} /></Card>}{causes && <Card title="Where the mistakes come from"><Causes causes={causes.causes} /></Card>}
        {bugs && <Card title={`${num(bugs.bugs.length)} bugs found`}><ul className="ticks">{bugs.bugs.map((b) => <li key={b.title}>{b.title}</li>)}</ul></Card>}{fixes.length > 0 && <Card title="Fixes tried so far"><Gains rows={fixes.map((f) => ({ id: f.name, name: f.name, gain: f.gain, note: fixWord(f as never) }))} /></Card>}</div>
    </>
  )
}

export default function ProjectPage() {
  const { id = '', tab = '' } = useParams(), { toast, refresh, projects } = useSession(), go = useNavigate(), [p, setP] = useState<FullProject | null>(null), [error, setError] = useState(''), name = projects.find((x) => x.id === id)?.name ?? p?.name
  const load = useCallback(async () => { try { setP(await api.project(id)); setError('') } catch (e) { setError((e as Error).message) } }, [id])
  useEffect(() => { load() }, [load])
  useEffect(() => { if (name) document.title = `${SECTIONS.find(([k]) => k === tab)?.[1] ?? 'Project'}: ${name} | BugHunter` }, [name, tab])
  useEffect(() => { if (tab && !(tab in PAGES)) go(`/projects/${id}`, { replace: true }) }, [tab, id, go])
  const act = useCallback(async (work: () => Promise<unknown>, ok = '') => { try { await work(); if (ok) toast(ok); await load(); refresh(); return true } catch (e) { toast((e as Error).message, true); return false } }, [toast, load, refresh])
  const desk = useMemo(() => (p?.result ? { p: { ...p, name: name ?? p.name }, r: p.result, act, reload: load } : null), [p, act, load, name]), done = useCallback(() => { load(); refresh() }, [load, refresh])
  if (error) return <p className="alert" role="alert">{error}</p>
  if (!p) return <Loading />
  if (p.status === 'running') return <Running id={id} onDone={done} />
  if (!desk) return <Card><Empty icon={<CircleAlert size={28} />} title="This hunt is not finished" text={p.step}><button type="button" className="btn main" onClick={() => act(() => api.rerun(id))}>Start again</button></Empty></Card>
  const Page = PAGES[tab] ?? Summary
  return <DeskContext.Provider value={desk}><Page /></DeskContext.Provider>
}
