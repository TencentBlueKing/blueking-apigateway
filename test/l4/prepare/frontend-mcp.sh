#!/usr/bin/env bash
set -euo pipefail
cd -P "$(dirname "$0")/../../.."
out="$PWD/test/l4/.build/optional"

# Match the working files used by the L4 build, including untracked modules.
archive() {
    git ls-files -z --cached --others --exclude-standard -- "$@" |
        while IFS= read -r -d '' file; do
            if [[ -f $file ]]; then printf '%s\0' "$file"; fi
        done | tar --no-recursion --null --mtime=@0 -cf - -T -
}

digest() {
    archive src/dashboard-front src/mcp-proxy test/l4/prepare/frontend-mcp.sh | sha256sum
}

case "${1:-}" in
    check) ;;
    '') docker image inspect nginx:1.28-alpine >/dev/null 2>&1 || docker pull nginx:1.28-alpine ;;
    *) echo 'Usage: bash prepare/frontend-mcp.sh [check]' >&2; exit 2 ;;
esac

version=$(digest)
if [[ -f $out/ready && $(<"$out/ready") == "$version" && -x $out/mcp-proxy &&
      -f $out/frontend/index.html && -f $out/frontend/.vite/manifest.json ]]; then
    exit 0
fi
if [[ ${1:-} == check ]]; then
    echo 'Missing or stale frontend or MCP Proxy build. Prepare the optional services first.' >&2
    exit 1
fi

mkdir -p "$out"
tmp=$(mktemp -d "$out/build.XXXXXXXX")
trap 'rm -rf -- "$tmp"' EXIT
(cd src/mcp-proxy && CGO_ENABLED=0 go build -o "$tmp/mcp-proxy" .)

# build-only rewrites index.html in place. Build in an isolated copy.
archive src/dashboard-front | tar x -C "$tmp"
(
    cd "$tmp/src/dashboard-front"
    pnpm install --frozen-lockfile
    NODE_OPTIONS=--max_old_space_size=8192 pnpm build-only
    sed -i -e 's#_BK_DASHBOARD_URL_#/backend#g' -e 's#_BK_SITE_PATH_#/#g' -e 's#_BK_STATIC_URL_#/#g' dist/index.html
)

if [[ $version != "$(digest)" ]]; then
    echo 'Frontend or MCP Proxy changed while building. Run prepare again.' >&2
    exit 1
fi
if [[ -d $out/frontend ]]; then mv "$out/frontend" "$tmp/previous"; fi
mv "$tmp/src/dashboard-front/dist" "$out/frontend"
mv "$tmp/mcp-proxy" "$out/mcp-proxy"
echo "$version" > "$out/ready"
