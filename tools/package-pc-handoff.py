#!/usr/bin/env python3
"""Export committed code and a small allowlist of frozen inputs for the private PC handoff."""
import argparse
import hashlib
import io
import shutil
import subprocess
import tarfile
from pathlib import Path
from tempfile import TemporaryDirectory


INPUTS = (
    "cache/assigned_wayback_urls.csv",
    "cache/capture_manifest.parquet",
    "cache/features.parquet",
    "cache/labels.parquet",
    "cache/master_excerpt.parquet",
    "cache/splits.csv",
    "cache/website_text.parquet",
    "outputs/archive_policy.json",
    "outputs/finbert_training_log.csv",
    "outputs/html_provenance.json",
    "outputs/model_dates.md",
    "outputs/predictions/finbert.csv",
    "outputs/predictions/indicators.csv",
    "outputs/predictions/tfidf_text.csv",
    "outputs/split_counts.csv",
)
TOOLS = {
    "tools/run-on-pc.sh": "run-on-pc.sh",
    "tools/requirements-rocm.txt": "requirements-rocm.txt",
    "docs/PC_HANDOFF.md": "PC_HANDOFF.md",
}


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def package(root, output):
    repo = Path(__file__).resolve().parents[1]

    def git(*args):
        return subprocess.check_output(["git", "-C", str(repo), *args])

    revision = git("rev-parse", "HEAD").decode().strip()
    code = git("archive", revision, "memesurv", *TOOLS)
    if output.exists():
        raise FileExistsError(f"Refusing to overwrite {output}")
    with TemporaryDirectory() as place:
        bundle = Path(place) / "memecoin-pc-handoff"
        bundle.mkdir()
        with tarfile.open(fileobj=io.BytesIO(code), mode="r:") as archive:
            for member in archive.getmembers():
                if not member.isfile():
                    continue
                dest = bundle / TOOLS.get(member.name, "code/" + member.name)
                dest.parent.mkdir(parents=True, exist_ok=True)
                with archive.extractfile(member) as content:
                    dest.write_bytes(content.read())
        for path in INPUTS:
            dest = bundle / "run" / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(root / path, dest)
        (bundle / "CODE_REVISION").write_text(revision + "\n")
        files = sorted(p for p in bundle.rglob("*") if p.is_file())
        (bundle / "SHA256SUMS").write_text("".join(
            f"{digest(file)}  {file.relative_to(bundle).as_posix()}\n" for file in files))
        with tarfile.open(output, "w:gz") as archive:
            archive.add(bundle, arcname=bundle.name)
    print(f"{digest(output)}  {output.name}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    options = parser.parse_args()
    package(options.root, options.output)
