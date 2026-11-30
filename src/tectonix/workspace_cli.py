"""Tectonic v2 workspaces backed by the pinned Nix resource bundle."""

import argparse
import json
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from .nix.workspace import BUNDLE, read_workspace


def create(root):
    # Upstream new/init resolves its initial bundle via HTTP. Create the same
    # editable three-file project without needing a network or compiler.
    files = {
        "Tectonic.toml": (
            f"[doc]\nname = {json.dumps(root.name, ensure_ascii=False)}\nbundle = \"{BUNDLE}\"\n\n"
            '[[output]]\nname = "default"\ntype = "pdf"\n'
        ),
        "src/_preamble.tex": "\\documentclass{article}\n\\title{My Title}\n\\begin{document}\n",
        "src/index.tex": "Hello, world.\n",
        "src/_postamble.tex": "\\end{document}\n",
    }
    for name in files:
        if os.path.lexists(root / name):
            raise SystemExit(f"tectonix: refusing to overwrite {root / name}")
    (root / "src").mkdir(parents=True, exist_ok=True)
    for name, content in files.items():
        with (root / name).open("x", encoding="utf-8") as f:
            f.write(content)
    print(f"Created {root / 'Tectonic.toml'}")


def run(argv, offline, nix_build, generate_vendor, compile_file):
    parser = argparse.ArgumentParser(prog="nextonix", description="Tectonic workspace commands with Nix resources")
    parser.add_argument("command", choices=("new", "init", "build", "vendor", "dump", "watch", "bundle", "show", "compile"))
    if not argv or argv[0] in ("-h", "--help"):
        parser.print_help()
        return 0
    if argv[0] in ("-V", "--version"):
        return compile_file(["--version"], offline)
    command = parser.parse_args(argv[:1]).command
    args = argv[1:]
    if command in ("new", "init", "vendor"):
        sub = argparse.ArgumentParser(prog=f"nextonix {command}")
        if command == "new":
            sub.add_argument("directory", nargs="?", default=".")
        if command == "vendor":
            sub.add_argument("packages", nargs="*", metavar="TEXLIVE-PACKAGE")
        parsed = sub.parse_args(args)
        if command != "vendor":
            create(Path(getattr(parsed, "directory", ".")).resolve())
            return 0
    if command == "compile":
        return compile_file(args, offline)

    def native(engine):
        os.execv(engine / "bin/tectonic", ["tectonic", "-X", command, *args])

    if command == "show" or any(a in ("-h", "--help") for a in args):
        native(nix_build(None, offline, "--argstr", "target", "engine"))

    cwd = Path.cwd()
    root = next((p for p in (cwd, *cwd.parents) if (p / "Tectonic.toml").is_file()), None)
    if root is None:
        raise SystemExit("tectonix: no Tectonic.toml here or in a parent directory")
    read_workspace(root)
    manifest = root / "vendor.nix"
    if command == "vendor" or not os.path.lexists(manifest):
        generate_vendor(root / "Tectonic.toml", offline, parsed.packages if command == "vendor" else ())
        print(f"Wrote {manifest}", file=sys.stderr)
    if command == "vendor":
        return 0
    compiler = nix_build(None, offline, "--argstr", "target", "compiler", "--argstr", "vendorFile", manifest)
    link = root / BUNDLE
    link.parent.mkdir(exist_ok=True)
    if not link.is_symlink() or link.readlink() != compiler / "bundle":
        if os.path.lexists(link) and not link.is_symlink():
            raise SystemExit(f"tectonix: refusing to replace {link}")
        with TemporaryDirectory(dir=link.parent) as tmp:
            staged = Path(tmp) / "bundle"
            staged.symlink_to(compiler / "bundle")
            staged.replace(link)
    # Upstream resolves relative bundle paths against the process directory.
    os.chdir(root)
    native(compiler)
