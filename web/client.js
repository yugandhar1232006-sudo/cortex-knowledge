const $=id=>document.getElementById(id);
let cfg=null,auth=null,clerk=null,profile=null,passages=[],history=[],lastOutput=null,readiness=null;
const text=(id,value)=>{$(id).textContent=value};
const elem=(tag,value)=>{const n=document.createElement(tag);n.textContent=value;return n};
const sample="Orion Studio | Fictional launch review\nThe pilot opens January 18.\nMira owns the training guide and must finish it by January 12.\nDev owns accessibility review; deadline January 15.";
let token=async()=>clerk?.session?await clerk.session.getToken():null;
async function api(path,body=null){
 const headers={};if(body!==null)headers["Content-Type"]="application/json";
 const t=await token();if(t)headers.Authorization="Bearer "+t;
 if(cfg?.provider==="public-demo"&&["/api/extract","/api/workflow","/api/readiness"].includes(path))path=path.replace("/api/","/demo/");
 const r=await fetch(path,{method:body===null?"GET":"POST",headers,body:body===null?undefined:JSON.stringify(body),credentials:"same-origin",cache:"no-store"});
 let d;try{d=await r.json()}catch{throw Error("Server could not process this request.")}
 if(!r.ok)throw Error(typeof d.detail==="string"?d.detail:"Request refused.");return d;
}
function signedIn(p){profile=p;$("login").hidden=true;$("workspace").hidden=false;$("profile").hidden=false}
function signedOut(){profile=null;passages=[];history=[];readiness=null;lastOutput=null;$("workspace").hidden=true;$("login").hidden=false;$("profile").hidden=true;for(const id of ["answer","citations","rows","history-list","bench-result"])text(id,"");}
async function initialize(){
 try{
  cfg=await api("/api/config");
  if(cfg.provider==="public-demo"){
   $("login").hidden=true;$("workspace").hidden=false;$("profile").hidden=true;
   $("demo-heading").hidden=false;
   document.querySelector("footer span").textContent="Public review · session-only";
   return;
  }
  if(!cfg.provider){text("auth-state","Dedicated authentication setup is pending. Sign in is blocked until configured.");return;}
  if(cfg.provider==="clerk"){
   $("login-form").hidden=true;document.querySelector(".actions").hidden=true;document.querySelector(".divider").hidden=true;$("google").hidden=true;$("github").hidden=true;
   text("auth-state",cfg.development?"Clerk development review only. Use fictional data.":"Sign in using your verified account.");
   const script=document.createElement("script");script.src=cfg.issuer+"/npm/@clerk/clerk-js@5/dist/clerk.browser.js";script.setAttribute("data-clerk-publishable-key",cfg.publishableKey);script.crossOrigin="anonymous";document.head.append(script);
   await new Promise((resolve,reject)=>{script.onload=resolve;script.onerror=reject});
   clerk=window.Clerk;await clerk.load();
   if(clerk.user){await api("/api/profile");signedIn(clerk.user);}
   else clerk.mountSignIn($("clerk-auth"),{signUpUrl:location.origin+"/?signup=1",forceRedirectUrl:location.origin,signUpForceRedirectUrl:location.origin});
   if(!clerk.user&&new URLSearchParams(location.search).has("signup")){clerk.unmountSignIn($("clerk-auth"));clerk.mountSignUp($("clerk-auth"),{signInUrl:location.origin,forceRedirectUrl:location.origin})}
   return;
  }
  const {initializeApp}=await import("https://www.gstatic.com/firebasejs/11.6.1/firebase-app.js");
  const sdk=await import("https://www.gstatic.com/firebasejs/11.6.1/firebase-auth.js");
  auth=sdk.getAuth(initializeApp(cfg));await sdk.setPersistence(auth,sdk.inMemoryPersistence);
  const finish=async u=>{if(!u.emailVerified){await sdk.sendEmailVerification(u);text("auth-state","Verification email sent. Verify and sign in again.");await sdk.signOut(auth);return;}signedIn(await api("/api/session",{token:await u.getIdToken()}));await sdk.signOut(auth)};
  let signup=false;for(const id of ["submit","signup","reset","google","github"])$(id).disabled=false;
  text("auth-state","Sign in with a verified email or an enabled provider.");
  $("signup").onclick=()=>{signup=!signup;text("auth-title",signup?"Create account":"Sign in");text("submit",signup?"Create account":"Sign in");text("signup",signup?"Back to sign in":"Create account")};
  $("login-form").onsubmit=async e=>{e.preventDefault();try{const fn=signup?sdk.createUserWithEmailAndPassword:sdk.signInWithEmailAndPassword;await finish((await fn(auth,$("email").value,$("password").value)).user);}catch{text("auth-state","Account action failed. Check your details and try again.");}finally{$("password").value=""}};
  $("reset").onclick=async()=>{try{await sdk.sendPasswordResetEmail(auth,$("email").value);text("auth-state","If an account exists, reset instructions will be sent.");}catch{text("auth-state","Enter an email address first.")}};
  for(const [id,Provider] of [["google",sdk.GoogleAuthProvider],["github",sdk.GithubAuthProvider]])$(id).onclick=async()=>{try{await finish((await sdk.signInWithPopup(auth,new Provider())).user)}catch{text("auth-state","Provider sign-in could not complete.")}};
  try{signedIn(await api("/api/profile"))}catch{}
 }catch{text("auth-state","Authentication service is unavailable. Workspace remains locked.")}
}
async function extractFiles(files){
 if(files.length>5)throw Error("Choose at most five files.");
 const result=[];
 for(const f of files){if(f.size>2500000)throw Error("Maximum file size is 2.5 MB."); const data=await new Promise((resolve,reject)=>{const r=new FileReader();r.onload=()=>resolve(r.result.split(",")[1]);r.onerror=reject;r.readAsDataURL(f)});
 result.push(...await api("/api/extract",{name:f.name,data}));}
 return result;
}
$("files").onchange=async()=>{try{passages=await extractFiles([...$("files").files]);history=[];renderHistory();text("sources",passages.length+" evidence passages loaded.")}catch(e){passages=[];history=[];renderHistory();text("sources",e.message)}};
$("sample").onclick=()=>{passages=[{id:"fictional-1",name:"Fictional launch brief.txt",location:"lines 1–4",text:sample}];history=[];renderHistory();text("sources","Fictional launch brief · 1 evidence passage")};
function download(file,data,type){const u=URL.createObjectURL(new Blob([data],{type}));const a=document.createElement("a");a.href=u;a.download=file;a.click();setTimeout(()=>URL.revokeObjectURL(u),1000)}
function showResult(r){lastOutput=r;text("answer",r.answer);text("run-state",r.provider+" · "+r.ms+" ms server processing");$("citations").replaceChildren();
 for(const c of r.citations){const d=document.createElement("details");d.append(elem("summary","["+c.index+"] "+c.source),elem("p",c.text));$("citations").append(d)}$("download").disabled=false;}
