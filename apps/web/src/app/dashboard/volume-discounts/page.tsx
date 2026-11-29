"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { apiGet, apiPut } from "@/lib/api";
import { getToken } from "@/lib/auth-client";

type Tier = { from_sqm: string; percent: string };
type Policy = {
  service_slug: string; configured: boolean; enabled: boolean; tiers: Tier[];
  minimum_margin_percent: string; marketing_percent: string;
  max_automatic_percent: string; equipment_cost_per_day_gbp: string;
  consumables_cost_per_sqm_gbp: string;
};
type Policies = { services: Policy[]; note: string };
const names: Record<string, string> = {
  "tarmac-driveway-restoration": "Tarmac recolouring",
  "block-paving-cleaning-sealing": "Block paving cleaning, sanding and sealing",
};
const ranges = ["Under 50m²", "50–99.99m²", "100–199.99m²", "200–349.99m²", "350–499.99m²", "500–999.99m²", "1,000m²+"];
const policyFields = [
  ["minimum_margin_percent", "Minimum target job profit margin (%)"],
  ["marketing_percent", "Marketing allocation (%)"],
  ["max_automatic_percent", "Maximum automatic discount (%)"],
  ["equipment_cost_per_day_gbp", "Equipment cost per working day (£)"],
  ["consumables_cost_per_sqm_gbp", "Consumables cost per m² (£)"],
] as const;

export default function VolumeDiscountSettings() {
  const [policies, setPolicies] = useState<Policy[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState("");
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  useEffect(() => {
    const token = getToken();
    if (!token) { setError("Sign in to manage discount settings."); setLoading(false); return; }
    apiGet<Policies>("/api/v1/volume-discounts", token)
      .then(data => setPolicies(data.services))
      .catch(err => setError(err instanceof Error ? err.message : "Could not load settings."))
      .finally(() => setLoading(false));
  }, []);

  function patch(slug: string, update: Partial<Policy>) {
    setPolicies(current => current.map(policy => policy.service_slug === slug ? { ...policy, ...update } : policy));
    setSuccess("");
  }
  function rate(slug: string, idx: number, percent: string) {
    setPolicies(current => current.map(policy => policy.service_slug === slug
      ? { ...policy, tiers: policy.tiers.map((tier, i) => i === idx ? { ...tier, percent } : tier) }
      : policy));
    setSuccess("");
  }
  async function save(policy: Policy) {
    setError(""); setSuccess("");
    const token = getToken();
    if (!token) { setError("Sign in before saving."); return; }
    const rates = policy.tiers.map(tier => Number(tier.percent));
    if (rates.length !== 7 || rates[0] !== 0 || rates.some(n => !Number.isFinite(n) || n < 0 || n > 25)) {
      setError("Enter seven percentages between 0% and 25%. Under 50m² must be 0%."); return;
    }
    const numericFields = policyFields.map(([key]) => Number(policy[key]));
    if (numericFields.some(n => !Number.isFinite(n) || n < 0)) {
      setError("All policy figures must be valid non-negative numbers."); return;
    }
    if (numericFields[0] + numericFields[1] >= 100) {
      setError("Margin target plus marketing must remain below 100%."); return;
    }
    setSaving(policy.service_slug);
    try {
      const saved = await apiPut<Policy>(
        "/api/v1/volume-discounts/" + encodeURIComponent(policy.service_slug),
        { enabled: policy.enabled, rates: policy.tiers.map(tier => tier.percent),
          minimum_margin_percent: policy.minimum_margin_percent,
          marketing_percent: policy.marketing_percent,
          max_automatic_percent: policy.max_automatic_percent,
          equipment_cost_per_day_gbp: policy.equipment_cost_per_day_gbp,
          consumables_cost_per_sqm_gbp: policy.consumables_cost_per_sqm_gbp }, token,
      );
      patch(policy.service_slug, saved);
      setSuccess("Saved and audited. New quotations will use this service's rules. Existing quotations are unchanged.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save pricing settings.");
    } finally { setSaving(""); }
  }

  return <div className="mx-auto max-w-5xl pb-16">
    <div className="flex flex-wrap items-start justify-between gap-4">
      <div>
        <h1 className="text-2xl font-semibold text-emerald-950">Volume discounts</h1>
        <p className="mt-2 max-w-2xl text-sm text-slate-600">The seven approved discounts are automatic for larger tarmac and block paving restorations. Each service can be managed independently.</p>
      </div>
      <Link href="/dashboard/quotations" className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-medium">View quotations</Link>
    </div>
    <p className="mt-4 rounded-lg border border-slate-200 bg-white p-4 text-sm text-slate-700">
      Discounts are applied to the complete customer price, including travel. If projected profit is below target, the quotation is flagged for review. The customer's approved discount is never silently reduced.
      Supplier material coverage and labour timings are configured in <Link href="/dashboard/restoration-materials" className="font-semibold underline">Materials & supplier settings</Link>.
    </p>
    {loading && <p className="mt-5 text-sm">Loading discount settings…</p>}
    {error && <p role="alert" className="mt-4 rounded-lg border border-red-300 bg-red-50 p-3 text-sm text-red-900">{error}</p>}
    {success && <p role="status" className="mt-4 rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-900">{success}</p>}
    <div className="mt-6 grid gap-5 lg:grid-cols-2">
      {policies.map(policy => <section key={policy.service_slug} className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm sm:p-6">
        <h2 className="text-lg font-semibold text-emerald-950">{names[policy.service_slug] ?? policy.service_slug}</h2>
        <p className="mt-1 text-xs text-slate-600">{policy.configured ? "Owner-configured pricing" : "Approved default discount rates"}</p>
        <label className="mt-4 flex items-center gap-2 text-sm font-medium text-slate-800">
          <input type="checkbox" checked={policy.enabled} onChange={event => patch(policy.service_slug, { enabled: event.target.checked })}/>
          Automatic volume discounts enabled
        </label>
        <div className="mt-4 space-y-2">
          {policy.tiers.map((tier, i) => <label key={tier.from_sqm} className="flex items-center justify-between gap-3 text-sm">
            <span>{ranges[i]}</span>
            <span className="flex items-center gap-2">
              <input type="number" min="0" max="25" step="0.01"
                disabled={i === 0} value={tier.percent} onChange={e => rate(policy.service_slug, i, e.target.value)}
                className="w-24 rounded-lg border border-slate-300 px-3 py-2 text-right disabled:bg-slate-100"/>
              <span>%</span>
            </span>
          </label>)}
        </div>
        <div className="mt-5 border-t border-slate-200 pt-4">
          <h3 className="mb-3 text-sm font-semibold">Margin and cost controls</h3>
          <div className="grid gap-3">
            {policyFields.map(([key, label]) => <label key={key} className="flex items-center justify-between gap-3 text-xs text-slate-700">
              {label}
              <input type="number" min="0" step="0.01" value={policy[key]}
                onChange={e => patch(policy.service_slug, { [key]: e.target.value })}
                className="w-24 rounded-lg border border-slate-300 px-3 py-2 text-right text-sm"/>
            </label>)}
          </div>
        </div>
        <button type="button" disabled={Boolean(saving)} onClick={() => void save(policy)}
          className="mt-5 min-h-11 w-full rounded-lg bg-emerald-900 px-4 py-3 font-semibold text-white disabled:opacity-50">
          {saving === policy.service_slug ? "Saving…" : "Save this service's settings"}
        </button>
      </section>)}
    </div>
  </div>;
}
