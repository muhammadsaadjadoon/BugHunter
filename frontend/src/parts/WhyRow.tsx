import { useEffect, useState } from 'react'
import { api, nice, num, pct, show, type Why } from '../api'
import { useDesk } from '../session'
import { Loading } from './ui'

/** One row: the chances, what pushed the model, and the rows that look most like it. */
export default function WhyRow({ point }: { point: number }) {
  const { p, r } = useDesk(), [w, setW] = useState<Why | null>(null), [error, setError] = useState('')
  useEffect(() => { let on = true; setW(null); setError(''); api.row(p.id, point).then((x) => { if (on) setW(x) }, (e: Error) => { if (on) setError(e.message) }); return () => { on = false } }, [p.id, point])
  if (error) return <p className="alert">{error}</p>
  if (!w) return <Loading rows={2} />
  const most = Math.max(0.02, ...w.push.map((q) => Math.abs(q.push))), same = w.like.filter((q) => q.answer === r.classes[w.truth]).length, said = w.like.filter((q) => q.answer === r.classes[w.guess]).length
  return (
    <div className="why"><div className="chances">{r.classes.map((c, i) => <div key={c} className={i === w.truth ? 'truth' : i === w.guess ? 'guess' : ''}><span>{c}{i === w.truth && <em>in the table</em>}{i === w.guess && <em>prediction</em>}</span><div><i style={{ width: pct(w.chances[i]) }} /></div><b>{pct(w.chances[i])}</b></div>)}</div>
      <section><h3>What pushed it to “{r.classes[w.guess]}”</h3><ul className="push">{w.push.slice(0, 6).map((q) => <li key={q.name}><span>{nice(q.name)}<small>{q.value === null ? 'empty' : show(q.value)}</small></span><div><i className={q.push >= 0 ? 'to' : 'away'} style={{ width: `${(Math.abs(q.push) / most) * 50}%` }} /></div></li>)}</ul><p className="muted small-text">Right: this value speaks for the prediction. Left: against it. Each value was exchanged for values of other rows.</p></section>
      <section><h3>The {num(w.like.length)} most similar rows</h3><p>{same === said ? 'They do not agree either.' : said > same ? `${num(said)} of them have the answer “${r.classes[w.guess]}”, like the prediction. ${said >= w.like.length - 1 ? 'The answer in the table is unusual here.' : ''}` : `${num(same)} of them have the answer “${r.classes[w.truth]}”. A better model could get this right.`}</p><div className="table-box"><table className="list tight"><thead><tr><th scope="col">Row</th><th scope="col">Answer</th>{w.push.slice(0, 4).map((q) => <th key={q.name} scope="col">{nice(q.name)}</th>)}</tr></thead><tbody><tr className="on"><td>{num(w.row)}</td><td className="strong">{r.classes[w.truth]}</td>{w.push.slice(0, 4).map((q) => <td key={q.name}>{show(w.values[q.name]) || 'empty'}</td>)}</tr>{w.like.map((q) => <tr key={q.row}><td>{num(q.row)}</td><td>{q.answer}</td>{w.push.slice(0, 4).map((c) => <td key={c.name}>{show(q.values[c.name]) || 'empty'}</td>)}</tr>)}</tbody></table></div></section>
      <details><summary>All values of this row</summary><dl className="facts cols">{Object.entries(w.values).map(([k, v]) => <div key={k}><dt>{nice(k)}</dt><dd>{show(v) || 'empty'}</dd></div>)}</dl></details></div>
  )
}
