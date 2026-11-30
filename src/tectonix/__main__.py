"""Build TeX documents with a pinned Nix environment."""

import argparse
import filecmp
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory, gettempdir


def tex_file(value):
    path = Path(value)
    if path.suffix != ".tex" or not path.is_file():
        raise argparse.ArgumentTypeError(f"expected an existing .tex file: {value}")
    # Upstream roots lookup at the entry's parent, even for a symlinked main file.
    return path.parent.resolve() / path.name


def parse_args(argv):
    common = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    # Allow --offline on either side of the subcommand.
    common.add_argument("--offline", action="store_true", default=argparse.SUPPRESS,
                        help="use only Nix inputs already available locally")
    options, rest = common.parse_known_args(argv)
    if rest[:1] == ["-X"]:
        return argparse.Namespace(command="workspace", workspace_args=rest[1:], **vars(options))
    if rest and rest[0] not in ("vendor", "build", "-h", "--help"):
        # Leave the native compile grammar (option values, --, stdin, etc.) to Tectonic.
        return argparse.Namespace(command="compile", tectonic_args=rest, **vars(options))
    parser = argparse.ArgumentParser(
        prog="tectonix", description=__doc__, parents=[common],
        usage="%(prog)s [--offline] FILE.tex [TECTONIC OPTIONS]\n       %(prog)s [--offline] {vendor,build} ...\n       %(prog)s [--offline] -X COMMAND ...",
        epilog="For Tectonic's compile flags, run: tectonix FILE.tex --help",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    vendor = commands.add_parser("vendor", parents=[common], help="discover and verify vendor.toml")
    build = commands.add_parser("build", parents=[common], help="build the PDF using vendor.toml")
    for cmd in (vendor, build):
        cmd.add_argument("document", metavar="FILE.tex", type=tex_file,
                         help="main TeX input file")
    vendor.add_argument("packages", metavar="TEXLIVE-PACKAGE", nargs="*",
                        help="optional extra packages; by default missing files are looked up automatically")
    return parser.parse_args(argv)


def nix_build(document, offline, *args):
    recipe = Path(__file__).resolve().with_name("nix")
    if shutil.which("nix-build") is None:
        sys.exit("tectonix requires Nix (nix-build on PATH); flakes are not required.")
    cmd = ["nix-build", recipe, "--no-out-link"]
    if offline:
        # Classic Nix has no --offline flag: use cached tarballs and local builds.
        cmd += ["--option", "substitute", "false", "--option", "builders", "",
                "--option", "tarball-ttl", "4294967295"]
    if document is not None:
        parent = document.parent
        # Don't implicitly copy a home directory or shared temp root into the Nix store.
        if Path.home().resolve().is_relative_to(parent) or parent == Path(gettempdir()).resolve():
            sys.exit(f"tectonix: refusing to copy all of {parent} into the Nix store; "
                     "put the document in a dedicated directory.")
        cmd += ["--argstr", "input", parent, "--argstr", "mainFile", document.name]
    return Path(subprocess.check_output([*cmd, *args], text=True).strip())


def exec_tectonic(argv, offline):
    options = argv[:argv.index("--")] if "--" in argv else argv
    info = next((arg for arg in options if arg in ("-h", "--help", "-V", "--version")), None)
    if info:
        root = nix_build(None, offline, "--argstr", "target", "engine")
        os.execv(root / "bin/tectonic", ["tectonic", info])

    # For stdin/no explicit .tex use the working directory. Don't try to parse
    # options such as -o or --hide just to guess which argument is the input.
    documents = {tex_file(arg) for arg in argv if Path(arg).suffix == ".tex" and Path(arg).is_file()}
    manifests = {doc.with_name("vendor.toml") for doc in documents}
    manifest = manifests.pop() if len(manifests) == 1 else Path.cwd() / "vendor.toml"
    if not os.path.lexists(manifest):
        if os.path.lexists(manifest.with_name("vendor.nix")):
            sys.exit("Found legacy vendor.nix; run tectonix vendor FILE.tex to generate vendor.toml.")
        if len(documents) != 1 or "-" in argv:
            sys.exit(f"Missing {manifest}; first use needs one .tex input. Run tectonix vendor FILE.tex first.")
        document = documents.pop()
        print(f"First build: discovering packages for {document.name} ...", file=sys.stderr)
        install(discover_vendor(document, offline), manifest)
        print(f"Wrote {manifest}", file=sys.stderr)
    if not manifest.is_file():
        sys.exit(f"tectonix: not a file: {manifest}")
    root = nix_build(None, offline, "--argstr", "target", "compiler", "--argstr", "vendorFile", manifest)
    os.execv(root / "bin/tectonic", ["tectonic", "--bundle", str(root / "bundle"), *argv])


def install(source, destination):
    # Publish only complete files; do not write through a destination symlink.
    with TemporaryDirectory(dir=destination.parent) as tmp:
        staged = Path(tmp) / destination.name
        shutil.copyfile(source, staged)
        staged.chmod(0o644)
        staged.replace(destination)


def discover_vendor(document, offline, packages=()):
    packages = set(packages)
    while True:
        broad = nix_build(document, offline, "--argstr", "target", "probe",
                          "--argstr", "extraPackages", " ".join(sorted(packages)))
        missing = broad / "need-package"
        if not missing.exists():
            break
        package = missing.read_text().strip()
        if package in packages:
            sys.exit(f"Discovery still needs a file from {package}; the lock was not updated.")
        print(f"tectonix: adding TeX Live package {package} and retrying discovery", file=sys.stderr)
        packages.add(package)
    candidate = broad / "vendor.toml"
    locked = nix_build(document, offline, "--argstr", "vendorFile", candidate)
    outputs = [p.relative_to(broad) for p in broad.rglob("*.pdf") if p.is_file()]
    if not outputs or any(not filecmp.cmp(broad / p, locked / p, shallow=False) for p in outputs):
        sys.exit("Locked PDF differs from discovery; the lock was not updated.")
    return candidate


def main(argv=None):
    args = parse_args(argv)
    offline = getattr(args, "offline", False)
    try:
        if args.command == "workspace":
            from .workspace_cli import run
            return run(args.workspace_args, offline, nix_build, discover_vendor, exec_tectonic)
        if args.command == "compile":
            exec_tectonic(args.tectonic_args, offline)
        document = args.document
        manifest = document.with_name("vendor.toml")
        if args.command == "vendor":
            install(discover_vendor(document, offline, args.packages), manifest)
            print(f"Wrote {manifest} (verified by rebuilding the PDF)")
        else:
            if not manifest.is_file():
                sys.exit(f"Missing {manifest}; run tectonix vendor first.")
            locked = nix_build(document, offline, "--argstr", "vendorFile", manifest)
            pdf = document.with_suffix(".pdf")
            install(locked / "document.pdf", pdf)
            print(f"Wrote {pdf}")
    except subprocess.CalledProcessError as exc:
        return exc.returncode  # Nix has already printed the build error on stderr.
    except OSError as exc:
        sys.exit(f"tectonix: {exc}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
