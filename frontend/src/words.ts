import { clearly, gap, list, nice, num, pct, plural, type Bug, type Fix, type Result, type Wall } from './api'

const up = (s: string) => s[0].toUpperCase() + s.slice(1)
/** One headline for the whole hunt. It follows from the sealed rows, not from hopes. */
export function headline(r: Result): string {
  const s = r.sealed, c = clearly(s.gain)
  if (s.same) return 'No fix helps. The limit is in the data'
  return c > 0 ? `${num(s.gain.value * 100, 1)} more of 100 are right now` : c < 0 ? 'The fixes did not hold on the sealed rows' : 'The fixes bring little that can be proven'
}
export const before = (r: Result) => `${pct(r.sealed.before, 1)} before, ${pct(r.sealed.after, 1)} after, on ${num(r.sealed.rows)} rows that stayed sealed until the end.`

export const WALL: Record<Wall['kind'], [string, string]> = {
  code: ['A hidden code blocks the model', 'A number such as 999 stands for a missing value. The model takes it for a real measurement.'],
  model: ['The kind of model is the limit', 'Another kind of model is clearly better on the same rows. So the columns hold more than this model can use.'],
  rows: ['More rows would help', 'The last doubling of the rows still made the model better. Collecting more is likely to pay.'],
  columns: ['The columns are the limit', 'More rows, other models and larger models all end at about the same place. Only new information can help.'],
}
export function wallText(r: Result): string {
  const w = r.wall, best = [...w.kinds].sort((a, b) => b.score - a.score)[0]
  if (w.kind === 'code') return `${list(Object.entries(r.codes).map(([c, v]) => `${v} in “${nice(c)}”`))} is read as a number. Without it, the same model is right ${num(Math.max(...r.fixes.filter((f) => f.id === 'codes' || f.id === 'missing').map((f) => f.gain.value)) * 100, 1)} points more often.`
  if (w.kind === 'model') return `Best on the same rows: ${best.name.toLowerCase()}, with ${pct(best.score, 1)}. Your model: ${pct(r.score, 1)}.`
  if (w.kind === 'rows') return `The last doubling of the rows brought ${gap(w.double.value)} points.`
  return `${pct(w.shared)} of your model’s mistakes are also made by two other kinds of model.`
}

/** What a bug means, in one or two sentences. */
export function bugText(b: Bug, r: Result): string {
  const n = b.numbers
  switch (b.kind) {
    case 'segment': return `${pct(n.error!)} of these rows are wrong, ${pct(n.rest!)} of all others. ${b.blind ? `The model expects only ${pct(n.expected!)}, so it does not know that it is weak here.` : 'The model knows that these rows are hard: it is less sure here.'}`
    case 'label': return `${plural(n.rows, 'row')} where two strong models, which had not seen the row, are sure of another answer.${b.where ? ` They are most frequent where ${b.where.text}.` : ''} A person should check them.`
    case 'twin': return `${plural(n.rows, 'row')} have a twin with the same inputs and a different answer. No model can get both right.`
    case 'code': return `${list(b.codes!.map((c) => `${c.value} appears ${num(c.rows)} times in “${nice(c.column)}”`))}, and does not fit to the other values. It probably means “missing”. Read as a number, it can spoil the whole model, not only these rows.`
    case 'gap': return `${pct(n.share)} of the rows have an empty cell, most often in “${nice(b.gaps![0].column)}”. ${n.error! > n.rest! + 0.02 ? `There, ${pct(n.error!)} are wrong, elsewhere ${pct(n.rest!)}.` : 'The model is not worse there.'}`
    case 'class': return `The model misses ${pct(n.error!)} of these rows. Most often it says “${b.instead}” instead. ${r.counts[b.class!] < (0.5 * r.rows) / r.classes.length ? 'This outcome is rare, so the model has seen few examples.' : ''}`
    case 'odd': return `The 3% of the rows that are least like any other. ${pct(n.error!)} of them are wrong, ${pct(n.rest!)} of the others.`
    case 'close': return `For ${pct(n.share)} of the rows, two answers are almost equally likely. ${pct(n.error!)} of them are wrong. The columns do not tell the answers apart.`
    case 'model': return `On the same rows, ${b.better!.toLowerCase()} can do clearly better.`
  }
}
export function fixState(b: Bug, r: Result): [string, 'good' | 'bad' | 'calm'] {
  const g = r.sealed.groups[b.id], f = r.fixes.find((x) => x.id === b.best_fix)
  if (b.kind === 'twin') return ['Cannot be fixed by a model', 'calm']
  if (b.kind === 'code' && (r.recipe.codes || r.recipe.missing)) return ['Fixed in the repaired model', 'good']
  if (b.kind === 'code' || b.kind === 'gap') { if (f?.helps !== 'yes' && !(g && g.before - g.after > 0.05)) return ['No harm found here', 'calm'] }
  if (b.kind === 'model') return r.recipe.family !== r.family || r.sealed.gain.low > 0 ? ['Repaired', 'good'] : ['Not repaired', 'bad']
  if (g && g.before - g.after > 0.05) return [`${pct(g.before)} wrong before, ${pct(g.after)} now`, 'good']
  if (g && g.after - g.before > 0.05) return [`Worse: ${pct(g.before)} wrong before, ${pct(g.after)} now`, 'bad']
  if (f?.helps === 'yes') return ['A fix exists', 'calm']
  return ['Still there', 'bad']
}
export const fixWord = (f: Fix) => (f.helps === 'yes' ? 'Helps' : f.helps === 'no' ? 'Makes it worse' : 'Could be luck')

/** What to do next, taken from what is left after the fixes. */
export function advice(r: Result): string[] {
  const out: string[] = [], lab = r.bugs.find((b) => b.kind === 'label'), blind = r.left.filter((q) => q.blind), rows = r.sealed.keep.find((k) => k.share === 0.8)!
  for (const q of blind.slice(0, 2)) out.push(`${up(q.title)}: still ${pct(q.numbers.error)} wrong, and the model does not know it. Look at these rows, their answers, and what is missing there.`)
  if (lab) out.push(`Check the ${plural(lab.numbers.rows, 'suspicious answer')}. Some of them may be noted wrong.`)
  if (r.wall.kind === 'rows') out.push('Collect more rows. The model still learns from them.')
  if (r.wall.kind === 'columns') out.push('Look for a new column. More of the same will not help much.')
  out.push(`Let a person decide the 20% of cases in which the model is least sure. On the rest it is right in ${pct(rows.right, 1)}.`)
  return out
}
