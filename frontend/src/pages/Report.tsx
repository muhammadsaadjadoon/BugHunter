import { useEffect, useState } from 'react'
import { ArrowLeft, Printer } from 'lucide-react'
import { Link, useParams } from 'react-router-dom'
import { FAMILY, STATE, api, day, gap, num, pct, type FullProject } from '../api'
import { Causes, Curve, Gains, Pair } from '../parts/charts'
import { Loading } from '../parts/ui'
import { WALL, advice, before, bugText, fixState, fixWord, headline, wallText } from '../words'

export default function Report() {
  const { id = '' } = useParams(), [p, setP] = useState<FullProject | null>(null), [error, setError] = useState(''), [today] = useState(() => new Date().toISOString())
  useEffect(() => { api.project(id).then(setP, (e: Error) => setError(e.message)) }, [id])
  useEffect(() => { if (p) document.title = `Report: ${p.name} | BugHunter` }, [p])
  if (error) return <main className="report"><p className="alert" role="alert">{error}</p></main>
  if (!p) return <main className="report"><Loading /></main>
  const r = p.result
  if (!r) return <main className="report"><p className="alert">This hunt is not finished.</p></main>
  const s = r.sealed
  return (
    <main className="report"><div className="report-bar"><Link className="btn" to={`/projects/${id}`}><ArrowLeft size={17} />Back</Link><button type="button" className="btn main" onClick={() => window.print()}><Printer size={17} />Print or save as PDF</button></div>
      <article><header><span className="brand"><img src="/logo.svg" width={30} height={30} alt="" /><span>BugHunter</span></span><span>{day(today)}</span></header><h1>{p.name}</h1><p className="lead">{headline(r)}. {before(r)}</p>
        <section><h2>Setup</h2><p>{num(r.rows)} rows from {p.file}, predicting “{r.target}”. First model: {FAMILY[r.family].toLowerCase()}. {num(r.work)} rows were used to find bugs and choose fixes, {num(r.sealed_rows)} were sealed and opened {r.opened === 1 ? 'once' : `${num(r.opened)} times`}. {r.fair ? 'Every outcome counts the same.' : 'The score is the share of right answers.'} Guessing is right in {pct(r.guess, 1)}.</p></section>
        <section><h2>Why was it stuck?</h2><p><strong>{WALL[r.wall.kind][0]}.</strong> {wallText(r)}</p><Curve name="Learning curve" x={(v) => num(v)} xName="Rows to learn from" lines={[{ key: 'old', name: 'Rows it has learned', points: r.wall.curve.map((c) => [c.rows, c.seen]) }, { key: 'new', name: 'New rows', points: r.wall.curve.map((c) => [c.rows, c.new]) }]} height={220} /></section>
        <section><h2>Where the mistakes come from</h2><Causes causes={r.causes} /></section>
        <section><h2>Bugs</h2><table className="list"><thead><tr><th scope="col">Bug</th><th scope="col">After the fixes</th><th scope="col">Decision</th></tr></thead><tbody>{r.bugs.map((b) => <tr key={b.id}><th scope="row">{b.title}<small>{bugText(b, r)}</small>{p.tickets[b.id]?.note && <small>Note: {p.tickets[b.id].note}</small>}</th><td>{fixState(b, r)[0]}</td><td>{STATE[p.tickets[b.id]?.state ?? 'open']}</td></tr>)}</tbody></table></section>
        <section><h2>Fixes, each tried alone</h2><Gains rows={[...r.fixes].sort((a, b) => b.gain.value - a.gain.value).map((f) => ({ id: f.id, name: f.name, gain: f.gain, note: fixWord(f) }))} /></section>
        <section><h2>The repaired model</h2><p>{r.recipe_text.join(', ')}.</p><Pair before={s.before} after={s.after} guess={r.guess} low={s.same ? undefined : s.gain.low} high={s.gain.high} /><p>Gain on sealed rows: {gap(s.gain.value)} points, 95% range {gap(s.gain.low)} to {gap(s.gain.high)}. {num(s.repaired)} mistakes repaired, {num(s.broken)} new.</p></section>
        <section><h2>Next steps</h2><ol className="steps">{advice(r).map((t) => <li key={t}>{t}</li>)}</ol></section>{r.notes.length > 0 && <section><h2>Notes</h2><ul className="ticks">{r.notes.map((n) => <li key={n}>{n}</li>)}</ul></section>}</article></main>
  )
}
