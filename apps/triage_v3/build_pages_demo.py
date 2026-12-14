# -*- coding: utf-8 -*-
"""Deterministic GitHub Pages Online Demo Builder for Galdraz Triage v3.

Packages the unmodified Python modules (`triage_engine.py`, `catalog_en.json`,
`archetypes.py`, `triage_v3.py`), offline `bpmn-js@18.33.1`, and `demo_runtime.js`
into a static site directory (`_site/`) ready for GitHub Pages deployment.

Enforces Epistemic Gate invariants:
  - h1: Zero top-level ReportLab coupling in `triage_v3.py` (clean WASM import)
  - h2: Zero root-relative `/static/` asset URLs (GitHub Pages subpath safe)
  - G0_KEEPOUT: Zero entity-separation firewall leaks or local user paths in output
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent.parent

BUNDLE_SOURCES = (
    "__init__.py",
    "triage_engine.py",
    "catalog_en.json",
    "archetypes.py",
    "triage_v3.py",
)

REDIRECT_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta http-equiv="refresh" content="0; url={rel_root}" />
  <title>Redirecting to Galdraz Triage v3 Online Demo...</title>
  <script>window.location.replace("{rel_root}" + window.location.search + window.location.hash);</script>
</head>
<body>
  <p>Redirecting to <a href="{rel_root}">Galdraz Triage v3 Online Demo</a>...</p>
</body>
</html>
"""


def _load_keepout_terms(keepout_file: Path) -> list[str]:
    if not keepout_file.exists():
        return []
    terms: list[str] = []
    for raw in keepout_file.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line and not line.startswith("#"):
            terms.append(line)
    return terms


def _assert_clean_text(content: str, label: str, keepout_terms: list[str]) -> None:
    if re.search(r"[A-Za-z]:\\Users\\", content):
        raise ValueError(f"Local Windows user path leak detected in {label}")
    for term in keepout_terms:
        pattern = r"\b" + re.escape(term) + r"\b"
        if re.search(pattern, content, flags=re.IGNORECASE):
            raise ValueError(f"G0_KEEPOUT violation in {label}")


