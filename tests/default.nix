{ system }:

let
  inherit (import ../lib.nix) mkDocument;
  check = src: mkDocument { inherit src system; };
in
{
  simple = check ./simple;
  japanese = check ./japanese;
  graphics-math = check ./graphics-math;
  bibtex = check ./bibtex;
  biblatex = check ./biblatex;
}
