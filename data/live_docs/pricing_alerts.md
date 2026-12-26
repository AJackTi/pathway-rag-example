# Meridian Cloud — Real-Time FinOps Pricing Alerts

Live streaming cloud GPU rates and automated daily budget guardrails for Meridian Cloud engineering teams.

## Active Rate Card & Alert Codes
- **`GPU-H100` Spot Tier:** Current spot rate is **$2.15/hr** per 80 GB card in `us-west-2`; on-demand reservation rate is **$3.40/hr**.
- **`ALERT-FIN-01` (Daily Budget Cap):** Triggers automatic non-prod autoscaler throttling whenever daily GPU spend exceeds **$5,000/day** across staging clusters.
- **`ALERT-FIN-02` (Idle Node Reaper):** Terminates untagged notebook instances with < 5% GPU utilization for 45 consecutive minutes.
