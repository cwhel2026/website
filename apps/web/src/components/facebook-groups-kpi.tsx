"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { apiGet } from "@/lib/api";
export function FacebookGroupsKpi(){
 const [s,setS]=useState<any>(null);
 useEffect(()=>{apiGet<any>("/api/v1/marketing/facebook-groups/summary").then(setS).catch(()=>setS(null))},[]);
 return <Link href="/dashboard/marketing/facebook-groups" className="mt-4 block rounded-2xl border border-white/10 bg-white/5 p-4"><div className="flex items-center justify-between"><div><p className="text-xs uppercase tracking-widest text-amber-300">Facebook Organic</p><p className="mt-1 font-semibold">Local group network</p></div><span>›</span></div><div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-5 text-xs"><span>Groups <b>{s?.total??"—"}</b></span><span className="text-emerald-300">Ready <b>{s?.ready_to_post??"—"}</b></span><span className="text-amber-200">Conditional <b>{s?.conditional??"—"}</b></span><span className="text-orange-300">Verify <b>{s?.needs_verification??"—"}</b></span><span>Today <b>{s?.today_eligible??"—"}</b></span></div></Link>
}