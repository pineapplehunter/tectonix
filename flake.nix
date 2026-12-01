{
  description = "Tectonix: Tectonic with Nix-managed TeX Live packages";

  inputs.nixpkgs.url = "github:nixos/nixpkgs?ref=nixos-unstable";
  inputs.flake-parts.url = "github:hercules-ci/flake-parts";

  outputs =
    { flake-parts, ... }@inputs:
    flake-parts.lib.mkFlake { inherit inputs; } (
      { config, ... }: {
        flake.lib = import ./lib.nix;
        systems = [
          "aarch64-darwin"
          "aarch64-linux"
          "x86_64-linux"
        ];

        flake.overlays.default = final: prev: {
          tectonix = final.python3Packages.callPackage ./package.nix { tectonic = null; };
        };

        perSystem =
          {
            pkgs,
            system,
            ...
          }:
          {
            _module.args.pkgs = import inputs.nixpkgs {
              inherit system;
              overlays = [
                config.flake.overlays.default
              ];
            };

            packages = {
              inherit (pkgs) tectonix;
              default = pkgs.tectonix;
            };

            checks = import ./tests { inherit system; } // {
              inherit (pkgs) tectonix;
            };

            devShells.default = pkgs.mkShell {
              packages = [
                (pkgs.python3.withPackages (
                  ps: with ps; [
                    tomlkit
                  ]
                ))
                pkgs.uv
              ];
            };

            formatter = pkgs.nixfmt-tree;
          };
      }
    );
}
