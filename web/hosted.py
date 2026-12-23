"""Stateless, authenticated hosting adapter; no document persistence or paid model use."""
import base64, os, time, re, threading, json
from pathlib import Path
from collections import defaultdict,deque
from fastapi import FastAPI,Request,HTTPException,Response
from fastapi.responses import FileResponse,JSONResponse
from pydantic import BaseModel,Field
import httpx,jwt
from cryptography.x509 import load_pem_x509_certificate
from core import extract,run,Passage
from readiness import assess
BASE=Path(__file__).resolve().parent
app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
times=defaultdict(deque); lock=threading.Lock()
COOKIE="__Host-cortex_session"
CERTS="https://www.googleapis.com/robot/v1/metadata/x509/securetoken@system.gserviceaccount.com"
def config():
    publishable=os.getenv("CORTEX_CLERK_PUBLISHABLE_KEY","")
    origin=os.getenv("CORTEX_WEB_ORIGIN","")
    if publishable.startswith(("pk_test_","pk_live_")) and origin.startswith("https://"):
        try:
            encoded=publishable[8:]
            domain=base64.b64decode(encoded+"="*(-len(encoded)%4),validate=True).decode().rstrip("$")
            if not re.fullmatch(r"[a-z0-9.-]+",domain) or "." not in domain:raise ValueError()
            return {"provider":"clerk","publishableKey":publishable,"issuer":"https://"+domain,"origin":origin,"development":publishable.startswith("pk_test_")}
        except Exception:return None
    project=os.getenv("CORTEX_FIREBASE_PROJECT","")
    key=os.getenv("CORTEX_FIREBASE_WEB_KEY","")
    appid=os.getenv("CORTEX_FIREBASE_APP_ID","")
    origin=os.getenv("CORTEX_WEB_ORIGIN","")
    if not re.fullmatch(r"[a-z][a-z0-9-]{4,29}",project) or not key or not appid or not origin.startswith("https://"): return None
    return {"provider":"firebase","projectId":project,"apiKey":key,"appId":appid,"authDomain":project+".firebaseapp.com","origin":origin}
def limit(key,n=30):
    with lock:
        now=time.monotonic()
        if len(times)>2048:
            for k in list(times):
                if not times[k] or times[k][-1]<now-60: times.pop(k,None)
            if len(times)>2048 and key not in times: raise HTTPException(429,"Busy. Try again.")
        q=times[key]
        while q and q[0]<now-60:q.popleft()
        if len(q)>=n:raise HTTPException(429,"Too many requests. Try again shortly.")
        q.append(now)
def origin(request):
    c=config()
    if not c:raise HTTPException(503,"Dedicated authentication not configured.")
    if request.headers.get("origin")!=c["origin"]:raise HTTPException(403,"Request origin refused.")
    return c
def verify(token):
    c=config()
    if not c:raise HTTPException(503,"Dedicated authentication not configured.")
    if not token or len(token)>7000:raise HTTPException(401,"Sign in required.")
    if c["provider"]=="clerk":
        try:
            key=jwt.PyJWKClient(c["issuer"]+"/.well-known/jwks.json",timeout=8).get_signing_key_from_jwt(token).key
            claims=jwt.decode(token,key,algorithms=["RS256"],issuer=c["issuer"],options={"require":["exp","iat","nbf","sub","sid","azp"],"verify_aud":False})
            if claims["azp"]!=c["origin"] or not claims["sub"].startswith("user_") or not claims["sid"].startswith("sess_") or claims.get("sts","active")!="active": raise ValueError()
            return {"id":claims["sub"],"session":claims["sid"]}
        except Exception:raise HTTPException(401,"Sign in required.") from None
    try:
        header=jwt.get_unverified_header(token)
        if header.get("alg")!="RS256":raise ValueError()
        with httpx.Client(timeout=8,follow_redirects=False) as client:
            certs=client.get(CERTS); certs.raise_for_status()
            cert=load_pem_x509_certificate(certs.json()[header["kid"]].encode()).public_key()
            claims=jwt.decode(token,cert,algorithms=["RS256"],audience=c["projectId"],issuer="https://securetoken.google.com/"+c["projectId"],options={"require":["exp","iat","sub","auth_time"]})
            if not claims["sub"] or claims["auth_time"]>time.time()+30:raise ValueError()
            r=client.post("https://identitytoolkit.googleapis.com/v1/accounts:lookup",params={"key":c["apiKey"]},json={"idToken":token});r.raise_for_status()
            u=r.json()["users"][0]
            if u.get("disabled") or u["localId"]!=claims["sub"] or not u.get("emailVerified"):raise ValueError()
            return {"id":u["localId"],"name":u.get("displayName",""),"email":u.get("email",""),"createdAt":u.get("createdAt",""),"lastLoginAt":u.get("lastLoginAt","")}
    except Exception:raise HTTPException(401,"Sign in with a verified email.") from None
def user(request):
    limit("ip:"+str(request.client.host if request.client else "unknown"),60)
    c=config()
    token=request.cookies.get(COOKIE,"")
    if c and c["provider"]=="clerk":
        auth=request.headers.get("authorization","")
        token=auth[7:] if auth.startswith("Bearer ") else ""
    u=verify(token)
    limit("uid:"+u["id"])
    return u
