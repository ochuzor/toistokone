#!/usr/bin/env bash
set -euo pipefail

app_dir="${APP_DIR:-/opt/toistokone/current}"
data_dir="${DATA_DIR:-$app_dir/data}"
backup_dir="${BACKUP_DIR:-/var/lib/toistokone/backups}"
timestamp="$(date -u +%Y%m%dT%H%M%SZ)"
snapshot="$backup_dir/$timestamp"

mkdir -p "$snapshot"
chmod 700 "$backup_dir" "$snapshot"

shopt -s nullglob
for database in "$data_dir"/accounts.sqlite "$data_dir"/content.sqlite "$data_dir"/progress.sqlite "$data_dir"/progress-user-*.sqlite; do
  sqlite3 "$database" ".backup '$snapshot/$(basename "$database")'"
done

tar -C "$app_dir" -czf "$snapshot/course-inputs.tar.gz" \
  dictionary.txt sentences grammar-guides learning-sets learning-paths frequency lexicon
chmod 600 "$snapshot"/*

find "$backup_dir" -mindepth 1 -maxdepth 1 -type d -mtime +13 -exec rm -rf {} +
