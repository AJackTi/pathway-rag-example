# Meridian Cloud — Live Region Health & Failover Feed

Real-time telemetry summary across Meridian Cloud primary availability zones.

## Regional Latency & Status
- **`us-west-2` (Oregon):** Status `HEALTHY`, p99 inference gateway latency **14 ms**, zero packet loss.
- **`ap-southeast-1` (Singapore):** Status `HEALTHY`, p99 inference gateway latency **18 ms**.
- **Failover Runbook (`FAILOVER-AP1`):** If `ap-southeast-1` error rate exceeds 2% for 60 seconds, Route Manager automatically shifts active traffic to `ap-northeast-1` within 15 seconds.
