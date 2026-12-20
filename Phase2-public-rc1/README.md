# Shido Phase 2 · 3.3.2-rc.1 · Linux amd64

**Release candidate. Publication does not authorize restart.** Keep the Phase 1 hold active until the validator coordinator explicitly approves this exact release, digest and restart window through the established authenticated channel.

Network `shido_9008-1` · last held block **51,370,000** · proposed recovery block **51,370,001**

## Prepare while held

Download the ZIP, shido-install-phase2.py and SHA256SUMS to the same directory. Keep the ZIP compressed. Compare the first command's output with the digest received independently from the coordinator. Stop on any mismatch.

```bash
sha256sum SHA256SUMS
```

```bash
sha256sum -c SHA256SUMS &&
python3 -I -S shido-install-phase2.py --simulate &&
sudo python3 -I -S shido-install-phase2.py &&
sudo python3 -I -S shido-install-phase2.py --preflight
```

The preview checks archive contents. Staging installs the verified daemon and Wasm runtime in /opt/shido-recovery-3.3.2-rc.1. Preflight inspects the active Phase 1 service, block ID, committed application hash and local signing height. These commands do not change the running service. Report the consensus address and preflight outcome privately. Never share keys, signer state files or credentials.

The automated switch supports an active Phase 1 installer-managed systemd service with a standard local FilePV signer and exactly one signing process. The service account may be root or non-root. For another service or RPC port add --unit example.service or --port 26657 to both preflight and activation. Confirm the RPC port belongs to that service. Remote signers, failover systems, containers, manually edited overrides, stopped nodes and nodes at a different height need separate operator review. Do not start a second signer or bypass a failed check.

## Coordinated activation only

Wait until the independent release review and signed multi-host rehearsal are complete and your coordinator confirms the exact release and your activation slot. Verify the files again against the authenticated manifest. Only then run

```bash
sudo python3 -I -S shido-install-phase2.py --activate 51370001
```

The command repeats preflight and asks for typed confirmation. It stops the hold service, checks signing state, adds a new systemd override, removes the hold variable from the new process and starts RC1 using the same service account and home. It leaves the Phase 1 override on disk. Do not delete the new override or revert to the old executable after signing.

If interrupted or unsuccessful the service may be stopped or already running RC1. Report the exact status immediately. Do not retry blindly, reset signer state, roll back the database or use an alternate signer. A running process does not confirm chain recovery. Coordinate comparison of committed heights, block IDs and application hashes across operators, including after the voting power transition. Keep external settlement paused pending separate reconciliation.
