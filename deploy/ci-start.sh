#!/usr/bin/env bash
# Startet nach einem Commit aus Actions die CI auf main (texte.yml und inhalte.yml, Job
# «uebernehmen»): Pushes mit GITHUB_TOKEN lösen keine Workflows aus (docs/betrieb.md, «CI nach
# Commits aus Actions»). Braucht GH_TOKEN mit actions: write und einen Klon mit origin.
#
#   deploy/ci-start.sh ci.yml [ci-web.yml]
#
# Endet immer mit 0: Die Texte sind schon auf main, ein Fehler hier ergibt nur einen Hinweis.
# Läuft oder lief die CI für den neusten Commit von main schon, startet nichts. Mehrere Starts
# kurz nacheinander: In der Gruppe (concurrency) läuft einer fertig, und nur der neuste wartet.
set -uo pipefail

summary=${GITHUB_STEP_SUMMARY:-/dev/null}
# Neuster Stand von main direkt aus Git: Die API könnte kurz nach dem Push noch den alten nennen,
# und dessen CI gälte dann fälschlich als die des neuen. Unlesbar: ohne Vergleich starten.
head=$(timeout 30 git ls-remote origin refs/heads/main 2>/dev/null | cut -f1) || head=""
for workflow in "$@"; do
  known=0
  if [[ "$head" =~ ^[0-9a-f]{40}$ ]]; then
    # Abgebrochene Läufe zählen nicht, Läufe von Pull Requests auch nicht (anderer Stand)
    known=$(timeout 30 gh api "repos/$GITHUB_REPOSITORY/actions/workflows/$workflow/runs?head_sha=$head&branch=main&per_page=100" \
      --jq '[.workflow_runs[] | select(.event == "push" or .event == "workflow_dispatch")
        | select(.status != "completed" or .conclusion == "success" or .conclusion == "failure")]
        | length' 2>/dev/null) || known=0
  fi
  if [[ "$known" =~ ^[1-9][0-9]*$ ]]; then
    echo "$workflow: prüft den neusten Stand von main (${head:0:7}) schon, nicht noch einmal gestartet." | tee -a "$summary"
  elif timeout 30 gh workflow run "$workflow" --repo "$GITHUB_REPOSITORY" --ref main; then
    echo "$workflow auf main gestartet." | tee -a "$summary"
  else
    echo "::warning title=CI nicht gestartet::$workflow auf main nicht gestartet. Die Texte sind auf main; bitte unter Actions von Hand starten (Run workflow, main)."
    echo "$workflow auf main nicht gestartet: bitte unter Actions von Hand starten." >> "$summary"
  fi
done
exit 0
