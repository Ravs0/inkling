"""Publish the web editor to the free static Hugging Face Space.

    HF_TOKEN=... python3 web/publish_space.py [owner/space]

Uploads web/index.html and everything in web/assets/ in one commit, so the live
page never pairs a new index.html with old assets. Refuses to publish a page with
merge-conflict markers or a reference to a local file that does not exist.
"""
import os, re, sys
from huggingface_hub import HfApi, CommitOperationAdd

HERE = os.path.dirname(os.path.abspath(__file__))
SPACE = sys.argv[1] if len(sys.argv) > 1 else "ravs0/inkling"


def main():
    page = open(os.path.join(HERE, "index.html"), encoding="utf-8").read()
    files = ["index.html"] + ["assets/" + f for f in sorted(os.listdir(os.path.join(HERE, "assets")))]
    for rel in files:
        text = open(os.path.join(HERE, rel), encoding="utf-8", errors="replace").read()
        if re.search(r"^(<<<<<<<|>>>>>>>) ", text, re.M) or re.search(r"^=======$", text, re.M):
            sys.exit(f"refusing to publish: merge-conflict markers in {rel}")
    for ref in re.findall(r'(?:src|href)="(?!https?:|data:|#|mailto:)([^"]+)"', page):
        if not os.path.exists(os.path.join(HERE, ref.lstrip("/"))):
            sys.exit(f"refusing to publish: index.html refers to {ref}, which does not exist")
    ops = [CommitOperationAdd(rel, os.path.join(HERE, rel)) for rel in files]
    api = HfApi(token=os.environ.get("HF_TOKEN"))
    info = api.create_commit(SPACE, repo_type="space", operations=ops, commit_message="Publish web editor")
    print(f"published {len(files)} files: {info.commit_url}")


if __name__ == "__main__":
    main()
