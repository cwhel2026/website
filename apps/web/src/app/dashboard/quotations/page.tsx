"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { apiGet, apiPatch, apiPost, apiPut } from "@/lib/api";
import { getToken } from "@/lib/auth-client";

type Line = { label: string; amount_gbp?: number };
type QuoteBreakdown = {
  lines?: Line[];
  volume_discount?: { original_gbp: number; percent: number; saving_gbp: number; final_gbp: number; below_target_margin: boolean };
  repair_allowance?: { condition_label: string; provisional_gbp: number; revised_gbp?: number; fixed_price_prepared?: boolean; profit_estimates_exclude_repairs?: boolean };
  costs?: {
    materials_gbp?: number; labour_gbp?: number; travel_gbp?: number;
    marketing_gbp?: number; equipment_gbp?: number; consumables_gbp?: number;
    total_cost_gbp?: number; estimated_profit_gbp?: number;
    estimated_profit_margin_percent?: number; cost_inputs_provisional?: boolean;
    working_days?: number;
  };
  estimated_working_days?: number;
  estimated_profit_per_working_day_gbp?: number;
};

type RepairPolicy = {
  good_gbp: string; minor_gbp: string; moderate_gbp: string; significant_gbp: string;
  note: string;
};

type PhotoReview = {
  id: string;
  quotation_reference: string | null;
  quotation_total_gbp: string | null;
  photo_count: number;
  ai_status: string;
  ai_summary: string | null;
  review_required: boolean;
  review_status: string;
  repair_price_gbp: string | null;
  marketing_use_allowed: boolean;
};

type Quotation = {
  id: string;
  reference: string;
  status: string;
  total_inc_vat_gbp: number;
  subtotal_ex_vat_gbp: number;
  vat_gbp: number;
  vat_charged: boolean;
  total_area_sqm: number;
  meets_minimum_margin: boolean;
  requires_approval: boolean;
  created_at: string;
  breakdown?: QuoteBreakdown | null;
};

