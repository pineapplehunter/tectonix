# Keep the source filter and mkDocument in sync with nextonix's manifest selection.
root:
let
  doc = (builtins.fromTOML (builtins.readFile (root + "/Tectonic.toml"))).doc;
  name = doc.metadata.tectonix.vendor or "vendor.nix";
in
if builtins.isString name && builtins.match "[^/]+\\.nix" name != null then name
else throw "tectonix: doc.metadata.tectonix.vendor must name a .nix file in the workspace root"
