#!/usr/bin/env bash
# Installs or upgrades the self-hosted platform with one command, without cloning the repository.
#
#   curl -fsSL https://github.com/__REPOSITORY__/releases/latest/download/get.sh | bash
#   curl -fsSL .../get.sh | bash -s -- ai.example.com     Answer the first question in advance
#
# It downloads the release bundle (docker-compose.yml, Caddyfile, scripts), checks its SHA-256,
# unpacks it into the installation folder, then runs install.sh, which asks its questions.
# Run again to upgrade: .env, certificates and backups are kept.
#
# Settings (environment variables):
#   AI_PLATFORM_DIR        Installation folder. Default: /opt/ai-platform when writable,
#                          otherwise ~/ai-platform
#   AI_PLATFORM_VERSION    Release to install, e.g. 0.2.0. Default: the release of this script
#
# The release workflow fills in the version and repository placeholders of main.
set -euo pipefail

# [Partial Download] Everything runs from main, called on the last line: a truncated download
# defines functions but runs nothing
fail() {
  echo "Error: $*" >&2
  exit 1
}

download() {
  # Writes the URL $1 to the file $2
  if command -v curl >/dev/null 2>&1; then
    curl -fsSL --retry 3 -o "$2" "$1"
  elif command -v wget >/dev/null 2>&1; then
    wget -q -O "$2" "$1"
  else
    fail "curl or wget is required."
  fi
}

sha256_of() {
  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum "$1" | cut -d' ' -f1
  else
    shasum -a 256 "$1" | cut -d' ' -f1
  fi
}

default_dir() {
  if [ -w /opt ] || [ -w /opt/ai-platform ]; then
    echo /opt/ai-platform
  else
    echo "$HOME/ai-platform"
  fi
}

main() {
  local repository="${AI_PLATFORM_REPOSITORY:-__REPOSITORY__}"
  local version="${AI_PLATFORM_VERSION:-__VERSION__}"
  local dir="${AI_PLATFORM_DIR:-$(default_dir)}"
  version="${version#v}"
  case "$version$repository" in
    *__*) fail "This copy of get.sh is a template: download it from the releases page, or set AI_PLATFORM_VERSION and AI_PLATFORM_REPOSITORY." ;;
  esac

  command -v docker >/dev/null 2>&1 || fail "Docker is not installed (https://docs.docker.com/engine/install/)."
  docker compose version >/dev/null 2>&1 || fail "Docker Compose v2 is required (the 'docker compose' command)."
  command -v tar >/dev/null 2>&1 || fail "tar is required."

  local base="${AI_PLATFORM_DOWNLOAD_URL:-https://github.com/${repository}/releases/download/v${version}}"
  local bundle="ai-platform-${version}.tar.gz"
  local work
  work="$(mktemp -d)"
  # shellcheck disable=SC2064 # [Cleanup] Expand now: $work is local to main; exec skips traps,
  # so the folder is also removed before install.sh takes over
  trap "rm -rf '$work'" EXIT

  echo "Downloading the platform ${version}..."
  download "${base}/${bundle}" "$work/$bundle" || fail "Cannot download ${base}/${bundle}."
  download "${base}/${bundle}.sha256" "$work/$bundle.sha256" || fail "Cannot download the checksum."
  # [Integrity] Refuse a bundle altered in transit or on a mirror
  [ "$(sha256_of "$work/$bundle")" = "$(cut -d' ' -f1 "$work/$bundle.sha256")" ] ||
    fail "The download is corrupted (SHA-256 mismatch). Try again."
  tar -xzf "$work/$bundle" -C "$work"

  mkdir -p "$dir"
  local upgrade=0
  [ -f "$dir/.env" ] && upgrade=1
  # [Keep Data] The bundle holds no .env, certificate or backup, so copying over keeps them
  cp -R "$work/ai-platform/." "$dir/"
  chmod +x "$dir"/*.sh

  if [ "$upgrade" = 1 ]; then
    local current
    current="$(grep -E '^PLATFORM_VERSION=' "$dir/.env" | cut -d= -f2- || true)"
    if [ "$current" != "$version" ]; then
      echo "Upgrading from ${current:-an unpinned version} to ${version}. A backup first is wise: $dir/backup.sh"
      if grep -qE '^PLATFORM_VERSION=' "$dir/.env"; then
        sed -i.bak "s|^PLATFORM_VERSION=.*|PLATFORM_VERSION=${version}|" "$dir/.env" && rm -f "$dir/.env.bak"
      else
        printf 'PLATFORM_VERSION=%s\n' "$version" >>"$dir/.env"
      fi
    fi
  fi

  rm -rf "$work"
  trap - EXIT
  echo "Files are in $dir"
  cd "$dir"
  # [Prompts] Under "curl | bash" standard input is this script: questions read the terminal
  if [ -r /dev/tty ] && { : </dev/tty; } 2>/dev/null; then
    exec ./install.sh "$@" </dev/tty
  fi
  exec ./install.sh "$@"
}

main "$@"
