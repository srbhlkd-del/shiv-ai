import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";

const auth = vi.hoisted(() => ({ value: { user: null as unknown, loading: false, signIn: vi.fn(), signUp: vi.fn(), signInGoogle: vi.fn(), signOut: vi.fn() } }));
vi.mock("../context/AuthContext", () => ({ useAuth: () => auth.value }));
vi.mock("../context/ThemeContext", () => ({ useTheme: () => ({ theme: "light", toggle: () => {} }) }));
const api = vi.hoisted(() => ({ post: vi.fn() }));
vi.mock("../lib/api", () => ({ post: api.post }));
vi.mock("../lib/supabase", () => ({ supabase: {}, supabaseConfigured: true }));

import ProtectedRoute from "../components/ProtectedRoute";
import Login from "../pages/Login";
import Register from "../pages/Register";
import Navbar from "../components/Navbar";
import Quiz from "../components/Quiz";
import Landing from "../pages/Landing";
import { I18nProvider } from "../lib/i18n";

const at = (path: string, ui: React.ReactNode) => render(<I18nProvider><MemoryRouter initialEntries={[path]}>{ui}</MemoryRouter></I18nProvider>);

describe("routing and auth screens", () => {
  it("redirects anonymous users from protected pages to login", () => {
    auth.value.user = null;
    at("/app", <Routes><Route element={<ProtectedRoute />}><Route path="/app" element={<p>secret</p>} /></Route><Route path="/login" element={<p>login page</p>} /></Routes>);
    expect(screen.getByText("login page")).toBeTruthy(); expect(screen.queryByText("secret")).toBeNull();
  });
  it("lets logged-in users through", () => {
    auth.value.user = { id: "u" };
    at("/app", <Routes><Route element={<ProtectedRoute />}><Route path="/app" element={<p>secret</p>} /></Route></Routes>); expect(screen.getByText("secret")).toBeTruthy();
  });
  it("shows a login error and does not navigate", async () => {
    auth.value.user = null; auth.value.signIn.mockRejectedValueOnce(new Error("Invalid login credentials"));
    at("/login", <Login />);
    fireEvent.change(screen.getByPlaceholderText("Email"), { target: { value: "a@b.co" } }); fireEvent.change(screen.getByPlaceholderText("Password"), { target: { value: "wrongpass" } });
    fireEvent.click(screen.getByRole("button", { name: "Log in" }));
    await waitFor(() => expect(screen.getByRole("alert").textContent).toContain("Invalid login credentials"));
  });
  it("registration enforces password length and terms", async () => {
    auth.value.user = null; at("/register", <Register />);
    fireEvent.change(screen.getByPlaceholderText("Full name"), { target: { value: "A" } }); fireEvent.change(screen.getByPlaceholderText("Email"), { target: { value: "a@b.co" } });
    fireEvent.change(screen.getByPlaceholderText(/Password/), { target: { value: "12345678" } });
    fireEvent.submit(screen.getByRole("button", { name: "Sign up" }).closest("form")!);
    await waitFor(() => expect(screen.getByRole("alert").textContent).toMatch(/Terms/)); expect(auth.value.signUp).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("checkbox")); auth.value.signUp.mockResolvedValueOnce({ needsVerification: true });
    fireEvent.submit(screen.getByRole("button", { name: "Sign up" }).closest("form")!);
    await waitFor(() => expect(screen.getByText(/verification link/)).toBeTruthy());
  });
  it("navbar changes with login state and interface language", () => {
    auth.value.user = null; const { unmount } = at("/", <Navbar />); expect(screen.getByText("Sign up free")).toBeTruthy(); expect(screen.queryByText("Documents")).toBeNull(); unmount();
    auth.value.user = { id: "u" }; at("/", <Navbar />); expect(screen.getByText("Documents")).toBeTruthy(); expect(screen.getByText("Log out")).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Interface language"), { target: { value: "hi" } }); expect(screen.getByText("लॉग आउट")).toBeTruthy();
  });
  it("every landing card is a link", () => {
    auth.value.user = { id: "u" }; at("/", <Landing />); const cards = screen.getAllByRole("link").filter(a => a.querySelector("h3"));
    expect(cards.length).toBeGreaterThanOrEqual(9); expect(cards.every(a => a.getAttribute("href")?.startsWith("/app"))).toBe(true);
    expect(cards.find(a => a.textContent?.includes("Document AI"))?.getAttribute("href")).toBe("/app/documents");
  });
});

describe("quiz component", () => {
  const quiz = { id: "q", title: "T", questions: [{ id: "q1", type: "mcq", topic: "A", difficulty: "easy", question: "2+2?", options: ["3", "4"] }] };
  it("submits answers to the server and shows the server score", async () => {
    api.post.mockResolvedValueOnce({ data: { score: 1, max_score: 1, percent: 100, by_topic: [{ topic: "A", percent: 100 }], weak_topics: [], note: "n", results: [{ id: "q1", type: "mcq", correct: true, question: "2+2?", options: ["3", "4"], correct_answer: 1, explanation: "four" }] } });
    render(<Quiz quiz={quiz} />); fireEvent.click(screen.getByLabelText("4")); fireEvent.click(screen.getByRole("button", { name: "Submit quiz" }));
    await waitFor(() => expect(screen.getByText(/Score: 1 \/ 1/)).toBeTruthy());
    expect(api.post).toHaveBeenCalledWith("/quizzes/q/submit", { answers: { q1: 1 }, self_marks: {} });
  });
  it("shows an error if scoring fails", async () => {
    api.post.mockRejectedValueOnce(new Error("Server down")); render(<Quiz quiz={quiz} />); fireEvent.click(screen.getByRole("button", { name: "Submit quiz" }));
    await waitFor(() => expect(screen.getByRole("alert").textContent).toContain("Server down"));
  });
});
