export const MODES = [
  ["child", "Small Child"], ["beginner", "Beginner"], ["student", "Student"],
  ["advanced", "Advanced"], ["professional", "Professional"], ["exam", "Exam Preparation"],
] as const;
export const STYLES = [
  ["lovingly", "Explain Lovingly"], ["teacher", "Like My Teacher"], ["slowly", "Slowly"],
  ["friend", "Like a Friend"], ["parent", "Like a Parent"], ["professional", "Professionally"],
  ["excited", "With Excitement"], ["patient", "Patiently"],
] as const;
import { LANGUAGE_NAMES } from "./languages";
// Listed does not mean tested. Voice/AI quality per language must be verified before launch.
export const LANGUAGES: string[] = LANGUAGE_NAMES;
export type Section = "teacher" | "math" | "explain" | "coding" | "study" | "writing" | "research";
export interface SectionDef { id: Section; label: string; hint: string; endpoint: string; tasks?: [string, string][] }
export const SECTIONS: SectionDef[] = [
  { id: "teacher", label: "AI Teacher", hint: "Ask anything. Get a teacher-style explanation.", endpoint: "/teacher" },
  { id: "math", label: "Math Solver", hint: "Type a problem, e.g. Solve x² − 5x + 6 = 0. Optionally turn on exact SymPy computation below.", endpoint: "/math" },
  { id: "explain", label: "Explain My Steps", hint: "Paste your solution, one step per line (2 to 20 lines).", endpoint: "/explain-steps" },
  { id: "coding", label: "Coding", hint: "Describe what you need. Paste code if relevant. SHIV AI does not run code.", endpoint: "/tools/coding",
    tasks: [["explain", "Explain code"], ["debug", "Find bugs"], ["fix", "Fix code"], ["generate", "Write code"], ["refactor", "Refactor"], ["document", "Add documentation"], ["tests", "Write unit tests"], ["complexity", "Explain complexity"], ["algorithm", "Explain algorithm"], ["tutorial", "Tutorial"]] },
  { id: "study", label: "Study", hint: "Tell me the subject, your level and your goal or exam date.", endpoint: "/tools/study",
    tasks: [["study_plan", "Study plan"], ["learning_path", "Learning path"], ["revision_schedule", "Revision schedule"], ["notes", "Study notes"], ["exam_prep", "Exam preparation"], ["practice_questions", "Practice questions"], ["weak_topics", "Weak topics (uses your quiz results)"]] },
  { id: "writing", label: "Writing", hint: "Paste your text or describe what to write.", endpoint: "/tools/writing",
    tasks: [["essay", "Write an essay"], ["grammar", "Fix grammar"], ["summarize", "Summarize"], ["rewrite", "Rewrite"], ["email", "Draft an email"], ["report", "Write a report"], ["explain_paragraph", "Explain a paragraph"], ["simplify", "Simplify text"]] },
  { id: "research", label: "Research", hint: "Ask about a topic. No internet or fake sources: answers are labelled unverified unless based on your documents.", endpoint: "/tools/research",
    tasks: [["summary", "Topic summary"], ["compare", "Compare concepts"], ["outline", "Research outline"]] },
];
