"use client";

import { useEffect, useState } from "react";
import { apiGet, apiPatch } from "@/lib/api";
import { getToken } from "@/lib/auth-client";

type FollowUp = { id: string; kind: string; title: string; due_at: string | null; customer_name: string; draft: string | null; service_messages_allowed: boolean; requires_owner_review: boolean };

type Customer = {
  id: string;
  full_name: string;
  email: string;
  phone: string | null;
  source: string | null;
  created_at: string;
};

type Enquiry = {
  id: string;
  intention: string | null;
  priority: string;
  callback_status: string;
  callback_preferred_time: string | null;
  callback_outcome: string | null;
  email_delivery: string;
  utm_source: string | null;
  utm_campaign: string | null;
};

const INTENTION_LABELS: Record<string, string> = {
  ready_to_book: "Ready to book",
  callback_requested: "Callback requested",
  estimate_requested: "Estimate requested",
};

export default function CustomersPage() {
  const [followups, setFollowups] = useState<FollowUp[] | null>(null);
  const [followupError, setFollowupError] = useState(false);
  async function refreshFollowups() {
    try {
      setFollowups(await apiGet<FollowUp[]>("/api/v1/crm/follow-ups", getToken() ?? undefined));
      setFollowupError(false);
    } catch {
      setFollowupError(true);
    }
  }
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [enquiries, setEnquiries] = useState<Enquiry[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [search,setSearch]=useState("");
  const [page,setPage]=useState(0);
  const [loading,setLoading]=useState(false);
  const visibleCustomers=customers;
  useEffect(()=>{let active=true;setLoading(true);const timer=setTimeout(()=>{apiGet<Customer[]>(`/api/v1/crm/customers?limit=50&offset=${page*50}&search=${encodeURIComponent(search)}`).then(rows=>{if(active){setCustomers(rows);setError(null)}}).catch(()=>{if(active)setError("Could not load customers.")}).finally(()=>{if(active)setLoading(false)});},250);return()=>{active=false;clearTimeout(timer)}},[search,page]);
  const [outcome, setOutcome] = useState<Record<string, string>>({});

  useEffect(() => {
    const token = getToken();
    if (!token) return;
    void refreshFollowups();
    apiGet<Enquiry[]>("/api/v1/crm/enquiries", token)
      .then(setEnquiries)
      .catch(() => setError("Could not load enquiries."));
  }, []);

  async function saveCallback(enquiry: Enquiry, completed: boolean) {
    const note = (outcome[enquiry.id] || enquiry.callback_outcome || "").trim();
    if (note.length < 2) {
      setError("Add a short note about the callback.");
      return;
    }
    const updated = await apiPatch<Enquiry>(`/api/v1/crm/enquiries/${enquiry.id}/callback`, {
      completed,
      outcome: note,
    });
    void refreshFollowups();
    setEnquiries((rows) => rows.map((row) => (row.id === updated.id ? { ...row, ...updated } : row)));
  }

  return (
    <div>
      <h1 className="text-2xl font-semibold text-emerald-950 portal-department-title">Customers</h1>
      <p className="mt-2 text-sm text-slate-600">CRM records with deduplication by email.</p>
      {error && <p className="mt-4 text-sm text-amber-700">{error}</p>}
      <section className="mt-6 rounded-2xl border bg-white p-4 text-slate-900">
        <h2 className="text-lg font-semibold">Customer follow-up queue</h2>
        <p className="mt-1 text-sm text-slate-600">New quote requests receive an automatic acknowledgement. Review employee reply drafts in Approvals before sending.</p>
        {followupError ? <p role="alert" className="mt-3 text-sm text-red-700">Could not load follow-ups. <button onClick={() => void refreshFollowups()} className="underline">Retry</button></p> : followups === null ? <p className="mt-3 text-sm">Loading follow-ups…</p> : followups.length === 0 ? <p className="mt-3 text-sm">No open follow-ups.</p> : (
          <ul className="mt-4 grid gap-3 md:grid-cols-2">
            {followups.map((task) => <li key={task.id} className="min-w-0 rounded-xl border p-3">
              <p className="font-semibold">{task.customer_name}</p>
              <p className="text-sm">{task.title}</p>
              <p className="mt-1 text-xs text-slate-600">{task.due_at ? new Date(task.due_at).toLocaleString("en-GB", { timeZone: "Europe/London" }) : "No deadline recorded"}</p>
              {task.draft ? <p className="mt-3 rounded-lg bg-slate-50 p-3 text-sm">{task.draft}</p> : <p className="mt-3 text-sm text-amber-800">Service messaging permission not recorded.</p>}
            </li>)}
          </ul>
        )}
      </section>
      <label className="mt-6 block text-sm">Find customer<input value={search} onChange={e=>{setSearch(e.target.value);setPage(0)}} className="mt-1 w-full rounded-lg border p-3" placeholder="Name, email or phone"/></label>
      <div className="mt-3 flex items-center gap-3"><button disabled={loading||page===0} onClick={()=>setPage(p=>p-1)} className="min-h-11 rounded border px-3 disabled:opacity-40">Previous</button><span className="text-sm">Page {page+1}{loading?" · Loading…":""}</span><button disabled={loading||customers.length<50} onClick={()=>setPage(p=>p+1)} className="min-h-11 rounded border px-3 disabled:opacity-40">Next</button></div>
      {visibleCustomers.length === 0 ? (
        <p className="mt-8 text-sm text-slate-500">No matching customers (check loading errors).</p>
      ) : (
        <div className="overflow-x-auto"><table className="mt-4 w-full text-left text-sm">
          <thead>
            <tr className="border-b text-slate-500">
              <th className="py-2">Name</th>
              <th>Email</th>
              <th>Phone</th>
              <th>Source</th>
            </tr>
          </thead>
          <tbody>
            {visibleCustomers.map((c) => (
              <tr key={c.id} className="border-b">
                <td className="py-2 font-medium">{c.full_name}</td>
                <td>{c.email}</td>
                <td>{c.phone ?? "—"}</td>
                <td>{c.source ?? "—"}</td>
              </tr>
            ))}
          </tbody>
        </table></div>
      )}

      <h2 className="mt-12 text-xl font-semibold text-emerald-950">Quotation requests</h2>
      <p className="mt-2 text-sm text-slate-600">
        Ready to book, callback requested, or estimate requested. A callback stays open until you record the outcome.
      </p>
      {enquiries.length === 0 ? (
        <p className="mt-6 text-sm text-slate-500">No quotation requests yet.</p>
      ) : (
        <ul className="mt-6 space-y-4">
          {enquiries.map((enquiry) => (
            <li key={enquiry.id} className="rounded-md border p-4 text-sm">
              <p className="font-medium">
                {INTENTION_LABELS[enquiry.intention ?? ""] ?? "Quotation"} · {enquiry.priority}
              </p>
              <p className="mt-1 text-slate-600">
                {enquiry.utm_source ?? "website"}
                {enquiry.utm_campaign ? ` · ${enquiry.utm_campaign}` : ""}
                {enquiry.intention === "estimate_requested" ? ` · email ${enquiry.email_delivery.split("_").join(" ")}` : ""}
              </p>
              {enquiry.intention === "callback_requested" && (
                <div className="mt-3 space-y-2">
                  <p>
                    {enquiry.callback_preferred_time ?? "No time given"} · {enquiry.callback_status.split("_").join(" ")}
                  </p>
                  <label className="block">
                    Outcome
                    <input
                      value={outcome[enquiry.id] ?? enquiry.callback_outcome ?? ""}
                      onChange={(event) =>
                        setOutcome((current) => ({ ...current, [enquiry.id]: event.target.value }))
                      }
                      className="mt-1 w-full rounded-md border px-3 py-2"
                    />
                  </label>
                  <button
                    type="button"
                    className="rounded-md bg-emerald-900 px-3 py-2 text-white"
                    onClick={() => void saveCallback(enquiry, true)}
                  >
                    Mark callback complete
                  </button>
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}