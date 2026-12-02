"use client";

import { useState } from "react";
import Link from "next/link";
import { apiGet } from "@/lib/api";
import { getToken } from "@/lib/auth-client";

type CostComponent = { base_gbp: string; multiplier: string; scenario_gbp: string };
type Scenario = {
  postcode: string;
  service_slug: string;
  area_sqm: string;
  customer_price_gbp: string;
  approved_volume_discount_percent: string;
  base_estimated_contribution_gbp: string;
  adjusted_estimated_contribution_gbp: string;
  estimated_cost_change_gbp: string;
  adjusted_contribution_margin_percent: string;
  adjusted_estimated_contribution_per_day_gbp: string | null;
  cost_components: Record<string, CostComponent>;
  requires_owner_review: boolean;
  costs_provisional: boolean;
  scenario_only: true;
  basis: string;
};

const fields = [
  ["materials", "Materials", "Price of coatings, cleaning agents and other materials"],
  ["labour", "Labour", "Estimated paid working time"],
  ["travel", "Travel", "Travel cost assumption for the scheduled visits"],
] as const;

function money(value: string | null) {
  if (value === null || !Number.isFinite(Number(value))) return "Unknown";
  return "£" + Number(value).toLocaleString("en-GB", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

export default function PricingIntelligencePage() {
  const [postcode, setPostcode] = useState("");
  const [area, setArea] = useState("55");
  const [service, setService] = useState("tarmac-driveway-restoration");
  const [factors, setFactors] = useState({ materials: "1.00", labour: "1.00", travel: "1.00" });
  const [result, setResult] = useState<Scenario | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function calculate() {
    setError("");
    setResult(null);
    const token = getToken();
    if (!token) { setError("Please sign into the owner dashboard first."); return; }
    if (!postcode.trim() || !Number.isFinite(Number(area)) || Number(area) < 1 || Number(area) > 2500) {
      setError("Enter a real service postcode and an area from 1 to 2,500 m².");
      return;
    }
    if (Object.values(factors).some((raw) => !Number.isFinite(Number(raw)) || Number(raw) < 0.5 || Number(raw) > 2)) {
      setError("Every cost multiplier must be between 0.50 and 2.00.");
      return;
    }
    const params = new URLSearchParams({
      postcode: postcode.trim().toUpperCase(),
      service_slug: service,
      area_sqm: area,
      materials_factor: factors.materials,
      labour_factor: factors.labour,
      travel_factor: factors.travel,
    });
    setLoading(true);
    try {
      setResult(await apiGet<Scenario>("/api/v1/analytics/pricing-scenario?" + params.toString(), token));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Pricing evidence unavailable. No estimate has been invented.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="mx-auto max-w-5xl space-y-6 pb-12">
      <header>
        <p className="text-xs font-semibold uppercase tracking-widest text-emerald-800">SurfaceCoat / Business intelligence</p>
        <h1 className="mt-2 text-3xl font-bold text-emerald-950">Pricing Intelligence Centre</h1>
        <p className="mt-2 max-w-3xl text-sm text-slate-700">
          Explore what higher or lower material, labour and travel costs could do to a job's
          estimated contribution. The current pricing engine calculates the baseline.
          Nothing here changes the customer's price, your approved size discounts or any saved job.
        </p>
      </header>

      <section className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm sm:p-6">
        <h2 className="text-lg font-semibold text-emerald-950">1. Set up a sample job</h2>
        <div className="mt-4 grid gap-4 md:grid-cols-3">
          <label className="block text-sm font-medium">
            Service
            <select value={service} onChange={(event) => setService(event.target.value)}
              className="mt-1 min-h-11 w-full rounded-lg border border-slate-300 bg-white px-3">
              <option value="tarmac-driveway-restoration">Tarmac recolouring</option>
              <option value="block-paving-cleaning-sealing">Block paving restoration</option>
            </select>
          </label>
          <label className="block text-sm font-medium">
            Customer postcode
            <input type="text" autoComplete="postal-code" placeholder="e.g. PR1 8..."
              value={postcode} onChange={(event) => setPostcode(event.target.value)}
              className="mt-1 min-h-11 w-full rounded-lg border border-slate-300 px-3" />
          </label>
          <label className="block text-sm font-medium">
            Surface area (m²)
            <input type="number" min="1" max="2500" step="0.5"
              value={area} onChange={(event) => setArea(event.target.value)}
              className="mt-1 min-h-11 w-full rounded-lg border border-slate-300 px-3" />
          </label>
        </div>
        <h2 className="mt-7 text-lg font-semibold text-emerald-950">2. Adjust cost assumptions</h2>
        <p className="mt-1 text-sm text-slate-600">
          1.00 = current estimate, 1.20 = costs increase by 20%, 0.80 = costs fall by 20%.
        </p>
        <div className="mt-4 grid gap-3 md:grid-cols-3">
          {fields.map(([id, label, description]) => (
            <label className="rounded-xl border border-slate-200 p-4" key={id}>
              <span className="block font-semibold">{label}</span>
              <span className="mt-1 block min-h-10 text-xs text-slate-600">{description}</span>
              <span className="mt-3 block text-xs text-slate-600">Cost multiplier</span>
              <input type="number" min="0.5" max="2" step="0.05"
                value={factors[id]}
                onChange={(event) => setFactors((current) => ({ ...current, [id]: event.target.value }))}
                className="mt-1 min-h-11 w-full rounded-lg border border-slate-300 px-3 text-lg tabular-nums" />
            </label>
          ))}
        </div>
        <button type="button" onClick={() => void calculate()} disabled={loading}
          className="mt-6 min-h-12 rounded-xl bg-emerald-900 px-6 py-3 font-semibold text-white disabled:opacity-50">
          {loading ? "Calculating…" : "Calculate scenario"}
        </button>
        {error && <p role="alert" className="mt-4 rounded-lg border border-rose-300 bg-rose-50 p-3 text-sm text-rose-900">{error}</p>}
      </section>

      {result && (
        <section className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm sm:p-6" aria-live="polite">
          <h2 className="text-lg font-semibold text-emerald-950">Scenario result</h2>
          <p className="mt-1 text-xs text-amber-800">Illustrative internal estimate, not an approved quote or verified actual profit</p>
          <dl className="mt-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {[
              ["Customer price (unchanged)", money(result.customer_price_gbp)],
              ["Approved size discount (unchanged)", result.approved_volume_discount_percent + "%"],
              ["Baseline estimated contribution", money(result.base_estimated_contribution_gbp)],
              ["Scenario estimated contribution", money(result.adjusted_estimated_contribution_gbp)],
              ["Change in estimated costs", money(result.estimated_cost_change_gbp)],
              ["Scenario contribution margin", result.adjusted_contribution_margin_percent + "%"],
              ["Estimated contribution per workday", money(result.adjusted_estimated_contribution_per_day_gbp)],
            ].map(([label, value]) => (
              <div key={label} className="rounded-xl bg-slate-50 p-4">
                <dt className="text-xs text-slate-600">{label}</dt>
                <dd className="mt-2 text-xl font-semibold tabular-nums">{value}</dd>
              </div>
            ))}
          </dl>
          <h3 className="mt-6 font-semibold">Modelled cost components</h3>
          <div className="mt-2 grid gap-2 sm:grid-cols-3">
            {Object.entries(result.cost_components).map(([name, item]) => (
              <div key={name} className="rounded-lg border border-slate-200 p-3 text-sm">
                <p className="font-medium capitalize">{name.replaceAll("_gbp", "")}</p>
                <p className="mt-1">{money(item.base_gbp)} × {item.multiplier}</p>
                <p className="font-semibold">{money(item.scenario_gbp)}</p>
              </div>
            ))}
          </div>
          {result.requires_owner_review && <p className="mt-4 text-sm font-semibold text-amber-900">The baseline pricing engine marked this job for owner review.</p>}
          <p className="mt-4 text-xs leading-relaxed text-slate-600">{result.basis}</p>
        </section>
      )}
      <p className="text-sm text-slate-700">
        To view existing customer quotes, open <Link className="font-semibold underline" href="/dashboard/quotations">Quotations</Link>.
        Approved volume discount settings remain in <Link className="font-semibold underline" href="/dashboard/volume-discounts">Volume discounts</Link>.
      </p>
    </div>
  );
}
