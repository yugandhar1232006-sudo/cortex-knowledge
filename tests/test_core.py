import os
from unittest.mock import Mock
import pytest
from core import extract,run
from fastapi.testclient import TestClient
from api import app
from streamlit.testing.v1 import AppTest
import io
from pypdf import PdfWriter

def corpus(): return extract("review.txt",b"Mira owns the training guide and must finish by January 12.\nDev owns accessibility and deadline January 15.")
def test_workflows():
    for mode in ("summary","brief","email"):
        r=run(corpus(),mode)
        assert "Mira" in r["answer"] and r["citations"] and r["ms"]>=0
def test_qa():
    assert "January 12" in run(corpus(),"qa","Who owns training?")["answer"]
    assert "Not enough" in run(corpus(),"qa","elephant")["answer"]
    assert "Mira" in run(corpus(),"qa","Tell me more about it",history=[("training","")])["answer"]
def test_validation():
    for name,b in [("a.exe",b"bad"),("a.pdf",b"bad"),("a.txt",b""),("a.txt",b"\xff")]:
        with pytest.raises(ValueError): extract(name,b)
def test_pdf_empty():
    w=PdfWriter();w.add_blank_page(612,792);b=io.BytesIO();w.write(b)
    with pytest.raises(ValueError,match="No selectable"): extract("empty.pdf",b.getvalue())
def test_mock_openai():
    m=Mock();m.responses.create.return_value.output_text="Mira [1]"
    with pytest.raises(ValueError):run(corpus(),"qa","training",provider="openai",client=m)
    m.responses.create.assert_not_called()
    assert run(corpus(),"qa","training",provider="openai",consent=True,client=m)["answer"]=="Mira [1]"
    assert m.responses.create.call_args.kwargs["store"] is False
    m.responses.create.return_value.output_text="Fake [99]"
    assert "did not provide" in run(corpus(),"qa","training",provider="openai",consent=True,client=m)["answer"]
def test_api(monkeypatch):
    monkeypatch.setenv("CORTEX_LOCAL_TOKEN","x"*32);c=TestClient(app)
    data={"text":"Training due January 12","mode":"qa","question":"training"}
    assert c.post("/v1/workflow",json=data).status_code==401
    r=c.post("/v1/workflow",json=data,headers={"Authorization":"Bearer "+"x"*32})
    assert r.status_code==200 and "January 12" in r.json()["answer"]
def test_streamlit():
    a=AppTest.from_file("../app.py",default_timeout=10).run()
    assert not a.exception
    next(b for b in a.button if b.label=="Create executive summary").click().run()
    assert not a.exception and any("Mira" in t.value for t in a.text)
    a.text_input[0].set_value("Who owns the training guide?").run()
    next(b for b in a.button if b.label=="Ask Cortex").click().run()
    assert not a.exception and any("Mira" in t.value for t in a.text)
