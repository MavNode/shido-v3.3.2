# Shido v3.3.2-rc.1

**Mainnet** `shido_9008-1` · **Linux amd64** · Validators, full nodes and RPC providers

## Download

Run these commands in the same Bash session with `curl`, `unzip` and `sha256sum` installed. Stop if any command fails.

```bash
test "$(uname -sm)" = "Linux x86_64" &&
D=$(mktemp -d "$HOME/shido-rc1.XXXXXXXX") &&
cd "$D" &&
BASE=https://raw.githubusercontent.com/MavNode/shido-v3.3.2/main/Universal &&
ZIP=shido-3.3.2-rc.1-linux-amd64.zip &&
curl -fLsS "$BASE/$ZIP" -o "$ZIP"
```

## Verify checksums

```bash
echo "4cf0cca98ed41b21739ea4a79698530ee79a25f47cde4efbd102be1e1aab405c  $ZIP" | sha256sum -c - &&
unzip -q "$ZIP" &&
echo "b7dc8e61efb869eb780323e562079769ed8b3b8c7ef98ca479b0f4001f40fa47  shidod
7f44bbf01efa3faef2de12fa7b6bdf304aadbcbae2fb0d99cdaa5531e99dd8e7  libwasmvm.x86_64.so" | sha256sum -c -
```

Continue only if the ZIP, executable and library all return `OK`. The ZIP digest is also available in [SHA256SUMS](SHA256SUMS).

## Install

This installs both files in a new directory and leaves existing services and node data untouched.

```bash
BIN=/opt/shido-3.3.2-rc.1 &&
sudo mkdir -m 0755 "$BIN" &&
sudo install -o root -g root -m 0755 shidod "$BIN/shidod" &&
sudo install -o root -g root -m 0644 libwasmvm.x86_64.so "$BIN/libwasmvm.x86_64.so"
```

## Verify version

```bash
LD_LIBRARY_PATH="$BIN" "$BIN/shidod" version
```

Expected version is `3.3.2-rc.1`.

## Compatibility

- Point your service at `/opt/shido-3.3.2-rc.1/shidod` and set `LD_LIBRARY_PATH=/opt/shido-3.3.2-rc.1`. Preserve the service account, node home and startup flags. Unset `SHIDO_HOLD_BOUNDARY` if present.
- Startup requires a verified `shido_9008-1` database at height **51,370,000 or later**. At exactly 51,370,000, RC1 also checks the application hash.
- **Validators** must preserve their signing keys and latest signing state. Never run two signers with the same key.
