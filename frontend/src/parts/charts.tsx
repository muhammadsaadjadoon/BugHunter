import { useState, type ReactNode } from 'react'
import { gap, num, pct, type Cause, type Result, type Span } from '../api'
import { useWidth } from './ui'

const step = (a: number, b: number) => { const raw = (b - a) / 4, p = 10 ** Math.floor(Math.log10(raw)); return [1, 2, 2.5, 5, 10].map((m) => m * p).find((x) => x >= raw)! }
export interface Line { key: string; name: string; points: [number, number][] }

/** One or two lines with points, for learning curves and for the share of rows that the model decides. */
export function Curve({ lines, name, x: fx, height = 260, xName, flip = false, mark }: { lines: Line[]; name: string; x: (v: number) => string; height?: number; xName: string; flip?: boolean; mark?: number }) {
  const [ref, w] = useWidth<HTMLDivElement>(600), [spot, setSpot] = useState<number | null>(null), xs = lines[0].points.map((p) => p[0]), ys = lines.flatMap((l) => l.points.map((p) => p[1]))
  const lo0 = Math.min(...ys), hi0 = Math.max(...ys), t = step(lo0 - 0.01, hi0 + 0.01), lo = Math.floor((lo0 - 0.005) / t) * t, hi = Math.ceil((hi0 + 0.005) / t) * t, L = 46, R = 16, T = 10, B = 44
  const a = Math.min(...xs), b = Math.max(...xs), X = (v: number) => { const q = (v - a) / (b - a || 1); return L + (flip ? 1 - q : q) * (w - L - R) }, Y = (v: number) => T + (1 - (v - lo) / (hi - lo)) * (height - T - B)
  const ticks: number[] = []; for (let v = lo; v <= hi + 1e-9; v += t) ticks.push(v)
  return (
    <div ref={ref} className="plot" onPointerLeave={() => setSpot(null)}>
      <svg width={w} height={height} role="img" aria-label={name} onPointerMove={(e) => { const r = e.currentTarget.getBoundingClientRect(), px = e.clientX - r.left; setSpot(xs.reduce((m, v) => (Math.abs(X(v) - px) < Math.abs(X(m) - px) ? v : m), xs[0])) }}>
        {ticks.map((v) => <g key={v}><line className="rule" x1={L} x2={w - R} y1={Y(v)} y2={Y(v)} /><text x={L - 9} y={Y(v) + 4} textAnchor="end">{pct(v, t < 0.01 ? 1 : 0)}</text></g>)}
        {xs.map((v, i) => (w > 480 || i % 2 === 0) && <text key={v} x={X(v)} y={height - 24} textAnchor="middle">{fx(v)}</text>)}<text className="axis" x={(L + w - R) / 2} y={height - 4} textAnchor="middle">{xName}</text>
        {mark !== undefined && <line className="cursor" x1={X(mark)} x2={X(mark)} y1={T} y2={height - B} />}{spot !== null && <line className="cursor" x1={X(spot)} x2={X(spot)} y1={T} y2={height - B} />}
        {lines.map((l) => <g key={l.key} className={`c-${l.key}`}><path className="line" d={l.points.map((p, i) => `${i ? 'L' : 'M'}${X(p[0]).toFixed(1)} ${Y(p[1]).toFixed(1)}`).join('')} />{l.points.map((p) => <circle key={p[0]} className="dot" cx={X(p[0])} cy={Y(p[1])} r={4.5} />)}</g>)}
      </svg>
      {spot !== null && <div className={`tip ${X(spot) > w * 0.55 ? 'left' : ''}`} style={{ left: X(spot), top: 14 }}><strong>{fx(spot)}</strong>{lines.map((l) => <span key={l.key}><Key c={l.key}>{l.name}</Key><em>{pct(l.points.find((p) => p[0] === spot)![1], 1)}</em></span>)}</div>}
      {lines.length > 1 && <p className="keys">{lines.map((l) => <Key key={l.key} c={l.key}>{l.name}</Key>)}</p>}
    </div>
  )
}
export const Key = ({ c, children }: { c: string; children: ReactNode }) => <span className={`key c-${c}`}><i />{children}</span>

