import streamlit as st
import time, hashlib, json
from readiness import assess, SAMPLE_POLICY, SAMPLE_FACTS, SAMPLE_REQUIREMENTS
from core import extract,run
st.set_page_config(page_title="Cortex • Knowledge studio",page_icon="◈",layout="wide")
st.markdown("""<style>
[data-testid="stAppViewContainer"]{background:#f7f8f5;color:#212e2b}
[data-testid="stSidebar"]{background:#e8eee9}
.stButton>button{border-radius:5px;border-color:#527668}
[data-testid="stMetric"]{background:white;padding:14px;border:1px solid #dce4dc;border-radius:6px}
h1,h2,h3{letter-spacing:-.035em} .stCaption{line-height:1.5}
</style>""",unsafe_allow_html=True)
for k,v in {"sources":[],"signature":None,"history":[],"outputs":[],"calls":0,"bench":None}.items():
    if k not in st.session_state: st.session_state[k]=v
ss=st.session_state
sample=b"""Orion Studio | Launch review
The pilot opens on January 18. The target is 20 customer accounts, not an actual completed launch.
Mira owns the training guide and must finish it by January 12.
Dev owns accessibility review; the deadline is January 15.
The team will postpone expansion if any critical sign-in defects remain.
A separate finance review must approve the budget before any spend.
"""
with st.sidebar:
    st.markdown("### CORTEX\nKnowledge studio")
    st.caption("PRIVATE REVIEW / Single-session workspace")
    upload=st.file_uploader("Add source documents",type=["pdf","txt","md"],accept_multiple_files=True)
    sample_on=st.checkbox("Use a fictional launch brief",value=True,disabled=bool(upload))
    st.divider()
    provider=st.radio("Processing",["local","openai"],format_func=lambda x:"Local extractive preview" if x=="local" else "OpenAI API")
    consent=False
    if provider=="openai":
        st.warning("Text passages and recent questions leave this device. API calls may incur charges.")
        consent=st.checkbox("I approve sending selected text and questions for this session",value=False)
    if st.button("Clear workspace"):
        for k in ("history","outputs","bench"): ss[k]=[] if k!="bench" else None
        ss.sources=[];ss.signature=None
        ss.pop("launch_report",None);ss.pop("launch_signature",None)
        st.info("Outputs and conversation history cleared. Remove uploaded files to remove sources.")
    st.caption("No accounts or shared storage in this loopback review. Do not expose it to a network.")
files=[(f.name,f.getvalue()) for f in upload] if upload else ([("Fictional launch brief.txt",sample)] if sample_on else [])
sig=tuple((n,hashlib.sha256(b).hexdigest()) for n,b in files)
if sig!=ss.signature:
    ss.sources=[];ss.history=[];ss.outputs=[];ss.bench=None
    if len(files)>5: st.error("Upload at most five files.")
    else:
        for n,b in files:
            try: ss.sources.extend(extract(n,b))
            except ValueError as e: st.error(f"{n}: {e}")
    ss.signature=sig
st.title("Turn reading into useful work.")
st.caption("Bring your own documents. Review evidence, build a summary, ask follow-ups and turn findings into reusable drafts.")
c1,c2,c3=st.columns(3)
c1.metric("Sources",len({p.name for p in ss.sources}));c2.metric("Evidence passages",len(ss.sources));c3.metric("Saved outputs",len(ss.outputs))
summary,qa,draft,launch,library,bench=st.tabs(["Overview","Ask Cortex","Draft studio","Customer readiness","Output library","Benchmark"])
def execute(mode,q=""):
    if provider=="openai" and ss.calls>=10:
        st.error("This review session has reached its ten-call limit.");return None
    try:
        if provider=="openai" and consent: ss.calls+=1
        with st.spinner("Working with your sources…"):
            r=run(ss.sources,mode,q,ss.history,provider,consent)
        ss.outputs.append((mode,q,r));return r
    except ValueError as e: st.error(str(e))
    except Exception: st.error("Provider unavailable. No response was saved. Try local preview or inspect your API configuration.")
def show(r):
    st.caption(f"{r['provider']} • {r['ms']} ms measured processing time")
    st.text(r["answer"])
    with st.expander("Inspect source evidence"):
        for c in r["citations"]:
            st.markdown(f"**[{c['index']}]**")
            st.text(c["source"]);st.text(c["text"])
    st.download_button("Download output",r["answer"],file_name="cortex-output.txt",key=f"d-{len(ss.outputs)}-{r['ms']}-{r['provider']}")
with summary:
    st.subheader("Source overview")
    for n in dict.fromkeys(p.name for p in ss.sources):
        st.text(n)
    if st.button("Create executive summary",type="primary",disabled=not ss.sources):
        r=execute("summary")
        if r: show(r)
    st.caption("Local mode extracts source passages and candidate actions; it is not generative.")
with qa:
    st.subheader("Ask with evidence")
    for q,r in ss.history:
        st.markdown("**Your question**");st.text(q);st.text(r)
    q=st.text_input("Question",placeholder="Who owns the training guide?",max_chars=1800)
    if st.button("Ask Cortex",type="primary",disabled=not q.strip() or not ss.sources):
        r=execute("qa",q)
        if r:
            ss.history.append((q,r["answer"]));show(r)
with draft:
    st.subheader("Create a reviewable draft")
    mode=st.selectbox("Format",["email","brief"],format_func=lambda s:"Follow-up email" if s=="email" else "Decision brief")
    request=st.text_input("Draft instructions (OpenAI mode only)",max_chars=1800)
    if st.button("Generate draft",type="primary",disabled=not ss.sources):
        r=execute(mode,request)
        if r: show(r)
    st.caption("Drafts are never sent automatically.")
