"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { apiGet, apiPost } from "@/lib/api";
import { MarketingCard, EmptyState } from "@/components/marketing-director-shell";

type Creative = {
  id: string; framework: string; hypothesis: string; headline: string;
  copy: string; creative: string; kpi: string; cta: string;
  needs_real_media_and_owner_approval: boolean;
};
type Area = {
  territory_code: string; territory_name: string; upcoming_appointments: number;
  recent_enquiries: number; recent_quotations: number; allocated_spare_slots: number;
  eligible_for_test: boolean; cluster_with_existing_work: boolean;
  reason: string;
};
type Growth = {
  generated_at: string; mode: string; focus_area: string | null;
  global_capacity: { spare_slots: number; booked_slots: number; horizon_days: number; note: string };
  areas: Area[];
  creatives: Creative[];
  budget_scenario: { suggested_daily_gbp: string; suggested_weekly_gbp: string; reason: string; status: string };
  strategy: { targeting: string; objective: string; testing: string; retargeting: string; offer: string };
  funnel: { advertising_spend_gbp: number | null; advertising_spend_unknown: boolean; collected_revenue_paid_jobs_gbp: number | null; warning: string };
  guardrails: string[];
  owner_controls: { weekly_limit_gbp: string; meta_daily_limit_gbp: string; live_paid_spend_approved: boolean; emergency_pause_all: boolean };
  organic_learning: { posts_analysed: number; observed_angles: Record<string, number>; boost_candidates: { post_id: string; platform: string; recommendation: string; confidence: string }[]; quality: string };
  competitor_research: { findings: { competitor_name: string; territory_code?: string; summary: string; source_url?: string; source_name: string }[]; quality: string };
};
type AttributionCampaign = {
  campaign_id: string; name: string; simulation_only: boolean; status: string;
  verified_linked_enquiries: number; uniquely_attributed_quotes: number;
  accepted_quotes_current_status: number; completed_jobs_with_recorded_payments: number;
  recorded_collected_revenue_gbp: string;
};
type Attribution = {
  window_days: number; campaigns: AttributionCampaign[]; ambiguous_quotation_count: number;
  events_truncated: boolean; warning: string;
};
type MetaCampaign = {
  campaign_id: string; campaign_name: string; spend_account_currency: string;
  impressions: number; clicks: number; click_through_rate_percent: string | null;
};
type Meta = {
  ok: boolean; reason?: string; source?: string; window_days?: number; campaigns: MetaCampaign[];
  total_spend_gbp?: string | null; total_spend_account_currency?: string; account_currency?: string; possibly_truncated?: boolean; warning?: string;
};
type SavedPlan = { plan_id: string; saved: boolean; external_actions: boolean; spend_authorised: boolean; message: string };

function gbp(value: string | number | null | undefined) {
  if (value === null || value === undefined || value === "") return "Unknown";
  const amount = Number(value);
  return Number.isFinite(amount) ? amount.toLocaleString("en-GB", { style: "currency", currency: "GBP" }) : "Unknown";
}

