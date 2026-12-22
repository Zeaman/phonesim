#!/usr/bin/env bash
# Installs phonesim two ways, as links into this folder (so `git pull` updates both):
#   1. command  the `phonesim` command, in ~/.local/bin
#   2. skill    the Claude Code skill, in ~/.claude/skills/phonesim
#
# Usage: ./install.sh            both
#        ./install.sh command    only the command
#        ./install.sh skill      only the skill
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
bin_dir="${PHONESIM_BIN_DIR:-$HOME/.local/bin}"
skills_dir="${CLAUDE_SKILLS_DIR:-$HOME/.claude/skills}"
what="${1:-both}"

case "$what" in
  both|command|skill) ;;
  *) echo "usage: $0 [command|skill]" >&2; exit 2 ;;
esac

if [ "$what" != skill ]; then
  chmod +x "$here/phonesim.py"
  mkdir -p "$bin_dir"
  ln -sfn "$here/phonesim.py" "$bin_dir/phonesim"
  echo "command  $bin_dir/phonesim -> $here/phonesim.py"
  case ":$PATH:" in
    *":$bin_dir:"*) ;;
    *) echo "         add $bin_dir to PATH, e.g. in ~/.bashrc: export PATH=\"$bin_dir:\$PATH\"" ;;
  esac
fi

if [ "$what" != command ]; then
  mkdir -p "$skills_dir"
  if [ -e "$skills_dir/phonesim" ] && [ ! -L "$skills_dir/phonesim" ]; then
    echo "skill    $skills_dir/phonesim already exists and is not a link; left it alone" >&2
    exit 1
  fi
  ln -sfn "$here/skills/phonesim" "$skills_dir/phonesim"
  echo "skill    $skills_dir/phonesim -> $here/skills/phonesim"
  echo "         start a new Claude Code session, then use /phonesim or ask to run an app"
fi
