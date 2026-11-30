"""Tectonic v2 workspaces backed by the pinned Nix resource bundle."""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from .nix.workspace import link_dir, prepare_workspace, read_workspace, vendor_file


def create(root):
    # Upstream new/init resolves its initial bundle via HTTP. Create the same
    # editable three-file project without needing a network or compiler.
    files = {
        "Tectonic.toml": (
            f"[doc]\nname = {json.dumps(root.name, ensure_ascii=False)}\n"
            'bundle = "https://data1.fullyjustified.net/tlextras-2022.0r0.tar"\n\n'
            '[doc.metadata.tectonix]\nvendor = "vendor.nix"\n\n'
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


def watch(engine, args, root, offline):
    # Watch the real project. Upstream watch runs `tectonic -X ...` on each
    # change; route those children through this wrapper so they read fresh TOML.
    with TemporaryDirectory() as tmp:
        launcher = Path(tmp) / "tectonic"
        flags = ["--offline"] if offline else []
        launcher.write_text(
            f"#!{sys.executable}\nimport sys\nsys.path[:0] = {sys.path!r}\n"
            "from tectonix.__main__ import main\n"
            f"sys.exit(main({flags!r} + sys.argv[1:]))\n"
        )
        launcher.chmod(0o755)
        # Having the real engine on PATH makes upstream invoke its children by
        # basename. Our temporary launcher comes first, only for the watcher.
        env = dict(os.environ, PATH=os.pathsep.join([tmp, str(engine.resolve().parent), os.environ["PATH"]]))
        try:
            return subprocess.run([engine, "-X", "watch", *args], cwd=root, env=env).returncode
        except KeyboardInterrupt:
            return 130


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
    config = read_workspace(root)
    manifest = vendor_file(root, config)
    if command == "vendor" or not os.path.lexists(manifest):
        generate_vendor(root / "Tectonic.toml", offline, parsed.packages if command == "vendor" else (), manifest=manifest)
        print(f"Wrote {manifest}", file=sys.stderr)
    if command == "vendor":
        return 0
    compiler = nix_build(None, offline, "--argstr", "target", "compiler", "--argstr", "vendorFile", manifest)
    if command == "watch":
        return watch(compiler / "bin/tectonic", args, root, offline)
    # Keep stable source paths for SyncTeX and put output in the usual place.
    work = root / "build/.tectonix"
    if work.is_symlink() or (work / "build").is_symlink():
        raise SystemExit(f"tectonix: refusing to write through a private workspace symlink in {work}")
    (work / "build").mkdir(parents=True, exist_ok=True)
    prepare_workspace(root, work, config, compiler / "bundle")
    for profile in config["output"]:
        name = profile["name"]
        link_dir(work / "build" / name, root / "build" / name)
        (root / "build" / name).mkdir(exist_ok=True)
    os.chdir(work)
    native(compiler)
