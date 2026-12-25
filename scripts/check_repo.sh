#!/usr/bin/env zsh

typeset -a files roots
typeset -A edges included visited book_tree other_tree

files=(*(N.))

include_re='^[[:space:]]*#[[:space:]]*include[[:space:]]*[<"]([^>"]+)[>"]'

for file in "${files[@]}"; do
    while IFS= read -r line; do
        if [[ "$line" =~ $include_re ]]; then
            dep="${match[1]}"

            [[ -f "$dep" ]] || continue

            edges[$file]+="$dep"$'\n'
            included[$dep]=1
        fi
    done < "$file"
done

for file in "${files[@]}"; do
    [[ -n "${included[$file]}" ]] || roots+=("$file")
done

walk() {
    local node="$1" dep

    [[ -n "${visited[$node]}" ]] && return
    visited[$node]=1

    for dep in "${(@f)edges[$node]}"; do
        [[ -n "$dep" ]] && walk "$dep"
    done
}

printf 'Root nodes:\n'
printf '  %s\n' "${roots[@]}"

if [[ ! -f book.hpp ]]; then
    exit 1
fi

visited=()
walk book.hpp
book_tree=("${(@kv)visited}")

visited=()

for root in "${roots[@]}"; do
    [[ "$root" == book.hpp ]] && continue
    walk "$root"
done

other_tree=("${(@kv)visited}")

printf '\nDependencies exclusive to book.hpp:\n'

for file in "${(@ok)book_tree}"; do
    [[ "$file" == book.hpp ]] && continue
    [[ -n "${other_tree[$file]}" ]] && continue

    printf '  %s\n' "$file"
done