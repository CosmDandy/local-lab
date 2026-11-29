# pve-local-l-02

Proxmox VE node. Enterprise 2U rack hardware from ~2010.

> **Naming vs. location.** Despite the `local` (home) name, this node sits on the office
> subnet — `vmbr0` is 192.168.20.154/24, alongside the `pve-kvt-l` cluster, while its
> sibling `pve-local-l-01` is on the home subnet 10.0.1.0/24. It also has **no Tailscale**,
> so it is reachable only from inside the office LAN. Both facts are worth resolving.

## Chassis

| | |
|---|---|
| Vendor / model | HP ProLiant DL380 G7 |
| BIOS | HP P67, 2018-05-21 |
| Form factor | 2U rack mount |

## CPU

| | |
|---|---|
| Model | 2 × Intel Xeon X5650 (Westmere-EP, 2010) |
| Topology | 2 sockets, 6 cores each, 24 threads total, 2 NUMA nodes |
| Clocks | 2.67 GHz base, 2.66 GHz sustained |
| Virtualization | VT-x |

## Memory

144 GiB total, 12 of 18 DIMM slots populated — **6 slots free**.

| Count | Size | Type | Rated | Running at | Slots |
|---|---|---|---|---|---|
| 6 | 16 GB | DDR3 ECC | 1600 MT/s | 1333 MT/s | PROC 1/2 DIMM 3A, 6B, 9C |
| 6 | 8 GB | DDR3 ECC | 1333 MT/s | 1333 MT/s | PROC 1/2 DIMM 2D, 5E, 8F |

Upgraded 2026-08-30, from 72 GiB: the 8 GB modules moved into the 4 GB slots and 16 GB
modules took the rest. Balanced across both sockets, one 16 GB module per channel.
Most memory in the fleet.

> The 16 GB modules are rated 1600 MT/s but run at 1333 — the Xeon X5650 tops out at
> DDR3-1333, so that ceiling only moves with different CPUs. Six free slots remain.

## Storage

Three SATA SSDs on the embedded Smart Array P410i, in two single-purpose arrays. All
drives sit in bays 1-3 of the front cage on port 1I; bays 4-8 are empty.

| Array | Logical drive | Level | Size | Device | Members | Role |
|---|---|---|---|---|---|---|
| A | 1 | RAID 0 | 111.76 GB | sda | `1I:1:1` Kingston SUV400S37120G, 120 GB | Boot — `pve-root` 38 G, swap 8 G, `local-lvm` 49 G |
| B | 2 | RAID 0 | 894.20 GB | sdb | `1I:1:2`, `1I:1:3` Kingston SEDC450R480G, 480 GB each | `ssd-stripe` thin pool, 894 G |

> Both arrays are RAID 0 — a single drive failure loses everything on it. Array B stripes
> two drives, so it is twice as likely to fail as either drive alone. Fine for scratch VM
> storage, wrong for anything that is not reproducible from elsewhere.

Controller cache is battery/capacitor-backed and healthy; write cache is 25 % read /
75 % write on the P410i. Drive write cache is disabled.

> **Drive health is readable after all** — the note that it was not is obsolete. `ssacli`
> is installed, and `smartctl` reaches the physical drives through the controller with an
> explicit device type. The device number selects the drive and the block device path is
> always `/dev/sda`, including for the Array B members:
>
> ```bash
> smartctl -d cciss,0 -i /dev/sda   # 1I:1:1, the boot SSD
> smartctl -d cciss,1 -i /dev/sda   # 1I:1:2
> smartctl -d cciss,2 -i /dev/sda   # 1I:1:3
> ```
>
> Plain `smartctl /dev/sda` still returns nothing.

The DV-28S-W optical drive listed in the previous inventory is gone: no `/dev/sr*` node
and nothing in `lsblk`. It disappeared between 2026-08-29 and 2026-09-09, during the
chassis work of that period — most likely its cable was left disconnected.

## Network

| | |
|---|---|
| NICs | 4 × Broadcom NetXtreme II BCM5709 1 GbE |
| Active | `mgmt` only; `nic1`, `nic2`, `nic3` are DOWN — **3 of 4 ports unused** |
| Bridge | `vmbr0` → 192.168.20.154/24 |
| Overlay | **none — Tailscale is not installed** |

### BMC — HP iLO 3

| | |
|---|---|
| Address | 192.168.20.209, **assigned by DHCP** |
| Firmware | 1.94 |
| IPMI | reachable via `ipmitool` on the host |
| Web UI | via `docker/ilo-bridge/` — TLS 1.0 / 3DES only, no modern browser will connect directly |

