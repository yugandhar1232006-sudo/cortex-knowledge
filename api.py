"""Optional loopback REST API, authenticated by server-set token."""
import os,hmac
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field
from core import extract,run
app=FastAPI(title="Cortex local REST API",docs_url=None,redoc_url=None,openapi_url=None)
class Request(BaseModel):
    text:str=Field(min_length=1,max_length=120000)
    mode:str
    question:str=Field(default="",max_length=1800)
@app.post("/v1/workflow")
def workflow(r:Request,authorization:str=Header(default="")):
    token=os.getenv("CORTEX_LOCAL_TOKEN","")
    if len(token)<32 or not hmac.compare_digest(authorization,"Bearer "+token): raise HTTPException(401,"Unauthorized")
    try: return run(extract("API source.txt",r.text.encode()),r.mode,r.question)
    except ValueError as e: raise HTTPException(400,str(e))

from readiness import assess
class ReadinessRequest(BaseModel):
    customer:str=Field(min_length=1,max_length=100)
    requirements:str=Field(min_length=1,max_length=3500)
    policy:str=Field(min_length=1,max_length=120000)
    intake:str=Field(default="",max_length=120000)
@app.post("/v1/readiness")
def readiness(r:ReadinessRequest,authorization:str=Header(default="")):
    token=os.getenv("CORTEX_LOCAL_TOKEN","")
    if len(token)<32 or not hmac.compare_digest(authorization,"Bearer "+token): raise HTTPException(401,"Unauthorized")
    try: return assess(r.customer,r.requirements,extract("API policy.txt",r.policy.encode()),extract("API intake.txt",r.intake.encode()) if r.intake.strip() else [])
    except ValueError as e: raise HTTPException(400,str(e))
