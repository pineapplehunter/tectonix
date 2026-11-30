"""Expose the pinned TeX Live environment as a Tectonic directory bundle."""

import hashlib
import os
from pathlib import Path
import shutil


# The directory IoProvider accepts literal names, not a TEXMF tree. Present the
# first match for each basename, following the bundle's TeX search order.
SEARCH = "tex/xelatex tex/latex tex/xetex tex/plain tex/generic bibtex web2c fonts dvipdfmx".split()


def make_view(view, env, bootstrap):
    choices = {}
    # Generated maps and language data override any distribution defaults.
    for layer, tree in enumerate((env / "share/texmf-var", env / "share/texmf")):
        directory = ""
        for line in (tree / "ls-R").read_text().splitlines():
            if line.startswith(".") and line.endswith(":"):
                directory = line.removeprefix("./")[:-1]
                continue
            if not line or line.startswith("%") or line.endswith(".fmt"):
                continue
            for i, prefix in enumerate(SEARCH):
                if directory == prefix or directory.startswith(prefix + "/"):
                    path = tree / directory / line
                    rank = (layer, i, directory)
                    if (line not in choices or rank < choices[line][0]) and path.is_file():
                        choices[line] = (rank, path)
                    break

    view.mkdir()
    for name, (_, path) in choices.items():
        (view / name).symlink_to(path)
    for path in bootstrap.glob("tectonic-format-*.tex"):
        (view / path.name).symlink_to(path)
    # All three inputs are immutable Nix store paths. A new compiler, bootstrap,
    # or TeX environment gets its own format cache key.
    fingerprint = "\n".join(map(str, (env, bootstrap, shutil.which("tectonic"), Path(__file__))))
    (view / "SHA256SUM").write_text(hashlib.sha256(fingerprint.encode()).hexdigest())


if __name__ == "__main__":
    make_view(Path(os.environ["out"]) / "bundle", Path(os.environ["texenv"]), Path(os.environ["bootstrap"]))
