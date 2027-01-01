#!/bin/bash
DIR="$(cd "$(dirname "$0")" && pwd)"
xattr -cr "$DIR"
export PATH="$DIR:$PATH"
"$DIR/DeepLiveCam" --execution-provider coreml "$@"
