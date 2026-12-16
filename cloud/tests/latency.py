"""How long the server takes: one sentence, a two-page contract, a Word file and a PDF.

    python tests/latency.py http://127.0.0.1:8080 [licence key]

Every sentence is new to the server (the neural model's memo can't help), except the "again" rows, which show what a
writer sees when a paragraph is read again after its next sentence ends.
"""
import io
import json
import os
import random
import statistics
import sys
import time
import urllib.request

BASE = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://127.0.0.1:8080"
KEY = sys.argv[2] if len(sys.argv) > 2 else None
HERE = os.path.dirname(os.path.abspath(__file__))
TAG = random.randint(1000, 9999)  # makes each run's sentences new to the server

SUBJECTS = ["the tenant", "the licensee", "the consultant", "the contractor", "the borrower", "the seller", "the employee", "the distributor"]
ACTS = ["will pay Rs {n} within {d} days of receipt of an invoice", "must deliver the reports to the client within {d} days",
        "will keep all confidential information secret for {d} months", "agrees that he did not signed the deed on 01/04/2026",
        "shall not sublet the premises without prior written consent", "will maintain insurance of Rs {n} with a reputed insurer"]


def sentence(i):
    s = random.Random(i * 7 + TAG)
    return (s.choice(SUBJECTS) + " " + s.choice(ACTS).format(n=10000 + s.randint(1, 90) * 1000, d=s.randint(5, 90))
            + f" under clause {s.randint(2, 19)}.{s.randint(1, 9)}.")


def contract(n_paras=34):
    out = ["service aggreement", f"This agreement is made on 01/04/2026 at Mumbai between Brightline Analytics Private Limited (the \"Client\") and Meera Iyer (the \"Consultant\"). Reference {TAG}."]
    heads = ["Services", "Payment", "Confidentiality", "Termination", "Liability", "Notices", "Dispute Resolution", "General"]
    k = 0
    for h in heads:
        out.append(h)
        for _ in range(n_paras // len(heads)):
            k += 1
            out.append(sentence(1000 + k).capitalize() + " " + sentence(2000 + k).capitalize())
    return out


def call(path, body=None, files=None):
    headers = {"Authorization": f"Bearer {KEY}"} if KEY else {}
    data = None
    if files:
        boundary = "----inkling" + str(TAG)
        name, blob, ctype = files
        data = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{name}\"\r\nContent-Type: {ctype}\r\n\r\n").encode() \
            + blob + f"\r\n--{boundary}--\r\n".encode()
        headers["Content-Type"] = f"multipart/form-data; boundary={boundary}"
    elif body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(BASE + path, data=data, headers=headers, method="POST" if data else "GET")
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=600) as r:
        out = json.loads(r.read())
    return (time.perf_counter() - t0) * 1000, out


def row(name, ms, extra=""):
    print(f"{name:52} {ms:8.0f} ms  {extra}")


def main():
    h = call("/api/health")[1]
    assert h["engines"]["ready"], "the engine is still loading; try again in a few seconds"
    print(f"server {BASE}  engines: {h['engines']}  load average: {os.getloadavg()[0]:.1f} on {os.cpu_count()} CPUs\n")
    one = [call("/api/proofread", {"text": sentence(i)})[0] for i in range(12)]
    row("one new sentence (median of 12)", statistics.median(one), f"min {min(one):.0f}, max {max(one):.0f}")
    para = " ".join(sentence(100 + i).capitalize() for i in range(3))
    ms, _ = call("/api/proofread", {"text": para})
    row("one new 3-sentence paragraph", ms)
    ms, _ = call("/api/proofread", {"text": para + " " + sentence(200).capitalize()})
    row("same paragraph again, one sentence added", ms)
    c = contract()
    words = sum(len(p.split()) for p in c)
    ms, r = call("/api/proofread", {"texts": c, "context": "\n".join(c[:2])})
    nfix = sum(len(x["fixes"]) for x in r["results"])
    row(f"2-page contract, {len(c)} paragraphs, {words} words (editor)", ms, f"{nfix} fixes")
    ms, r = call("/api/proofread", {"texts": c, "context": "\n".join(c[:2])})
    row("same contract again (answers remembered)", ms)
    from docx import Document
    d = Document()
    for p in contract():
        d.add_paragraph(p.replace(str(TAG), str(TAG + 1)))
    b = io.BytesIO()
    d.save(b)
    ms, r = call("/api/document", files=("contract.docx", b.getvalue(), "application/octet-stream"))
    row("2-page contract as a Word file (/api/document)", ms, f"{r['fixes']} fixes, {len(r['flags'])} to check")
    with open(os.path.join(os.path.dirname(os.path.dirname(HERE)), "desktop", "tests", "fixtures", "leave-and-licence.pdf"), "rb") as f:
        pdf = f.read()
    ms, r = call("/api/pdf", files=("lease.pdf", pdf, "application/pdf"))
    row("2-page PDF, first time (/api/pdf)", ms, f"{r['fixes']} fixes")


if __name__ == "__main__":
    main()
