/* eslint-disable @typescript-eslint/no-explicit-any */
// Razorpay Checkout runs in the browser. Its success callback is NOT proof of payment: we only go back to the billing page and wait for the server (signed webhook).
let loading: Promise<void> | null = null;
export function loadRazorpay(): Promise<void> {
  if ((window as any).Razorpay) return Promise.resolve();
  if (!loading) loading = new Promise((resolve, reject) => {
    const s = document.createElement("script"); s.src = "https://checkout.razorpay.com/v1/checkout.js"; s.async = true;
    s.onload = () => resolve(); s.onerror = () => { loading = null; reject(new Error("Could not load Razorpay. Check your connection or ad blocker.")); }; document.head.appendChild(s);
  });
  return loading;
}
export async function openRazorpay(p: { key_id: string; subscription_id: string; email?: string }, done: () => void, dismissed: () => void) {
  await loadRazorpay();
  const R = (window as any).Razorpay; if (!R) throw new Error("Razorpay is unavailable.");
  new R({ key: p.key_id, subscription_id: p.subscription_id, name: "SHIV AI", description: "SHIV AI subscription", prefill: p.email ? { email: p.email } : undefined,
          handler: () => done(), modal: { ondismiss: dismissed } }).open();
}
