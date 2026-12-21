#!/system/bin/sh
for key in ro.product.model ro.product.board ro.board.platform ro.hardware ro.product.cpu.abilist ro.build.version.release ro.build.display.id; do
  echo "$key=$(getprop "$key")"
done
uname -m
grep MemTotal /proc/meminfo
for key in model compatible amlogic-dt-id; do
  file=/proc/device-tree/$key
  if [ -r "$file" ]; then
    echo "$key"
    tr '\000' '\n' < "$file"
  fi
done
cat /proc/partitions