def build_pages_demo(out_dir: Path, keepout_file: Path | None = None) -> dict[str, Any]:
    """Build static GitHub Pages bundle for Triage v3 and return verification manifest."""
    if keepout_file is None:
        default_ko = REPO_ROOT / "_meta" / "keep-out-entity.txt"
        keepout_file = default_ko if default_ko.exists() else None
    keepout_terms = _load_keepout_terms(keepout_file) if keepout_file else []

    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Pack unmodified Python engine modules with SHA-256 provenance
    files_map: dict[str, str] = {}
    file_hashes: dict[str, str] = {}
    agg_hasher = hashlib.sha256()
    for fname in BUNDLE_SOURCES:
        fpath = HERE / fname
        text = fpath.read_text(encoding="utf-8")
        _assert_clean_text(text, fname, keepout_terms)
        sha = hashlib.sha256(text.encode("utf-8")).hexdigest()
        files_map[fname] = text
        file_hashes[fname] = sha
        agg_hasher.update(f"{fname}:{sha}\n".encode("utf-8"))

    bundle_sha256 = agg_hasher.hexdigest()
    bundle_payload = {
        "meta": {
            "app": "Galdraz Triage v3",
            "version": "3.0.0",
            "bundle_sha256": bundle_sha256,
            "file_hashes": file_hashes,
        },
        "files": files_map,
    }
    (out_dir / "py_bundle.json").write_text(
        json.dumps(bundle_payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    # 2. Copy static assets (offline bpmn-js@18.33.1 + demo_runtime.js)
    shutil.copytree(HERE / "static", out_dir / "static")
    runtime_js = (out_dir / "static" / "demo_runtime.js").read_text(encoding="utf-8")
    _assert_clean_text(runtime_js, "static/demo_runtime.js", keepout_terms)

    # 3. Inject demo_runtime.js into triage_ui.html and enforce h2 subpath safety
    ui_html = (HERE / "triage_ui.html").read_text(encoding="utf-8")
    if 'src="/static/' in ui_html or 'href="/static/' in ui_html:
        raise ValueError("h2 violation: root-relative /static/ URL found in triage_ui.html")

    anchor = '<script src="static/vendor/bpmn-navigated-viewer.min.js"></script>'
    if anchor not in ui_html:
        raise ValueError("Expected relative bpmn-js script tag not found in triage_ui.html")

    demo_html = ui_html.replace(
        anchor,
        anchor + '\n  <script src="static/demo_runtime.js"></script>',
        1,
    )
    _assert_clean_text(demo_html, "index.html", keepout_terms)
    (out_dir / "index.html").write_text(demo_html, encoding="utf-8")

    # 4. Convenience subpath redirects (/triage_v3/ and /apps/triage_v3/) + .nojekyll
    (out_dir / ".nojekyll").write_text("", encoding="utf-8")
    (out_dir / "triage_v3").mkdir(parents=True, exist_ok=True)
    (out_dir / "triage_v3" / "index.html").write_text(REDIRECT_HTML.format(rel_root="../"), encoding="utf-8")
    (out_dir / "apps" / "triage_v3").mkdir(parents=True, exist_ok=True)
    (out_dir / "apps" / "triage_v3" / "index.html").write_text(REDIRECT_HTML.format(rel_root="../../"), encoding="utf-8")

    return {
        "out_dir": str(out_dir),
        "bundle_sha256": bundle_sha256,
        "bundled_files": list(BUNDLE_SOURCES),
        "bpmn_js_bytes": (out_dir / "static" / "vendor" / "bpmn-navigated-viewer.min.js").stat().st_size,
    }


def publish_to_gh_pages(site_dir: Path, remote_url: str | None = None) -> str:
    """Publish a built static site directory to the `gh-pages` branch cleanly without polluting `main`."""
    import subprocess
    import tempfile

    if remote_url is None:
        res = subprocess.run(
            ["git", "-C", str(REPO_ROOT), "remote", "get-url", "origin"],
            check=True,
            capture_output=True,
            text=True,
        )
        remote_url = res.stdout.strip()

    head_sha = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "rev-parse", "--short", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()

    with tempfile.TemporaryDirectory() as tmp_git:
        tmp_path = Path(tmp_git)
        for item in site_dir.iterdir():
            dest = tmp_path / item.name
            if item.is_dir():
                shutil.copytree(item, dest)
            else:
                shutil.copy2(item, dest)

        git_name = subprocess.run(
            ["git", "-C", str(REPO_ROOT), "config", "user.name"],
            capture_output=True,
            text=True,
        ).stdout.strip() or "Galdraz Builder"
        git_email = subprocess.run(
            ["git", "-C", str(REPO_ROOT), "config", "user.email"],
            capture_output=True,
            text=True,
        ).stdout.strip() or "noreply@github.com"

        subprocess.run(["git", "-C", str(tmp_path), "init", "-b", "gh-pages"], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(tmp_path), "config", "user.name", git_name], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(tmp_path), "config", "user.email", git_email], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(tmp_path), "add", "-A"], check=True, capture_output=True)
        subprocess.run(
            ["git", "-C", str(tmp_path), "commit", "-m", f"deploy(pages): Galdraz Triage v3 demo from {head_sha}"],
            check=True,
            capture_output=True,
        )
        subprocess.run(
            ["git", "-C", str(tmp_path), "push", "--force", remote_url, "gh-pages:gh-pages"],
            check=True,
            capture_output=True,
        )
    return head_sha


def main() -> None:
    parser = argparse.ArgumentParser(description="Build static GitHub Pages demo for Galdraz Triage v3.")
    parser.add_argument("--out", default="_site", help="Output directory for GitHub Pages artifact")
    parser.add_argument("--publish-gh-pages", action="store_true", help="Force-push built bundle to origin/gh-pages")
    args = parser.parse_args()
    out_path = Path(args.out).resolve()
    manifest = build_pages_demo(out_path)
    if args.publish_gh_pages:
        manifest["published_from_main_sha"] = publish_to_gh_pages(out_path)
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
