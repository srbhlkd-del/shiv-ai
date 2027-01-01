export function money(minor: number | null | undefined, currency: string | null | undefined, locale = "en-IN"): string {
  if (minor === null || minor === undefined || !currency) return "—";
  try { return new Intl.NumberFormat(locale, { style: "currency", currency }).format(minor / 100); } catch { return `${currency} ${(minor / 100).toFixed(2)}`; }
}
export const intervalLabel = (i: string | null | undefined) => (i === "year" ? "year" : i === "month" ? "month" : "");
