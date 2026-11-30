"""Tectonic v2 workspaces backed by the pinned Nix resource bundle."""

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import tomlkit

from .nix.workspace import link_dir, parse_workspace, prepare_workspace


def create(root):
    # Upstream new/init resolves its initial bundle via HTTP. Create the same
    # editable three-file project without needing a network or compiler.
    files = {
        "Tectonic.toml": (
            f"[doc]\nname = {json.dumps(root.name, ensure_ascii=False)}\n"
            'bundle = "https://data1.fullyjustified.net/tlextras-2022.0r0.tar"\n\n'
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


def lock_workspace(path, offline, packages, refresh, discover_vendor):
    original = path.read_bytes()
    config = parse_workspace(original)
    options = config["doc"]
    inline = isinstance(options, tomlkit.items.InlineTable)
    for key in ("metadata", "tectonix"):
        if key not in options:
            options[key] = {}
        options = options[key]
        inline |= isinstance(options, tomlkit.items.InlineTable)
        if not isinstance(options, dict):
            raise SystemExit("tectonix: doc.metadata and doc.metadata.tectonix must be tables to store the lock")

    if not refresh:
        if isinstance(options.get("vendor"), dict):
            return config  # ordinary builds never refresh an existing lock
        if "vendor" in options or os.path.lexists(path.with_name("vendor.nix")):
            raise SystemExit("tectonix: expected an embedded vendor table; run nextonix vendor to regenerate it")

    if path.is_symlink():
        raise SystemExit(f"tectonix: refusing to replace symlink {path}")
    candidate = discover_vendor(path, offline, packages)
    lock = tomlkit.loads(candidate.read_text(encoding="utf-8")).unwrap()
    if not inline and "vendor" not in options:
        # Append a new table without reserializing any user-written TOML.
        block = tomlkit.dumps({"doc": {"metadata": {"tectonix": {"vendor": lock}}}})
        updated = original + b"\n\n" + block.encode("utf-8")
    else:
        if not isinstance(options.get("vendor"), tomlkit.items.Table):
            value = tomlkit.inline_table()
            value.update(lock)
        else:
            value = lock
        options["vendor"] = value
        updated = config.as_string().encode("utf-8")
    config = parse_workspace(updated)
    if config["doc"].get("metadata", {}).get("tectonix", {}).get("vendor") != lock:
        raise SystemExit(f"tectonix: could not update the vendor table in {path}; original left untouched")
    with TemporaryDirectory(dir=path.parent) as tmp:
        staged = Path(tmp) / path.name
        staged.write_bytes(updated)
        shutil.copymode(path, staged)
        if path.read_bytes() != original:
            raise SystemExit(f"tectonix: {path} changed during discovery; not installing the lock")
        staged.replace(path)
    print(f"Updated doc.metadata.tectonix.vendor in {path}", file=sys.stderr)
    return config


def run(argv, offline, nix_build, discover_vendor, compile_file):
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
    manifest = root / "Tectonic.toml"
    refresh = command == "vendor"
    config = lock_workspace(manifest, offline, parsed.packages if refresh else (), refresh, discover_vendor)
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