@app.middleware("http")
async def guard(req,call_next):
    raw=req.headers.get("content-length","0")
    try:
        if int(raw)>4_000_000: return JSONResponse({"detail":"Request too large."},413)
    except ValueError:return JSONResponse({"detail":"Malformed request."},400)
    response=await call_next(req)
    c=config();clerk=(c["issuer"] if c and c.get("provider")=="clerk" else "")

    for k,v in {"Cache-Control":"no-store","X-Content-Type-Options":"nosniff","X-Frame-Options":"DENY","Referrer-Policy":"no-referrer","Permissions-Policy":"camera=(), microphone=(), geolocation=()","Content-Security-Policy":"default-src 'self'; script-src 'self' https://www.gstatic.com; style-src 'self'; connect-src 'self' https://identitytoolkit.googleapis.com https://securetoken.googleapis.com https://www.googleapis.com https://apis.google.com https://*.firebaseapp.com; frame-src https://*.firebaseapp.com https://accounts.google.com; img-src 'self' data:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'","Strict-Transport-Security":"max-age=31536000; includeSubDomains"}.items():response.headers[k]=v
    if clerk:
        response.headers["Content-Security-Policy"]="default-src 'self'; script-src 'self' "+clerk+" https://challenges.cloudflare.com; style-src 'self' 'unsafe-inline'; connect-src 'self' "+clerk+" https://clerk-telemetry.com https://challenges.cloudflare.com; frame-src "+clerk+" https://challenges.cloudflare.com; img-src 'self' data: https://img.clerk.com; font-src 'self' data:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"
    return response
@app.get("/")
def index():return FileResponse(BASE/"index.html")
@app.get("/style.css")
def css():return FileResponse(BASE/"style.css",media_type="text/css")
@app.get("/client.js")
def js():return FileResponse(BASE/"client.js",media_type="application/javascript")
@app.get("/api/config")
def cfg():
    if os.getenv("CORTEX_PUBLIC_DEMO")=="1":return {"provider":"public-demo","configured":False}
    return config() or {"configured":False}
@app.get("/health")
def health():return {"ok":True,"auth_configured":bool(config()),"public_demo":os.getenv("CORTEX_PUBLIC_DEMO")=="1"}
class Login(BaseModel): token:str=Field(min_length=1,max_length=7000)
@app.post("/api/session")
def session(data:Login,request:Request,response:Response):
    origin(request);limit("login:"+str(request.client.host if request.client else "unknown"),12)
    if config()["provider"]!="firebase":raise HTTPException(400,"Use Clerk session bearer.")
    u=verify(data.token)
    response.set_cookie(COOKIE,data.token,max_age=3300,httponly=True,secure=True,samesite="strict",path="/")
    return u
@app.get("/api/profile")
def profile(request:Request):return user(request)
@app.post("/api/logout")
def logout(request:Request,response:Response):
    origin(request);response.delete_cookie(COOKIE,path="/",secure=True,httponly=True,samesite="strict");return {"ok":True}
class FileInput(BaseModel):
    name:str=Field(min_length=1,max_length=160)
    data:str=Field(min_length=1,max_length=3_600_000)
@app.post("/api/extract")
def uploaded(data:FileInput,request:Request):
    origin(request);user(request)
    return process_upload(data)
def process_upload(data):
    try:
        raw=base64.b64decode(data.data,validate=True)
        if len(raw)>2_500_000:raise ValueError("Hosted file limit is 2.5 MB.")
        return [p.__dict__ for p in extract(data.name,raw)]
    except ValueError as e:raise HTTPException(400,str(e))
class PassageInput(BaseModel):
    id:str=Field(max_length=80);name:str=Field(max_length=160);location:str=Field(max_length=100);text:str=Field(max_length=1600)
class Workflow(BaseModel):
    passages:list[PassageInput]=Field(max_length=400)
    mode:str
    question:str=Field(default="",max_length=1800)
    previous_questions:list[str]=Field(default=[],max_length=3)
@app.post("/api/workflow")
def workflow(data:Workflow,request:Request):
    origin(request);user(request)
    return process_workflow(data)
def process_workflow(data):
    try:
        if any(len(q)>1800 for q in data.previous_questions):raise ValueError("Previous question too long.")
        return run([Passage(**p.model_dump()) for p in data.passages],data.mode,data.question,[(q,"") for q in data.previous_questions])
    except ValueError as e:raise HTTPException(400,str(e))
class Readiness(BaseModel):
    customer:str=Field(max_length=100);requirements:str=Field(max_length=3500)
    policy:str=Field(max_length=120000);intake:str=Field(max_length=120000)
    policy_passages:list[PassageInput]=Field(default=[],max_length=200)
    intake_passages:list[PassageInput]=Field(default=[],max_length=200)
@app.post("/api/readiness")
def readiness(data:Readiness,request:Request):
    origin(request);user(request)
    return process_readiness(data)
def process_readiness(data):
    try:
        p=([*extract("Policy.txt",data.policy.encode())] if data.policy.strip() else [])+[Passage(**x.model_dump()) for x in data.policy_passages]
        f=([*extract("Intake.txt",data.intake.encode())] if data.intake.strip() else [])+[Passage(**x.model_dump()) for x in data.intake_passages]
        return assess(data.customer,data.requirements,p,f)
    except ValueError as e:raise HTTPException(400,str(e))

def demo_guard(request):
    if os.getenv("CORTEX_PUBLIC_DEMO")!="1":
        raise HTTPException(404,"Public demo is disabled.")
    allowed=os.getenv("CORTEX_WEB_ORIGIN","")
    if not allowed.startswith("https://") or request.headers.get("origin")!=allowed:
        raise HTTPException(403,"Request origin refused.")
    limit("public-demo:"+str(request.client.host if request.client else "unknown"),25)

@app.post("/demo/extract")
def demo_extract(data:FileInput,request:Request):
    demo_guard(request)
    return process_upload(data)

@app.post("/demo/workflow")
def demo_workflow(data:Workflow,request:Request):
    demo_guard(request)
    return process_workflow(data)

@app.post("/demo/readiness")
def demo_readiness(data:Readiness,request:Request):
    demo_guard(request)
    return process_readiness(data)