export default function GrowthEnginePage() {
  const [growth, setGrowth] = useState<Growth | null>(null);
  const [attribution, setAttribution] = useState<Attribution | null>(null);
  const [meta, setMeta] = useState<Meta | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [secondaryError, setSecondaryError] = useState("");
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState("");
  const [checkingMeta, setCheckingMeta] = useState(false);

  useEffect(() => {
    let cancelled = false;
    Promise.allSettled([
      apiGet<Growth>("/api/v1/marketing/growth-engine"),
      apiGet<Attribution>("/api/v1/marketing/growth-engine/attribution?days=30"),
    ]).then(([overview, ledger]) => {
      if (cancelled) return;
      if (overview.status === "fulfilled") setGrowth(overview.value);
      else setError(overview.reason instanceof Error ? overview.reason.message : "Could not load Growth Engine.");
      if (ledger.status === "fulfilled") setAttribution(ledger.value);
      else setSecondaryError("Campaign attribution cannot be verified right now.");
      setLoading(false);
    });
    return () => { cancelled = true; };
  }, []);

  async function savePlan() {
    if (saving || !growth) return;
    setSaving(true); setMessage(""); setError("");
    try {
      const result = await apiPost<SavedPlan>("/api/v1/marketing/growth-engine/plan", {});
      setMessage(result.message + " Reference: " + result.plan_id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save campaign plan.");
    } finally {
      setSaving(false);
    }
  }

  async function checkMeta() {
    setCheckingMeta(true); setSecondaryError("");
    try {
      setMeta(await apiGet<Meta>("/api/v1/marketing/growth-engine/meta?days=7"));
    } catch (err) {
      setSecondaryError(err instanceof Error ? err.message : "Meta account insights unavailable.");
    } finally {
      setCheckingMeta(false);
    }
  }

  if (loading) return <EmptyState message="Reading Alex's live diary, quotations and marketing records…" />;
  if (!growth) return <EmptyState message={error || "Growth Engine data is unavailable. No values have been estimated."} />;

  return (
    <div className="space-y-4 pb-16">
      <div className="rounded-2xl border border-[#eab308]/40 bg-[#1a1a1a] p-5 text-white">
        <p className="text-xs font-semibold uppercase tracking-[0.18em] text-[#eab308]">SurfaceCoat · Alex</p>
        <h1 className="mt-2 text-2xl font-semibold">Growth Engine</h1>
        <p className="mt-2 max-w-2xl text-sm text-white/80">
          Turn faded driveways into genuine demand. Plan bold Facebook and Instagram tests based on our working areas, spare diary capacity and actual saved business data.
        </p>
        <div className="mt-4 flex flex-wrap gap-2">
          <span className="rounded-full border border-[#eab308]/40 bg-[#eab308]/10 px-3 py-2 text-xs font-semibold text-[#eab308]">Approval-only · no ad spend</span>
          <span className="rounded-full border border-white/25 px-3 py-2 text-xs">Focus: {growth.focus_area ?? "No eligible area yet"}</span>
        </div>
        <div className="mt-4 flex flex-wrap gap-2">
          <button type="button" onClick={() => void savePlan()} disabled={saving}
            className="min-h-11 rounded-xl bg-[#eab308] px-4 py-3 text-sm font-bold text-[#1a1a1a] disabled:opacity-60">
            {saving ? "Saving plan…" : "Save Alex's campaign plan"}
          </button>
          <Link href="/dashboard/marketing/budget" className="flex min-h-11 items-center rounded-xl border border-white/25 px-4 py-3 text-sm font-semibold text-white">
            Review budget limits
          </Link>
        </div>
        <p className="mt-3 text-xs text-white/65">Saving a plan creates an internal review record only. It will not launch a campaign, contact anyone or spend money.</p>
        <p className="mt-2 text-xs text-white/75">Owner weekly cap: {gbp(growth.owner_controls.weekly_limit_gbp)} · Paid campaigns: {growth.owner_controls.live_paid_spend_approved ? "policy enabled; campaign-level approval still required" : "disabled"}</p>
        {growth.owner_controls.emergency_pause_all && <p className="mt-2 font-semibold text-red-300">Emergency marketing pause is active.</p>}
      </div>

      {error && <p role="alert" className="rounded-xl border border-red-300 bg-red-50 p-3 text-sm text-red-900">{error}</p>}
      {message && <p role="status" className="rounded-xl border border-emerald-300 bg-emerald-50 p-3 text-sm text-emerald-900">{message}</p>}

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatCard label="Spare diary slots" value={String(growth.global_capacity.spare_slots)} hint={"Next " + growth.global_capacity.horizon_days + " days"} />
        <StatCard label="Booked slots" value={String(growth.global_capacity.booked_slots)} hint="Recorded in diary" />
        <StatCard label="Weekly test scenario" value={gbp(growth.budget_scenario.suggested_weekly_gbp)} hint="Not approved spend" />
        <StatCard label="Daily scenario" value={gbp(growth.budget_scenario.suggested_daily_gbp)} hint="Bounded by policy" />
      </div>

      <MarketingCard title="Where Alex should focus">
        <p className="mb-3 text-xs text-slate-600">{growth.global_capacity.note} Areas use recorded diary capacity and enquiries, not invented Meta audience demand.</p>
        {growth.areas.length === 0
          ? <p className="text-sm text-slate-600">No active service territories available. Review the territory configuration.</p>
          : <div className="grid gap-2 sm:grid-cols-2">
              {growth.areas.slice(0, 8).map(area => (
                <div key={area.territory_code} className="rounded-xl border border-slate-200 bg-slate-50 p-3">
                  <div className="flex items-start justify-between gap-2">
                    <strong className="text-sm">{area.territory_name}</strong>
                    <span className={"rounded-full px-2 py-1 text-[10px] font-semibold " + (area.eligible_for_test ? "bg-emerald-100 text-emerald-900" : "bg-slate-200 text-slate-700")}>
                      {area.eligible_for_test ? "Test candidate" : "Hold"}
                    </span>
                  </div>
                  <p className="mt-2 text-xs text-slate-600">Upcoming visits: {area.upcoming_appointments} · Allocated free slots: {area.allocated_spare_slots}</p>
                  <p className="mt-1 text-xs text-slate-600">Recent enquiries: {area.recent_enquiries} · Quotes: {area.recent_quotations}</p>
                  {area.cluster_with_existing_work && <p className="mt-2 text-xs font-semibold text-emerald-800">Existing work nearby: possible route-cluster opportunity</p>}
                </div>
              ))}
            </div>
        }
      </MarketingCard>

      <MarketingCard title="Broad-interest advertising strategy">
        <p className="text-sm font-medium">Sell the transformation, not the trade name.</p>
        <div className="mt-3 space-y-2 text-xs text-slate-700">
          <p><strong>Targeting:</strong> {growth.strategy.targeting}</p>
          <p><strong>Goal:</strong> {growth.strategy.objective}</p>
          <p><strong>Testing:</strong> {growth.strategy.testing}</p>
          <p><strong>Volume offer:</strong> {growth.strategy.offer}</p>
          <p><strong>Retargeting:</strong> {growth.strategy.retargeting}</p>
        </div>
      </MarketingCard>

      <MarketingCard title="Five creative tests, ready for real footage">
        {growth.creatives.length === 0 ? (
          <p className="text-sm text-slate-600">No geographic target is eligible for a paid test. Creative recommendations will appear when the diary and territory data support them.</p>
        ) : (
          <div className="space-y-3">
            {growth.creatives.map((creative, index) => (
              <details key={creative.id} className="group rounded-xl border border-slate-200 bg-slate-50 p-4" open={index === 0}>
                <summary className="cursor-pointer font-semibold">
                  <span className="mr-2 text-xs font-semibold text-amber-700">TEST {index + 1}</span>
                  {creative.headline}
                </summary>
                <p className="mt-2 text-xs font-semibold uppercase tracking-wide text-slate-500">{creative.framework} · Hypothesis only</p>
                <p className="mt-3 text-sm text-slate-800">{creative.copy}</p>
                <p className="mt-2 text-xs text-slate-700"><strong>Visual:</strong> {creative.creative}</p>
                <p className="mt-2 text-xs text-slate-700"><strong>Test question:</strong> {creative.hypothesis}</p>
                <p className="mt-2 text-xs text-slate-600">Measure: {creative.kpi.replaceAll("_", " ")} · CTA: {creative.cta}</p>
                <p className="mt-2 text-xs font-semibold text-amber-800">Real, permission-cleared images and owner approval are required.</p>
              </details>
            ))}
          </div>
        )}
      </MarketingCard>

      <MarketingCard title="Alex's evidence library">
        <p className="text-xs text-slate-600">Learning from imported real posts and sourced competitor information. These are research leads, not proven winning adverts.</p>
        <div className="mt-3 grid gap-3 sm:grid-cols-2">
          <div className="rounded-xl bg-slate-50 p-3">
            <p className="font-semibold">Organic creative signals</p>
            <p className="mt-1 text-xs text-slate-600">Posts analysed: {growth.organic_learning.posts_analysed}</p>
            {Object.keys(growth.organic_learning.observed_angles).length ? (
              <div className="mt-2 flex flex-wrap gap-2">
                {Object.entries(growth.organic_learning.observed_angles).map(([angle, count]) =>
                  <span key={angle} className="rounded-full bg-white px-2 py-1 text-[11px]">{angle.replaceAll("_", " ")}: {count}</span>)}
              </div>
            ) : <p className="mt-2 text-xs text-slate-500">No labelled organic creative data yet.</p>}
            {growth.organic_learning.boost_candidates.slice(0, 3).map(item =>
              <p key={item.post_id} className="mt-2 text-xs text-slate-700">{item.platform}: {item.recommendation} ({item.confidence} confidence)</p>)}
          </div>
          <div className="rounded-xl bg-slate-50 p-3">
            <p className="font-semibold">Recorded competitor research</p>
            {growth.competitor_research.findings.length ? growth.competitor_research.findings.slice(0, 4).map(item =>
              <div key={item.competitor_name + (item.territory_code || "")} className="mt-2 text-xs text-slate-700">
                <strong>{item.competitor_name}</strong>
                <p>{item.source_name} · {item.summary}</p>
                {item.source_url?.startsWith("https://") &&
                  <a href={item.source_url} target="_blank" rel="noopener noreferrer" className="font-semibold underline">See source</a>}
              </div>) : <p className="mt-2 text-xs text-slate-500">No verified competitor findings stored yet.</p>}
          </div>
        </div>
        <p className="mt-3 text-xs text-amber-800">Creative experiments still require approved real photos, comparable data and sufficient conversion samples before Alex can call a winner.</p>
      </MarketingCard>

      <MarketingCard title="Paid-job attribution, not vanity clicks">
        {secondaryError && <p role="alert" className="mb-3 text-xs text-red-700">{secondaryError}</p>}
        {!attribution ? (
          <p className="text-sm text-slate-500">CRM attribution is unavailable. No profitability figures are being fabricated.</p>
        ) : (
          <>
            <p className="mb-3 text-xs text-slate-600">{attribution.window_days}-day source-linked review. Multi-campaign quotes excluded from exclusive credit: {attribution.ambiguous_quotation_count}.</p>
            {attribution.campaigns.length === 0 ? <p className="text-sm text-slate-600">No recorded Meta campaigns yet.</p> :
              <div className="space-y-3">
                {attribution.campaigns.slice(0, 12).map(campaign => (
                  <div key={campaign.campaign_id} className="rounded-xl border border-slate-200 p-3">
                    <p className="font-semibold">{campaign.name}</p>
                    <p className="mt-1 text-xs text-slate-500">{campaign.simulation_only ? "Simulation only" : campaign.status}</p>
                    <div className="mt-2 grid grid-cols-2 gap-3 text-xs">
                      <span>Linked leads: <strong>{campaign.verified_linked_enquiries}</strong></span>
                      <span>Matched quotes: <strong>{campaign.uniquely_attributed_quotes}</strong></span>
                      <span>Accepted quotes: <strong>{campaign.accepted_quotes_current_status}</strong></span>
                      <span>Completed paid jobs: <strong>{campaign.completed_jobs_with_recorded_payments}</strong></span>
                    </div>
                    <p className="mt-2 text-sm font-semibold">Recorded linked payments: {gbp(campaign.recorded_collected_revenue_gbp)}</p>
                  </div>
                ))}
              </div>}
            <p className="mt-3 text-xs text-amber-800">{attribution.warning}</p>
          </>
        )}
      </MarketingCard>

      <MarketingCard title="Meta's actual advertising data">
        <p className="text-xs text-slate-600">This checks live campaign-level spend, impressions and clicks. It does not spend money or launch an ad.</p>
        <button type="button" onClick={() => void checkMeta()} disabled={checkingMeta}
          className="mt-3 min-h-11 rounded-xl bg-[#1a1a1a] px-4 py-2 text-sm font-semibold text-white disabled:opacity-50">
          {checkingMeta ? "Checking Meta…" : "Load live Meta insights"}
        </button>
        {meta && !meta.ok && <p className="mt-3 text-xs text-amber-800">{meta.reason || "Meta is not connected."}</p>}
        {meta?.ok && (
          <div className="mt-4">
            <p className="text-sm font-semibold">Platform-reported 7-day spend: {meta.account_currency === "GBP" ? gbp(meta.total_spend_gbp) : (meta.total_spend_account_currency ?? "Unknown") + " " + (meta.account_currency ?? "currency unknown")}</p>
            {meta.campaigns.length === 0 ? <p className="mt-2 text-xs text-slate-600">No reported campaigns in this period.</p> : (
              <div className="mt-2 space-y-2">
                {meta.campaigns.map(c => <div key={c.campaign_id} className="rounded-lg bg-slate-50 p-3 text-xs">
                  <strong>{c.campaign_name}</strong>
                  <p className="mt-1">Spend: {meta.account_currency === "GBP" ? gbp(c.spend_account_currency) : c.spend_account_currency + " " + (meta.account_currency ?? "")} · Impressions: {c.impressions.toLocaleString("en-GB")} · Clicks: {c.clicks.toLocaleString("en-GB")}</p>
                  <p>Click-through rate: {c.click_through_rate_percent ?? "Not available"}{c.click_through_rate_percent ? "%" : ""}</p>
                </div>)}
              </div>
            )}
            {meta.account_currency === "GBP" && meta.total_spend_gbp != null &&
                Number(meta.total_spend_gbp) > Number(growth.owner_controls.weekly_limit_gbp) && (
                <p className="mt-2 rounded-lg bg-red-50 p-3 text-xs font-semibold text-red-800">
                  Warning: Meta-reported 7-day spend exceeds the recorded weekly cap. Investigate delivery and billing. No external changes were made.
                </p>
              )}
            {meta.possibly_truncated && <p className="mt-2 text-xs text-amber-800">More pages may exist. This report is truncated; do not use this total for budget decisions.</p>}
            <p className="mt-2 text-xs text-slate-600">{meta.warning}</p>
          </div>
        )}
        <Link href="/dashboard/marketing/integrations" className="mt-3 inline-flex text-xs font-semibold underline">Manage Meta integration</Link>
      </MarketingCard>
      <p className="rounded-xl border border-white/10 p-3 text-xs text-white/65">
        Alex can recommend a strategy and save a draft. Ad activation, spending, customer messages and publishing remain behind explicit business approvals. Unconnected data is reported as unavailable, not guessed.
      </p>
    </div>
  );
}

function StatCard({ label, value, hint }: { label: string; value: string; hint: string }) {
  return <div className="rounded-xl border border-white/10 bg-white p-4 text-[#1a1a1a]">
    <p className="text-xs text-slate-600">{label}</p>
    <p className="mt-2 text-xl font-semibold">{value}</p>
    <p className="mt-1 text-[11px] text-slate-500">{hint}</p>
  </div>;
}
