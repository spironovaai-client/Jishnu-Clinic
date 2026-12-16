"""Build the checked-in CSS and JavaScript bundles using esbuild (Node.js)."""
import os
import subprocess

from app.config import ROOT

STATIC = ROOT / "app" / "static"

def minify(source, output, kind):
    cli = os.environ.get("JISHNU_ESBUILD")
    command = [cli] if cli else ["npx.cmd" if os.name == "nt" else "npx", "--yes", "esbuild@0.28.2"]
    result = subprocess.run(
        [*command, f"--loader={kind}", "--minify"],
        input=source, text=True, check=True, stdout=subprocess.PIPE,
    )
    output.write_text(result.stdout, encoding="utf-8")

def main():
    styles = ("variables", "main", "components", "responsive")
    css = "\n".join((STATIC / "css" / f"{name}.css").read_text(encoding="utf-8") for name in styles)
    minify(css, STATIC / "css" / "site.min.css", "css")
    for name in ("main", "animations", "home-intro"):
        source = (STATIC / "js" / f"{name}.js").read_text(encoding="utf-8")
        minify(source, STATIC / "js" / f"{name}.min.js", "js")

if __name__ == "__main__":
    main()
