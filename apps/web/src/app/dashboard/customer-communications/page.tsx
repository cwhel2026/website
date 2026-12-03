"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { apiGet } from "@/lib/api";
import { getToken } from "@/lib/auth-client";

type DeliveryStatus = "sent" | "queued" | "failed" | "cancelled" | "sending_unconfirmed" | "missing_outbox" | "unknown";
type RecordItem = {
  enquiry_id: string;
  quotation_reference: string | null;
  customer_name: string;
  intention: string;
  created_at: string;
  email_status: DeliveryStatus;
  email_requires_review: boolean;
  followups_open: number;
  followup_overdue: boolean;
};
type Report = {
  as_of: string;
  sampled_requests: number;
  total_eligible_requests: number;
  truncated: boolean;
  email_status_counts: Record<DeliveryStatus, number>;
  open_followups_in_sample: number;
  overdue_followups_in_sample: number;
  records: RecordItem[];
  basis: string;
};
const statusLabels: Record<DeliveryStatus, string> = {
  sent: "Sent (Gmail API acknowledged)",
  queued: "Queued",
  failed: "Failed, review Gmail Sent",
  cancelled: "Cancelled",
  sending_unconfirmed: "Send uncertain, check Gmail",
  missing_outbox: "No saved email evidence",
  unknown: "Unknown",
};
function readable(value: string) { return value.replaceAll("_", " "); }

export default function CustomerCommunicationsPage() {
  const [report, setReport] = useState<Report | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [refresh, setRefresh] = useState(0);
  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    const token = getToken();
    if (!token) {
      setError("Please sign in to review customer communications.");
      setLoading(false);
      return;
    }
    apiGet<Report>("/api/v1/communications-health?limit=30", token)
      .then(data => { if (active) setReport(data); })
      .catch(err => { if (active) setError(err instanceof Error ? err.message : "Communication evidence unavailable"); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [refresh]);
  return <main className="mx-auto max-w-5xl space-y-5 pb-20">
    <header>
      <p className="text-xs font-bold uppercase tracking-widest text-amber-500">SurfaceCoat / Sales</p>
      <h1 className="mt-2 text-3xl font-bold">Customer communications</h1>
      <p className="mt-2 text-sm opacity-75">See which quotation enquiries have email delivery evidence and still need a follow-up. This page never sends messages or confirms appointments.</p>
    </header>
    <div className="flex flex-wrap items-center gap-3">
      <button className="min-h-11 rounded-xl border border-current/30 px-5 text-sm font-semibold disabled:opacity-50"
        disabled={loading} onClick={() => setRefresh(v => v + 1)}>Refresh evidence</button>
      <Link href="/dashboard/customers" className="text-sm underline">Open customers</Link>
      <Link href="/dashboard/quotations" className="text-sm underline">Open quotations</Link>
    </div>
    {loading && <p role="status">Loading saved customer requests…</p>}
    {error && <p role="alert" className="rounded-xl border border-red-500/40 p-4 text-sm">{error}</p>}
    {report && <div className="space-y-5">
      <dl className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {([
          ["Requests examined", report.sampled_requests],
          ["Emails acknowledged sent", report.email_status_counts.sent],
          ["Delivery needs review", report.email_status_counts.failed + report.email_status_counts.missing_outbox + report.email_status_counts.sending_unconfirmed],
          ["Overdue follow-ups", report.overdue_followups_in_sample],
        ] as [string, number][]).map(([label, count]) => <div key={label} className="rounded-2xl border border-current/15 p-4">
          <dt className="text-xs opacity-70">{label}</dt><dd className="mt-2 text-3xl font-bold">{count}</dd>
        </div>)}
      </dl>
      {report.truncated && <p className="text-sm text-amber-500">Showing the latest {report.sampled_requests} of {report.total_eligible_requests} eligible requests. Totals below cover only this sample.</p>}
      <section aria-label="Recent customer requests" className="space-y-3">
        <h2 className="text-lg font-semibold">Recent requests</h2>
        {report.records.length === 0 && <p className="rounded-xl border border-current/20 p-4 text-sm">No genuine saved requests in this report.</p>}
        {report.records.map(item => <article key={item.enquiry_id} className="rounded-2xl border border-current/20 p-4">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <h3 className="font-bold">{item.customer_name}</h3>
            <span className={item.email_requires_review ? "rounded-full border border-amber-500 px-3 py-1 text-xs text-amber-500" : "rounded-full border border-current/30 px-3 py-1 text-xs"}>
              {statusLabels[item.email_status]}
            </span>
          </div>
          <p className="mt-2 text-sm opacity-75">{item.quotation_reference ?? "No genuine quotation linked"} · {readable(item.intention)} · {new Date(item.created_at).toLocaleString("en-GB")}</p>
          <p className="mt-2 text-sm">{item.followups_open} open follow-up{item.followups_open === 1 ? "" : "s"}{item.followup_overdue ? " · Overdue action" : ""}</p>
          {item.quotation_reference && <Link className="mt-3 inline-flex min-h-11 items-center text-sm font-semibold underline" href={`/dashboard/quotations?search=${encodeURIComponent(item.quotation_reference)}`}>Review quotation</Link>}
        </article>)}
      </section>
      <p className="text-xs leading-relaxed opacity-70">{report.basis}</p>
      <p className="text-sm">A sent state means Google accepted the message, not proof the customer opened it. If delivery failed or is uncertain, check Gmail Sent before any manual retry to avoid duplicates.</p>
    </div>}
  </main>;
}
