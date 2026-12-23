import base64
from fastapi.testclient import TestClient
import web.hosted as web
from core import extract
from unittest.mock import Mock
ORIGIN="https://cortex.example.com"
def configure(monkeypatch):
    monkeypatch.setenv("CORTEX_WEB_ORIGIN",ORIGIN)
    monkeypatch.setenv("CORTEX_CLERK_PUBLISHABLE_KEY","pk_test_"+base64.b64encode(b"fictional.clerk.accounts.dev$").decode().rstrip("="))
    web.times.clear()
def test_fail_closed(monkeypatch):
    monkeypatch.delenv("CORTEX_CLERK_PUBLISHABLE_KEY",raising=False)
    monkeypatch.delenv("CORTEX_FIREBASE_PROJECT",raising=False)
    c=TestClient(web.app)
    assert c.get("/").status_code==200 and "Dedicated" not in c.get("/").text
    assert c.get("/health").json()["auth_configured"] is False
    assert c.get("/api/profile").status_code==503
    assert c.post("/api/readiness",json={"customer":"x","requirements":"x","policy":"x","intake":""},headers={"Origin":ORIGIN}).status_code==503
def test_origin_and_auth(monkeypatch):
    configure(monkeypatch);c=TestClient(web.app)
    assert c.get("/health").json()["auth_configured"]
    assert c.get("/api/profile").status_code==401
    p={"passages":[],"mode":"summary"}
    assert c.post("/api/workflow",json=p,headers={"Origin":"https://bad.invalid"}).status_code==403
    assert c.post("/api/workflow",json=p,headers={"Origin":ORIGIN}).status_code==401
    assert c.get("/").headers["X-Frame-Options"]=="DENY"
def test_mock_identity_workflow(monkeypatch):
    configure(monkeypatch)
    monkeypatch.setattr(web,"verify",lambda t:{"id":"user_fixture","session":"sess_fixture"} if t=="fixture" else (_ for _ in ()).throw(web.HTTPException(401,"Sign in required")))
    c=TestClient(web.app);headers={"Origin":ORIGIN,"Authorization":"Bearer fixture"}
    assert c.post("/api/extract",json={"name":"a.txt","data":base64.b64encode(b"Training by January 12.").decode()},headers=headers).status_code==200
    p=[x.__dict__ for x in extract("a.txt",b"Training by January 12.")]
    r=c.post("/api/workflow",json={"passages":p,"mode":"qa","question":"training"},headers=headers)
    assert r.status_code==200 and "January 12" in r.json()["answer"]
    r=c.post("/api/readiness",json={"customer":"Atlas","requirements":"Training","policy":"Training required.","intake":"Training | NOT MET | not delivered"},headers=headers)
    assert r.status_code==200 and r.json()["status"]=="BLOCKED" and not r.json()["reviewed"]
def test_clerk_claim_scope(monkeypatch):
    configure(monkeypatch);keyclient=Mock();keyclient.get_signing_key_from_jwt.return_value.key="mock"
    monkeypatch.setattr(web.jwt,"PyJWKClient",lambda *a,**k:keyclient)
    monkeypatch.setattr(web.jwt,"decode",lambda *a,**k:{"azp":"https://wrong.invalid","sub":"user_x","sid":"sess_x"})
    assert TestClient(web.app).get("/api/profile",headers={"Authorization":"Bearer fixture"}).status_code==401
def test_public_demo_isolated(monkeypatch):
    monkeypatch.delenv("CORTEX_CLERK_PUBLISHABLE_KEY",raising=False)
    monkeypatch.delenv("CORTEX_FIREBASE_PROJECT",raising=False)
    monkeypatch.setenv("CORTEX_WEB_ORIGIN",ORIGIN)
    monkeypatch.setenv("CORTEX_PUBLIC_DEMO","1")
    web.times.clear()
    c=TestClient(web.app);headers={"Origin":ORIGIN}
    assert c.get("/api/config").json()["provider"]=="public-demo"
    data={"name":"fictional.txt","data":base64.b64encode(b"Training due January 12.").decode()}
    assert c.post("/demo/extract",json=data).status_code==403
    r=c.post("/demo/extract",json=data,headers=headers)
    assert r.status_code==200
    p=r.json()
    r=c.post("/demo/workflow",json={"passages":p,"mode":"qa","question":"training"},headers=headers)
    assert r.status_code==200 and "January 12" in r.json()["answer"]
    r=c.post("/demo/readiness",json={"customer":"Atlas","requirements":"Training","policy":"Training required.","intake":""},headers=headers)
    assert r.status_code==200 and r.json()["status"]=="UNVERIFIED"
    assert c.get("/api/profile").status_code==503
    assert c.post("/api/extract",json=data,headers=headers).status_code==503
    monkeypatch.setenv("CORTEX_PUBLIC_DEMO","0")
    assert c.post("/demo/extract",json=data,headers=headers).status_code==404
