import SettingsEditor from "../../components/admin/SettingsEditor";
import { Page } from "../../components/admin/ui";
export default function Settings() {
  return (
    <Page title="System settings">
      <div className="card p-4 text-sm bg-amber-50 dark:bg-amber-500/10"><b>Maintenance mode</b> pauses every AI feature for normal users. Staff admins can still test. Turn it off when you are done.</div>
      <SettingsEditor keys={k => k === "maintenance_mode" || k === "free_daily_requests"} />
      <p className="text-sm text-slate-500">Plans, prices and subscriptions are managed under Subscriptions and Pricing and plans. The free plan's daily limit can also be set there.</p>
    </Page>
  );
}
