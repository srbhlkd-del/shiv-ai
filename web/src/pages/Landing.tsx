import { Link } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { motion } from "framer-motion";
const features: [string, string, string, string][] = [
  ["🎓", "AI Teacher", "Explains like a patient teacher: concept, example, why, summary.", "/app/chat/teacher"],
  ["➗", "Math Solver", "Every step checked with SymPy: calculus, equations, Laplace, ODEs, numerical methods.", "/app/chat/math"],
  ["🔍", "Explain My Steps", "Paste a solution with skipped steps. We verify and explain each line.", "/app/chat/explain"],
  ["📄", "Document AI", "Upload PDF, Word, PowerPoint, Excel, CSV or images. Ask questions with page references.", "/app/documents"],
  ["💻", "Coding Assistant", "Explain, debug, refactor, document and test code. Code is never run.", "/app/chat/coding"],
  ["📝", "Quizzes and study plans", "Generate quizzes, get scored, find weak topics, plan revision.", "/app/quiz"],
  ["🎙️", "Voice Assistant", "Speak your question and hear the answer, with 8 voice personalities.", "/app/voice"],
  ["🌍", "Many languages", "Ask in Hindi, Marathi, Japanese and more. Translate with math kept intact.", "/app/translate"],
  ["✍️", "Writing and research", "Grammar, rewriting, emails, reports and honest research outlines.", "/app/chat/writing"],
];
export default function Landing() {
  const { user } = useAuth();
  return (
    <div>
      <section className="mx-auto max-w-6xl px-4 pt-16 pb-12 text-center">
        <motion.h1 initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.5 }}
          className="text-4xl sm:text-6xl font-extrabold leading-tight">
          Don't Just Get Answers.<br />
          <span className="bg-gradient-to-r from-brand to-violet bg-clip-text text-transparent">Understand Everything.</span>
        </motion.h1>
        <p className="mt-5 text-lg text-slate-600 dark:text-slate-300 max-w-2xl mx-auto">
          SHIV AI is a friendly AI teacher for children, students and professionals. It explains with simple examples and step-by-step reasoning.
        </p>
        <div className="mt-8 flex justify-center gap-3">
          <Link to="/register" className="btn-primary">Start learning free</Link>
          <Link to="/pricing" className="btn-ghost">See pricing</Link>
        </div>
      </section>
      <section className="mx-auto max-w-6xl px-4 pb-16 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {features.map(([icon, t, d, to], i) => (
          <motion.div key={t} initial={{ opacity: 0, y: 12 }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true }} transition={{ delay: i * 0.04 }}>
            <Link to={user ? to : "/register"} className="card p-5 block h-full hover:border-brand transition">
              <div className="text-2xl">{icon}</div>
              <h3 className="mt-2 font-bold">{t}</h3>
              <p className="text-sm text-slate-600 dark:text-slate-300 mt-1">{d}</p>
            </Link>
          </motion.div>
        ))}
      </section>
    </div>
  );
}
