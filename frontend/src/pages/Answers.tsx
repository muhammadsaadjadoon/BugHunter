import { useEffect, useMemo, useState } from 'react'
import { Check, Download, RefreshCw, Undo2 } from 'lucide-react'
import { api, num, pct, plural } from '../api'
import { useDesk } from '../session'
import WhyRow from '../parts/WhyRow'
import { Card, Empty } from '../parts/ui'

/** The queue of suspicious answers. The person decides, the app only asks. */
export default function Answers() {
  const { p, r, act } = useDesk(), q = r.points, queue = useMemo(() => q.row.map((row, i) => ({ row, i })).filter(({ i }) => q.doubt[i] > 0.6).sort((a, b) => q.doubt[b.i] - q.doubt[a.i]), [q]), waiting = queue.filter((x) => p.reviews[String(x.row)] === undefined)
  const [pick, setPick] = useState<number | null>(null), now = queue.find((x) => x.i === pick) ?? waiting[0] ?? queue[0], done = queue.length - waiting.length, changed = Object.entries(p.reviews).filter(([row, a]) => { const i = q.row.indexOf(Number(row)); return i >= 0 && r.classes[q.y[i]] !== a }).length
  const say = async (answer: string | null) => { if (now && await act(() => api.review(p.id, now.row, answer))) setPick(answer === null ? now.i : null) }
  useEffect(() => { const f = (e: KeyboardEvent) => { if ((e.target as HTMLElement).closest('input, textarea, select, dialog') || !now) return; if (e.key === 'k') say(r.classes[q.y[now.i]]) }; window.addEventListener('keydown', f); return () => window.removeEventListener('keydown', f) })
  if (!queue.length) return <Card><Empty icon={<Check size={28} />} title="No suspicious answers" text="Two strong models found no row in which they are sure that the table is wrong." /></Card>
  const truth = r.classes[q.y[now.i]], mine = p.reviews[String(now.row)], other = [...r.classes].filter((c) => c !== truth)
  return (
    <>
      <div className="toolbar"><div><p className="huge">{waiting.length ? `${plural(waiting.length, 'answer')} to check` : 'All answers are checked'}</p><p className="muted">In these rows, two strong models are sure of another answer. They can be wrong: rare cases look the same. Please look at the source of the data before you correct anything.</p></div><div className="row">{Object.keys(p.reviews).length > 0 && <a className="btn" href={`/api/projects/${p.id}/corrected.csv`}><Download size={17} />Checked table</a>}{changed > 0 && <button type="button" className="btn main" onClick={() => act(() => api.rerun(p.id))}><RefreshCw size={17} />Hunt again with {plural(changed, 'correction')}</button>}</div></div>
      <div className="list-detail"><Card className="flush"><div className="count"><progress max={queue.length} value={done} aria-label="Checked answers" /><p>{num(done)} of {num(queue.length)} checked, {num(changed)} corrected</p></div><ul className="picks short">{queue.slice(0, 200).map((x) => { const a = p.reviews[String(x.row)], t = r.classes[q.y[x.i]]; return <li key={x.i}><button type="button" aria-pressed={x.i === now.i} onClick={() => setPick(x.i)}><small>Row {num(x.row)}</small><em className={`pill ${a === undefined ? 'open' : a === t ? 'accepted' : 'fixed'}`}>{a === undefined ? pct(q.doubt[x.i]) : a === t ? 'Kept' : 'Corrected'}</em><strong>{t}</strong></button></li> })}</ul></Card>
        <Card title={`Row ${num(now.row)} says “${truth}”`} text={`Doubt: ${pct(q.doubt[now.i])}. Is this right?`}><div className="decide"><button type="button" className={`btn ${mine === truth ? 'main' : ''}`} onClick={() => say(truth)}><Check size={17} />Yes, keep “{truth}”</button>{other.slice(0, 11).map((c) => <button key={c} type="button" className={`btn ${mine === c ? 'main' : ''}`} onClick={() => say(c)}>No, it is “{c}”</button>)}{mine !== undefined && <button type="button" className="btn plain" onClick={() => say(null)}><Undo2 size={17} />Undo</button>}</div><WhyRow point={now.i} /></Card></div>
    </>
  )
}
