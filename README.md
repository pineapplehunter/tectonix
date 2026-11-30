# Tectonix

Run Tectonic as usual, with TeX Live files supplied by Nix instead of a web bundle:

```sh
tectonix paper.tex                  # first run writes vendor.nix and paper.pdf
tectonix paper.tex --keep-logs      # reuses vendor.nix; flags go to Tectonic
```

Commit `vendor.nix` with the document. Tectonix never refreshes an existing manifest on a normal compile. To add dependencies after changing the document, run `tectonix vendor paper.tex`.

## Install once

You need Nix on the machine. **No flakes, experimental Nix commands, or configured nixpkgs channel are required.** From the root of this repository, choose one:

```sh
nix-env -if .          # install in your Nix profile
# or, with Python tooling:
uv tool install .      # installs a Python command; nix-build must be on PATH
```

`pipx install .` is another option. To try it without installing into a profile, use `nix-build` and run `./result/bin/tectonix`. Flakes are optional: `nix run . -- paper.tex` and `nix profile install .` are also supported.

Once installed, change into your document directory and run `tectonix paper.tex`. Neither this source checkout nor a flake in the document directory is needed. On a cold machine Nix will fetch dependencies on the first build; subsequent documents share packages and compiler environments in the Nix store.

## Chapters, figures, and other project files

Keep related files under one source directory. For example:

```text
paper/
  main.tex
  chapters/intro.tex
  figures/plot.pdf
```

In `main.tex`, use `\input{chapters/intro}` and, with `graphicx` loaded, `\includegraphics{figures/plot.pdf}`. Like upstream Tectonic, the CLI resolves these paths relative to the main file, **not** the shell's working directory. From the directory containing `paper/`:

```sh
tectonix paper/main.tex         # first use creates paper/vendor.nix
tectonix build paper/main.tex   # sandboxed build writes paper/main.pdf
```

Discovery and locked CLI builds send the main file's directory tree to Nix, so keep inputs within that tree. They don't scan parent directories to find a project root or resolve files above it. For a locked Nix build that needs a wider tree, pass that tree as `src` and set `mainFile` to the relative entry path, for example `src = ./paper; mainFile = "src/main.tex";`.

In a Nix project, pass the directory itself:

```nix
tx.mkDocument {
  src = ./paper;
  mainFile = "main.tex";  # the default for a directory
  # inherit pkgs;          # optional: use the project's nixpkgs
}
```

`mainFile` is relative to `src`; TeX resolves inputs relative to the main file's directory. Keep referenced files inside `src`. The default manifest for directory input is `paper/vendor.nix`, and the derivation produces `$out/document.pdf`. The single-file form `src = ./paper/main.tex;` still provides **only** that file, not its siblings.

Use a dedicated source directory: its contents go into the Nix store, so don't include secrets. The CLI won't implicitly snapshot your home directory, its ancestors, or the temporary directory root. Tectonix skips `.git`, `.direnv`, Nix `result` symlinks, the root `vendor.nix`, and the main document's generated PDF/log/aux/XDV/SyncTeX files. Other PDFs are kept as graphics. When consuming a Git flake, remember to add new figures and chapters to Git so Nix can see them.

## First use and locked builds

- **No `vendor.nix` yet:** start a sandboxed compile against `texliveSmall`. If LaTeX or fontspec reports a missing file, look up its owner in the pinned TeX Live runtime file catalogue and retry with that package. If xdvipdfmx reports an unmapped font, look for a same-name virtual or outline font. For example, `bbding` supplies the metrics for `bbding10`, but `niceframe-type1` supplies its Type 1 outline and map. This works for transitive dependencies too; it doesn't require installing all of TeX Live. After compilation, map the files actually read (including format generation) to their Nix TeX Live package owners. Build again with just the selected packages plus `texliveInfraOnly`, letting nixpkgs regenerate font maps and language data. Install `vendor.nix` **only if both PDFs match byte for byte**. Then run the requested native compile with its original flags.
- **Manifest exists:** `tectonix paper.tex -o out` runs pinned Tectonic in your working directory. The wrapper supplies `--bundle`; Tectonic handles other compile options, local inputs, and output paths. Only use manifests you trust: `vendor.nix` is a Nix expression.
- **CI / reproducible output:** `tectonix build paper.tex` writes `paper.pdf` from an ordinary Nix derivation. It requires a pre-existing manifest and never rewrites it. Use `tectonix --offline build paper.tex` with a warmed store (cached tarballs, no substitutes or remote builders).
- **Regenerate:** `tectonix vendor paper.tex` runs the same automatic discovery even if a manifest exists. This includes chapters and figures under the main file's directory; no package names are needed. If a lookup is ambiguous or a package is only used when already installed, you can still seed discovery explicitly, e.g. `tectonix vendor paper.tex tcolorbox`. Unknown files and unrelated TeX errors stop the build without replacing the manifest.

