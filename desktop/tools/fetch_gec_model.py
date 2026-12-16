"""Download Unbabel's T5-small grammar correction model (Apache-2.0) and convert it to CTranslate2 int8 for
inkling/gec.py. Build-time only (needs torch and transformers); the app itself needs only ctranslate2.

    python tools/fetch_gec_model.py
"""
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "inkling", "models", "gec-t5-small")
REPO, REVISION = "Unbabel/gec-t5_small", "c958d53bfbce19c87342b69fc6bcaba7303d076f"  # pinned commit (Sept 2021)


def main():
    if os.path.exists(os.path.join(OUT, "model.bin")):
        print("already there:", OUT)
        return
    from huggingface_hub import snapshot_download
    src = snapshot_download(REPO, revision=REVISION, local_dir=os.path.join(tempfile.mkdtemp(), "src"))
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    subprocess.check_call([sys.executable, "-m", "ctranslate2.converters.transformers", "--model", src, "--output_dir", OUT,
                           "--quantization", "int8", "--force"])
    shutil.copy(os.path.join(src, "spiece.model"), OUT)
    shutil.copy(os.path.join(src, "README.md"), os.path.join(OUT, "MODEL_CARD.md"))
    with open(os.path.join(OUT, "LICENSE.txt"), "w", encoding="utf-8") as f:
        f.write("Unbabel/gec-t5_small, licensed under the Apache License 2.0: https://www.apache.org/licenses/LICENSE-2.0\n")
    print("model ready:", OUT)


if __name__ == "__main__":
    main()