> The iLO takes its address from DHCP, but `docker/ilo-bridge/` hardcodes 192.168.20.209.
> A lease change silently breaks the bridge. Worth a reservation on the router.
>
> This already happened: the lease moved off 192.168.20.207 around 2026-09-16 and a Proxmox
> guest took the address, so the bridge got `connection refused` from a stranger rather than
> a timeout. Identify the iLO by MAC — it shares the HP block of the host NICs
> (`3c:4a:92:71:8d:1d` against `…:14` on NIC 1) — or by its SSH banner, `RomSShell_4.62`.

**Reading the logs needs no iLO password.** `hponcfg` is installed and talks to the iLO
over the local `hpilo` driver, which authenticates by being root on the host — the
credentials in the RIBCL block are ignored. Feed it XML and it answers:

```bash
ssh pve-local-l-02 'hponcfg -f /tmp/get_iml.xml'   # <GET_EVENT_LOG /> — the IML
ssh pve-local-l-02 'hponcfg -f /tmp/get_health.xml' # <GET_EMBEDDED_HEALTH /> — fans, temps, PSUs
```

Two logs exist and they are not the same. The IML (iLO's own, via `hponcfg`) holds POST
errors, fan and PSU events, and is the one worth reading. The IPMI SEL (`ipmitool sel`) is
a separate 1 KB ring: it had filled up in 2021 and silently dropped everything since, so it
was cleared on 2026-09-09 and is now recording again. Check `ipmitool sel info` for
`Overflow` before trusting it.

> The iLO clock runs in UTC while the host is on MSK. An IML entry at 10:18 is 13:18 local —
> worth remembering before concluding an event does not line up with a boot.

## Cooling and noise

Six system fans, all OK and fully redundant. With no expansion card fitted the whole wall
sits at its floor of 13 % and the chassis draws 130 W.

**A card in PCIe slot 3 raises the floor of the entire fan wall.** Measured 2026-09-09 with
a second Smart Array P410 (no drives, no enclosure attached) fitted in slot 3:

| Configuration | Fan 1 | Fan 2 | Fan 3 | Fan 4 | Fan 5 | Fan 6 | Power |
|---|---|---|---|---|---|---|---|
| slot 3 empty | 13 % | 13 % | 13 % | 13 % | 13 % | 13 % | 130 W |
| P410 in slot 3 | 33 % | 39 % | 39 % | 38 % | 32 % | 13 % | 144 W |

Five of the six fans jump by 19-26 points; Fan 6 is already at the floor and does not move.
The difference is audible without instruments — it is what prompted this measurement.

The extra airflow is not a response to heat. Pulling the card *raised* temperatures by 3-5 °C
(memory 33 → 38 °C, hottest sensor 71 → 75 °C) and everything stayed far below its caution
threshold — 87 °C for memory, 110 °C for that hottest sensor. The P410 has a passive
heatsink and the PCIe zone gets almost no dedicated airflow, so the system ROM compensates
pre-emptively with the only lever it has: the whole fan wall.

> **Consequence for the second drive cage.** Both P410i ports are already taken by the
> standard 8SFF backplane (`Internal Drive Cage at Port 1I, Box 1` and `at Port 2I, Box 1`),
> so a second cage needs its own controller — and that controller costs the noise above.
> Bays 4-8 of the existing cage are free and cost nothing, so the cage is only worth it
> beyond eight drives.

An unconfigured controller also logs `POST Error: 1785-Drive Array not Configured` to the
IML on every boot. Harmless, but it is what that message means — not a fault with the
drives that are present.

## GPU

AMD ES1000 (server VGA, console only).

## Software

| | |
|---|---|
| OS | Debian GNU/Linux 13 (trixie) |
| Proxmox | pve-manager 9.2.11 |
| Kernel | 7.0.14-14-pve |

## Storage pools

| Pool | Type | Total | Used | Backing |
|---|---|---|---|---|
| `local` | dir | 37 GiB | 16.0 % | Array A |
| `local-lvm` | lvmthin | 49 GiB | 0 % | Array A |
| `ssd-stripe` | lvmthin | 894 GiB | 0 % | Array B |

## Guests

None. **This node is empty** — 24 threads and 144 GiB of ECC RAM currently doing nothing.

## Reachability

Intermittent during collection on 2026-08-29: SSH answered, then timed out repeatedly on
192.168.20.154. Worth investigating before this node is given any real workload.

Stable throughout a 2026-09-09 session, but the machine had been rebooted minutes earlier
and was idle, so that is not evidence the fault is gone.
