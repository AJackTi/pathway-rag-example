# Meridian Cloud — Continuous Compliance & Data Residency (`SOC2-LIVE`)

Live compliance policies enforced across all Meridian Cloud streaming RAG connectors.

## Residency & Retention Rules
- **Policy Identifier (`SOC2-LIVE`):** All customer document embeddings must be indexed exclusively in-region without cross-border replication.
- **GDPR Workloads:** Must be pinned to **`EU-CENTRAL-1`** (Frankfurt) storage buckets with customer-managed KMS keys.
- **Audit Log Retention:** Access and retrieval audit logs are retained for **90 days** in immutable object storage before scheduled purge.
