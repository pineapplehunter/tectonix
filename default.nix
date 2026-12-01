# Classic Nix entry point. Reading the JSON pin does not evaluate a flake
# or require a channel, NIX_PATH, or any experimental features.
{
  pkgs ?
    import
      (
        let
          pin = (builtins.fromJSON (builtins.readFile ./flake.lock)).nodes.nixpkgs.locked;
        in
        builtins.fetchTarball {
          name = "source";
          url = "https://github.com/${pin.owner}/${pin.repo}/archive/${pin.rev}.tar.gz";
          sha256 = pin.narHash;
        }
      )
      {
        config = { };
        overlays = [ ];
      },
}:
pkgs.python3Packages.callPackage ./package.nix { tectonic = null; }
