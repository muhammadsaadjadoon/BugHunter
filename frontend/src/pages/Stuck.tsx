import { Check } from 'lucide-react'
import { gap, num, pct, type Wall } from '../api'
import { useDesk } from '../session'
import { Bar, Curve } from '../parts/charts'
import { Card } from '../parts/ui'
import { WALL, wallText } from '../words'

export default function Stuck() {
  const { r } = useDesk(), w = r.wall, kinds: Wall['kind'][] = ['code', 'model', 'rows', 'columns'], best = Math.max(...w.kinds.map((k) => k.score)), last = w.curve[w.curve.length - 1]
  return (
    <>
      <div className="toolbar"><div><p className="huge">{WALL[w.kind][0]}</p><p className="muted">{WALL[w.kind][1]} {wallText(r)}</p></div></div>
      <ol className="suspects">{kinds.map((k) => <li key={k} className={k === w.kind ? 'on' : ''}><span>{k === w.kind && <Check size={16} strokeWidth={3} />}</span>{{ code: 'A hidden code', model: 'The kind of model', rows: 'Too few rows', columns: 'Missing information' }[k]}</li>)}</ol>
      <div className="two"><Card title="Would more rows help?" text={w.double.low > 0 && w.double.value > 0.005 ? 'Yes. The line for new rows is still rising.' : 'Hardly. The line for new rows is flat at the end.'}><Curve name="Right answers with more rows to learn from" x={(v) => num(v)} xName="Rows to learn from" lines={[{ key: 'old', name: 'Rows it has learned', points: w.curve.map((c) => [c.rows, c.seen]) }, { key: 'new', name: 'New rows', points: w.curve.map((c) => [c.rows, c.new]) }]} height={290} /><p className="muted">The last doubling brought {gap(w.double.value)} points (95% range {gap(w.double.low)} to {gap(w.double.high)}). {last.seen - last.new > 0.05 ? `The gap of ${num((last.seen - last.new) * 100, 0)} points between the lines means that the model learns details that do not repeat.` : 'The two lines are close, so the model does not learn by heart.'}</p></Card>
        <div className="stack"><Card title="Would another model help?"><ul className="measure">{w.kinds.map((k) => <li key={k.id} className={k.id === r.family ? 'mine' : ''}><span>{k.name}{k.id === r.family && <small>Your model</small>}</span><Bar v={k.score} c={k.score === best && w.spread > 0.01 ? 'new' : 'old'} /><b>{pct(k.score, 1)}</b></li>)}<li><span>Guessing</span><Bar v={r.guess} c="grey" /><b>{pct(r.guess, 1)}</b></li></ul></Card>
          <Card title="Simpler or larger?" text="The same kind of model, with fewer or more details."><ul className="measure">{w.sizes.map((k) => <li key={k.id}><span>{k.name}</span><Bar v={k.score} /><b>{pct(k.score, 1)}</b></li>)}</ul></Card></div></div>
      <div className="two"><Card title="Do all models fail on the same rows?"><div className="big-share"><strong>{pct(w.shared)}</strong><p>of your model’s mistakes are also made by two other kinds of model. {w.shared > 0.6 ? 'They think in different ways. If all of them fail on the same rows, the answer is probably not in the columns.' : 'So for many of these rows the answer is in the columns. Your model just cannot use it.'}</p></div></Card>
        <Card title="How to read this page"><p className="muted">All numbers come from rows that the model had not seen: the work rows are divided into five parts, and each part is predicted by a model that learned from the other four. The sealed rows are not used here.</p></Card></div>
    </>
  )
}
