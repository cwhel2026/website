"use client";

import { useEffect, useState } from "react";
import { apiGet } from "@/lib/api";
import { getToken } from "@/lib/auth-client";
import { gbp } from "@/lib/format";
import { withLoadError } from "@/lib/load-errors";

type Overview = {
  period_days: number;
  enquiries: number;
  quotations: number;
  revenue_collected_gbp: number;
  quoted_revenue_gbp: number;
  quote_conversion_rate: number;
};

type FunnelGroup = {
  postcode_district: string;
  service: string;
  matured_calculations: number;
  linked_submissions: number;
  calculation_link_percent: number | null;
  small_sample: boolean;
  data_quality_warning: boolean;
};
type Funnel = {
  period_days: number;
  matured_before: string;
  basis: string;
  current: { groups: FunnelGroup[]; truncated: boolean };
  previous: { groups: FunnelGroup[]; truncated: boolean };
};

function FunnelTable({ groups, label, truncated }: { groups: FunnelGroup[]; label: string; truncated: boolean }) {
  return (
    <div>
      <h3 className="mb-2 font-semibold">{label}</h3>
      {groups.length === 0 ? (
        <p className="text-sm text-white/70">No matured calculation journeys recorded for this period.</p>
      ) : (
        <div className="overflow-x-auto rounded-xl border border-white/15">
          <table className="w-full min-w-[480px] text-left text-sm">
            <thead className="bg-white/10 text-white/80"><tr>
              <th className="p-3">Area</th><th className="p-3">Service</th>
              <th className="p-3 text-right">Calculations</th>
              <th className="p-3 text-right">Linked quotes</th>
              <th className="p-3 text-right">Link rate</th>
            </tr></thead>
            <tbody>
              {groups.map((g) => <tr className="border-t border-white/10" key={g.postcode_district + ":" + g.service}>
                <td className="p-3 font-semibold">{g.postcode_district}</td>
                <td className="p-3">{g.service.replaceAll("-", " ")}</td>
                <td className="p-3 text-right tabular-nums">{g.matured_calculations}</td>
                <td className="p-3 text-right tabular-nums">{g.linked_submissions}</td>
                <td className="p-3 text-right tabular-nums">
                  {g.calculation_link_percent == null ? "Unknown" : g.calculation_link_percent + "%"}
                  {g.small_sample ? <span className="block text-xs text-amber-200">Small sample</span> : null}
                  {g.data_quality_warning ? <span className="block text-xs text-amber-200">Review data</span> : null}
                </td>
              </tr>)}
            </tbody>
          </table>
        </div>
      )}
      {truncated && <p className="mt-2 text-xs text-amber-200">Only the 30 busiest area/service combinations are shown.</p>}
    </div>
  );
}

export default function AnalyticsPage() {
  const [overview, setOverview] = useState<Overview | null>(null);
  const [funnelDays, setFunnelDays] = useState<7 | 30 | 90>(30);
  const [funnel, setFunnel] = useState<Funnel | null>(null);
  const [funnelError, setFunnelError] = useState(false);
  const [regional, setRegional] = useState<{ territories: Array<{ territory_code: string; estimated_profit_gbp: number }> } | null>(null);

  useEffect(() => {
    const token = getToken();
    if (!token) return;
    apiGet<Overview>("/api/v1/analytics/overview?days=30", token).then(setOverview).catch(withLoadError(() => setOverview(null)));
    apiGet<{ territories: Array<{ territory_code: string; estimated_profit_gbp: number }> }>(
      "/api/v1/analytics/regional",
      token,
    )
      .then(setRegional)
      .catch(withLoadError(() => setRegional(null)));
  }, []);

  useEffect(() => {
    const token = getToken();
    if (!token) {
      setFunnelError(true);
      return;
    }
    let active = true;
    setFunnel(null);
    setFunnelError(false);
    apiGet<Funnel>(`/api/v1/analytics/quote-funnel?days=${funnelDays}`, token)
      .then((data) => { if (active) setFunnel(data); })
      .catch(() => { if (active) setFunnelError(true); });
    return () => { active = false; };
  }, [funnelDays]);

  return (
    <div>
      <h1 className="text-2xl font-semibold text-emerald-950">Analytics</h1>
      <p className="mt-2 text-sm text-slate-600">Real records only — zeros when empty.</p>
      {overview && (
        <dl className="mt-6 grid gap-3 text-sm md:grid-cols-2">
          <div className="rounded border p-3">Enquiries: {overview.enquiries}</div>
          <div className="rounded border p-3">Quotations: {overview.quotations}</div>
          <div className="rounded border p-3">
            Collected revenue: £{Number(overview.revenue_collected_gbp).toFixed(2)}
          </div>
          <div className="rounded border p-3">
            Quoted revenue: £{Number(overview.quoted_revenue_gbp).toFixed(2)}
          </div>
          <div className="rounded border p-3">Conversion (quotes/enquiries): {overview.quote_conversion_rate}%</div>
        </dl>
      )}
      <section className="mt-8 rounded-2xl border border-white/15 bg-[#1c2422] p-4 text-white sm:p-6" aria-labelledby="quote-funnel-heading">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h2 id="quote-funnel-heading" className="text-lg font-semibold">Price calculation to saved quotation</h2>
            <p className="mt-1 text-sm text-white/65">First-party calculations only. No visitor tracking or inferred lost leads.</p>
          </div>
          <label className="flex items-center gap-2 text-sm">
            Reporting window
            <select className="min-h-11 rounded-lg border border-white/25 bg-[#1c2422] px-3 text-white"
              value={funnelDays} onChange={(event) => setFunnelDays(Number(event.target.value) as 7 | 30 | 90)}>
              <option value={7}>7 days</option><option value={30}>30 days</option><option value={90}>90 days</option>
            </select>
          </label>
        </div>
        {funnelError ? <p role="alert" className="mt-4 text-sm text-amber-200">Funnel evidence is unavailable. No figures are being estimated.</p>
          : !funnel ? <p role="status" className="mt-4 text-sm text-white/65">Loading recorded funnel evidence…</p>
          : <div className="mt-5 space-y-6">
            <FunnelTable label="Current period" groups={funnel.current.groups} truncated={funnel.current.truncated} />
            <FunnelTable label="Previous comparable period" groups={funnel.previous.groups} truncated={funnel.previous.truncated} />
            <p className="text-xs leading-relaxed text-white/65">{funnel.basis}</p>
          </div>}
      </section>
      {regional && (
        <section className="mt-8">
          <h2 className="font-semibold">Regional contribution (est.)</h2>
          <ul className="mt-2 text-sm">
            {regional.territories.map((t) => (
              <li key={t.territory_code}>
                {t.territory_code}: {gbp(t.estimated_profit_gbp)}
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}