import { useEffect, useState } from 'react'
import { ChevronLeft, ChevronRight, Download, X } from 'lucide-react'
import { useSearchParams } from 'react-router-dom'
import { CAUSES, api, num, pct, type Cause, type Miss } from '../api'
import { useDesk } from '../session'
import { Confusion } from '../parts/charts'
import WhyRow from '../parts/WhyRow'
import { Card } from '../parts/ui'

const TAKE = 12
export default function Mistakes() {
  const { p, r } = useDesk(), [query, setQuery] = useSearchParams(), [skip, setSkip] = useState(0), [list, setList] = useState<{ total: number; rows: Miss[] } | null>(null), [open, setOpen] = useState<number | null>(null)
  const cause = query.get('cause') ?? '', truth = Number(query.get('truth') ?? -1), guess = Number(query.get('guess') ?? -1), bug = query.get('bug') ?? '', sort = query.get('sort') ?? 'sure'
  const set = (x: Record<string, string | null>) => { const q = new URLSearchParams(query); for (const [k, v] of Object.entries(x)) if (v === null) q.delete(k); else q.set(k, v); setSkip(0); setQuery(q, { replace: true }) }
  useEffect(() => { let on = true; api.rows(p.id, { cause, truth, guess, bug, sort, skip, take: TAKE }).then((x) => { if (on) { setList(x); setOpen(x.rows[0]?.point ?? null) } }, () => undefined); return () => { on = false } }, [p.id, cause, truth, guess, bug, sort, skip])
  const spot = r.bugs.find((b) => b.id === bug), filters: [string, () => void][] = [...(spot ? [[spot.title, () => set({ bug: null })] as [string, () => void]] : []), ...(truth >= 0 ? [[`Truth: ${r.classes[truth]}`, () => set({ truth: null })] as [string, () => void]] : []), ...(guess >= 0 ? [[`Says: ${r.classes[guess]}`, () => set({ guess: null })] as [string, () => void]] : [])]
  return (
    <>
      <div className="toolbar"><div className="row"><label className="inline">Cause<select value={cause} onChange={(e) => set({ cause: e.target.value || null })}><option value="">All</option>{r.causes.filter((c) => c.count).map((c) => <option key={c.id} value={c.id}>{c.name} ({num(c.count)})</option>)}</select></label><label className="inline">Order<select value={sort} onChange={(e) => set({ sort: e.target.value })}><option value="sure">Most sure first</option><option value="close">Closest first</option><option value="doubt">Most suspicious first</option></select></label>{filters.map(([t, f]) => <button key={t} type="button" className="chip" onClick={f}>{t}<X size={15} /></button>)}</div><a className="btn" href={`/api/projects/${p.id}/mistakes.csv`}><Download size={17} />All mistakes</a></div>
      <div className="mistakes"><div className="stack"><Card title={list ? `${num(list.total)} mistakes` : 'Mistakes'} text="Of the first model, on rows that it had not seen" className="flush"><ul className="misses">{list?.rows.map((m) => <li key={m.point}><button type="button" aria-pressed={m.point === open} onClick={() => setOpen(m.point)}><span><strong>Row {num(m.row)}</strong><small>{CAUSES[m.cause as Cause]}</small></span><span className="flow"><em>{m.truth}</em><small>called</small><b>{m.guess}</b></span><i>{pct(m.sure)}</i></button></li>)}{list && !list.rows.length && <li className="none">No mistakes of this kind.</li>}</ul><div className="pager"><button type="button" className="btn slim" disabled={!skip} onClick={() => setSkip(Math.max(0, skip - TAKE))}><ChevronLeft size={16} />Back</button><span>{list && list.total > 0 ? `${num(skip + 1)} to ${num(Math.min(list.total, skip + TAKE))}` : ''}</span><button type="button" className="btn slim" disabled={!list || skip + TAKE >= list.total} onClick={() => setSkip(skip + TAKE)}>More<ChevronRight size={16} /></button></div></Card>
        <Card title="What is mixed up?" text="Press a number to see these rows."><Confusion r={r} pick={truth >= 0 && guess >= 0 ? [truth, guess] : null} onPick={(t, g) => set({ truth: String(t), guess: String(g) })} /></Card></div>
        <Card title={open === null ? 'Choose a row' : 'Why did it say this?'} className="sticky wide">{open !== null && <WhyRow point={open} />}</Card></div>
    </>
  )
}
