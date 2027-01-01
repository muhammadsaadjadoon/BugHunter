import { Check, X } from 'lucide-react'
import { Link } from 'react-router-dom'
import { gap, num, pct } from '../api'
import { useDesk } from '../session'
import { Gains, Pair } from '../parts/charts'
import { Card } from '../parts/ui'
import { before, fixWord, headline } from '../words'

export default function Fixes() {
  const { p, r } = useDesk(), rows = [...r.fixes].sort((a, b) => b.gain.value - a.gain.value), yes = rows.filter((f) => f.helps === 'yes').length, s = r.sealed, rare = s.each_before.map((_, i) => i)
  return (
    <>
      <div className="toolbar"><div><p className="huge">{yes ? `${num(yes)} of ${num(rows.length)} fixes help clearly` : 'No single fix helps clearly'}</p><p className="muted">Each one was tried alone, on the same rows and the same five parts as your model. The sealed rows were not touched.</p></div><Link to={`/projects/${p.id}/lab`} className="btn">Try your own</Link></div>
      <Card title="Every fix, tried alone" text="Change of right answers in points. The bar is the 95% range. Left of the middle line the model gets worse."><Gains rows={rows.map((f) => ({ id: f.id, name: f.name, text: f.text, gain: f.gain, note: <><b className={f.helps}>{fixWord(f)}</b>{`${num(f.repaired)} repaired, ${num(f.broken)} broken`}</> }))} /></Card>
      <div className="two"><Card title="Joining them" text="The best fix first. Another one is added only if it helps on top of the others.">{r.steps.length ? <ol className="joins"><li><span className="ok"><Check size={15} strokeWidth={3} /></span><span><strong>Your model</strong></span><b>{pct(r.score, 1)}</b></li>{r.steps.map((q, i) => <li key={q.id + i} className={q.taken ? '' : 'out'}><span className={q.taken ? 'ok' : ''}>{q.taken ? <Check size={15} strokeWidth={3} /> : <X size={15} strokeWidth={3} />}</span><span><strong>{q.name}</strong><small>{q.taken ? 'Added' : 'Left out'}, {gap(q.gain.value)} points on top</small></span><b>{pct(q.score, 1)}</b></li>)}</ol> : <p className="muted">There was nothing to join.</p>}</Card>
        <Card title="Then the seal was broken"><p className="strong">{headline(r)}</p><Pair before={s.before} after={s.after} guess={r.guess} low={s.same ? undefined : s.gain.low} high={s.gain.high} /><p className="muted">{before(r)} {s.same ? '' : `${num(s.repaired)} mistakes were repaired and ${num(s.broken)} are new. ${s.p < 0.05 ? 'That is more than luck.' : 'That could be luck.'}`}</p>
          <table className="list small"><thead><tr><th scope="col">True outcome</th><th scope="col" className="r">Found before</th><th scope="col" className="r">Found after</th></tr></thead><tbody>{rare.map((i) => <tr key={i}><th scope="row">{r.classes[i]}</th><td className="r">{pct(s.each_before[i])}</td><td className="r strong">{pct(s.each_after[i])}</td></tr>)}</tbody></table></Card></div>
    </>
  )
}
