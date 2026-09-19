{
  description = "Data Mining and Visualization — Track B environment";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-26.05";

  outputs = { nixpkgs, ... }:
    let
      system = "x86_64-linux";
      pkgs = import nixpkgs { inherit system; };
    in {
      devShells.${system}.default = pkgs.mkShell {
        packages = with pkgs; [ python311 poetry basedpyright ruff ];
        # Native shared libraries used by PyPI's Linux scientific wheels.
        LD_LIBRARY_PATH = pkgs.lib.makeLibraryPath [ pkgs.stdenv.cc.cc.lib pkgs.zlib ];
        POETRY_VIRTUALENVS_IN_PROJECT = "true";
        PYTHONNOUSERSITE = "1";
        shellHook = ''
          export PATH="${pkgs.ruff}/bin:$PWD/.venv/bin:$PATH"
        '';
      };
    };
}
