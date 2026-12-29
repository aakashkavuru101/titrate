#!/bin/sh
set -eu

parent=${1:-runs/tenryu-audit}
mkdir -p "$parent"
stage=$(mktemp -d "$parent/sample.XXXXXX")
trap 'rm -rf -- "$stage"' EXIT
trap 'exit 130' INT TERM

portal=https://opendata.pref.shizuoka.jp/dataset
register='%E5%A4%A9%E7%AB%9C_%E6%A3%AE%E6%9E%97%E7%B0%BF'
plan='%E5%A4%A9%E7%AB%9C_%E8%A8%88%E7%94%BB%E5%9B%B3'
codebook='R6%E6%A3%AE%E6%9E%97%E7%B0%BF%E3%82%B3%E3%83%BC%E3%83%89%E8%A1%A8%EF%BC%88%E8%A9%B3%E7%B4%B0%E7%89%88%EF%BC%89.docx'

download() {
    curl --fail --location --silent --show-error --proto '=https' --proto-redir '=https' \
        --connect-timeout 15 --max-time 300 --output "$stage/$1" "$portal/$2"
    test -s "$stage/$1"
}

download register-2024.csv "11738/resource/97124/${register}20240331.csv"
download codebook-2024.docx "11738/resource/97122/$codebook"
download plan-2024.zip "11739/resource/97127/${plan}20240331.zip"
download register-2025.xlsx "12530/resource/103952/${register}20250331.xlsx"
download codebook-2025.docx "12530/resource/103948/$codebook"
download plan-2025.zip "12528/resource/103946/${plan}20250331.zip"

(
    cd "$stage"
    shasum -a 256 ./*.csv ./*.xlsx ./*.docx ./*.zip > SHA256SUMS
)
trap - EXIT INT TERM
printf '%s\n' "$stage"