/** Gains with their ranges around zero. */
export function Gains({ rows, onPick }: { rows: { id: string; name: string; text?: string; gain: Span; note: ReactNode; on?: boolean }[]; onPick?: (id: string) => void }) {
  const most = Math.max(0.01, ...rows.flatMap((r) => [Math.abs(r.gain.low), Math.abs(r.gain.high)])) * 1.05, at = (v: number) => `${50 + (v / most) * 50}%`
  return <ul className="gains">{rows.map((r) => { const c = r.gain.low > 0 ? 'good' : r.gain.high < 0 ? 'bad' : 'open', In = <><span><strong>{r.name}</strong>{r.text && <small>{r.text}</small>}</span><div className={c}><i style={{ left: at(r.gain.low), width: `${((r.gain.high - r.gain.low) / most) * 50}%` }} /><b style={{ left: at(r.gain.value) }} /></div><em>{gap(r.gain.value)}</em><small className="note">{r.note}</small></>; return <li key={r.id} className={r.on ? 'on' : ''}>{onPick ? <button type="button" aria-pressed={r.on} onClick={() => onPick(r.id)}>{In}</button> : <div className="row-in">{In}</div>}</li> })}</ul>
}

/** Where the mistakes come from, as one bar and a list. */
export function Causes({ causes, onPick, pick }: { causes: Result['causes']; onPick?: (c: Cause) => void; pick?: string }) {
  const all = causes.reduce((n, c) => n + c.count, 0) || 1, shown = causes.filter((c) => c.count).sort((a, b) => b.count - a.count)
  return <div className="causes"><div className="stack-bar" role="img" aria-label="Share of each cause">{shown.map((c) => <i key={c.id} className={`q-${c.id}`} style={{ width: `${(c.count / all) * 100}%` }} title={`${c.name}: ${num(c.count)}`} />)}</div>
    <ul>{shown.map((c) => { const In = <><i className={`q-${c.id}`} /><span><strong>{c.name}</strong><small>{c.text}</small></span><b>{pct(c.count / all)}<small>{num(c.count)}</small></b></>; return <li key={c.id}>{onPick ? <button type="button" aria-pressed={pick === c.id} onClick={() => onPick(c.id)}>{In}</button> : <div>{In}</div>}</li> })}</ul></div>
}

/** Truth in rows, prediction in columns. */
export function Confusion({ r, pick, onPick }: { r: Result; pick?: [number, number] | null; onPick?: (t: number, g: number) => void }) {
  const k = r.classes.length, of = (a: number, b: number) => r.confusion[a * k + b]
  return <div className="table-box"><table className="confusion"><thead><tr><th scope="col"><small>Truth</small></th>{r.classes.map((c) => <th key={c} scope="col"><small>says</small>{c}</th>)}</tr></thead><tbody>{r.classes.map((c, a) => { const n = r.classes.reduce((s, _, b) => s + of(a, b), 0) || 1; return <tr key={c}><th scope="row">{c}</th>{r.classes.map((_, b) => { const v = of(a, b), In = <>{num(v)}<small>{pct(v / n)}</small></>; return <td key={b} className={a === b ? 'own' : ''} style={{ ['--h' as string]: v / n }}>{a !== b && v > 0 && onPick ? <button type="button" aria-pressed={pick?.[0] === a && pick[1] === b} aria-label={`Truth ${c}, prediction ${r.classes[b]}: ${v}`} onClick={() => onPick(a, b)}>{In}</button> : <span>{In}</span>}</td> })}</tr> })}</tbody></table></div>
}

/** Two bars, before and after. */
export function Pair({ before, after, guess, low, high }: { before: number; after: number; guess?: number; low?: number; high?: number }) {
  return <div className="pair"><div><span>Before</span><div><i className="c-old" style={{ width: pct(before, 2) }} />{guess !== undefined && <s style={{ left: pct(guess, 2) }} title={`Guessing: ${pct(guess)}`} />}</div><b>{pct(before, 1)}</b></div><div><span>After</span><div><i className="c-new" style={{ width: pct(after, 2) }} />{guess !== undefined && <s style={{ left: pct(guess, 2) }} />}{low !== undefined && <u style={{ left: pct(Math.max(0, before + low), 2), width: pct(high! - low, 2) }} />}</div><b>{pct(after, 1)}</b></div></div>
}
export const Bar = ({ v, most = 1, c = 'old' }: { v: number; most?: number; c?: string }) => <span className="bar"><i className={`c-${c}`} style={{ width: `${Math.min(100, (v / most) * 100)}%` }} /></span>
