{ lib, python3Packages, nix }:
python3Packages.buildPythonApplication {
  pname = "tectonix";
  version = "0.1.0";
  pyproject = true;
  src = lib.fileset.toSource {
    root = ./.;
    fileset = lib.fileset.unions [ ./pyproject.toml ./README.md ./LICENSE ./src ];
  };
  build-system = [ python3Packages.uv-build ];
  dependencies = [ python3Packages.tomli-w ];
  # The Python wrapper resets argv[0]. Dispatch the nextonix symlink here,
  # before entering Python, just as upstream nextonic selects the v2 CLI.
  postInstall = ''
    ln -s tectonix "$out/bin/nextonix"
  '';
  makeWrapperArgs = [
    "--prefix" "PATH" ":" (lib.makeBinPath [ nix ])
    "--run" ''if [[ "''${0##*/}" == nextonix ]]; then set -- -X "$@"; fi''
  ];
  pythonImportsCheck = [ "tectonix" ];
  meta = {
    description = "Tectonic with per-document Nix TeX Live dependencies";
    license = lib.licenses.mit;
    mainProgram = "tectonix";
  };
}
