import { Link } from 'react-router-dom'
import { CAUSES, type Cause } from '../api'
import { Card } from '../parts/ui'

const TEXT: Record<Cause, string> = { label: 'Two strong models that had not seen the row are sure of another answer.', twin: 'Exactly the same inputs appear with different answers.', code: 'A cell is empty or holds a code such as 999, and rows like this are wrong more often.', class: 'The true outcome is rare and the model chose a more common one.', odd: 'The row is among the 3% that are least like any other.', close: 'The two best answers are less than 20 points apart.', segment: 'The row belongs to a group with clearly more mistakes than the rest.', other: 'None of these. The model was sure and wrong.' }
const WORDS: [string, string][] = [['Work rows', 'Seven of ten rows. Here mistakes are studied and fixes are chosen. Every one is predicted by a model that has not learned from it.'], ['Sealed rows', 'Three of ten rows. They are opened at the end, for the final proof. The app never shows them.'], ['Weak spot', 'A simple rule, such as “region is island”, under which the model is wrong much more often. Hundreds of rules are tried, so only very clear ones are reported.'], ['Does not know it', 'The model is sure of its answers in a weak spot, although many are wrong. Here something is missing or wrong in the data.'], ['95% range', 'Where the gain could be with other rows. If it contains 0, the gain could be luck.'], ['Guessing', 'Always giving the most common answer.']]
export default function Guide() {
  return (
    <>
      <div className="two"><Card title="The way of a hunt"><ol className="steps"><li><Link to="/new">Open a table</Link> or an example, and choose the model that is stuck.</li><li>Read why it is stuck: a hidden code, the kind of model, too few rows, or missing information.</li><li>Go through the bugs. Set each one to fixed or accepted, and write down what you know.</li><li>Check the suspicious answers. Your corrections can be used in the next hunt.</li><li>Look at the fixes, or build your own. Use the repaired model for new rows.</li></ol></Card>
        <Card title="Why are rows sealed?"><p>If you look at all mistakes, change the model, and then test it on the same rows, the result is too good. You have repaired what you saw.</p><p>So the app puts three of ten rows away first. Nobody looks at them. At the end, the old and the repaired model answer them once. Only this number counts.</p></Card></div>
      <Card title="Causes of a mistake" text="Every mistake gets the first cause that fits, in this order."><dl className="words">{(Object.keys(CAUSES) as Cause[]).map((c) => <div key={c}><dt><i className={`q-${c}`} />{CAUSES[c]}</dt><dd>{TEXT[c]}</dd></div>)}</dl></Card>
      <Card title="Words"><dl className="words">{WORDS.map(([a, b]) => <div key={a}><dt>{a}</dt><dd>{b}</dd></div>)}</dl></Card>
      <Card title="Be careful"><ul className="ticks"><li>A suspicious answer is a question, not a proof. In the example Parcels, where the wrong answers are known, most suspicious rows were in fact right.</li><li>A fix that removes hard rows from the test would always look good. Here they stay in every test.</li><li>Sometimes the honest result is: no fix helps. Then look for new columns, not for new models.</li></ul></Card>
    </>
  )
}
