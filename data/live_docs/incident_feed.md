# Meridian Cloud — Active Operations Incident Feed

Streaming operations advisories automatically synced to on-call engineering assistants via Pathway.

## Open & Recent Advisories
- **`INC-701` (NAT Gateway Egress Spike):** Triggered when cross-AZ egress exceeds **500 GB/hr** on shared data pipelines. Immediate mitigation command: `meridian-net throttle --profile egress-safe --limit 250gbh`.
- **`INC-688` (TLS Cert Auto-Renew):** Resolved — ACME webhook rotated edge certificates 14 days prior to expiry with zero dropped connections.
