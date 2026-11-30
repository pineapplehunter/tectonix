"""The small part of Tectonic.toml that Tectonix needs to inspect."""

from pathlib import Path

BUNDLE = "build/tectonix-bundle"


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
    if config.get("doc", {}).get("bundle") != BUNDLE:
        raise SystemExit(f'tectonix: set bundle = "{BUNDLE}" in [doc] of {root / "Tectonic.toml"}')
    outputs = config.get("output")
    if not isinstance(outputs, list) or not outputs:
        raise SystemExit("tectonix: expected at least one [[output]] in Tectonic.toml")
    for output in outputs:
        name = output.get("name") if isinstance(output, dict) else None
        if not name or not isinstance(name, str) or Path(name).name != name or name in ("..", "tectonix-bundle"):
            raise SystemExit(f"tectonix: invalid workspace output name: {name!r}")
    return config
