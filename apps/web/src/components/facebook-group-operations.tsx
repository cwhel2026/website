"use client";
import { useEffect, useState } from "react";
import { apiGet, apiPost } from "@/lib/api";

const BASE = "/api/v1/marketing/facebook-groups";
type State = {budget:{used:number;limit:number;remaining:number};pending_verification:number;priority_targets:Array<{area:string;town:string;category:string;known_groups:number;priority:number}>};
type Performance = {posts_recorded:number;groups:Array<{id:string;name:string;town:string|null;posts:number}>;enquiries_attributed:number|null;revenue_attributed:number|null};
type Opportunity = {areas:Array<{town:string;appointment_date:string;eligible_groups:Array<{name:string;facebook_url:string}>}>;unmatched_appointment_count:number};

export function FacebookGroupOperations() {
  const [state,setState] = useState<State|null>(null);
  const [perf,setPerf] = useState<Performance|null>(null);
  const [jobs,setJobs] = useState<Opportunity|null>(null);
  const [busy,setBusy] = useState(false);
  const [message,setMessage] = useState("");
  async function refresh() {
    try {
      const [s,p,j] = await Promise.all([
        apiGet<State>(BASE+"/discovery/state"),
        apiGet<Performance>(BASE+"/performance"),
        apiGet<Opportunity>(BASE+"/job-areas"),
      ]);
      setState(s);setPerf(p);setJobs(j);
    } catch { setMessage("Unable to load scanner intelligence."); }
  }
  useEffect(()=>{void refresh()},[]);
  async function queue() {
    setBusy(true);setMessage("");
    try {
      await apiPost(BASE+"/discovery/queue",{});
      setMessage("Background search queued. Refresh later to view discovered groups.");
    } catch { setMessage("Worker queue unavailable. Check Redis and worker health."); }
    finally {setBusy(false);}
  }
  return <section className="space-y-4 rounded-2xl border border-white/10 bg-white/5 p-4">
    <div className="flex items-center justify-between gap-3"><div><h2 className="text-lg font-semibold">Intelligent scanner</h2><p className="text-xs text-white/55">Automatic discovery: 3 searches daily, manual posting only.</p></div><button className="min-h-11 rounded-xl border border-white/20 px-3 text-sm" onClick={()=>void refresh()}>Refresh</button></div>
    {state&&<div className="grid grid-cols-2 gap-2 text-sm">
      <div className="rounded-xl bg-white/10 p-3"><p className="text-xs text-white/60">Monthly Brave usage</p><strong className="text-xl">{state.budget.used} / {state.budget.limit}</strong><p>{state.budget.remaining} remaining</p></div>
      <div className="rounded-xl bg-white/10 p-3"><p className="text-xs text-white/60">Awaiting rule review</p><strong className="text-xl">{state.pending_verification}</strong><p className="text-xs text-white/50">Not eligible to post</p></div>
    </div>}
    <button disabled={busy||!state||state.budget.remaining===0} className="min-h-12 w-full rounded-xl bg-amber-400 font-semibold text-black disabled:opacity-40" onClick={()=>void queue()}>{busy?"Queuing…":"Run background discovery"}</button>
    {message&&<p role="status" className="text-sm text-amber-200">{message}</p>}
    <div><h3 className="font-semibold">Priority areas</h3><div className="mt-2 grid gap-2 sm:grid-cols-2">{state?.priority_targets.slice(0,6).map((t,i)=><div key={i} className="rounded-xl border border-white/10 p-3 text-sm"><strong>{t.town}</strong> <span className="text-white/60">· {t.category}</span><p className="text-xs text-white/50">{t.area} · {t.known_groups} known</p></div>)}</div></div>
    <div><h3 className="font-semibold">Posting performance (last 30 days)</h3><p className="text-sm text-white/65">{perf?.posts_recorded??"?"} manually recorded shares. Group-level enquiries and revenue are not yet attributable.</p>{perf?.groups.slice(0,5).map(g=><p key={g.id} className="mt-2 text-sm">{g.name}: {g.posts} posts</p>)}</div>
    <div><h3 className="font-semibold">Marketing near upcoming jobs</h3>{jobs?.areas.length?jobs.areas.map((area,i)=><div key={i} className="mt-2 rounded-xl border border-white/10 p-3 text-sm"><strong>{area.town}</strong> · {area.appointment_date}<p className="text-white/60">{area.eligible_groups.length} verified local groups</p></div>):<p className="text-sm text-white/60">No exact-town posting opportunities matched to upcoming jobs.</p>}</div>
  </section>;
}

