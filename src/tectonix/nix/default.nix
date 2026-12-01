# The CLI passes absolute filenames; Nix callers can pass path literals.
{
  input ? null,
  mainFile ? null,
  vendorFile ? null,
  sourceVendorFile ? vendorFile,
  extraPackages ? "",
  target ? "document",
  packageSet ? null,
  tectonic ? null,
  system ? builtins.currentSystem,
}:
# Don't emit a discovery manifest claiming our default pin for some other package set.
assert packageSet == null || vendorFile != null;
let
  discovering = vendorFile == null;
  data = builtins.fromTOML (builtins.readFile (/. + vendorFile));
  vendor =
    if baseNameOf vendorFile == "Tectonic.toml" then
      data.doc.metadata.tectonix.vendor or (throw "Missing workspace lock: run nextonix vendor first")
    else
      data;
  pin =
    if discovering then
      {
        rev = "5adc50831c259f87faeb09ddf930d43597197473";
        sha256 = "sha256-Q/8KLB6jNfpaUN1HAedE/u/Et9feE/zYSsutBLKrCFk=";
      }
    else
      vendor.nixpkgs;
  pkgs =
    if packageSet != null then
      packageSet
    else
      import
        (builtins.fetchTarball {
          name = "source";
          url = "https://github.com/NixOS/nixpkgs/archive/${pin.rev}.tar.gz";
          inherit (pin) sha256;
        })
        {
          inherit system;
          config = { };
          overlays = [ ];
        };
  base = if discovering then pkgs.texliveSmall else pkgs.texliveInfraOnly;
  names = if discovering then pkgs.lib.splitString " " extraPackages else vendor.packages;
  texenv = base.withPackages (ps: map (name: ps.${name}) (builtins.filter (s: s != "") names));
  # Record exact .tex output owners, not guesses based on store path names.
  owners = map (p: [
    p.outPath
    p.pname
  ]) (builtins.filter (p: (p.tlOutputName or "") == "tex") texenv.includedTeXPackages);
  inputPath = /. + input;
  directory = builtins.readFileType inputPath == "directory";
  entry =
    if directory then
      (if mainFile == null then "main.tex" else mainFile)
    else if mainFile == null then
      baseNameOf input
    else
      throw "tectonix: mainFile is only used with a source directory";
  job = toString (inputPath + "/${pkgs.lib.removeSuffix ".tex" entry}");
  # A prior compile in-place must not turn its output into a source dependency.
  # Do not exclude PDFs in general: many documents include them as figures.
  sourceFilter =
    path: type:
    let
      name = baseNameOf path;
    in
    !(builtins.elem name [
      ".git"
      ".direnv"
    ])
    && !(type == "symlink" && (name == "result" || pkgs.lib.hasPrefix "result-" name))
    && !(entry == "Tectonic.toml" && path == "${toString inputPath}/build")
    && path != "${toString inputPath}/vendor.toml"
    && !(
      sourceVendorFile != null && entry != "Tectonic.toml" && path == toString (/. + sourceVendorFile)
    )
    && !(builtins.elem path (
      map (ext: job + ext) [
        ".pdf"
        ".log"
        ".aux"
        ".xdv"
        ".synctex.gz"
      ]
    ));
  engine =
    if tectonic != null then
      tectonic
    else if builtins.pathExists ./installed-engine.nix then
      # The CLI has the installed engine's store path, not its derivation.
      pkgs.linkFarm "tectonix-engine" [
        {
          name = "bin/tectonic";
          path = "${import ./installed-engine.nix}/bin/tectonic";
        }
      ]
    else
      # Match our pinned TeX Live, not Tectonic's older downloadable bundle.
      pkgs.tectonic.override { biber-for-tectonic = pkgs.biber; };
  bootstrap = ./tectonic;
  compiler =
    pkgs.runCommand "tectonix-compiler"
      {
        inherit texenv bootstrap;
        nativeBuildInputs = [
          pkgs.python3
          engine
        ];
      }
      ''
        mkdir -p "$out/bin"
        ln -s ${engine}/bin/tectonic "$out/bin/tectonic"
        python3 ${./view.py}
      '';
in
if target == "engine" then
  engine
else if target == "compiler" then
  compiler
else
  pkgs.runCommand (if discovering then "tectonix-discovery" else "tectonix-document")
    {
      nativeBuildInputs = [
        (pkgs.python3.withPackages (ps: [ ps.tomlkit ]))
        compiler
      ];
      inherit compiler texenv bootstrap;
      source = builtins.path (
        {
          path = inputPath;
          name = if directory then "document-sources" else "document.tex";
        }
        // pkgs.lib.optionalAttrs directory { filter = sourceFilter; }
      );
      mainName = entry;
      workspaceSeeds =
        if discovering && entry == "Tectonic.toml" then
          builtins.toJSON ([ "scheme-small" ] ++ names)
        else
          "";
      nixpkgsPin = if discovering then builtins.toJSON pin else "";
      packageDatabase = if target == "probe" && discovering then pkgs.texlive.tlpdb.xz else "";
      ownerIndex =
        if discovering then pkgs.writeText "texlive-owners.json" (builtins.toJSON owners) else "";
    }
    ''
      export HOME="$PWD/home" TECTONIC_CACHE_DIR="$PWD/cache" SOURCE_DATE_EPOCH=1 TZ=UTC
      mkdir -p "$HOME" "$out" work
      # Named system fonts are not supported by this proof of concept.
      export FONTCONFIG_FILE="$PWD/fonts.conf"
      echo '<fontconfig></fontconfig>' > "$FONTCONFIG_FILE"
      python3 ${./.}/build.py
    ''
