{
  description = "Tectonix: Tectonic with Nix-managed TeX Live packages";

  inputs.nixpkgs.url = "github:nixos/nixpkgs?ref=nixos-unstable";
  inputs.flake-parts.url = "github:hercules-ci/flake-parts";

  outputs =
    { flake-parts, ... }@inputs:
    flake-parts.lib.mkFlake { inherit inputs; } {
      flake.lib = import ./lib.nix;
      systems = [
        "aarch64-darwin"
        "aarch64-linux"
        "x86_64-linux"
      ];

      perSystem =
        { pkgs, system, ... }:
        let
          tectonix = pkgs.callPackage ./package.nix { };
        in
        {
          _module.args.pkgs = import inputs.nixpkgs {
            inherit system;
            overlays = [
              # Add overlays as needed
            ];
          };

          packages = { inherit tectonix; default = tectonix; };
          devShells.default = pkgs.mkShell {
            packages = [ tectonix pkgs.python3 ];
          };

          # Use nixfmt for all nix files
          formatter = pkgs.nixfmt-tree;
        };
    };
}
