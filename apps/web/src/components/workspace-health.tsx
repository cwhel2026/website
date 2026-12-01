"use client";
import { useState } from "react";
import { useApi } from "@/lib/use-api";
import { apiPost } from "@/lib/api";
type Status = {email:string; configured:boolean; authorized:boolean; customer_request_email_enabled:boolean};
export function WorkspaceHealth(){
 const {data,error}=useApi<Status>("/api/v1/integrations/google/status");
 const [busy,setBusy]=useState(false); const [message,setMessage]=useState("");
 async function check(){setBusy(true);try{const r=await apiPost<{message:string;email:string}>("/api/v1/integrations/google/verify",{});setMessage(`${r.email}: ${r.message}`);}catch{setMessage("Mailbox check unavailable. Please try again.");}finally{setBusy(false);}}
 async function connect(){setBusy(true);try{const r=await apiPost<{authorize_url:string}>("/api/v1/integrations/google/connect",{});const url=new URL(r.authorize_url);if(url.protocol!=="https:"||url.hostname!=="accounts.google.com")throw new Error();window.location.assign(url.href);}catch{setMessage("Google connection could not start. Check the server's Google configuration.");setBusy(false);}}
 return <section className="rounded-2xl border p-5"><h2 className="font-semibold">Business email · Google Workspace</h2>{error?<p>Connection status unavailable.</p>:<><p className="mt-2">{data?.email??"Checking mailbox…"}</p><p className="text-sm">{data?.authorized?"Saved Google authorization available":"Google authorization needs checking"} · Customer acknowledgements {data?.customer_request_email_enabled?"enabled":"paused"}</p></>}<div className="mt-3 flex flex-wrap gap-3"><button disabled={busy||!data?.authorized} onClick={()=>void check()} className="rounded border px-4 py-3 disabled:opacity-50">Check connection</button><button disabled={busy||!data?.configured} onClick={()=>void connect()} className="rounded border px-4 py-3 disabled:opacity-50">Connect Google Workspace</button></div><p role="status" className="mt-3 text-sm">{message}</p><p className="text-xs">This checks the Google identity without sending an email. Delivery failures appear in the dashboard action centre.</p></section>;
}
