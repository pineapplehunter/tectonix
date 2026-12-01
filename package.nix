{
  lib,
  buildPythonApplication,
  uv-build,
  tomlkit,
  tectonic ? null,
}:
buildPythonApplication {
  pname = "tectonix";
  version = "0.1.0";
  pyproject = true;
  src = lib.fileset.toSource {
    root = ./.;
    fileset = lib.fileset.unions [
      ./pyproject.toml
      ./README.md
      ./LICENSE
      ./src
    ];
  };
  build-system = [ uv-build ];
  dependencies = [ tomlkit ];
  # Keep the custom engine in the installed package's Nix closure.
  postPatch = lib.optionalString (tectonic != null) ''
    echo 'builtins.storePath "${tectonic}"' > src/tectonix/nix/installed-engine.nix
  '';
  postInstall = ''
    makeWrapper "$out/bin/tectonix" "$out/bin/nextonix" --add-flags -X
  '';
  pythonImportsCheck = [ "tectonix" ];
  meta = {
    description = "Tectonic with per-document Nix TeX Live dependencies";
    license = lib.licenses.mit;
    mainProgram = "tectonix";
  };
}
