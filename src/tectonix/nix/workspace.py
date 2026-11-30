"""The small part of Tectonic.toml that Tectonix needs to inspect."""

import os
from pathlib import Path
from tempfile import NamedTemporaryFile


def read_workspace(root):
    try:
        import tomllib
    except ImportError:
        raise SystemExit("tectonix: workspace commands require Python 3.11 or newer")
    try:
        with (root / "Tectonic.toml").open("rb") as f:
            config = tomllib.load(f)
    except tomllib.TOMLDecodeError as exc:
        raise SystemExit(f"tectonix: invalid Tectonic.toml: {exc}")
    if not isinstance(config.get("doc"), dict):
        raise SystemExit("tectonix: expected [doc] in Tectonic.toml")
    outputs = config.get("output")
    if not isinstance(outputs, list) or not outputs:
        raise SystemExit("tectonix: expected at least one [[output]] in Tectonic.toml")
    for output in outputs:
        name = output.get("name") if isinstance(output, dict) else None
        if not name or not isinstance(name, str) or Path(name).name != name or name in ("..", ".tectonix"):
            raise SystemExit(f"tectonix: invalid workspace output name: {name!r}")
    return config


def vendor_file(root, config):
    metadata = config["doc"].get("metadata")
    options = metadata.get("tectonix", {}) if isinstance(metadata, dict) else {}
    name = options.get("vendor", "vendor.nix") if isinstance(options, dict) else None
    if not isinstance(name, str) or Path(name).name != name or Path(name).suffix != ".nix":
        raise SystemExit("tectonix: doc.metadata.tectonix.vendor must name a .nix file in the workspace root")
    return root / name


def link_dir(link, target):
    relative = Path(os.path.relpath(target, link.parent))
    if link.is_symlink() and link.resolve() == target.resolve():
        return
    link.symlink_to(relative, target_is_directory=True)  # never replace an existing file


def prepare_workspace(root, work, config, bundle):
    """Give the unmodified engine a private TOML. Never edit the real workspace."""
    import tomli_w

    doc = config["doc"]
    doc["bundle"] = str(bundle)
    if doc.get("extra_paths"):
        doc["extra_paths"] = [str(root / p) for p in doc["extra_paths"]]
    for profile in config["output"]:
        if profile.get("shell_escape_cwd"):
            profile["shell_escape_cwd"] = str(root / profile["shell_escape_cwd"])
    link_dir(work / "src", root / "src")
    # Replace atomically: never write through a symlink or expose half a config.
    with NamedTemporaryFile(dir=work, delete=False) as f:
        tomli_w.dump(config, f)
    Path(f.name).replace(work / "Tectonic.toml")
