# Inkling AI service

The desktop app's AI features (legal redrafting, chat, drafting a contract from a conversation, the PDF legal
rewrite, the mood check-in) call this service. You run it; customers only type the licence key you sell them.
Everything else in Inkling (typing fixes, spelling, grammar, formatting, PDF fixing) runs offline and never calls it.

## What it does

- Holds **your** Anthropic API key (customers never see it).
- Checks each request's licence key (stored hashed) and a **daily request limit** per licence (default 300).
- Calls Claude: Opus 5.5 for drafting, Sonnet 5.5 for chat, Haiku 5.5 for the webcam photo. If Claude declines a
  drafting or chat request, the API retries on a fallback model in the same call (`fallbacks: "default"`).
- Never logs or stores prompts or replies; it keeps only per-licence counts of requests and tokens per day.

## Run it

```bash
docker build -t inkling-ai .
docker run -d -p 8080:8080 -v inkling-data:/data -e ANTHROPIC_API_KEY=sk-ant-... inkling-ai
```

Put it behind HTTPS (any host with a TLS proxy: Fly.io, Render, Railway, a VPS with Caddy). Then build the
installer with that address (`desktop/build/build.ps1 -Server https://ai.example.com`).

## Licences

```bash
docker exec -it <container> python admin.py add "Priya Nair, order 1043" --daily 300   # prints the key to send her
docker exec -it <container> python admin.py list
docker exec -it <container> python admin.py revoke INK-....
```

Hook `admin.py add` to your payment provider's "order paid" webhook (Paddle, Lemon Squeezy) to issue keys automatically.

## Tests

`python -m pytest tests` runs the app's own client code against this server over HTTP, with Claude replaced by a
stand-in (no API key, no cost).
