import { useCallback, useEffect, useState, type FormEvent } from "react";
import Quiz from "../components/Quiz";
import { ApiError, get, post } from "../lib/api";
/* eslint-disable @typescript-eslint/no-explicit-any */
export default function QuizPage() {
  const [topic, setTopic] = useState(""); const [kind, setKind] = useState("mcq"); const [count, setCount] = useState(5); const [difficulty, setDifficulty] = useState("medium");
  const [quiz, setQuiz] = useState<any>(null); const [busy, setBusy] = useState(false); const [err, setErr] = useState(""); const [weak, setWeak] = useState<any>(null); const [attempts, setAttempts] = useState<any[]>([]);
  const refresh = useCallback(async () => { try { setWeak((await get("/study/weak-topics")).data); setAttempts((await get("/quizzes/attempts?limit=5")).data.attempts); } catch { /* shown empty */ } }, []);
  useEffect(() => { refresh(); }, [refresh]);
  async function make(e: FormEvent) {
    e.preventDefault(); setErr(""); setQuiz(null); setBusy(true);
    try { setQuiz((await post("/quizzes", { topic: topic.trim(), kind, count, difficulty })).data); } catch (x) { setErr(x instanceof ApiError ? x.message : "Could not create the quiz."); } finally { setBusy(false); }
  }
  return (
    <div className="mx-auto max-w-3xl px-4 py-6 space-y-4">
      <h1 className="text-2xl font-extrabold">Quiz generator</h1>
      <form onSubmit={make} className="card p-4 grid gap-3 sm:grid-cols-2">
        <input className="input sm:col-span-2" required maxLength={300} placeholder="Topic, e.g. Quadratic equations" value={topic} onChange={e => setTopic(e.target.value)} />
        <select className="input" aria-label="Type" value={kind} onChange={e => setKind(e.target.value)}><option value="mcq">Multiple choice</option><option value="mixed">Mixed</option><option value="short">Short answer</option><option value="long">Long answer</option></select>
        <select className="input" aria-label="Difficulty" value={difficulty} onChange={e => setDifficulty(e.target.value)}><option>easy</option><option>medium</option><option>hard</option></select>
        <label className="text-sm">Questions: {count}<input type="range" min={1} max={15} value={count} onChange={e => setCount(Number(e.target.value))} className="w-full" /></label>
        <button className="btn-primary" disabled={busy || !topic.trim()}>{busy ? "Creating…" : "Create quiz"}</button>
        <p className="text-xs text-slate-500 sm:col-span-2">To quiz yourself on a document, open Documents and choose "Quiz (MCQ)". Multiple-choice answers are scored by the server. Short and long answers are marked by you.</p>
      </form>
      {err && <p role="alert" className="text-sm text-red-600">{err}</p>}
      {quiz && <>{quiz.dropped_invalid_questions > 0 && <p className="text-xs text-amber-600">{quiz.dropped_invalid_questions} unusable AI question(s) were dropped.</p>}<Quiz quiz={quiz} onDone={refresh} /></>}
      {weak && <div className="card p-4 text-sm"><h2 className="font-bold mb-2">Your topics</h2>{weak.topics.length === 0 ? <p className="text-slate-500">Take a quiz to see your strengths and weak spots.</p> :
        weak.topics.map((t: any) => <p key={t.topic}>{t.percent < 60 ? "⚠️" : "✅"} {t.topic}: {t.percent}% ({t.questions} questions)</p>)}<p className="text-xs text-slate-500 mt-1">{weak.basis}</p></div>}
      {attempts.length > 0 && <div className="card p-4 text-sm"><h2 className="font-bold mb-2">Recent results</h2>{attempts.map(a => <p key={a.id}>{new Date(a.created_at).toLocaleString()}: {a.score}/{a.max_score}</p>)}</div>}
    </div>);
}
