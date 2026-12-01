"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { apiPost } from "@/lib/api";
import { useApi } from "@/lib/use-api";

type Outcome = {result:string;notes:string;evidence_reference:string;basis:string};
type Work = {outcome:Outcome|null;id: string; title: string; agent: string; status: string; attempts: number; result: null | {summary?: string; error?: string; items?: {title: string; detail: string; href: string}[]; evidence?: unknown; campaign_id?: string; plan?: {launch_blockers?: string[]; research_status?: string; budget?: {total_gbp: string; safety_buffer_pct: string}; scenarios?: Record<string, {forecast: {reach: string; enquiries: string; jobs: string; fulfillable_jobs: string}}>}}};
export function EmployeeWork() {
  const {data, loading, error, reload} = useApi<Work[]>("/api/v1/business-director/employee-work");
  useEffect(() => {const timer = setInterval(() => {if (!document.hidden) reload();}, 15000); return () => clearInterval(timer);}, [reload]);
  return <section className="rounded-2xl border border-white/10 bg-[#202422] p-4 text-white">
    <div className="flex items-center justify-between gap-3"><h2 className="font-semibold">Employee work</h2><button onClick={reload} className="rounded border border-white/30 px-3 py-2 text-sm">Refresh</button></div>
    {error ? <p role="alert">Could not load employee work. Refresh to retry.</p> : loading && !data ? <p>Loading…</p> : !data?.length ? <p className="mt-2 text-sm text-white/60">No saved work yet. Ask your employees in Telegram to prepare a campaign or review finances and operations.</p> : data.map(item => <details key={item.id} className="mt-3 rounded-lg bg-white/5 p-3">
      <summary className="cursor-pointer">{item.title} <span className="text-amber-300">· {item.status.replaceAll("_", " ")}</span></summary>
      <p className="mt-3 text-sm">{item.result?.summary ?? item.result?.error ?? `Waiting for execution. Attempts: ${item.attempts}.`}</p>
      {item.result?.plan?.budget && <p className="mt-2 text-sm">Proposed seven-day budget: £{item.result.plan.budget.total_gbp}. Safety buffer: {item.result.plan.budget.safety_buffer_pct}%. No spend authorised.</p>}
      {item.result?.plan?.scenarios && <div className="mt-3 overflow-x-auto"><p className="text-xs text-white/60">Illustrative assumptions, not Meta estimates or guaranteed outcomes.</p><table className="mt-2 w-full text-left text-xs"><thead><tr><th>Scenario</th><th>Reach</th><th>Enquiries</th><th>Demand</th><th>Capacity-limited jobs</th></tr></thead><tbody>{Object.entries(item.result.plan.scenarios).map(([name, s]) => <tr key={name}><td className="py-2 pr-2">{name.replaceAll("_", " ")}</td><td>{s.forecast.reach}</td><td>{s.forecast.enquiries}</td><td>{s.forecast.jobs}</td><td>{s.forecast.fulfillable_jobs}</td></tr>)}</tbody></table></div>}
      {item.result?.plan?.launch_blockers && <><h3 className="mt-3 text-sm font-semibold">Before launch</h3><ul className="list-disc pl-5 text-sm">{item.result.plan.launch_blockers.map(b => <li key={b}>{b}</li>)}</ul></>}
      {item.result?.items?.map((action, i) => <Link key={i} href={action.href} className="mt-3 block rounded-lg border border-white/20 p-3"><strong className="text-sm">{action.title}</strong><p className="mt-1 text-sm text-white/70">{action.detail}</p></Link>)}
      {item.result?.evidence != null && <details className="mt-3"><summary className="cursor-pointer text-sm">Saved evidence</summary><pre className="mt-2 max-h-80 overflow-auto whitespace-pre-wrap break-words text-xs">{JSON.stringify(item.result.evidence, null, 2)}</pre></details>}
      {item.result?.campaign_id && <Link className="mt-3 inline-block text-sm underline" href="/dashboard/advertising">Review saved campaign</Link>}
      {item.status === "completed" && <OutcomeReview id={item.id} outcome={item.outcome} reload={reload} />}
      <p className="mt-2 break-all text-xs text-white/50">Reference: {item.id}</p>
    </details>)}
  </section>;
}

function OutcomeReview({id,outcome,reload}:{id:string;outcome:Outcome|null;reload:()=>void}){
 const [result,setResult]=useState("inconclusive"); const [notes,setNotes]=useState(""); const [evidence,setEvidence]=useState(""); const [message,setMessage]=useState(""); const [busy,setBusy]=useState(false);
 async function save(){setBusy(true);try{await apiPost(`/api/v1/business-director/employee-work/${id}/outcome`,{result,notes,evidence_reference:evidence});setMessage("Outcome saved for future employee reviews.");reload();}catch{setMessage("Could not save outcome. Check your permissions and try again.");}finally{setBusy(false);}}
 return <details className="mt-3 rounded border border-white/20 p-3"><summary>Review what happened {outcome?`· ${outcome.result.replaceAll("_"," ")}`:""}</summary>{outcome&&<p className="mt-2 text-sm">Owner reported: {outcome.notes} · Evidence: {outcome.evidence_reference}</p>}<label className="mt-3 block text-sm">Result<select value={result} onChange={e=>setResult(e.target.value)} className="ml-2 rounded bg-[#222] p-2">{["helpful","not_helpful","not_used","inconclusive"].map(x=><option key={x} value={x}>{x.replaceAll("_"," ")}</option>)}</select></label><label className="mt-2 block text-sm">What happened?<textarea value={notes} maxLength={2000} onChange={e=>setNotes(e.target.value)} className="mt-1 w-full rounded bg-black/30 p-2"/></label><label className="mt-2 block text-sm">Supporting job, quote or campaign reference<input value={evidence} maxLength={200} onChange={e=>setEvidence(e.target.value)} className="mt-1 w-full rounded bg-black/30 p-2"/></label><button disabled={busy||notes.trim().length<10||evidence.trim().length<3} onClick={()=>void save()} className="mt-3 rounded border px-3 py-2 disabled:opacity-50">Save outcome review</button><p role="status" className="mt-2 text-sm">{message}</p></details>;
}
