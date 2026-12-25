#!/usr/bin/env zsh

setopt extended_glob

target="${1:-.}"

for file in "$target"/**/*(N.); do
    printf '\n=== %s ===\n' "$file"
    gr "${file:t}" **/*~(bin/*|*/bin/*)(N.)
done