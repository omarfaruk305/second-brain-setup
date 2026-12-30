#!/usr/bin/env bash
# second-brain setup - the easy way (macOS / Linux).
#
#   ./setup.sh        (or: bash setup.sh)
#
# Asks a few plain questions, explains each feature, then runs install.py for you.
# You never need to remember any flags. install.py does the actual work.

set -u
cd "$(dirname "$0")" || exit 1

# --- helpers --------------------------------------------------------------------------

line()  { printf '%s\n' "------------------------------------------------------------"; }
title() { echo; line; printf '  %s\n' "$1"; line; }

# ask_yes "Question" default(y|n) -> sets REPLY_YES to yes|no
ask_yes() {
  local q="$1" def="$2" hint ans
  if [ "$def" = "y" ]; then hint="Y/n"; else hint="y/N"; fi
  while true; do
    read -r -p "  $q [$hint]: " ans
    ans="$(printf '%s' "${ans:-$def}" | tr '[:upper:]' '[:lower:]')"
    case "$ans" in
      y|yes) REPLY_YES=yes; return ;;
      n|no)  REPLY_YES=no;  return ;;
      *) echo "  Please answer y or n." ;;
    esac
  done
}

flag() { if [ "$2" = "yes" ]; then printf -- '--%s' "$1"; else printf -- '--no-%s' "$1"; fi; }
onoff() { if [ "$1" = "yes" ]; then echo "ON"; else echo "off"; fi; }

# --- python -----------------------------------------------------------------------------

PY=""
for cand in python3 python; do
  if command -v "$cand" >/dev/null 2>&1 &&
     "$cand" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' 2>/dev/null; then
    PY="$cand"; break
  fi
done
if [ -z "$PY" ]; then
  echo "Python 3.9 or newer is needed (it runs the small helper scripts)."
  echo "macOS: install it from https://www.python.org/downloads/ or run: brew install python"
  exit 1
fi

# --- menu -------------------------------------------------------------------------------

title "second-brain setup"
if [ -f "$HOME/.second-brain/config.json" ]; then
  echo "  Already installed on this machine."
  DEFAULT_CHOICE=2
else
  echo "  Not installed yet on this machine."
  DEFAULT_CHOICE=1
fi
echo
echo "  1) Install (first setup, or change your answers)"
echo "  2) Update  (after 'git pull'; keeps your answers)"
echo "  3) Uninstall (your vault and notes are kept)"
echo "  4) Run the self-tests (safe: temporary folder only)"
echo "  5) Quit"
echo
read -r -p "  Choose [${DEFAULT_CHOICE}]: " CHOICE
CHOICE="${CHOICE:-$DEFAULT_CHOICE}"

case "$CHOICE" in
  2) title "Update"; exec "$PY" install.py --update ;;
  3) title "Uninstall"; exec "$PY" install.py --uninstall ;;
  4) title "Self-tests"; exec "$PY" -m unittest discover tests ;;
  5) exit 0 ;;
  1) ;;
  *) echo "  Unknown choice."; exit 1 ;;
esac

# --- install questions ------------------------------------------------------------------

title "1. Where should your vault live?"
echo "  The vault is a normal folder of Markdown notes (Obsidian can open it)."
echo "  Each machine has its own vault (for example: personal laptop vs work laptop)."
read -r -p "  Vault folder [~/second-brain]: " VAULT
VAULT="${VAULT:-~/second-brain}"

title "2. Which AI tool do you use on this machine?"
echo "  1) Claude Code"
echo "  2) GitHub Copilot (CLI or VS Code)"
echo "  3) Both"
DEF_TOOL=1
if [ -d "$HOME/.claude" ] && [ -d "$HOME/.copilot" ]; then DEF_TOOL=3
elif [ -d "$HOME/.copilot" ]; then DEF_TOOL=2; fi
read -r -p "  Choose [$DEF_TOOL]: " T
case "${T:-$DEF_TOOL}" in
  1) TOOLS=claude ;;
  2) TOOLS=copilot ;;
  3) TOOLS=claude,copilot ;;
  *) echo "  Unknown choice."; exit 1 ;;
