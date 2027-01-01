# SHIV AI website (React + Vite + TypeScript + Tailwind)

```
cp .env.example .env     # PowerShell: Copy-Item .env.example .env   (public values only)
npm install
npm run dev              # http://localhost:5173  (start the API too: ../backend)
npm test                 # vitest, 54 tests
npm run build            # typecheck + production build
```
Routes: `/` landing · `/pricing` · `/help` `/privacy` `/terms` · `/login` `/register` `/forgot-password` `/reset-password` · protected: `/app` dashboard, `/app/chat/:section` (teacher, math, explain, coding, study, writing, research), `/app/documents`, `/app/quiz`, `/app/voice`, `/app/translate`, `/app/saved`, `/app/profile`.
The browser uses Supabase only to log in. All data goes through the API (`VITE_API_URL` + `/v1`). Supabase auth setup: see the root README, section 6.
Not browser-tested here: microphone/speech features and real login. See docs/TEST_REPORT.md.

Staff area: `/admin/login`, then `/admin` (overview), `/admin/users`, `/admin/support`, `/admin/feedback`, `/admin/announcements`, `/admin/ai`, `/admin/languages`, `/admin/settings`, `/admin/audit`. The menu is built from the permission list returned by `GET /v1/admin/me`; the server re-checks the role on every call. User pages added: `/app/support` (support requests and feedback).

Payments: `/pricing` (plans from the server; Stripe redirects, Razorpay opens its checkout) and `/app/billing` (plan, usage, change/cancel/resume, payment history, invoice PDFs). Staff: `/admin/subscriptions`, `/admin/pricing`. After checkout the site only waits for the server; it never decides that a payment succeeded.
