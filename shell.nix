{ pkgs ? import <nixpkgs> { } }:

pkgs.mkShell {
  packages = with pkgs; [
    python311
    poetry
    basedpyright
    ruff
  ];

  LD_LIBRARY_PATH = pkgs.lib.makeLibraryPath [
    pkgs.stdenv.cc.cc.lib
    pkgs.zlib
  ];
  POETRY_VIRTUALENVS_IN_PROJECT = "true";
  PYTHONNOUSERSITE = "1";

  shellHook = ''
    export PATH="${pkgs.ruff}/bin:$PWD/.venv/bin:$PATH"
    export PYTHONPATH="$PWD/.venv/lib/python3.11/site-packages"
  '';
}
