"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { apiGet } from "@/lib/api";
import { getToken } from "@/lib/auth-client";

type WarningRecord = {
  invoice_number: string;
  status: string;
  invoice_total_gbp: string;
  locally_reported_paid_gbp: string;
  local_payment_event_total_gbp: string | null;
  warnings: string[];
};
type Summary = {
  sampled_issued_invoices: number;
  invoices_with_evidence_warnings: number;
  reported_paid_amount_sample_gbp: string;
  bank_verified_paid_amount_gbp: string | null;
  provider_verified_paid_amount_gbp: string | null;
  truncated_at: number | null;
  warning_records: WarningRecord[];
  warning_records_truncated: boolean;
  basis: string;
};
const descriptions: Record<string, string> = {
  invalid_payment_amount: "Invalid amount",
  invalid_or_negative_balance: "Negative or invalid balance",
  reported_overpayment: "Paid amount exceeds invoice total",
  paid_status_and_amount_disagree: "Paid status conflicts with the recorded total",
  part_paid_status_and_amount_disagree: "Part-paid status conflicts with the recorded total",
  open_status_but_fully_paid_amount: "Invoice still open despite fully paid recorded amount",
  local_payment_ledger_disagrees: "Payment events do not equal the invoice paid total",
  reported_payment_without_local_event: "Invoice reports money collected without a local payment event",
};
function money(value: string | null) {
  if (value === null) return "Not independently verified";
  return "£" + Number(value).toLocaleString("en-GB", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

export default function FinanceQualityPage() {
  const [data, setData] = useState<Summary | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    const token = getToken();
    if (!token) { setError("Please sign in to view reconciliation evidence."); return; }
    apiGet<Summary>("/api/v1/finance/insights/reconciliation/quality", token)
      .then(setData)
      .catch((err) => setError(err instanceof Error ? err.message : "Finance evidence unavailable."));
  }, []);
  return <div className="mx-auto max-w-5xl space-y-6 pb-12">
    <header>
      <p className="text-xs font-semibold uppercase tracking-widest text-emerald-800">SurfaceCoat / Finance</p>
      <h1 className="mt-2 text-3xl font-bold text-emerald-950">Reconciliation evidence</h1>
      <p className="mt-2 text-sm text-slate-700">
        Check that invoice payment figures and locally recorded payment events agree.
        This report does not prove funds arrived in Mettle, FreeAgent or GoCardless.
      </p>
    </header>
    {error && <p role="alert" className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-900">{error}</p>}
    {!data && !error && <p role="status" className="text-sm">Loading real invoice evidence…</p>}
    {data && <>
      <dl className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {[
          ["Issued invoices examined", String(data.sampled_issued_invoices)],
          ["Invoices needing review", String(data.invoices_with_evidence_warnings)],
          ["Locally reported paid amount", money(data.reported_paid_amount_sample_gbp)],
          ["Bank verified amount", money(data.bank_verified_paid_amount_gbp)],
          ["Provider verified amount", money(data.provider_verified_paid_amount_gbp)],
        ].map(([label, value]) => <div key={label} className="rounded-xl border border-slate-200 bg-white p-4">
          <dt className="text-xs text-slate-600">{label}</dt>
          <dd className="mt-2 text-lg font-semibold">{value}</dd>
        </div>)}
      </dl>
      <section className="rounded-2xl border border-slate-200 bg-white p-4 sm:p-6">
        <h2 className="text-lg font-semibold text-emerald-950">Records to review</h2>
        {data.warning_records.length === 0 ? <p className="mt-2 text-sm text-slate-700">No local invoice/payment inconsistencies found in the examined records. This is not evidence of bank settlement.</p>
          : <div className="mt-4 space-y-3">
              {data.warning_records.map((record) => <article key={record.invoice_number} className="rounded-xl border border-amber-200 bg-amber-50 p-4">
                <h3 className="font-semibold text-slate-900">{record.invoice_number} · {record.status.replaceAll("_", " ")}</h3>
                <p className="mt-1 text-sm text-slate-700">Invoice {money(record.invoice_total_gbp)} · Recorded paid {money(record.locally_reported_paid_gbp)}</p>
                <p className="mt-1 text-sm text-slate-700">Local payment events: {money(record.local_payment_event_total_gbp)}</p>
                <ul className="mt-2 list-inside list-disc text-xs text-amber-900">
                  {record.warnings.map((warning) => <li key={warning}>{descriptions[warning] ?? warning.replaceAll("_", " ")}</li>)}
                </ul>
              </article>)}
            </div>}
        {data.warning_records_truncated && <p className="mt-3 text-xs text-amber-800">Only the first 50 flagged records are shown.</p>}
        {data.truncated_at && <p className="mt-2 text-xs text-amber-800">Review limited to the latest {data.truncated_at} issued invoices. Totals refer only to the examined sample.</p>}
      </section>
      <p className="text-xs leading-relaxed text-slate-600">{data.basis}</p>
      <Link href="/dashboard/finance-hub" className="inline-flex min-h-11 items-center text-sm font-semibold underline">Return to Money hub</Link>
    </>}
  </div>;
}
