import { useEffect, useState } from 'react'
import { ArrowRight } from 'lucide-react'
import { Link, useNavigate } from 'react-router-dom'
import { api, clearly, gap, low, num, pct, plural, type Project, type Sample } from '../api'
import { useSession } from '../session'
import { Pair } from '../parts/charts'
import { Card } from '../parts/ui'
import { WALL } from '../words'

export function ProjectCard({ p }: { p: Project }) {
  const s = p.summary
  return <Link to={`/projects/${p.id}`} className="tile project"><header><h3>{p.name}</h3><small>predicts {p.target}</small></header>{s && p.status === 'done' ? <><Pair before={s.before} after={s.after} guess={s.guess} /><dl><div><dt>Open bugs</dt><dd>{Math.max(0, s.bugs - p.closed)}</dd></div><div><dt>Gain</dt><dd className={clearly(s.gain) > 0 ? 'good-text' : ''}>{gap(s.gain.value)}</dd></div><div><dt>Limit</dt><dd>{WALL[s.wall][0]}</dd></div></dl></> : p.status === 'running' ? <div className="stack tiny"><progress max={100} value={p.progress} aria-label="Progress" /><p className="muted">{p.step}</p></div> : <p className="muted">{p.step}</p>}</Link>
}

export default function Home() {
  const { projects } = useSession(), go = useNavigate(), [samples, setSamples] = useState<Sample[]>([]), done = projects.filter((p) => p.summary), fixed = done.filter((p) => clearly(p.summary!.gain) > 0)
  useEffect(() => { api.samples().then(setSamples, () => undefined) }, [])
  return (
    <>
      {!projects.length ? <section className="hello"><div><h2>Your model stopped getting better. Find out why.</h2><p>BugHunter collects every mistake on rows that the model has not seen, finds what they have in common, tries repairs, and proves the result on rows that stayed sealed until the end.</p><Link to="/new" className="btn main big">Use your own table<ArrowRight size={18} /></Link></div><ol><li><b>1</b>Find the mistakes</li><li><b>2</b>Name their causes</li><li><b>3</b>Try the fixes</li><li><b>4</b>Prove them</li></ol></section>
        : <><div className="toolbar"><div><p className="huge">{done.length ? `${num(done.reduce((n, p) => n + Math.max(0, p.summary!.bugs - p.closed), 0))} open bugs in ${plural(done.length, 'model')}` : 'The first hunt is on'}</p><p className="muted">{done.length ? `${fixed.length ? `${num(fixed.length)} of them became clearly better` : 'None became clearly better yet'}, measured on sealed rows.` : 'It takes a minute or two. You can leave this page.'}</p></div><Link to="/projects" className="more">All projects</Link></div><div className="cards">{projects.slice(0, 6).map((p) => <ProjectCard key={p.id} p={p} />)}</div></>}
      <Card title={projects.length ? 'Start another example' : 'Or start with an example'} className="flush"><ul className="samples">{samples.map((s) => <li key={s.id}><button type="button" onClick={() => go(`/new?sample=${s.id}`)}><span><strong>{s.title}</strong><small>{s.source}</small></span><span>{s.about} {s.text}</span><em>{num(s.rows)} rows</em><b aria-label={`Open ${low(s.title)}`}><ArrowRight size={18} /></b></button></li>)}</ul></Card>
      {done.length > 0 && <p className="muted small-text">The mark in each bar shows how often plain guessing is right, for example {pct(done[0].summary!.guess)} for {done[0].name}.</p>}
    </>
  )
}
