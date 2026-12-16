# Homepage Configuration

## Proxmox API Tokens

Homepage reads node stats (CPU, RAM, storage) through a Proxmox API token holding the
read-only `PVEAuditor` role.

### Tokens are not stored here

`services.yaml` references them as `{{HOMEPAGE_VAR_*}}` placeholders. The values live
encrypted in `../secrets.sops.yaml` and are injected at startup:

```bash
cd docker
sops exec-env homepage/secrets.sops.yaml 'docker compose up -d'
```

Starting the stack without them fails immediately — the compose file marks each variable
required, so a dashboard never comes up with silently broken widgets.

The root `docker/compose.yaml` includes this block in `homepage-stack` alongside the
independent iLO and IMM blocks. See `docker/README.md` for stack and per-block commands.

### How the tokens were created

On each Proxmox node, over SSH:

```bash
pveum user add api@pve                              # if it does not exist
pveum aclmod / -user api@pve -role PVEAuditor       # read-only, whole tree
pveum user token add api@pve homepage --privsep 0   # inherit the user's permissions
```

### Managing them

```bash
pveum user token list api@pve
pveum user token remove api@pve homepage
pveum user token add api@pve homepage --privsep 0   # rotate
```

After rotating, re-encrypt the new value:

```bash
sops docker/homepage/secrets.sops.yaml
```

### Current mapping

| Node | Widget URL | Variable |
|---|---|---|
| pve-kvt-l-01 | https://192.168.20.151:8006/ | `HOMEPAGE_VAR_PVE_KVT_TOKEN` |
| pve-kvt-l-02 | https://192.168.20.152:8006/ | `HOMEPAGE_VAR_PVE_KVT_TOKEN` |
| pve-kvt-l-03 | https://192.168.20.153:8006/ | `HOMEPAGE_VAR_PVE_KVT_TOKEN` |
| pve-local-l-01 | https://10.0.1.101:8006/ | `HOMEPAGE_VAR_PVE_LOCAL_L_01_TOKEN` |
| pve-local-l-02 | https://192.168.20.154:8006/ | `HOMEPAGE_VAR_PVE_LOCAL_L_02_TOKEN` |

The three KVT nodes form one cluster and share a single token.

`pve-local-l-01` is routinely powered off. Its card uses ICMP for reachability
and the Proxmox API for VM, CPU, and RAM metrics. ICMP does not verify that the
API is up. On API error, the widget shows muted dashes; click the row or focus
it and press Enter to open Homepage’s native error details.

### Widget shape in services.yaml

```yaml
widget:
    type: proxmox
    url: https://<node-ip>:8006/
    username: api@pve!homepage
    password: {{HOMEPAGE_VAR_<NAME>}}
    node: <node-name>
```

## Local Icons

`services.yaml` and `bookmarks.yaml` use `/icons/<file>`. Put new icons in
`../icons/`, which Compose mounts read-only at `/app/public/icons`. Keep PNGs
at or below 96 px on their longest side. Restart Homepage after adding a new
icon path; the running server can return 404 for files added after startup.

Sources: [Dashboard Icons](https://github.com/homarr-labs/dashboard-icons) for
service and dashboard logos, [Simple Icons](https://simpleicons.org/) (CC0) for
brand SVGs, and [Material Design Icons](https://pictogrammers.com/library/mdi/)
(Apache 2.0) for `server-network.svg`. The SVGs use the configured brand colors
or the slate gradient. The other icons are favicons from their respective sites;
Beget's was sourced through Google's favicon cache because its original URL
returned HTTP 403. See `../LICENSE-icons-Apache-2.0` for the Apache license.
The [When Resets favicon](https://whenresets.cc/favicon.svg) and the
transparent PNG from the [Servury favicon](https://servury.com/assets/img/favicon.ico)
are from their respective sites.

## Custom Styling

Custom CSS (`custom.css`) provides:
- Dot pattern and soft gradient background, rendered by CSS before hydration without a blur filter
- Glass-style backdrop blur with rounded hover borders: 16px on service cards, 8px on bookmarks
- Hover glow effect on cards and bookmarks
- Gentle opacity pulse and radial glow on healthy site-monitor and ping dots only
- Active tab highlighting
- Keyboard focus outlines and reduced-motion support for custom effects
