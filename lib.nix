# No flake inputs or dependency manager are required. The result contains document.pdf.
{
  mkDocument =
    {
      src,
      mainFile ? null,
      pkgs ? null,
      tectonic ? null,
      system ? builtins.currentSystem,
      vendorFile ? (
        if mainFile == "Tectonic.toml" then
          src + "/Tectonic.toml"
        else
          (if builtins.readFileType src == "directory" then src else builtins.dirOf src) + "/vendor.toml"
      ),
    }:
    assert vendorFile != null;
    import ./src/tectonix/nix {
      input = src;
      inherit
        vendorFile
        mainFile
        system
        tectonic
        ;
      packageSet = pkgs;
    };
}