function renderHistory(){$("history-list").replaceChildren();for(const h of history){const d=document.createElement("details");d.append(elem("summary",h.mode+" / "+h.question),elem("pre",h.answer));$("history-list").append(d)}if(!history.length)text("history-list","No saved outputs.")}
$("run").onclick=async()=>{if(!passages.length){text("run-state","Add source documents first.");return;}try{$("run").disabled=true;text("run-state","Processing…");const mode=$("mode").value,question=$("question").value;const r=await api("/api/workflow",{passages,mode,question,previous_questions:history.filter(h=>h.mode==="qa").slice(-3).map(h=>h.question)});showResult(r);history.push({mode,question,answer:r.answer});renderHistory()}catch(e){text("run-state",e.message)}finally{$("run").disabled=false}};
$("download").onclick=()=>lastOutput&&download("cortex-output.txt",lastOutput.answer,"text/plain");
$("delivery-sample").onclick=()=>{$("customer").value="Atlas Studio";$("req").value="SSO testing\nData mapping\nTraining";$("policy").value="SSO testing: Must complete sign-in tests.\nData mapping: Verify field mappings.\nTraining: Confirm training handoff."; $("intake").value="SSO testing | NOT MET | Login test T-102 failed.\nData mapping | MET | Signed mapping checklist M-14.";invalidate()};
function invalidate(){readiness=null;text("readiness-status","Pending review");$("rows").replaceChildren();$("review").checked=false;$("export").disabled=true;$("plan").value=""}
for(const id of ["customer","req","policy","intake","policy-files","intake-files"])$(id).addEventListener("input",invalidate);
$("check").onclick=async()=>{try{$("check").disabled=true;invalidate();text("readiness-status","Checking evidence…");readiness=await api("/api/readiness",{customer:$("customer").value,requirements:$("req").value,policy:$("policy").value,intake:$("intake").value,policy_passages:await extractFiles([...$("policy-files").files]),intake_passages:await extractFiles([...$("intake-files").files])});text("readiness-status","Recommended: "+readiness.status);
 for(const r of readiness.requirements){const d=document.createElement("div");d.className="status";d.dataset.status=r.status;d.append(elem("h3",r.status+" · "+r.requirement),elem("p",r.reason),elem("strong","Policy evidence"));for(const p of r.policy)d.append(elem("p",p.source+": "+p.text));d.append(elem("strong","Customer evidence"));for(const p of r.intake)d.append(elem("p",p.source+": "+p.text));$("rows").append(d)} if(readiness.unmatched_evidence.length){const d=elem("details","");d.append(elem("summary","Unmatched evidence (not used)"));for(const p of readiness.unmatched_evidence)d.append(elem("p",p.source+": "+p.text));$("rows").append(d)}$("plan").value=readiness.action_plan.join("\n")||"Confirm evidence with reviewer."}catch(e){text("readiness-status",e.message)}finally{$("check").disabled=false}};
