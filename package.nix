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
  dependencies = [ python3Packages.tomlkit ];
  postInstall = ''
    makeWrapper "$out/bin/tectonix" "$out/bin/nextonix" --add-flags -X
  '';
  makeWrapperArgs = [
    "--prefix" "PATH" ":" (lib.makeBinPath [ nix ])
  ];
  pythonImportsCheck = [ "tectonix" ];
  meta = {
    description = "Tectonic with per-document Nix TeX Live dependencies";
    license = lib.licenses.mit;
    mainProgram = "tectonix";
  };
}
