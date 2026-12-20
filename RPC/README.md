# Shido RPC nodes · 3.3.2-rc.1 · Linux amd64

Single upgrade for dedicated non-validator RPC nodes on shido_9008-1 at the committed halt block **51,370,000**. No Phase 1 hold installation is required. This is a release candidate. Publication does not authorize restart.

Use this only for an active, direct shidod systemd service with its own unused local node signer, zero voting power and no validator duties. Never use validator keys on an RPC server. Remote signers, wrappers, containers, automatic failover, custom environment files and unsupported flags need operator-specific review. A node at another height needs separate instructions. Do not reset a database or signing state to make checks pass.

## Download and verify

Run in Bash. The coordinator should provide the approved full Git commit and the SHA-256 of this RPC folder's SHA256SUMS through an authenticated channel. The validator folder's checksum is different. If either is missing, wait. Keep the ZIP compressed.

```bash
read -rp 'Approved 40-character Git commit: ' REV
read -rp 'RPC SHA256SUMS digest: ' DIGEST
[[ "$REV" =~ ^[0-9a-f]{40}$ && "$DIGEST" =~ ^[0-9a-f]{64}$ ]] &&
D=$(mktemp -d "$HOME/shido-rpc.XXXXXXXX") &&
cd "$D" &&
BASE="https://raw.githubusercontent.com/MavNode/shido-v3.3.2/$REV/RPC" &&
wget -q "$BASE/SHA256SUMS" &&
echo "$DIGEST  SHA256SUMS" | sha256sum -c - &&
wget "$BASE/Shido-Phase2-3.3.2-rc.1-linux-amd64.zip" &&
wget -q "$BASE/shido-install-phase2.py" &&
sha256sum -c SHA256SUMS &&
pwd
```

Continue only if all three checks say OK. Stay in the printed directory.

## Preview, stage and check

```bash
python3 -I -S shido-install-phase2.py --rpc --simulate &&
sudo python3 -I -S shido-install-phase2.py --rpc &&
sudo python3 -I -S shido-install-phase2.py --rpc --preflight
```

For a different unit or local CometBFT port append `--unit myrpc.service --port 26657` to preflight and activation, using your own values. The port must belong to shidod itself. Do not use the EVM or reverse proxy port.

These commands keep the current service online. Review the proposed command, home, runtime and service user. Stop if anything differs from your intended configuration. Keep backups. Do not send private keys, signing state or credentials.

## Restart only during the approved RPC window

Arrange the switch before the chain advances past the halt. Drain traffic from this instance first. Verify the manifest again against the coordinator digest. From the same directory run

```bash
sha256sum -c SHA256SUMS &&
sudo python3 -I -S shido-install-phase2.py --rpc --activate 51370001
```

Confirm by entering `RPC RESTART 51370001` only when authorized. The installer stops the selected service, writes a systemd override, reloads systemd and starts the same service with RC1. It retains the service account and supported arguments and sets the chain ID if absent. The service will be briefly unavailable. No automatic rollback is performed.

If activation fails, check service status and report the error before further changes. Do not switch to validator mode. Successful startup is local evidence only. Keep traffic drained until chain progress, peer agreement, sync status and your public API endpoints have been checked. RPC nodes do not provide voting power.
