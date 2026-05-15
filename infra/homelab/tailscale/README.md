# Tailscale

Tailscale is the network fabric across all three tiers (cloud Spot, homelab, Mac). Why Tailscale over hand-rolled WireGuard:

- ACLs that name machines by tag, not IP
- MagicDNS — `mlflow.tailnet-name.ts.net` resolves everywhere
- OAuth-based machine auth keys (rotatable)
- Free tier is enough for this project

## Topology

```
[Mac M4]  --- tag:dev      ---┐
[MS-A2]   --- tag:platform ---┤  same tailnet
[Spot EC2]--- tag:training ---┘
```

## ACL skeleton

Replace the contents of your tailnet ACL with:

```jsonc
{
  "tagOwners": {
    "tag:platform": ["autogroup:admin"],
    "tag:training": ["autogroup:admin"],
    "tag:dev":      ["autogroup:admin"]
  },
  "acls": [
    // Devs see everything on the platform
    { "action": "accept", "src": ["tag:dev"], "dst": ["tag:platform:*"] },
    // Training Spot instances only need MLflow + MinIO
    { "action": "accept", "src": ["tag:training"], "dst": ["tag:platform:5000,9000"] },
    // Platform can reach itself
    { "action": "accept", "src": ["tag:platform"], "dst": ["tag:platform:*"] }
  ],
  "ssh": [
    { "action": "accept", "src": ["tag:dev"], "dst": ["tag:platform", "tag:training"], "users": ["autogroup:nonroot", "root"] }
  ]
}
```

## Auth key for Spot instances

Create a reusable, ephemeral, tagged auth key:

```bash
# Via tailscale admin console > Keys > Generate
# - reusable: yes
# - ephemeral: yes (auto-removed when Spot terminates)
# - tags: tag:training
# - expiry: 90 days
```

Store as `airflow-tailscale-auth-key` sealed-secret in the `platform` namespace. The Spot userdata script joins the tailnet with `tailscale up --authkey=$KEY --advertise-tags=tag:training`.

## Verifying connectivity

From the Mac, after both Mac and MS-A2 are on the tailnet:

```bash
tailscale ping ms-a2
curl http://ms-a2:5000/health   # MLflow
mc alias set home http://ms-a2:9000 minio change-me-please
mc ls home/
```

From a Spot instance (after userdata joins it):

```bash
curl http://ms-a2:5000/health
```
