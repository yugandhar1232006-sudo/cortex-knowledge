# Cortex | Knowledge studio

Private, local-first review application for structured document productivity.

## Run
1. Use Python 3.14 and create a virtual environment.
2. Install requirements: `pip install -r requirements.txt`.
3. Run `streamlit run app.py`. Open http://127.0.0.1:8512.
4. Use the fictional sample or import up to five UTF-8 TXT/Markdown or text-enabled PDFs (10 MB, max 100 pages each, max 120,000 extracted characters per document). No OCR.
5. Generate an extractive summary, follow-up Q&A, decision brief or email; inspect source excerpts and download drafts. Local mode is deterministic and not a language model.
6. Optional: set OPENAI_API_KEY and CORTEX_OPENAI_MODEL as server-side environment variables, and explicitly consent in the UI. The selected source text and up to three recent questions go to the provider. No live API calls were performed during development. API usage can cost money. The app does not send drafts or execute tools.
7. Optional loopback REST API: set a random 32+ character CORTEX_LOCAL_TOKEN privately in the launch environment, run `uvicorn api:app --host 127.0.0.1 --port 8513`. POST /v1/workflow with Authorization: Bearer token and JSON text, mode, question. Local extractive processing only.
8. Run `python -m pytest -q`.

## Architecture
Streamlit session -> validation & text extraction (pypdf) -> bounded passages -> keyword ranking -> extractive drafts OR explicitly consented OpenAI Responses API -> cited output -> session output list. FastAPI exposes a separate protected local endpoint. Sources and history are in memory, reset when corpus changes. No database, public account, deployment or external file upload service.

## Measurement
Benchmark measures five local server-side summary runs, shows observed median, and allows user to enter actual manual time for the same task. This does not establish equivalent quality or 70% productivity savings. Do not put any percentage on a resume before independently measuring end-to-end completion and correctness.

## Security and readiness
Review only: loopback bind, CORS/XSRF protections, no credentials in frontend, file type/size limits, no external model calls without consent, ten model requests per session, untrusted source handling, bounded input/output, invalid model citation refusal, no automatic tool calls or outgoing emails. Model citations index source excerpts but do not prove semantic factual consistency. PDF parsing is not sandboxed; use trusted test PDFs. This is not a multi-user production release. Authentication, tenant isolation, distributed rate limits, CSP/HSTS behind verified HTTPS, dependency/SAST/DAST audit, privacy/terms, monitoring and recoverability are required before public deployment. Source data and API key never committed. 

## Customer readiness (FDE workflow)
Use the Customer readiness tab. Customer name, custom requirement names, independent SOP/policy text/files and customer intake text/files remain session-local. For deterministic evidence validation, put one explicit fact per line: `Requirement name | MET / NOT MET / UNKNOWN | evidence detail`. The assessment matches requirement phrases in policy excerpts and exact normalized requirement names in customer records. Conflicting positive/negative facts block, missing/unknown facts remain unverified, and all explicit positive facts with matching policy excerpts lead to a provisional READY recommendation. This is not an automatic launch decision or semantic policy interpreter. Review and edit the action plan, then explicitly mark it reviewed to enable JSON download; approval of launch/actual CRM updates are separate and not implemented. Optional FastAPI `POST /v1/readiness` uses the existing bearer token and accepts JSON customer, requirements, policy and intake strings; it returns an unreviewed recommendation only. No outbound requests, no customer credentials or third-party data sent.

## Hosted portfolio review (Vercel, stateless FastAPI)
The separate `web/` frontend uses the same Python engines. The browser retains sources and outputs only in memory. For hosted review, public access to the login page does not grant access to any processing endpoint. Hosted file limit is 2.5 MB per file because serverless request sizes are constrained; extracted text returns to the authenticated browser. All server requests are stateless. No model-provider calls for hosted review; OpenAI is available only in the local Streamlit mode after explicit configuration and consent. Never upload private college or company documents for the development demo.

Configure a dedicated managed auth project. Clerk development instance uses shared OAuth credentials only for development/review and is NOT a production deployment. Enable email and password, mandatory email verification, signup, password reset, Google and GitHub social connections in the separate Clerk dashboard; set `CORTEX_CLERK_PUBLISHABLE_KEY` and exact HTTPS `CORTEX_WEB_ORIGIN` in the Vercel project. The app serves the configured Clerk frontend SDK and verifies JWT signature, issuer, expiration, subject, session and exact authorized party server-side for each request. No Clerk secret is required for this public-key validation. User profile shows the current provider identity and date metadata, not fabricated full sign-in history. Alternative dedicated Firebase web auth is supported via the env example, but provider setup and quota must be verified separately. With no auth configuration, the login screen explicitly indicates pending setup and protected endpoints fail closed. Do not link existing projects' credentials.

The hosting adapter has per-instance request throttling (not distributed limits), same-origin checks, no cross-origin API authorization, session token verification, no-store, CSP and response security headers. Deployment sign-in, production email delivery, OAuth and browser/mobile validation, distributed rate limits, dependency security audit, custom domain, legal pages and monitoring remain launch requirements; tests use mock identities and synthetic documents. Do not present this as production-ready until verified. See Vercel FastAPI deployment docs and Clerk production environment docs for setup.

### No-sign-in hosted portfolio demo
When `CORTEX_PUBLIC_DEMO=1` and `CORTEX_WEB_ORIGIN` is the exact hosted HTTPS origin, the frontend opens an explicitly labelled public demo without account features. Separate same-origin `/demo/extract`, `/demo/workflow`, and `/demo/readiness` endpoints enforce size and per-instance rate limits. The original `/api/*` protected routes remain fail-closed when authentication is unconfigured. Upload only synthetic or redacted files: processing takes place on the server, with no Cortex database, paid AI call or outbound customer action. Public demo does not have production authentication, distributed abuse controls or a verified security audit; disable public mode for real data.