type Suggestions={days_mentioned:string[];frequency_days_mentioned:number|null;business_prohibition_mentioned:boolean;external_link_prohibition_mentioned:boolean;admin_approval_mentioned:boolean;advertising_thread_mentioned:boolean;warning:string};
export function FacebookRulesReview({group,onSaved}:{group:{id:string;name:string};onSaved:()=>void}){
  const [rules,setRules]=useState("");
  const [source,setSource]=useState("");
  const [days,setDays]=useState("");
  const [frequency,setFrequency]=useState("");
  const [advertising,setAdvertising]=useState(false);
  const [services,setServices]=useState(false);
  const [pages,setPages]=useState(false);
  const [shares,setShares]=useState(false);
  const [approval,setApproval]=useState(false);
  const [thread,setThread]=useState(false);
  const [suggestions,setSuggestions]=useState<Suggestions|null>(null);
  const [busy,setBusy]=useState(false);
  const [message,setMessage]=useState("");
  async function analyse(){
    setBusy(true);try{
      const result=await apiPost<Suggestions>(BASE+"/rules/analyse",{text:rules});
      setSuggestions(result);
      setMessage("Suggestions only: check the group's original rules before confirming.");
    }catch{setMessage("Unable to analyse rules.");}finally{setBusy(false);}
  }
  async function save(){
    setBusy(true);try{
      await apiPost(BASE+"/"+group.id+"/rules/confirm",{
        terms_summary:rules,source_evidence:source,
        business_advertising_allowed:advertising,service_advertising_allowed:services,
        page_posts_allowed:pages,shared_page_posts_allowed:shares,
        admin_approval_required:approval,advertising_thread_required:thread,
        permitted_days:days||null,max_post_frequency_days:frequency?Number(frequency):null,
      });
      setMessage("Rule review recorded.");onSaved();
    }catch{setMessage("Could not save. Check the evidence, weekday names and frequency.");}
    finally{setBusy(false);}
  }
  return <section className="mt-5 space-y-3 rounded-2xl border border-white/15 bg-white/5 p-3">
    <h3 className="font-semibold">Review group advertising rules</h3>
    <p className="text-xs text-white/60">Only confirm permissions you've checked directly. Analysis never approves a group.</p>
    <textarea value={rules} onChange={e=>setRules(e.target.value)} placeholder="Paste the current Facebook group rules here" className="w-full min-h-32 rounded-xl bg-neutral-800 p-3 text-sm"/>
    <button disabled={busy||rules.length<5} onClick={()=>void analyse()} className="w-full min-h-11 rounded-xl border border-white/30">Analyse rule text</button>
    {suggestions&&<div className="rounded-xl border border-amber-500/25 p-3 text-xs"><p>Days mentioned: {suggestions.days_mentioned.join(", ")||"None"}</p><p>Frequency mentioned: {suggestions.frequency_days_mentioned??"Unknown"} days</p><p>Business ban detected: {suggestions.business_prohibition_mentioned?"Yes":"No explicit match"}</p><p>Admin approval mentioned: {suggestions.admin_approval_mentioned?"Yes":"No explicit match"}</p><p>{suggestions.warning}</p></div>}
    <input value={source} onChange={e=>setSource(e.target.value)} placeholder="Rule evidence URL or how and when you verified it" className="min-h-11 w-full rounded-xl bg-neutral-800 px-3 text-sm"/>
    <p className="text-sm font-medium">Checked permissions</p>
    {([{label:"Business adverts permitted",value:advertising,set:setAdvertising},{label:"Service adverts permitted",value:services,set:setServices},{label:"Page posts permitted",value:pages,set:setPages},{label:"Shared Page posts permitted",value:shares,set:setShares},{label:"Admin approval required",value:approval,set:setApproval},{label:"Advertising thread required",value:thread,set:setThread}]).map(row=><label key={row.label} className="flex items-center gap-3 rounded-xl p-2 text-sm"><input type="checkbox" checked={row.value} onChange={e=>row.set(e.target.checked)} className="h-5 w-5"/>{row.label}</label>)}
    <input value={days} onChange={e=>setDays(e.target.value)} placeholder="Allowed days, e.g. Monday,Friday (optional)" className="min-h-11 w-full rounded-xl bg-neutral-800 px-3 text-sm"/>
    <input value={frequency} onChange={e=>setFrequency(e.target.value)} type="number" min="1" max="365" placeholder="Minimum days between posts (optional)" className="min-h-11 w-full rounded-xl bg-neutral-800 px-3 text-sm"/>
    <button disabled={busy||rules.length<10||source.length<10} className="min-h-12 w-full rounded-xl bg-amber-400 font-semibold text-black disabled:opacity-40" onClick={()=>void save()}>Save verified review</button>
    {message&&<p role="status" className="text-xs text-white/70">{message}</p>}
  </section>;
}
