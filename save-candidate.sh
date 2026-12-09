#!/usr/bin/env bash
set -Eeuo pipefail
DEST=$1
OUT=$2
shopt -s nullglob
images=("$DEST"/*-huasifei_wh3000-pro-squashfs-sysupgrade.bin)
valid=()
for image in "${images[@]}"; do [[ -f "$image" && -s "$image" ]] && valid+=("$image"); done
if ((${#valid[@]} == 0)); then
  echo 'No exact WH3000 Pro sysupgrade image available for recovery'
  exit 0
fi
mkdir -p "$OUT/candidate"
printf '%s\n' 'UNVERIFIED: do not flash; final validation/publication has not completed.' > "$OUT/candidate/DO-NOT-FLASH.txt"
for image in "${valid[@]}"; do
  target="$OUT/candidate/$(basename "$image")"
  if [[ ! -f "$target" ]] || ! cmp -s "$image" "$target"; then cp "$image" "$target"; fi
done
# Record any upstream manifest, but never confuse it with image contents.
for mf in "$DEST"/*.manifest; do
  [[ -f "$mf" ]] || continue
  cp "$mf" "$OUT/candidate/upstream-$(basename "$mf")"
done
(cd "$OUT/candidate"; sha256sum -- *.bin > SHA256SUMS)
echo 'Preserved raw candidate; do not flash until verified'
