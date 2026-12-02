"use client";

import { useEffect, useState } from "react";
import { apiGet } from "@/lib/api";
import { getToken } from "@/lib/auth-client";
import { withLoadError } from "@/lib/load-errors";

type Job = {
  reference: string;
  status: string;
  drying_status: string;
  seven_day_target_date: string | null;
  seven_day_at_risk: boolean | null;
};

type CoatingQueue = { today_uk: string; jobs: Array<{
  reference: string; status: string; seven_day_target_date: string | null;
  preparation_completed_at: string; drying_status: string;
  coating_appointment_at: string | null; appointment_status: string | null;
  weather_suitable_at_last_record: boolean | null;
}>; counts: Record<string, number>; truncated: boolean; basis: string };

export default function WashPendingPage() {
  const [jobs, setJobs] = useState<Job[]>([]);
  const [risk, setRisk] = useState<CoatingQueue | null>(null);
  const [riskError, setRiskError] = useState(false);

  useEffect(() => {
    const token = getToken();
    if (!token) return;
    apiGet<Job[]>("/api/v1/jobs/wash-pending-coat", token).then(setJobs).catch(withLoadError(() => setJobs([])));
    apiGet<CoatingQueue>("/api/v1/analytics/coating-deadlines", token)
      .then(setRisk)
      .catch(() => setRiskError(true));
  }, []);

  return (
    <div>
      <h1 className="text-2xl font-semibold text-emerald-950">Washed — awaiting coating</h1>
      <p className="mt-2 text-sm text-slate-600">Priority queue by seven-day target and weather windows.</p>
      <section className="mt-6 rounded-xl border border-emerald-900/20 bg-white p-4 shadow-sm sm:p-5">
        <h2 className="font-semibold text-emerald-950">Seven-day coating risk</h2>
        <p className="mt-1 text-xs text-slate-600">Recorded preparation dates and appointments only. Weather flags may be stale and are not live forecasts.</p>
        {riskError ? <p role="alert" className="mt-3 text-sm text-red-800">Deadline intelligence unavailable. No urgency score is being guessed.</p>
          : !risk ? <p role="status" className="mt-3 text-sm">Checking the job diary…</p>
          : <>
            <div className="mt-4 flex flex-wrap gap-2 text-xs font-medium">
              {Object.entries(risk.counts).map(([state, count]) => <span key={state} className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2">{state.replaceAll("_", " ")}: {count}</span>)}
            </div>
            {risk.jobs.length === 0 ? <p className="mt-3 text-sm text-slate-600">No recorded two-visit jobs awaiting their coating stage.</p>
              : <div className="mt-3 space-y-2">
                {risk.jobs.map(item => <article key={item.reference} className={"rounded-lg border p-3 text-sm " + (item.status === "overdue" || item.status === "due_soon_weather_flagged" ? "border-amber-300 bg-amber-50" : "border-slate-200")}>
                  <div className="flex flex-wrap justify-between gap-2">
                    <strong>{item.reference}</strong><span className="font-medium">{item.status.replaceAll("_", " ")}</span>
                  </div>
                  <p className="mt-1">Target: {item.seven_day_target_date ?? "Missing target"} · Drying: {item.drying_status.replaceAll("_", " ")}</p>
                  <p className="mt-1 text-xs text-slate-600">{item.coating_appointment_at ? "Recorded visit: " + item.coating_appointment_at + " (" + item.appointment_status + ")" : "No recorded future coating appointment"}</p>
                </article>)}
              </div>}
            {risk.truncated && <p className="mt-2 text-xs text-amber-800">The queue is limited to the first 100 jobs.</p>}
            <p className="mt-3 text-xs leading-relaxed text-slate-600">{risk.basis}</p>
          </>}
      </section>
      {jobs.length === 0 ? (
        <p className="mt-8 text-sm text-slate-500">No driveways awaiting coating.</p>
      ) : (
        <ul className="mt-6 space-y-3">
          {jobs.map((j) => (
            <li
              key={j.reference}
              className={`rounded-lg border p-4 text-sm ${j.seven_day_at_risk ? "border-red-300 bg-red-50" : ""}`}
            >
              <div className="font-semibold">{j.reference}</div>
              <div>Drying: {j.drying_status}</div>
              {j.seven_day_target_date && <div>Target date: {j.seven_day_target_date}</div>}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}