with launch:
    st.subheader("Customer launch readiness")
    st.caption("FDE workflow · assess a customer against source policies, identify blockers and review a plan. Deterministic local checks, no live CRM.")
    use_sample=st.checkbox("Use fictional customer and policy",value=True,key="readiness_sample")
    customer=st.text_input("Customer name",value="Atlas Studio" if use_sample else "",key=f"launch_customer_{use_sample}",max_chars=100)
    requirements=st.text_area("Requirements (one per line)",value=SAMPLE_REQUIREMENTS if use_sample else "",key=f"launch_req_{use_sample}",max_chars=3500,height=100)
    cpolicy,cintake=st.columns(2)
    with cpolicy:
        policy_text=st.text_area("Policy / SOP text",value=SAMPLE_POLICY if use_sample else "",key=f"launch_policy_{use_sample}",max_chars=120000,height=160)
        policy_files=st.file_uploader("Or add policy files",type=["txt","md","pdf"],accept_multiple_files=True,key="launch_policy_files")
        use_workspace=st.checkbox("Include documents from Overview as policy evidence",value=False)
    with cintake:
        intake_text=st.text_area("Customer intake evidence",value=SAMPLE_FACTS if use_sample else "",key=f"launch_intake_{use_sample}",max_chars=120000,height=160,help="One record per line: Requirement name | MET, NOT MET, or UNKNOWN | evidence detail")
        intake_files=st.file_uploader("Or add customer evidence files",type=["txt","md","pdf"],accept_multiple_files=True,key="launch_intake_files")
        st.caption("For exact validation, enter one record per line: Requirement name | MET / NOT MET / UNKNOWN | evidence detail. Unstructured evidence stays unverified; do not guess.")
    fingerprint=hashlib.sha256(repr((customer,requirements,policy_text,intake_text,use_workspace,ss.signature if use_workspace else None,[(f.name,hashlib.sha256(f.getvalue()).hexdigest()) for f in policy_files+intake_files])).encode()).hexdigest()
    if ss.get("launch_signature")!=fingerprint:
        ss.pop("launch_report",None);ss.launch_signature=fingerprint
    if st.button("Check launch readiness",type="primary"):
        try:
            def collect(text,files,name):
                if len(files)>5: raise ValueError("At most five files per evidence group.")
                result=extract(name,text.encode()) if text.strip() else []
                for f in files: result.extend(extract(f.name,f.getvalue()))
                return result
            p=collect(policy_text,policy_files,"Pasted policy.txt")
            if use_workspace:p.extend(ss.sources)
            facts=collect(intake_text,intake_files,"Pasted customer intake.txt")
            ss.launch_report=assess(customer,requirements,p,facts)
        except ValueError as e:
            ss.pop("launch_report",None);st.error(str(e))
    if ss.get("launch_report"):
        report=ss.launch_report
        st.markdown(f"### Recommended status: {report['status']}")
        st.caption("Readiness is a recommendation, not approval to launch. A reviewer must validate asserted facts and policy meaning.")
        for row in report["requirements"]:
            with st.expander(f"{row['status']} · {row['requirement']}",expanded=True):
                st.text(row["reason"])
                st.markdown("**Policy excerpts**")
                for ref in row["policy"]:st.text(ref["source"]+": "+ref["text"])
                if not row["policy"]:st.info("No policy match.")
                st.markdown("**Customer evidence records**")
                for ref in row["intake"]:st.text(ref["source"]+": "+ref["text"])
                if not row["intake"]:st.info("No exact customer evidence record.")
        if report["unmatched_evidence"]:
            with st.expander("Unmatched evidence (not used)"):
                for ref in report["unmatched_evidence"]:st.text(ref["source"]+": "+ref["text"]+" ("+ref["reason"]+")")
        action_plan=st.text_area("Editable action plan",value="\n".join(report["action_plan"]) or "Confirm evidence with reviewer before launch.",key=f"plan_{fingerprint}",height=130,max_chars=10000)
        reviewed=st.checkbox("I reviewed the evidence and prepared this plan (not launch approval)",key=f"review_{fingerprint}_{hashlib.sha256(action_plan.encode()).hexdigest()}")
        payload={**report,"action_plan":action_plan.splitlines(),"reviewed":reviewed}
        st.download_button("Export readiness JSON",json.dumps(payload,indent=2),file_name="cortex-readiness.json",mime="application/json",disabled=not reviewed)
        st.caption("Export stays local. Editing data invalidates the report; no CRM write or automated approval occurs.")
with library:
    st.subheader("Session outputs")
    if not ss.outputs: st.info("Your summaries, answers and drafts will appear here.")
    for i,(mode,q,r) in enumerate(reversed(ss.outputs)):
        with st.expander(f"{mode.title()} · {r['provider']}"):
            st.text(q);st.text(r["answer"]);st.download_button("Export text",r["answer"],file_name=f"cortex-{mode}.txt",key=f"out-{i}")
    st.caption("Session-only; refreshing or changing source files may reset history.")
with bench:
    st.subheader("Measure your own workflow")
    st.caption("Compare manual completion of the same task with local extraction. Quality must be reviewed; a timing comparison alone does not demonstrate equivalent accuracy.")
    manual=st.number_input("Your measured manual time (seconds)",min_value=0.0,value=0.0,step=1.0)
    if st.button("Run 5 local summary trials",disabled=not ss.sources):
        times=[run(ss.sources,"summary")["ms"] for _ in range(5)]
        ss.bench=times
    if ss.bench:
        t=sorted(ss.bench)[2]/1000
        st.write(f"Median local processing time: {t:.4f} s")
        st.write("Recorded trials (ms):",ss.bench)
        if manual>0:
            st.write(f"Processing-time difference: {(1-t/manual)*100:.1f}% (not validated productivity savings).")
