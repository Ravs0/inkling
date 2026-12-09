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