The manifest records the nixpkgs revision, hash, and sorted package names. Keep the same Tectonix release and target system for replay. The optional flake lock pins the packaging tools separately; updating it does not silently upgrade a document.

## Tectonic workspaces

The Nix package installs `nextonix` as a link to `tectonix` that selects workspace mode. `nextonix build` is shorthand for `tectonix -X build`, **not** the sandboxed single-file command `tectonix build paper.tex`.

```sh
nextonix new paper           # or: nextonix init, in an existing directory
cd paper
nextonix build               # creates vendor.nix on first use; writes build/default/default.pdf
nextonix build --target default --keep-logs
nextonix dump default.aux
nextonix watch               # native watcher, using the current pinned bundle
nextonix vendor              # explicitly rediscover after adding dependencies
```

Run these from the workspace root or a subdirectory. `new` and `init` work without fetching a bundle and refuse to overwrite existing project files. No change is needed to use an existing upstream workspace: Tectonix ignores `[doc].bundle`, whether it is a URL, a path, or absent. Upstream Tectonic can still use that setting. Tectonix gives the engine a private copy of the configuration with the Nix bundle; it never rewrites your `Tectonic.toml`. Commit `Tectonic.toml`, `src/` and `vendor.nix`, not `build/`.

To use a different dependency manifest, specify its filename in `Tectonic.toml`. This setting is optional and defaults to `vendor.nix` beside `Tectonic.toml`:

```toml
[doc.metadata.tectonix]
vendor = "tex-packages.nix"
```

First use and `nextonix vendor` compile **all PDF profiles** in the Nix sandbox, replay them with the candidate manifest, and compare each PDF before installing it. The native workspace builder doesn't report individual resource reads, so workspace manifests retain the `scheme-small` baseline plus any extra packages discovered. Automatic workspace discovery doesn't support HTML, shell escape, or `extra_paths`. After vendoring, `build`, `dump`, and `watch` run the native workspace commands; `--offline` uses the warmed Nix store. Workspace configuration requires Python 3.11 or later (provided by the Nix package).

## Use it in an existing Nix project

Tectonix doesn't look for a project manager or parse its pins. Give Nix the **Tectonix source** and, optionally, an evaluated **`pkgs`**. For example, this `document.nix` works unchanged with a flake, plain `default.nix`, npins, tack, or a local checkout:

```nix
{ tectonixSrc, pkgs }:
let tx = import "${tectonixSrc}/lib.nix";
in {
  cli = pkgs.callPackage "${tectonixSrc}/package.nix" {};
  paper = tx.mkDocument { src = ./paper.tex; inherit pkgs; };
}
```

Use `cli` in your shell or system packages. `paper` is a derivation whose output contains `document.pdf`. `mkDocument` reads `vendor.nix` inside a source directory or beside a single source file by default; use `vendorFile = ./another/vendor.nix;` to select a different manifest. The manifest must already exist: Nix evaluation never generates or modifies a project's source files.

- **Flakes:** `inputs.tectonix.lib.mkDocument { src = ./paper.tex; inherit pkgs; }` can be a `packages.${system}` output. The packaged CLI is `inputs.tectonix.packages.${system}.tectonix`.
- **Classic Nix / npins:** for example, `let s = import ./npins; in import ./document.nix { tectonixSrc = s.tectonix; pkgs = import s.nixpkgs {}; }` can be your `default.nix`; then `nix-build -A paper`. Plain paths and `fetchTarball` sources work the same way.
- **Tack or another pin manager:** pass its resolved paths/package set to that same `document.nix`. No Tectonix-specific adapter or flake conversion is needed.

**Choose whose pin controls TeX.** Pass `pkgs` to use the project's exact package set, including overlays; the manifest still selects the package *names*, but versions and PDF bytes may differ. Omit `pkgs` to replay the manifest's own nixpkgs pin, as the CLI does: `tx.mkDocument { src = ./paper.tex; inherit system; }` (pass `system` explicitly in pure flake evaluation). The caller's nixpkgs must provide the TeX Live APIs and named packages used by the recipe.

## Prototype limits

Discovery (including first use) and `build` verify a default LaTeX PDF. Local chapters, styles and graphics must be supplied in the source tree. These commands do not discover arbitrary native flags, named system fonts, Biber or shell escape. A native compile with an existing manifest can use local files; it isn't the sandboxed build. Stdin or ambiguous inputs require a manifest already in place. Arbitrary partial TEXMF paths are not supported.

## Try the included example

The [sample document](examples/tectonix/main.tex) uses `bxjsarticle`, a Japanese font from TeX Live, a local PNG, and a numbered equation. From the root of this repository, with `tectonix` installed or in `nix develop`:

```sh
tectonix build examples/tectonix/main.tex    # writes examples/tectonix/main.pdf
tectonix vendor examples/tectonix/main.tex   # regenerates the manifest without package hints
```

## License

Tectonix is licensed under the [MIT License](LICENSE). Tectonic and the TeX Live packages used at build time retain their own licenses.
