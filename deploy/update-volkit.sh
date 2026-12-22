#!/usr/bin/env bash
# Deploy VolKit (dash.raisethevoices.org) from Raise-the-Voices/volkit.
#
# Run on the server, by the deployer user, whose key is forced to run this and
# nothing else. Also fine by hand:
#
#   sudo /usr/local/sbin/update-volkit            # deploy main's tip
#   sudo /usr/local/sbin/update-volkit <sha>      # deploy that commit
#
# The commit to deploy is the one the CI run tested. The GitHub workflow passes
# it: the SHA the CI run was for. Without it the branch's tip is used, and the
# tip moves while the deploy runs, so a deploy can ship a commit nobody tested.
#
# This file is the record of the deploy: it is installed at
# /usr/local/sbin/update-volkit, and each run copies the copy in the checkout
# over it, so the script on the server and the script in the repo are the same
# script. A script that lives only on the server cannot be read or reviewed by
# anyone else, and it goes out of date.
set -euo pipefail

SRC=${VOLKIT_SRC:-/opt/volkit-src}
DIR=${VOLKIT_DIR:-/opt/volkit}
INSTALL=${VOLKIT_INSTALL:-/usr/local/sbin/update-volkit}
VERSION=${1:-main}

cd "$SRC"
# A SHA is not a ref, so fetching it by name can be refused. Fetch everything
# first: the commit is already in the remote's history, so it comes with the
# branch and the fetch by name is only needed for a commit on no branch.
git fetch -q origin --tags --prune
git fetch -q origin "$VERSION" 2>/dev/null || true
# A branch name means the remote's branch: the checkout's own "main" never moves.
if git rev-parse -q --verify "origin/$VERSION^{commit}" >/dev/null; then
  VERSION=$(git rev-parse "origin/$VERSION")
fi
if ! git cat-file -e "$VERSION^{commit}" 2>/dev/null; then
  echo "the commit is not on the remote: $VERSION" >&2
  exit 1
fi
git reset -q --hard "$VERSION"
echo "volkit $(git log -1 --format='%h %s')"

# The script that is running is the one in the checkout, so the installed copy
# is put back from it. Skipped when this file IS the installed copy.
if [ "$(readlink -f "$0")" != "$(readlink -f "$INSTALL")" ]; then
  install -m 0755 "$SRC/deploy/update-volkit.sh" "$INSTALL"
  echo "installed $INSTALL"
fi

ansible-playbook -i deploy/ansible/inventory.ini deploy/ansible/playbook.yml \
  -e @/opt/volkit/vars.yml -e "volkit_version=$VERSION" </dev/null

for i in $(seq 1 20); do
  code=$(curl -s -o /dev/null -w '%{http_code}' -H 'Host: dash.raisethevoices.org' http://127.0.0.1/api/nav/)
  [ "$code" = 200 ] && { echo "volkit up"; exit 0; }
  sleep 2
done
echo "volkit not answering: $code" >&2; exit 1
