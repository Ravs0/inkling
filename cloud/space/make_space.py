"""Put Inkling Web on a free Hugging Face Space (Docker), from a machine where the Harper wheel is built and the
neural model is converted, so the Space's own build only installs Python packages (a few minutes, no Rust, no torch).

    python cloud/space/make_space.py build  [folder]            assemble the Space in a folder (default: build/space)
    python cloud/space/make_space.py push   [folder] [name]     create or update <your account>/<name> (default: inkling)

`push` needs a Hugging Face access token with write access (HF_TOKEN, or `huggingface-cli login`).
The Space runs in demo mode: anyone with the link can use it, with daily limits on the Claude features. Licence keys
live in the Space's temporary storage on the free tier; they are lost when the Space restarts.
"""
from __future__ import annotations

import glob
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

README = """---
title: Inkling
emoji: 🐙
colorFrom: indigo
colorTo: green
sdk: docker
app_port: 7860
pinned: false
short_description: Contract drafting assistant for Indian lawyers
---

# Inkling

A contract-drafting assistant for Indian lawyers: type a contract and it tidies itself as you go ("shall" where a
party is bound, INR amounts in words and figures, defined terms, grammar), flags legal risks under Indian law, and
fixes Word and PDF contracts. Source: https://github.com/Ravs0/inkling
"""

DOCKERFILE = """# Inkling Web on a Hugging Face Space. Built by cloud/space/make_space.py: the Harper grammar engine (wheels/) and
# the neural grammar model (desktop/inkling/models/) arrive pre-built, so this build only installs Python packages.
FROM python:3.12.8-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends \\
        fonts-liberation fonts-crosextra-carlito fonts-crosextra-caladea fonts-dejavu-core libgomp1 \\
    && rm -rf /var/lib/apt/lists/*
# Spaces run the container as user 1000 with no persistent disk: keep licence keys and work files in a folder it owns
RUN useradd --create-home --uid 1000 user
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PORT=7860 \\
    INKLING_DB=/home/user/data/licences.db INKLING_WORK=/home/user/work DEMO_MODE=1 DEMO_AI_DAILY=300
COPY requirements.txt /tmp/requirements.txt
COPY wheels /tmp/wheels
RUN pip install -r /tmp/requirements.txt /tmp/wheels/*.whl && rm -rf /tmp/wheels /tmp/requirements.txt
COPY --chown=user app /app
RUN python -c "import sys; sys.path[:0] = ['/app/desktop']; import inkling_harper, spacy, en_core_web_sm, ctranslate2; from inkling import brain, gec; brain.load(); assert brain._nlp and brain._harper and gec.available()"
USER user
RUN mkdir -p /home/user/data /home/user/work
WORKDIR /app/cloud
EXPOSE 7860
CMD ["sh", "-c", "uvicorn app:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips='*' --timeout-keep-alive 75 --no-access-log"]
"""


def build(out):
    model = os.path.join(ROOT, "desktop", "inkling", "models", "gec-t5-small")
    wheels = sorted(glob.glob(os.path.join(ROOT, "desktop", "native", "harper_py", "target", "wheels", "inkling_harper-*manylinux*.whl")))
    if not os.path.exists(os.path.join(model, "model.bin")):
        sys.exit("The neural model isn't here: run python desktop/tools/fetch_gec_model.py first.")
    if not wheels:
        sys.exit("The Harper wheel isn't built: run maturin build --release in desktop/native/harper_py first.")
    if os.path.exists(out):
        shutil.rmtree(out)
    app = os.path.join(out, "app")
    shutil.copytree(os.path.join(ROOT, "desktop", "inkling"), os.path.join(app, "desktop", "inkling"),
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "service.json"))
    os.makedirs(os.path.join(app, "desktop", "tools"))
    shutil.copy(os.path.join(ROOT, "desktop", "tools", "tidy_document.py"), os.path.join(app, "desktop", "tools"))
    os.makedirs(os.path.join(app, "server"))
    for f in ("inkling_server.py", "admin.py"):
        shutil.copy(os.path.join(ROOT, "server", f), os.path.join(app, "server"))
    os.makedirs(os.path.join(app, "cloud"))
    shutil.copy(os.path.join(ROOT, "cloud", "app.py"), os.path.join(app, "cloud"))
    shutil.copytree(os.path.join(ROOT, "cloud", "static"), os.path.join(app, "cloud", "static"))
    shutil.copytree(os.path.join(ROOT, "web", "assets"), os.path.join(app, "web", "assets"))
    os.makedirs(os.path.join(out, "wheels"))
    shutil.copy(wheels[-1], os.path.join(out, "wheels"))
    shutil.copy(os.path.join(ROOT, "cloud", "requirements.txt"), out)
    with open(os.path.join(out, "Dockerfile"), "w", encoding="utf-8") as f:
        f.write(DOCKERFILE)
    with open(os.path.join(out, "README.md"), "w", encoding="utf-8") as f:
        f.write(README)
    with open(os.path.join(out, ".gitattributes"), "w", encoding="utf-8") as f:
        f.write("*.bin filter=lfs diff=lfs merge=lfs -text\n*.whl filter=lfs diff=lfs merge=lfs -text\n*.model filter=lfs diff=lfs merge=lfs -text\n")
    size = sum(os.path.getsize(os.path.join(d, f)) for d, _, fs in os.walk(out) for f in fs)
    print(f"Space assembled in {out} ({size / 1e6:.0f} MB)")


def push(out, name):
    from huggingface_hub import HfApi
    api = HfApi()
    user = api.whoami()["name"]
    repo = f"{user}/{name}"
    api.create_repo(repo, repo_type="space", space_sdk="docker", exist_ok=True)
    api.upload_folder(folder_path=out, repo_id=repo, repo_type="space", commit_message="Inkling Web")
    print(f"https://huggingface.co/spaces/{repo}")
    print(f"https://{user.lower().replace('_', '-')}-{name.lower()}.hf.space")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "build"
    folder = os.path.abspath(sys.argv[2]) if len(sys.argv) > 2 else os.path.join(ROOT, "build", "space")
    if cmd == "build":
        build(folder)
    elif cmd == "push":
        push(folder, sys.argv[3] if len(sys.argv) > 3 else "inkling")
    else:
        sys.exit(__doc__)
