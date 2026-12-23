from readiness import assess,SAMPLE_REQUIREMENTS,SAMPLE_POLICY,SAMPLE_FACTS
from core import extract
from api import app
from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest
import pytest

def result(customer="Atlas Studio", req=SAMPLE_REQUIREMENTS, policy=SAMPLE_POLICY, facts=SAMPLE_FACTS):
    return assess(customer,req,extract("policy.txt",policy.encode()),extract("intake.txt",facts.encode()) if facts else [])
def test_sample():
    r=result()
    assert r["status"]=="BLOCKED" and [x["status"] for x in r["requirements"]]==["BLOCKED","READY","UNVERIFIED"]
    assert r["requirements"][0]["policy"][0]["source"].startswith("policy.txt")
    assert r["requirements"][0]["intake"][0]["source"].startswith("intake.txt")
    assert r["reviewed"] is False
def test_custom_customer():
    r=result("Birch Labs","Billing integration\nConsent recording","Billing integration required.\nConsent recording required.","Billing integration | MET | Completed test invoice INV1.\nConsent recording | MET | Reviewer log 12.")
    assert r["status"]=="READY" and r["customer"]=="Birch Labs" and r["reviewed"] is False
def test_no_inference():
    r=result("Birch","Billing","Billing must be confirmed.","Billing not ready yet.")
    assert r["status"]=="UNVERIFIED" and r["unmatched_evidence"]
    assert result("Birch","Billing","Other requirement","Billing | MET | asserted")["status"]=="UNVERIFIED"
    assert result("Birch","Billing","Billing","")["status"]=="UNVERIFIED"
def test_conflict_and_unknown():
    assert result("Birch","Billing","Billing","Billing | MET | test1\nBilling | NOT MET | test2")["status"]=="BLOCKED"
    assert result("Birch","Billing","Billing","Billing | MET | test1\nBilling | UNKNOWN | test2")["status"]=="UNVERIFIED"
def test_duplicate_requirements():
    with pytest.raises(ValueError): result(req="Billing\nbilling")
def test_rest_auth(monkeypatch):
    monkeypatch.setenv("CORTEX_LOCAL_TOKEN","y"*32)
    c=TestClient(app);data={"customer":"Birch","requirements":"Billing","policy":"Billing is required","intake":"Billing | MET | Test invoice"}
    assert c.post("/v1/readiness",json=data).status_code==401
    r=c.post("/v1/readiness",json=data,headers={"Authorization":"Bearer "+"y"*32})
    assert r.status_code==200 and r.json()["status"]=="READY" and r.json()["reviewed"] is False
def test_streamlit_readiness_and_edit():
    a=AppTest.from_file("../app.py",default_timeout=10).run()
    next(b for b in a.button if b.label=="Check launch readiness").click().run()
    assert not a.exception
    assert any("Recommended status: BLOCKED" in m.value for m in a.markdown)
    review=next(c for c in a.checkbox if "I reviewed" in c.label)
    assert review.value is False
    review.check().run()
    assert next(c for c in a.checkbox if "I reviewed" in c.label).value
    next(t for t in a.text_area if t.label=="Editable action plan").set_value("Updated plan").run()
    assert not next(c for c in a.checkbox if "I reviewed" in c.label).value
    next(t for t in a.text_area if t.label=="Customer intake evidence").set_value("SSO testing | MET | new record").run()
    assert not any("Recommended status:" in m.value for m in a.markdown)
