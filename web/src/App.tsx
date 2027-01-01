import { BrowserRouter, Route, Routes } from "react-router-dom";
import { AuthProvider } from "./context/AuthContext";
import { ThemeProvider } from "./context/ThemeContext";
import Layout from "./components/Layout";
import ProtectedRoute from "./components/ProtectedRoute";
import { supabaseConfigured } from "./lib/supabase";
import Landing from "./pages/Landing";
import Pricing from "./pages/Pricing";
import Login from "./pages/Login";
import Register from "./pages/Register";
import ForgotPassword from "./pages/ForgotPassword";
import ResetPassword from "./pages/ResetPassword";
import Dashboard from "./pages/Dashboard";
import Chat from "./pages/Chat";
import Profile from "./pages/Profile";
import Voice from "./pages/Voice";
import Translate from "./pages/Translate";
import Documents from "./pages/Documents";
import QuizPage from "./pages/QuizPage";
import Saved from "./pages/Saved";
import Support from "./pages/Support";
import AdminLayout from "./components/admin/AdminLayout";
import AdminLogin from "./pages/admin/AdminLogin";
import Overview from "./pages/admin/Overview";
import Users from "./pages/admin/Users";
import AdminSupport from "./pages/admin/Support";
import AdminFeedback from "./pages/admin/Feedback";
import Announcements from "./pages/admin/Announcements";
import AiVoice from "./pages/admin/AiVoice";
import Languages from "./pages/admin/Languages";
import AdminSettings from "./pages/admin/Settings";
import Audit from "./pages/admin/Audit";
import Subscriptions from "./pages/admin/Subscriptions";
import BillingPlans from "./pages/admin/BillingPlans";
import Billing from "./pages/Billing";
import { I18nProvider } from "./lib/i18n";
import { Help, NotFound, Privacy, Terms } from "./pages/Static";

function SetupNeeded() {
  return <div className="mx-auto max-w-xl p-10"><h1 className="text-2xl font-bold">Setup needed</h1>
    <p className="mt-3">Copy <code>web/.env.example</code> to <code>web/.env</code>, fill <code>VITE_SUPABASE_URL</code> and <code>VITE_SUPABASE_ANON_KEY</code>, then restart <code>npm run dev</code>.</p></div>;
}
export default function App() {
  if (!supabaseConfigured) return <SetupNeeded />;
  return (
    <ThemeProvider><I18nProvider><AuthProvider><BrowserRouter>
      <Routes>
        <Route path="/admin/login" element={<AdminLogin />} />
        <Route path="/admin" element={<AdminLayout />}>
          <Route index element={<Overview />} /><Route path="users" element={<Users />} /><Route path="support" element={<AdminSupport />} /><Route path="feedback" element={<AdminFeedback />} />
          <Route path="announcements" element={<Announcements />} /><Route path="ai" element={<AiVoice />} /><Route path="languages" element={<Languages />} /><Route path="settings" element={<AdminSettings />} /><Route path="audit" element={<Audit />} /><Route path="subscriptions" element={<Subscriptions />} /><Route path="pricing" element={<BillingPlans />} />
        </Route>
        <Route element={<Layout />}>
          <Route path="/" element={<Landing />} />
          <Route path="/pricing" element={<Pricing />} />
          <Route path="/help" element={<Help />} />
          <Route path="/privacy" element={<Privacy />} />
          <Route path="/terms" element={<Terms />} />
          <Route path="/login" element={<Login />} />
          <Route path="/register" element={<Register />} />
          <Route path="/forgot-password" element={<ForgotPassword />} />
          <Route path="/reset-password" element={<ResetPassword />} />
          <Route element={<ProtectedRoute />}>
            <Route path="/app" element={<Dashboard />} />
            <Route path="/app/chat" element={<Chat />} />
            <Route path="/app/chat/:section" element={<Chat />} />
            <Route path="/app/profile" element={<Profile />} />
            <Route path="/app/voice" element={<Voice />} />
            <Route path="/app/translate" element={<Translate />} />
            <Route path="/app/documents" element={<Documents />} />
            <Route path="/app/quiz" element={<QuizPage />} />
            <Route path="/app/saved" element={<Saved />} />
            <Route path="/app/support" element={<Support />} />
            <Route path="/app/billing" element={<Billing />} />
          </Route>
          <Route path="*" element={<NotFound />} />
        </Route>
      </Routes>
    </BrowserRouter></AuthProvider></I18nProvider></ThemeProvider>
  );
}
