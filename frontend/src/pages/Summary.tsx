import { ArrowRight, FileText, RefreshCw } from 'lucide-react'
import { Link, useNavigate } from 'react-router-dom'
import { api, gap, num, pct, plural } from '../api'
import { useDesk } from '../session'
import { Causes, Pair } from '../parts/charts'
import { Card } from '../parts/ui'
import { WALL, advice, before, fixState, headline, wallText } from '../words'

export default function Summary() {
  const { p, r, act } = useDesk(), go = useNavigate(), s = r.sealed, open = r.bugs.filter((b) => !['fixed', 'accepted'].includes(p.tickets[b.id]?.state ?? 'open')), checked = Object.keys(p.reviews).length, base = `/projects/${p.id}`
  return (
    <>
      <div className="toolbar"><div><p className="huge">{headline(r)}</p><p className="muted">{before(r)}</p></div><div className="row">{checked > 0 && <button type="button" className="btn" onClick={() => act(() => api.rerun(p.id))} title="Uses the answers that you have corrected"><RefreshCw size={17} />Hunt again</button>}<Link className="btn" to={`${base}/report`}><FileText size={17} />Report</Link></div></div>
      <div className="main-side"><Card title="Proof on sealed rows"><Pair before={s.before} after={s.after} guess={r.guess} low={s.same ? undefined : s.gain.low} high={s.gain.high} /><div className="numbers inside"><div><small>{r.fair ? 'Gain, every outcome the same' : 'Gain'}</small><strong className={s.gain.low > 0 ? 'good-text' : ''}>{gap(s.gain.value)}</strong><p>{s.same ? 'The model is unchanged' : `${gap(s.gain.low)} to ${gap(s.gain.high)}`}</p></div><div><small>Repaired</small><strong>{num(s.repaired)}</strong><p>wrong before, right now</p></div><div><small>Newly broken</small><strong>{num(s.broken)}</strong><p>right before, wrong now</p></div></div><p className="muted">The line in the bar shows how often guessing is right. The thin bar is the 95% range. {r.opened > 1 ? `The sealed rows were opened ${num(r.opened)} times, so be a little careful with this number.` : 'The sealed rows were opened once.'}</p></Card>
        <Card title="The repaired model"><ul className="recipe">{r.recipe_text.map((t) => <li key={t}>{t}</li>)}</ul>{r.own && <p className="muted">You chose this model on the page Your own fix.</p>}<Link to={`${base}/fixes`} className="more">How was it chosen?<ArrowRight size={16} /></Link><hr /><h3>{WALL[r.wall.kind][0]}</h3><p className="muted">{wallText(r)}</p><Link to={`${base}/stuck`} className="more">Why is it stuck?<ArrowRight size={16} /></Link></Card></div>
      <div className="two"><Card title={`Where ${plural(r.mistakes, 'mistake')} come from`} text={`Of ${num(r.work)} rows that the first model had not seen. Each mistake is counted once.`}><Causes causes={r.causes} onPick={(c) => go(`${base}/mistakes?cause=${c}`)} /></Card>
        <div className="stack"><Card title="Worst bugs" aside={<Link to={`${base}/bugs`} className="more">All {num(r.bugs.length)}<ArrowRight size={16} /></Link>}><ul className="bug-list">{(open.length ? open : r.bugs).slice(0, 5).map((b) => { const [t, c] = fixState(b, r); return <li key={b.id}><Link to={`${base}/bugs?id=${b.id}`}><strong>{b.title}</strong><span className={`state ${c}`}>{t}</span></Link></li> })}</ul></Card>
          <Card title="What to do next"><ol className="steps">{advice(r).map((t) => <li key={t}>{t}</li>)}</ol></Card></div></div>
      {r.left.length > 0 && <Card title="Weak spots that remain" text={`The search was repeated with the repaired model. It is wrong in ${pct(1 - s.after)} of all rows.`} className="flush"><div className="table-box"><table className="list"><thead><tr><th scope="col">Rows</th><th scope="col" className="r">How many</th><th scope="col" className="r">Wrong</th><th scope="col" className="r">The model expects</th><th scope="col">Meaning</th></tr></thead><tbody>{r.left.map((q) => <tr key={q.title}><th scope="row">{q.title[0].toUpperCase() + q.title.slice(1)}</th><td className="r">{num(q.numbers.rows)}</td><td className="r strong">{pct(q.numbers.error)}</td><td className="r">{pct(q.numbers.expected)}</td><td className="means">{q.blind ? 'The model does not know that it is weak here. Something is missing or wrong in these rows.' : 'Hard cases, and the model knows it.'}</td></tr>)}</tbody></table></div></Card>}
      {r.notes.length > 0 && <ul className="ticks muted">{r.notes.map((n) => <li key={n}>{n}</li>)}</ul>}
    </>
  )
}
