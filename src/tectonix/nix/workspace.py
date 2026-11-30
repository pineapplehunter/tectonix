"""The small part of Tectonic.toml that Tectonix needs to inspect."""

import os
from pathlib import Path
from tempfile import NamedTemporaryFile

import tomlkit


def parse_workspace(source):
    try:
        config = tomlkit.parse(source.decode("utf-8"))
    except (UnicodeDecodeError, tomlkit.exceptions.ParseError) as exc:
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


def link_dir(link, target):
    relative = Path(os.path.relpath(target, link.parent))
    if link.is_symlink() and link.resolve() == target.resolve():
        return
    link.symlink_to(relative, target_is_directory=True)  # never replace an existing file


def prepare_workspace(root, work, config, bundle):
    """Give the unmodified engine a private TOML. Never edit the real workspace."""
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
        f.write(config.as_string().encode("utf-8"))
    Path(f.name).replace(work / "Tectonic.toml")