export default function QuotationsPage() {
  const [quotes, setQuotes] = useState<Quotation[]>([]);
  const [reviews, setReviews] = useState<PhotoReview[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [prices, setPrices] = useState<Record<string, string>>({});
  const [notes, setNotes] = useState<Record<string, string>>({});
  const [discountInputs, setDiscountInputs] = useState<Record<string, string>>({});
  const [discountReasons, setDiscountReasons] = useState<Record<string, string>>({});
  const [discountSaving, setDiscountSaving] = useState<string | null>(null);
  const [repairPolicy, setRepairPolicy] = useState<RepairPolicy | null>(null);
  const [repairPolicySaving, setRepairPolicySaving] = useState(false);
  const [repairPriceInputs, setRepairPriceInputs] = useState<Record<string, string>>({});
  const [repairPriceReasons, setRepairPriceReasons] = useState<Record<string, string>>({});
  const [repairPriceFixed, setRepairPriceFixed] = useState<Record<string, boolean>>({});
  const [repairPriceSaving, setRepairPriceSaving] = useState<string | null>(null);

  function load() {
    const token = getToken();
    if (!token) return;
    apiGet<Quotation[]>("/api/v1/quotations", token)
      .then(setQuotes)
      .catch(() => setError("Could not load quotations."));
    apiGet<RepairPolicy>("/api/v1/repair-allowances", token)
      .then(setRepairPolicy)
      .catch(() => setError("Could not load repair allowance settings."));
    apiGet<PhotoReview[]>("/api/v1/quotation-photos/admin/reviews", token)
      .then(setReviews)
      .catch(() => setReviews([]));
  }

  useEffect(() => {
    load();
  }, []);

  async function saveRepair(review: PhotoReview) {
    const token = getToken();
    if (!token) return;
    const raw = (prices[review.id] ?? review.repair_price_gbp ?? "").trim();
    const note = (notes[review.id] ?? "").trim();
    if (note.length < 2) {
      setError("Add a short note before saving the repair price.");
      return;
    }
    await apiPatch(
      `/api/v1/quotation-photos/admin/sets/${review.id}/repair`,
      {
        repair_price_gbp: raw ? Number(raw) : null,
        repair_note: note,
        approved: true,
      },
      token,
    );
    setError(null);
    load();
  }

  async function saveVolumeOverride(q: Quotation) {
    if (!["provisional", "pending_approval"].includes(q.status)) {
      setError("Only unaccepted quotations can be amended."); return;
    }
    const percent = Number(discountInputs[q.id] ?? q.breakdown?.volume_discount?.percent ?? 0);
    const reason = (discountReasons[q.id] ?? "").trim();
    if (!Number.isFinite(percent) || percent < 0 || percent > 25 || reason.length < 5) {
      setError("Enter a 0–25% discount and a reason of at least five characters."); return;
    }
    if (!window.confirm("Change this saved quotation and require approval? Previously accepted quotes cannot be changed.")) return;
    setDiscountSaving(q.id);
    try {
      const token = getToken();
      if (!token) throw new Error("Sign in first.");
      await apiPatch("/api/v1/quotations/" + encodeURIComponent(q.id) + "/volume-discount",
        { discount_percent: percent, reason }, token);
      setDiscountReasons(curr => ({ ...curr, [q.id]: "" }));
      setError(null);
      load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not amend quote.");
    } finally { setDiscountSaving(null); }
  }

  async function saveRepairPolicy() {
    if (!repairPolicy) return;
    const values = [repairPolicy.good_gbp, repairPolicy.minor_gbp, repairPolicy.moderate_gbp, repairPolicy.significant_gbp];
    if (values.some(v => v.trim() === "" || !Number.isFinite(Number(v)) || Number(v) < 0 || Number(v) > 100000)) {
      setError("Enter a valid amount for each condition.");
      return;
    }
    if (!window.confirm("Save new provisional allowances for future quotations? Existing quotations will not change.")) return;
    setRepairPolicySaving(true);
    try {
      const token = getToken();
      if (!token) throw new Error("Sign in first.");
      const result = await apiPut<RepairPolicy>("/api/v1/repair-allowances", {
        good_gbp: repairPolicy.good_gbp,
        minor_gbp: repairPolicy.minor_gbp,
        moderate_gbp: repairPolicy.moderate_gbp,
        significant_gbp: repairPolicy.significant_gbp,
      }, token);
      setRepairPolicy(result);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save repair allowances.");
    } finally { setRepairPolicySaving(false); }
  }

  async function reviseQuoteRepair(q: Quotation) {
    const repair = q.breakdown?.repair_allowance;
    if (!repair) return;
    const raw = repairPriceInputs[q.id] ?? String(repair.revised_gbp ?? repair.provisional_gbp);
    const reason = (repairPriceReasons[q.id] ?? "").trim();
    const fixed = Boolean(repairPriceFixed[q.id]);
    if (!Number.isFinite(Number(raw)) || raw.trim() === "" || Number(raw) < 0 || reason.length < 5) {
      setError("Enter a repair amount and an assessment note of at least five characters."); return;
    }
    if (!window.confirm(fixed ? "Prepare this fixed repair price for owner approval? No message will be sent to the customer." : "Save the revised provisional repair price?")) return;
    setRepairPriceSaving(q.id);
    try {
      const token = getToken();
      if (!token) throw new Error("Sign in first.");
      await apiPatch("/api/v1/quotations/" + encodeURIComponent(q.id) + "/repair-price",
        { repair_price_gbp: raw, reason, fixed_price: fixed }, token);
      setRepairPriceReasons(prev => ({...prev, [q.id]: ""}));
      setError(null);
      load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save repair price.");
    } finally { setRepairPriceSaving(null); }
  }

  async function acceptAndCreate(q: Quotation) {
    if (!window.confirm(`Confirm customer agreed £${Number(q.total_inc_vat_gbp).toFixed(2)} and create job?`)) return;
    try {
      await apiPost(`/api/v1/quotations/${q.id}/accept`, { agreed_total_gbp: q.total_inc_vat_gbp, customer_confirmed: true });
      await apiPost(`/api/v1/jobs/from-quotation/${q.id}`, {});
      setError(null); load();
    } catch (e) { setError(e instanceof Error ? e.message : "Could not create job"); }
  }

  return (
    <div>
      <div className="flex flex-wrap items-center justify-between gap-3"><h1 className="text-2xl font-semibold text-emerald-950 portal-department-title">Quotations</h1><Link href="/dashboard/volume-discounts" className="rounded-lg border border-emerald-700 px-3 py-2 text-sm font-semibold text-emerald-950">Volume discount settings</Link></div>
      <p className="mt-2 text-sm text-slate-600">
        Customer totals, with the internal costing breakdown kept here for audit.
      </p>
      {error && <p className="mt-4 text-sm text-amber-700" role="alert">{error}</p>}
      <section className="mt-6 rounded-lg border border-slate-200 bg-white p-4">
        <h2 className="text-lg font-semibold text-emerald-950">Provisional tarmac repair allowances</h2>
        <p className="mt-1 text-sm text-slate-600">Applied after restoration volume discounts. You review the damage and agree a final price with each customer.</p>
        {repairPolicy ? (
          <div className="mt-4 flex flex-wrap items-end gap-3">
            {([
              ["good_gbp", "Good condition"],
              ["minor_gbp", "Minor damage"],
              ["moderate_gbp", "Moderate damage"],
              ["significant_gbp", "Significant damage (from)"],
            ] as const).map(([key, label]) => (
              <label key={key} className="block min-w-[130px] text-sm font-medium">{label}
                <span className="mt-1 flex items-center gap-1">
                  £ <input type="number" min="0" max="100000" step="0.01"
                    value={repairPolicy[key]}
                    onChange={e => setRepairPolicy(p => p ? {...p, [key]: e.target.value} : p)}
                    className="w-28 rounded border border-slate-300 px-2 py-2" />
                </span>
              </label>
            ))}
            <button type="button" disabled={repairPolicySaving} onClick={() => void saveRepairPolicy()}
              className="rounded bg-emerald-900 px-4 py-2 font-semibold text-white disabled:opacity-50">
              {repairPolicySaving ? "Saving…" : "Save allowances"}
            </button>
          </div>
        ) : <p className="mt-3 text-sm text-slate-500">Loading repair settings…</p>}
      </section>
      {reviews.length > 0 && (
        <section className="mt-10">
          <h2 className="text-lg font-semibold text-emerald-950">Photograph review</h2>
          <p className="mt-1 text-sm text-slate-600">
            A repair price here is separate from the estimate. Saving it does not change the quotation total.
          </p>
          <ul className="mt-4 space-y-4">
            {reviews.map((review) => (
              <li key={review.id} className="rounded-lg border p-4 text-sm">
                <p className="font-medium">
                  {review.quotation_reference ?? "Not linked yet"} · {review.photo_count} photograph
                  {review.photo_count === 1 ? "" : "s"}
                  {review.quotation_total_gbp ? ` · estimate £${review.quotation_total_gbp}` : ""}
                </p>
                <p className="mt-1 text-slate-600">
                  Assessment: {review.ai_status}
                  {review.review_required ? " · flagged for review" : ""}
                  {review.review_status === "approved" ? " · repair price approved" : ""}
                </p>
                {review.ai_summary && <p className="mt-1 text-slate-600">{review.ai_summary}</p>}
                {review.marketing_use_allowed ? null : (
                  <p className="mt-1 text-slate-500">Not approved for marketing.</p>
                )}
                <div className="mt-3 flex flex-wrap items-end gap-2">
                  <label className="text-xs">
                    Repair price £
                    <input
                      value={prices[review.id] ?? review.repair_price_gbp ?? ""}
                      onChange={(event) => setPrices((current) => ({ ...current, [review.id]: event.target.value }))}
                      className="mt-1 block w-28 rounded border px-2 py-1"
                    />
                  </label>
                  <label className="text-xs">
                    Note
                    <input
                      value={notes[review.id] ?? ""}
                      onChange={(event) => setNotes((current) => ({ ...current, [review.id]: event.target.value }))}
                      className="mt-1 block w-64 rounded border px-2 py-1"
                    />
                  </label>
                  <button type="button" className="rounded bg-emerald-900 px-3 py-1.5 text-white" onClick={() => void saveRepair(review)}>
                    Save repair price
                  </button>
                </div>
              </li>
            ))}
          </ul>
        </section>
      )}
      {quotes.length === 0 ? (
        <p className="mt-8 text-sm text-slate-500">No quotations yet.</p>
      ) : (
        <div className="mt-8 overflow-x-auto"><table className="w-full min-w-[760px] text-left text-sm">
          <thead>
            <tr className="border-b text-slate-500">
              <th className="py-2">Reference</th>
              <th>Status</th>
              <th>Customer total</th>
              <th>Area (m²)</th>
              <th>Approval</th>
            </tr>
          </thead>
          <tbody>
            {quotes.map((q) => (
              <tr key={q.reference} className="border-b">
                <td className="py-2 font-medium">{q.reference}</td>
                <td>{q.status}</td>
                <td>
                  £{Number(q.total_inc_vat_gbp).toFixed(2)}
                  {q.vat_charged ? " inc. VAT" : ""}
                  {q.breakdown?.volume_discount?.percent ? (
                    <p className="mt-1 text-xs font-semibold text-emerald-700">
                      {q.breakdown.volume_discount.percent}% discount · Saved £{Number(q.breakdown.volume_discount.saving_gbp).toFixed(2)}
                    </p>
                  ) : null}
                  {q.breakdown ? (
                    <details className="mt-1 text-xs text-slate-600">
                      <summary>Internal breakdown & profitability</summary>
                      {q.breakdown.volume_discount && Number(q.breakdown.volume_discount.percent) > 0 ? (
                        <div className="mt-2">
                          <p>Original quote: £{Number(q.breakdown.volume_discount.original_gbp).toFixed(2)}</p>
                          <p>Volume saving: £{Number(q.breakdown.volume_discount.saving_gbp).toFixed(2)}</p>
                          <p>Discounted restoration: £{Number(q.breakdown.volume_discount.final_gbp).toFixed(2)}</p>
                        </div>
                      ) : null}
                      {q.breakdown.repair_allowance && (
                        <div className="mt-2 border-t border-slate-200 pt-2">
                          <p className="font-semibold">{q.breakdown.repair_allowance.condition_label}</p>
                          <p>Original provisional repairs: £{Number(q.breakdown.repair_allowance.provisional_gbp).toFixed(2)}</p>
                          {q.breakdown.repair_allowance.revised_gbp != null && (
                            <p>Owner-revised repair price: £{Number(q.breakdown.repair_allowance.revised_gbp).toFixed(2)}{q.breakdown.repair_allowance.fixed_price_prepared ? " · fixed price prepared" : " · provisional"}</p>
                          )}
                          <p className="text-amber-700">Repair material and labour costs remain unverified until assessed.</p>
                          {["provisional", "pending_approval"].includes(q.status) && (
                            <div className="mt-3 flex flex-wrap items-end gap-2">
                              <label>Repair price £
                                <input type="number" step="0.01" min="0" value={repairPriceInputs[q.id] ?? String(q.breakdown.repair_allowance.revised_gbp ?? q.breakdown.repair_allowance.provisional_gbp)}
                                  onChange={e => setRepairPriceInputs(x => ({...x, [q.id]: e.target.value}))} className="mt-1 block w-28 rounded border px-2 py-2" />
                              </label>
                              <label>Assessment note
                                <input value={repairPriceReasons[q.id] ?? ""} onChange={e => setRepairPriceReasons(x => ({...x, [q.id]: e.target.value}))}
                                  className="mt-1 block w-48 rounded border px-2 py-2" placeholder="e.g. Reviewed customer photos" />
                              </label>
                              <label className="flex items-center gap-1 pb-2">
                                <input type="checkbox" checked={Boolean(repairPriceFixed[q.id])} onChange={e => setRepairPriceFixed(x => ({...x, [q.id]: e.target.checked}))} />
                                Fixed price prepared
                              </label>
                              <button type="button" disabled={repairPriceSaving !== null} onClick={() => void reviseQuoteRepair(q)}
                                className="rounded bg-emerald-900 px-3 py-2 text-white disabled:opacity-50">
                                {repairPriceSaving === q.id ? "Saving…" : "Save repair revision"}
                              </button>
                            </div>
                          )}
                        </div>
                      )}
                      {q.breakdown.costs ? (
                        <div className="mt-2 grid gap-1 border-t border-slate-200 pt-2">
                          <p>Materials: £{Number(q.breakdown.costs.materials_gbp ?? 0).toFixed(2)}</p>
                          <p>Labour: £{Number(q.breakdown.costs.labour_gbp ?? 0).toFixed(2)}</p>
                          <p>Travel (internal only): £{Number(q.breakdown.costs.travel_gbp ?? 0).toFixed(2)}</p>
                          <p>Equipment: £{Number(q.breakdown.costs.equipment_gbp ?? 0).toFixed(2)}</p>
                          <p>Consumables: £{Number(q.breakdown.costs.consumables_gbp ?? 0).toFixed(2)}</p>
                          <p>Marketing allocation: £{Number(q.breakdown.costs.marketing_gbp ?? 0).toFixed(2)}</p>
                          <p className="font-semibold">Total estimated costs: £{Number(q.breakdown.costs.total_cost_gbp ?? 0).toFixed(2)}</p>
                          <p className="font-semibold">Estimated profit: £{Number(q.breakdown.costs.estimated_profit_gbp ?? 0).toFixed(2)}</p>
                          <p>Estimated margin: {Number(q.breakdown.costs.estimated_profit_margin_percent ?? 0).toFixed(1)}%</p>
                          <p>Estimated working days: {q.breakdown.estimated_working_days ?? q.breakdown.costs.working_days ?? "Not available"}</p>
                          <p>Estimated profit per day: £{Number(q.breakdown.estimated_profit_per_working_day_gbp ?? 0).toFixed(2)}</p>
                          {q.breakdown.costs.cost_inputs_provisional && (
                            <p className="font-medium text-amber-700">Provisional costs: configure verified supplier and labour data before relying on this margin.</p>
                          )}
                          {q.breakdown.volume_discount?.below_target_margin && (
                            <p className="font-medium text-amber-700">Below the configured target profit margin. Owner review required.</p>
                          )}
                        </div>
                      ) : null}
                      {["provisional", "pending_approval"].includes(q.status) && (
                        <div className="mt-3 border-t border-slate-200 pt-3">
                          <p className="font-semibold text-emerald-900">Owner-only manual discount override</p>
                          <p className="mt-1 text-slate-600">Amends the original quote once, preserves the pricing history and requires approval. Does not email the customer.</p>
                          <div className="mt-2 flex flex-wrap items-end gap-2">
                            <label className="block">Discount %
                              <input type="number" step="0.01" min="0" max="25"
                                value={discountInputs[q.id] ?? String(q.breakdown?.volume_discount?.percent ?? 0)}
                                onChange={e => setDiscountInputs(curr => ({ ...curr, [q.id]: e.target.value }))}
                                className="mt-1 block w-24 rounded border border-slate-300 px-2 py-2"/>
                            </label>
                            <label className="block">Reason
                              <input value={discountReasons[q.id] ?? ""}
                                onChange={e => setDiscountReasons(curr => ({ ...curr, [q.id]: e.target.value }))}
                                placeholder="Reason for exception"
                                className="mt-1 block w-48 rounded border border-slate-300 px-2 py-2"/>
                            </label>
                            <button type="button" disabled={discountSaving !== null}
                              onClick={() => void saveVolumeOverride(q)}
                              className="rounded bg-emerald-900 px-3 py-2 font-semibold text-white disabled:opacity-50">
                              {discountSaving === q.id ? "Saving…" : "Save override"}
                            </button>
                          </div>
                        </div>
                      )}
                      <ul className="mt-3 space-y-0.5 border-t border-slate-200 pt-2">
                        {(q.breakdown.lines ?? []).map((line) => (
                          <li key={line.label} className="flex justify-between gap-4">
                            <span>{line.label}</span>
                            <span>{line.amount_gbp != null ? `£${Number(line.amount_gbp).toFixed(2)}` : ""}</span>
                          </li>
                        ))}
                      </ul>
                    </details>
                  ) : null}
                </td>
                <td>{Number(q.total_area_sqm).toFixed(1)}</td>
                <td>{q.requires_approval ? "Required" : !["rejected", "expired"].includes(q.status) && <button className="rounded border px-2 py-1" onClick={() => void acceptAndCreate(q)}>Confirm agreement / create job</button>}</td>
              </tr>
            ))}
          </tbody>
        </table></div>
      )}
    </div>
  );
}