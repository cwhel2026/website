"use client";
import { useState } from "react";
import { apiGet } from "@/lib/api";
import { useApi } from "@/lib/use-api";
type Plan={complete:boolean;reason?:string;basis?:string;visits:{start:string;end:string;appointment_type:string;travel_minutes:number}[]};
export function MultiDayPlan(){
 const {data:jobs}=useApi<{id:string;reference:string;status:string}[]>("/api/v1/jobs");
 const [id,setId]=useState("");const [plan,setPlan]=useState<Plan|null>(null);const [busy,setBusy]=useState(false);const [error,setError]=useState("");
 async function load(){setBusy(true);setError("");setPlan(null);try{setPlan(await apiGet<Plan>(`/api/v1/jobs/${id}/multi-day-plan`));}catch{setError("Plan unavailable. Check the job's location, status and live weather connection.");}finally{setBusy(false);}}
 return <section className="rounded-xl border p-4"><h2 className="font-semibold">Plan a larger job</h2><p className="text-sm">Split preparation and coating across working days. Proposals do not reserve dates.</p><select aria-label="Job to plan" value={id} onChange={e=>{setId(e.target.value);setPlan(null);}} className="mt-3 w-full rounded border bg-transparent p-2"><option value="">Choose an open job</option>{jobs?.filter(j=>!["completed","cancelled","on_hold"].includes(j.status)).map(j=><option key={j.id} value={j.id}>{j.reference}</option>)}</select><button disabled={busy||!id} onClick={()=>void load()} className="mt-3 rounded border px-4 py-3 disabled:opacity-50">{busy?"Checking forecast and diary…":"Find a multi-day plan"}</button>{error&&<p role="alert">{error}</p>}{plan&&!plan.complete&&<p className="mt-3">{plan.reason}</p>}{plan?.visits.map((v,i)=><p key={i} className="mt-3 rounded border p-3 text-sm">{v.appointment_type} · {new Date(v.start).toLocaleString("en-GB",{timeZone:"Europe/London"})} — {new Date(v.end).toLocaleTimeString("en-GB",{timeZone:"Europe/London"})}<br/>Travel allowance: {v.travel_minutes} minutes each side</p>)}{plan?.complete&&<p className="mt-3 text-sm">{plan.basis}</p>}</section>;
}
