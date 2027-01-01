import { useState } from 'react'
import { FolderKanban, Pencil, Search, Trash2 } from 'lucide-react'
import { Link, useNavigate } from 'react-router-dom'
import { ago, api, clearly, gap, num, pct, type Project } from '../api'
import { useSession } from '../session'
import { Card, Dialog, Empty } from '../parts/ui'
import { WALL } from '../words'

export default function Projects() {
  const { projects, refresh, toast } = useSession(), go = useNavigate(), [q, setQ] = useState(''), [name, setName] = useState<Project | null>(null), [text, setText] = useState(''), [gone, setGone] = useState<Project | null>(null)
  const found = projects.filter((s) => `${s.name} ${s.file} ${s.target}`.toLowerCase().includes(q.toLowerCase())), run = async (work: () => Promise<unknown>, ok: string) => { try { await work(); toast(ok); refresh() } catch (e) { toast((e as Error).message, true) } }
  if (!projects.length) return <Card><Empty icon={<FolderKanban size={28} />} title="No projects yet" text="A project holds one table, one model, and all its bugs."><Link to="/new" className="btn main">New project</Link></Empty></Card>
  return (
    <>
      <div className="toolbar"><label className="find-in"><Search size={18} /><input value={q} placeholder="Find a project" aria-label="Find a project" onChange={(e) => setQ(e.target.value)} /></label></div>
      <Card className="flush"><div className="table-box"><table className="list"><thead><tr><th scope="col">Project</th><th scope="col" className="r">Rows</th><th scope="col" className="r">Before</th><th scope="col" className="r">After</th><th scope="col" className="r">Gain</th><th scope="col" className="r">Open bugs</th><th scope="col">Limit</th><th scope="col">Created</th><th /></tr></thead>
        <tbody>{found.map((p) => { const s = p.status === 'done' ? p.summary : null; return <tr key={p.id} className="go" onClick={() => go(`/projects/${p.id}`)}><th scope="row"><Link to={`/projects/${p.id}`} onClick={(e) => e.stopPropagation()}>{p.name}</Link><small>predicts {p.target}</small></th>{s ? <><td className="r">{num(s.rows)}</td><td className="r">{pct(s.before, 1)}</td><td className="r strong">{pct(s.after, 1)}</td><td className={`r ${clearly(s.gain) > 0 ? 'good-text strong' : ''}`}>{gap(s.gain.value)}</td><td className="r">{Math.max(0, s.bugs - p.closed)}</td><td>{WALL[s.wall][0]}</td></> : <td colSpan={6}>{p.status === 'running' ? `${p.progress}%, ${p.step.toLowerCase()}` : p.step}</td>}<td className="nowrap">{ago(p.created)}</td>
          <td className="r nowrap" onClick={(e) => e.stopPropagation()}><button type="button" className="icon" aria-label={`Rename ${p.name}`} onClick={() => { setName(p); setText(p.name) }}><Pencil size={17} /></button><button type="button" className="icon" aria-label={`Delete ${p.name}`} onClick={() => setGone(p)}><Trash2 size={17} /></button></td></tr> })}{!found.length && <tr><td colSpan={9}>Nothing matches “{q}”.</td></tr>}</tbody></table></div><p className="foot">Before and after are measured on sealed rows. A green gain is clear, others could be luck.</p></Card>
      {name && <Dialog title="Rename project" onClose={() => setName(null)}><form onSubmit={(e) => { e.preventDefault(); run(() => api.rename(name.id, text), 'Renamed.'); setName(null) }}><label className="field"><span>Name</span><input value={text} required maxLength={120} onChange={(e) => setText(e.target.value)} /></label><div><button className="btn main">Save name</button></div></form></Dialog>}
      {gone && <Dialog title={`Delete ${gone.name}?`} onClose={() => setGone(null)}><p>Its bugs, notes, corrections and models are deleted. This cannot be undone.</p><div className="row"><button type="button" className="btn danger" onClick={() => { run(() => api.drop(gone.id), 'Deleted.'); setGone(null) }}>Delete project</button><button type="button" className="btn" onClick={() => setGone(null)}>Keep it</button></div></Dialog>}
    </>
  )
}
