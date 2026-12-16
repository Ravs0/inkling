"""A stand-in for the Anthropic Messages API (streaming), for end-to-end runs without a real key or tokens.

    python tests/fake_claude.py 8799     then start the app with ANTHROPIC_BASE_URL=http://127.0.0.1:8799 ANTHROPIC_API_KEY=test

It answers the way Claude would for Inkling's prompts and records each request in fake_claude_requests.jsonl
(next to this file's working directory) so a test can check the model, effort and fallbacks that were sent.
"""
import json
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

LOG = "fake_claude_requests.jsonl"


def reply_for(prompt):
    if "Redraft this text" in prompt:
        body = prompt.rsplit("Redraft this text:", 1)[1]
        if "pay" in body.lower():
            return "The Licensee shall pay the monthly licence fee of Rs 45000 on or before the fifth day of each calendar month."
        return "The Parties shall perform their respective obligations under this Agreement in good faith."
    if "Reply with ONLY a JSON array" in prompt:
        return json.dumps([{"quote": "best efforts", "replacement": "reasonable efforts", "type": "risk",
                            "reason": "Indian courts have not settled what best efforts requires.", "law": ""}])
    if "Draft the contract they agreed" in prompt:
        return json.dumps({"title": "Consultancy Agreement", "agreed": ["Monthly analysis for retail clients", "Fee of INR 1,50,000 a month"],
                           "open_points": ["Start date"], "paragraphs": [
            {"k": "title", "t": "Consultancy Agreement"},
            {"k": "preamble", "t": "This Agreement is made on [Date] between Brightline Analytics Private Limited (the “Client”) and Meera Iyer (the “Consultant”)."},
            {"k": "heading", "t": "Services"},
            {"k": "clause", "t": "The Consultant will prepare the monthly analysis for the Client’s retail clients."},
            {"k": "heading", "t": "Fees"},
            {"k": "clause", "t": "The Client shall pay the Consultant a fee of Rs 150000 per month within 30 days of invoice."},
            {"k": "signature", "t": "IN WITNESS WHEREOF the Parties have signed this Agreement."}]})
    if "Check this draft contract" in prompt:
        return json.dumps({"verdict": "Lawful and workable once the start date is filled in.", "issues": [
            {"severity": "check", "clause": "Fees", "problem": "No late-payment interest.", "law": "", "fix": "Add interest at 12% a year."}],
            "mismatches": [], "improve_for_user": ["Add a limitation of liability."], "missing": ["Data protection"]})
    if "Match the sections by topic" in prompt:
        ids = sorted(set(re.findall(r"\b([AB]\d+) \[", prompt)), key=lambda i: (i[0], int(i[1:])))
        a = [i for i in ids if i.startswith("A")]
        b = [i for i in ids if i.startswith("B")]
        n = max(len(a), len(b))
        a += [None] * (n - len(a))
        b += [None] * (n - len(b))
        topics = [{"topic": f"Section {k + 1}", "a": [x] if x else [], "b": [y] if y else [], "pick": "a" if x else "b",
                   "favours": "balanced", "why": "Clearer and enforceable.", "improve": "Name the seat of arbitration."}
                  for k, (x, y) in enumerate(zip(a, b))]
        return json.dumps({"title": "Consultancy Agreement", "summary": "A balanced merge of both drafts.", "topics": topics, "missing": []})
    if '"heading"' in prompt and "paragraphs" in prompt:
        return json.dumps({"heading": "Non-Solicitation", "paragraphs": [
            "During the term of this Agreement and for twelve (12) months after it ends, the Consultant shall not solicit any employee of the Client."]})
    return "OK"


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        n = int(self.headers.get("content-length", 0))
        req = json.loads(self.rfile.read(n) or b"{}")
        with open(LOG, "a") as f:
            f.write(json.dumps({"path": self.path, "headers": {k.lower(): v for k, v in self.headers.items() if k.lower().startswith("anthropic")},
                                "body": {k: v for k, v in req.items() if k != "messages"}}) + "\n")
        content = req["messages"][0]["content"]
        prompt = content if isinstance(content, str) else "".join(b.get("text", "") for b in content)
        text = reply_for(prompt)
        model = req.get("model", "claude-opus-5-5")
        events = [
            ("message_start", {"type": "message_start", "message": {"id": "msg_fake", "type": "message", "role": "assistant", "model": model,
                                                                     "content": [], "stop_reason": None, "stop_sequence": None,
                                                                     "usage": {"input_tokens": len(prompt) // 4, "output_tokens": 1}}}),
            ("content_block_start", {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}}),
        ]
        for piece in re.findall(r".{1,40}", text, re.S):
            events.append(("content_block_delta", {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": piece}}))
        events += [("content_block_stop", {"type": "content_block_stop", "index": 0}),
                   ("message_delta", {"type": "message_delta", "delta": {"stop_reason": "end_turn", "stop_sequence": None},
                                      "usage": {"output_tokens": len(text) // 4}}),
                   ("message_stop", {"type": "message_stop"})]
        self.send_response(200)
        self.send_header("content-type", "text/event-stream")
        self.end_headers()
        for name, data in events:
            self.wfile.write(f"event: {name}\ndata: {json.dumps(data)}\n\n".encode())
        self.wfile.flush()


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1]) if len(sys.argv) > 1 else 8799), H).serve_forever()