$("review").onchange=()=>{$("export").disabled=!readiness||!$("review").checked};$("plan").oninput=()=>{$("review").checked=false;$("export").disabled=true};
$("export").onclick=()=>{if(readiness&&$("review").checked)download("cortex-readiness.json",JSON.stringify({...readiness,action_plan:$("plan").value.split("\n"),reviewed:true},null,2),"application/json")};
$("bench").onclick=async()=>{if(!passages.length){text("bench-result","Load sources first.");return;}try{$("bench").disabled=true;const times=[];for(let i=0;i<5;i++){const r=await api("/api/workflow",{passages,mode:"summary"});times.push(r.ms)}text("bench-result","Actual trials (ms): "+times.join(", ")+"\nMedian: "+times.slice().sort((a,b)=>a-b)[2]+" ms")}catch(e){text("bench-result",e.message)}finally{$("bench").disabled=false}};
for(const b of document.querySelectorAll("[data-view]"))b.onclick=()=>{for(const v of document.querySelectorAll(".view"))v.hidden=v.id!==b.dataset.view;for(const n of document.querySelectorAll("[data-view]"))n.classList.toggle("selected",n===b)};
$("profile").onclick=()=>{let p=profile||{};if(clerk){p={name:clerk.user?.fullName,email:clerk.user?.primaryEmailAddress?.emailAddress,createdAt:clerk.user?.createdAt,lastLoginAt:clerk.user?.lastSignInAt}}const fmt=v=>v?new Date(/^[0-9]+$/.test(String(v))?Number(v):v).toLocaleString():"Unavailable";text("profile-info",[p.name,p.email,"Created: "+fmt(p.createdAt),"Last sign-in: "+fmt(p.lastLoginAt)].filter(Boolean).join("\n"));$("profile-dialog").showModal()};
$("close-profile").onclick=()=>$("profile-dialog").close();
$("signout").onclick=async()=>{try{if(clerk)await clerk.signOut();else await api("/api/logout",{})}finally{signedOut();$("profile-dialog").close();location.reload()}};
initialize();
