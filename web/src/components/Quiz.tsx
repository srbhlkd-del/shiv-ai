import { useState } from "react";
import { post } from "../lib/api";
/* eslint-disable @typescript-eslint/no-explicit-any */
export default function Quiz({ quiz, onDone }: { quiz: any; onDone?: () => void }) {
  const [ans, setAns] = useState<Record<string, number | string>>({}); const [marks, setMarks] = useState<Record<string, number>>({});
  const [res, setRes] = useState<any>(null); const [busy, setBusy] = useState(false); const [err, setErr] = useState("");
  async function submit() {
    setBusy(true); setErr("");
    try { setRes((await post(`/quizzes/${quiz.id}/submit`, { answers: ans, self_marks: marks })).data); onDone?.(); }
    catch (x) { setErr(x instanceof Error ? x.message : "Could not submit"); } finally { setBusy(false); }
  }
  if (res) return (
    <div className="space-y-3">
      <div className="card p-4"><b className="text-lg">Score: {res.score} / {res.max_score} ({res.percent}%)</b>
        {res.by_topic.map((t: any) => <p key={t.topic} className="text-sm">{t.topic}: {t.percent}%</p>)}
        {res.weak_topics.length > 0 && <p className="text-sm text-amber-600 mt-1">Needs practice: {res.weak_topics.join(", ")}</p>}
        <p className="text-xs text-slate-500 mt-1">{res.note}</p></div>
      {res.results.map((r: any, i: number) => (
        <div key={r.id} className="card p-4 text-sm" dir="auto">
          <p className="font-semibold">{i + 1}. {r.question} {r.correct === true ? "✅" : r.correct === false ? "❌" : ""}</p>
          {r.type === "mcq" ? <p>Correct answer: <b>{r.options[r.correct_answer]}</b></p> : <p>Model answer: <b>{r.model_answer}</b></p>}
          {r.explanation && <p className="text-slate-600 dark:text-slate-300">{r.explanation}</p>}
        </div>))}
    </div>);
  return (
    <div className="space-y-3">
      <h2 className="font-bold text-lg">{quiz.title}</h2>
      {quiz.questions.map((q: any, i: number) => (
        <div key={q.id} className="card p-4 text-sm space-y-2" dir="auto">
          <p className="font-semibold">{i + 1}. {q.question} <span className="text-xs text-slate-500">({q.topic}, {q.difficulty})</span></p>
          {q.type === "mcq" ? q.options.map((o: string, k: number) => (
            <label key={k} className="flex gap-2 items-center"><input type="radio" name={q.id} checked={ans[q.id] === k} onChange={() => setAns({ ...ans, [q.id]: k })} />{o}</label>))
            : <>
              <textarea className="input" rows={3} placeholder="Your answer" value={String(ans[q.id] ?? "")} onChange={e => setAns({ ...ans, [q.id]: e.target.value })} />
              <label className="text-xs">Mark yourself after seeing the model answer (0 = wrong, 1 = right): <input type="number" min={0} max={1} step={0.25} className="input !w-20 inline" value={marks[q.id] ?? ""} onChange={e => setMarks({ ...marks, [q.id]: Number(e.target.value) })} /></label></>}
        </div>))}
      {err && <p role="alert" className="text-sm text-red-600">{err}</p>}
      <button className="btn-primary" disabled={busy} onClick={submit}>{busy ? "Scoring…" : "Submit quiz"}</button>
    </div>);
}
