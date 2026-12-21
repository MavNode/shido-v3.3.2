# Shido 3.3.2-rc.1 · Linux amd64

**Mainnet `shido_9008-1`** · One package for validators, full nodes and RPC providers. No Phase 1 installation or Phase 2 installer required. This is the original recovery release candidate. The ZIP contains only `shidod` and `libwasmvm.x86_64.so`.

**Already on RC1 and following the recovered chain?** Leave your service alone. Skip to step 5.

## 1. Download and verify

Use Bash on Linux x86_64 with curl, unzip and sha256sum. Run as your normal account. Confirm the ZIP digest with the coordinator through a trusted channel. Run the sections in the same terminal. Stop on any error.

```bash
test "$(uname -sm)" = "Linux x86_64" &&
D=$(mktemp -d "$HOME/shido-rc1.XXXXXXXX") &&
cd "$D" &&
BASE=https://raw.githubusercontent.com/MavNode/shido-v3.3.2/main/Universal &&
ZIP=shido-3.3.2-rc.1-linux-amd64.zip &&
curl -fLsS "$BASE/$ZIP" -o "$ZIP" &&
echo "4cf0cca98ed41b21739ea4a79698530ee79a25f47cde4efbd102be1e1aab405c  $ZIP" | sha256sum -c - &&
unzip -q "$ZIP" &&
echo "b7dc8e61efb869eb780323e562079769ed8b3b8c7ef98ca479b0f4001f40fa47  shidod
7f44bbf01efa3faef2de12fa7b6bdf304aadbcbae2fb0d99cdaa5531e99dd8e7  libwasmvm.x86_64.so" | sha256sum -c - &&
pwd
```

Expect three `OK` results. For an offline download, the adjacent `SHA256SUMS` covers the ZIP.

## 2. Install both files together

This creates a new directory. It leaves running services and node data untouched. If the directory exists, stop and check its contents before proceeding.

```bash
BIN=/opt/shido-3.3.2-rc.1 &&
sudo mkdir -m 0755 "$BIN" &&
sudo install -o root -g root -m 0755 shidod "$BIN/shidod" &&
sudo install -o root -g root -m 0644 libwasmvm.x86_64.so "$BIN/libwasmvm.x86_64.so" &&
LD_LIBRARY_PATH="$BIN" "$BIN/shidod" version
```

Expect `3.3.2-rc.1`. Managed deployments can use the two verified files directly in their own image or service manager. Use the same runtime directory in `LD_LIBRARY_PATH`, preserve the original service user, home and flags, set `--chain-id shido_9008-1` and remove `SHIDO_HOLD_BOUNDARY`. Never run a second instance against a live home.

## 3. Check startup compatibility

Anyone can install the files. To start RC1, the node must have a verified `shido_9008-1` database at height 51,370,000 or later. A fresh installation can stop after step 2 until the node is configured and its data is ready.

- At 51,370,000, the required application hash is `798F43B35D3C1209C9661D60245CFBD64A072DEB680B4013D5A057369CAD9892`. RC1 applies recovery at 51,370,001.
- Above 51,370,000, verify agreement with a trusted recovered node before switching. Step 5 includes a common-height comparison. If the state is uncertain, leave the service unchanged.

**Before any switch**, back up the existing node while stopped. Preserve the node's own configuration, keys and latest signing state. Never import another node's signer, reset signing history or start a validator with a second signer or failover active. If the signer may have signed on a conflicting chain, stop and reconcile with the coordinator before starting. Drain public traffic until verified.

## 4. Switch an existing direct systemd service

These commands assume `shidod.service` directly runs `shidod start` with its default home. First inspect the active command, account and drop-ins locally.

```bash
sudo systemctl show shidod.service --no-pager -p User -p ExecStart -p DropInPaths -p ActiveState
```

For custom flags (especially `--home`), retain them on the new ExecStart line, using only one chain ID. For wrappers, containers, remote signers or custom environment files, use your deployment manager instead of the default example. Never use a validator home for a new RPC.

After step 3, stop the old service. Continue only on a clean stop with `MainPID=0`, `ActiveState=inactive` and `Result=success`. If already stopped, inspect the status first. On timeout or failure, leave it stopped and investigate.

```bash
sudo systemctl stop shidod.service &&
sudo systemctl show shidod.service --no-pager -p MainPID -p ActiveState -p Result
```

Complete your stopped backup. Confirm no other process uses this home or signer. For the default command only, create a new override. This refuses to replace an existing file.

```bash
sudo mkdir -p /etc/systemd/system/shidod.service.d &&
sudo bash -C -c 'cat > /etc/systemd/system/shidod.service.d/zz-universal-shido-rc1.conf' <<'UNIT'
[Service]
UnsetEnvironment=SHIDO_HOLD_BOUNDARY
Environment="LD_LIBRARY_PATH=/opt/shido-3.3.2-rc.1"
ExecStart=
ExecStart=/opt/shido-3.3.2-rc.1/shidod start --chain-id shido_9008-1
TimeoutStopSec=300
UNIT
```

```bash
sudo systemctl daemon-reload &&
sudo systemctl show shidod.service --no-pager -p User -p ExecStart -p UnsetEnvironment -p MainPID
```

Check the original account, expected home and arguments, new binary path, hold variable removal and zero PID. Starting a validator can immediately enable signing. Start only after all checks pass.

```bash
sudo systemctl start shidod.service &&
sudo systemctl is-active shidod.service
```

## 5. Confirm progress and agreement

Run twice about 15 seconds apart. Allow startup time. Use the local CometBFT port.

```bash
curl -fsS http://127.0.0.1:26657/abci_info
echo
curl -fsS http://127.0.0.1:26657/status
echo
```

Check version `3.3.2-rc.1`, network `shido_9008-1`, advancing heights and eventually `catching_up=false`. Confirm the expected validator address and voting activity if signing. Dedicated RPCs should have zero voting power. Verify public APIs separately before restoring traffic.

Compare the following output on your node and a trusted recovered node at the **same height**. Choose a recent committed height both retain, at least 51,370,002. The header AppHash reflects the preceding block's application state.

```bash
read -rp 'Common committed height: ' H
[[ "$H" =~ ^[0-9]+$ && "$H" -ge 51370002 ]] &&
curl -fsS "http://127.0.0.1:26657/block?height=$H" | python3 -c 'import sys,json; r=json.load(sys.stdin)["result"]; h=r["block"]["header"]; print(h["chain_id"], h["height"], r["block_id"]["hash"], h["app_hash"])'
```

If hashes differ or startup fails, keep traffic off, preserve logs and contact the coordinator. Do not reset signer state, roll back the database or repeatedly restart.

```bash
sudo journalctl -u shidod.service -n 40 --no-pager -o cat
```
