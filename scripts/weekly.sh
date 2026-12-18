#!/bin/zsh
# Unattended weekly refresh, run by launchd (Wednesday 16:00, Thursday 11:00, Monday 11:00).
# EIA posts the weekly spot prices on Wednesday; Thursday and Monday are backup runs
# that catch a week EIA posts late.
#   1. build_charts.py pulls the EIA series and rewrites output/.
#   2. If the CSV changed: commit and push. GitHub Pages then serves the new
#      chart at data4thepeople.github.io/CrackSpreadCalc/output/crack_spread_321_weekly.html
#   3. After the push: scripts/update_prismic.py sets the page's updated date and
#      schema dates in Prismic, as a draft in the Migration Release.
# Success and failure each show a macOS alert box; details are in logs/weekly.log.
set -u
ROOT="${0:A:h:h}"
PY="$ROOT/.venv/bin/python"
LOG="$ROOT/logs/weekly.log"
URL="https://data4thepeople.github.io/CrackSpreadCalc/output/crack_spread_321_weekly.html"
mkdir -p "$ROOT/logs"
exec >>"$LOG" 2>&1
cd "$ROOT" || exit 1
echo "\n=== $(date '+%Y-%m-%d %H:%M %Z') ==="

# An alert box stays on screen until clicked; a banner notification can come
# and go unseen. "Open chart" opens the live page.
alert() {
  b=$(osascript -e "display alert \"$1\" message \"$2\" buttons {\"Open chart\", \"OK\"} default button \"OK\" giving up after 86400" 2>/dev/null)
  [[ "$b" == *"Open chart"* ]] && open "$URL"
}

fail() {
  echo "FAILED: $1"
  git checkout -q -- output 2>/dev/null
  alert "Crack spread weekly update failed" "$1. Details in logs/weekly.log."
  exit 1
}

git pull -q --rebase || fail "git pull"
"$PY" build_charts.py || fail "build_charts.py"

if git diff --quiet -- output/crack_spread_data.csv; then
  echo "no new week"; git checkout -q -- output; exit 0
fi

IFS=, read -r week ny gc wti < <(tail -1 output/crack_spread_data.csv)
# EIA can post some series before others (e.g. gasoline before WTI), which
# leaves the newest row blank. Wait for the full week instead of pushing it.
if [[ -z "$ny" || -z "$gc" || -z "$wti" ]]; then
  echo "partial week $week (NY '$ny', GC '$gc', WTI '$wti'); not pushing"
  git checkout -q -- output; exit 0
fi
"$PY" scripts/write_latest.py || echo "latest.json not refreshed"
git add output
[[ -f latest.json ]] && git add latest.json
git commit -q -m "Refresh crack spread with EIA week ending $week

Automatic weekly update (scripts/weekly.sh). NY 3-2-1 \$$ny, GC \$$gc, WTI \$$wti." || fail "git commit"
git push -q || fail "git push"
echo "pushed: week ending $week"
# Only after a complete week is pushed: set the page's updated date and schema
# dates in Prismic and send it to the Migration Release as a draft.
if "$PY" scripts/update_prismic.py; then
  prismic="Prismic page draft updated in the Migration Release; publish it there."
else
  prismic="Prismic update FAILED; details in logs/weekly.log."
fi
alert "Crack spread chart updated" "Week ending $week: NY 3-2-1 \$$ny, Gulf Coast \$$gc, WTI \$$wti. Live on GitHub Pages in a minute or two. $prismic"
