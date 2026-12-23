"""Deterministic readiness review; policy and customer evidence are separate."""
import re
from core import extract,source_label

SAMPLE_POLICY="""Atlas onboarding policy (fictional)
SSO testing: A customer must complete sign-in tests.
Data mapping: The customer must verify field mappings before migration.
Training: The onboarding team must receive a confirmed training handoff.
"""
SAMPLE_FACTS="""SSO testing | NOT MET | Login test T-102 failed for the test account.
Data mapping | MET | The customer signed off mapping checklist M-14.
"""
SAMPLE_REQUIREMENTS="SSO testing\nData mapping\nTraining"
def norm(value): return " ".join(value.strip().casefold().split())
def assess(customer,requirements,policy,intake):
    customer=customer.strip()
    if not customer or len(customer)>100: raise ValueError("Enter a customer name (up to 100 characters).")
    names=[x.strip() for x in requirements.splitlines() if x.strip()]
    if not names or len(names)>20 or any(len(x)>160 or "|" in x for x in names): raise ValueError("Enter 1–20 unique requirements, one per line, without pipe characters.")
    if len({norm(n) for n in names})!=len(names): raise ValueError("Duplicate requirement names.")
    if not policy: raise ValueError("Include policy/SOP evidence.")
    facts=[]; unmatched=[]; known={norm(x) for x in names}
    for p in intake:
        for line in p.text.splitlines():
            if not line.strip(): continue
            fields=[f.strip() for f in line.split("|",2)]
            if len(fields)!=3 or fields[1].upper() not in ("MET","NOT MET","UNKNOWN") or not fields[2]:
                unmatched.append({"source":source_label(p),"text":line[:500],"reason":"Not a structured evidence record"}); continue
            key,state,detail=fields
            if norm(key) not in known:
                unmatched.append({"source":source_label(p),"text":line[:500],"reason":"No exact requirement match"}); continue
            facts.append({"key":norm(key),"state":state.upper(),"detail":detail,"text":line,"source":source_label(p)})
    rows=[]; actions=[]
    for name in names:
        policy_refs=[]
        for p in policy:
            for line in p.text.splitlines():
                # Exact whole phrase; don't infer policy meaning automatically.
                if re.search(r"(?<!\w)"+re.escape(norm(name))+r"(?!\w)",norm(line)):
                    policy_refs.append({"source":source_label(p),"text":line[:500]})
        matches=[f for f in facts if f["key"]==norm(name)]
        statuses={f["state"] for f in matches}
        if not policy_refs: state,reason="UNVERIFIED","Requirement has no matching policy excerpt."
        elif "MET" in statuses and "NOT MET" in statuses: state,reason="BLOCKED","Conflicting customer evidence: resolve the discrepancy."
        elif "NOT MET" in statuses: state,reason="BLOCKED","Customer intake explicitly reports an unmet requirement."
        elif statuses=={"MET"}: state,reason="READY","Customer intake asserts MET; confirm evidence with reviewer."
        else: state,reason="UNVERIFIED","No confirmed customer evidence, or an UNKNOWN record is present."
        row={"requirement":name,"status":state,"reason":reason,"policy":policy_refs[:5],"intake":matches[:10]}
        rows.append(row)
        if state!="READY": actions.append(f"{name}: {reason} Obtain or reconcile evidence and recheck.")
    status="BLOCKED" if any(r["status"]=="BLOCKED" for r in rows) else "UNVERIFIED" if any(r["status"]=="UNVERIFIED" for r in rows) else "READY"
    return {"customer":customer,"status":status,"requirements":rows,"unmatched_evidence":unmatched[:20],"action_plan":actions,"reviewed":False,"scope":"Local readiness recommendation only. No CRM update or launch approval."}