esac

title "3. Features (turn each one on or off)"

echo
echo "  [Automatic upkeep]  (recommended)"
echo "  Small scripts that run by themselves, costing zero AI tokens:"
echo "   - keep index.md (the table of contents) and log.md up to date after every save"
echo "   - at the start of each session, tell the AI where your vault is, plus the"
echo "     current project's page and your standing rules"
ask_yes "Turn on automatic upkeep?" y
HOOKS=$REPLY_YES

NUDGE=no
if [ "$HOOKS" = "yes" ] && [ "$TOOLS" != "copilot" ]; then
  echo
  echo "  [Save reminder]  (Claude Code only)"
  echo "  In long sessions the AI may forget to save useful things by itself."
  echo "  This asks it once in a while (first after 8 of your prompts, then at most"
  echo "  every 15) to check if anything is worth saving. Costs one short extra AI"
  echo "  reply each time. Short sessions never see it."
  ask_yes "Turn on the save reminder?" n
  NUDGE=$REPLY_YES
fi

GUARD=no
GUARD_ROOT=""
if [ "$HOOKS" = "yes" ]; then
  echo
  echo "  [Delete gate]"
  echo "  Before the AI deletes something outside the current project, you get a"
  echo "  yes/no question. Costs zero AI tokens."
  ask_yes "Turn on the delete gate?" n
  GUARD=$REPLY_YES
  if [ "$GUARD" = "yes" ]; then
    echo "  Optional: ask only outside one folder, such as the one with all your projects."
    echo "  Press Enter to keep the current setting (at first: the current project)."
    echo "  Type 'project' to go back to the current project."
    read -r -p "  Folder: " GUARD_ROOT
  fi
fi

echo
echo "  [Vault history with git]  (recommended)"
echo "  Keeps a local history of your notes, so nothing is ever really lost."
echo "  Local only: nothing is uploaded anywhere. Only used for a NEW vault."
ask_yes "Turn on vault history?" y
GIT=$REPLY_YES

# --- summary + run ----------------------------------------------------------------------

title "Summary"
echo "  Vault folder:       $VAULT"
echo "  AI tool(s):         $TOOLS"
echo "  Automatic upkeep:   $(onoff "$HOOKS")"
echo "  Save reminder:      $(onoff "$NUDGE")"
echo "  Delete gate:        $(onoff "$GUARD")${GUARD_ROOT:+ (folder: $GUARD_ROOT)}"
echo "  Vault history:      $(onoff "$GIT")"

ARGS=(install.py --yes --vault "$VAULT" --tools "$TOOLS"
      "$(flag hooks "$HOOKS")" "$(flag nudge "$NUDGE")" "$(flag guard "$GUARD")"
      "$(flag git "$GIT")")
if [ -n "$GUARD_ROOT" ]; then ARGS+=(--guard-root "$GUARD_ROOT"); fi

echo
ask_yes "Show a preview of every change first? (nothing is changed)" y
if [ "$REPLY_YES" = "yes" ]; then
  title "Preview"
  "$PY" "${ARGS[@]}" --dry-run || exit 1
fi

echo
ask_yes "Install now?" y
if [ "$REPLY_YES" != "yes" ]; then
  echo "  Cancelled. Nothing was changed."
  exit 0
fi

title "Installing"
"$PY" "${ARGS[@]}"
STATUS=$?
echo
if [ $STATUS -eq 0 ]; then
  echo "  All set. Open a NEW session of your AI tool (in any project) and try:"
  echo "    \"save this: I prefer short answers\""
  echo "  To change anything later, just run ./setup.sh again."
else
  echo "  Something went wrong (see the messages above)."
fi
exit $STATUS
