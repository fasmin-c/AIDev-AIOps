# Checklist (based on the AWS Well-Architected Framework)

Reliability
- Compute runs in an Autoscaling Group, not a single standalone instance.
- Traffic goes through a load balancer with health checks.
- Resources span at least two Availability Zones.

Security
- No hardcoded password, keys or tokens in code or templates.
- Security groups only allow the portal they need; instances accept traffic only from load balancer.
- Instances use IAM roles, not stored credentials.

Performance Efficiency
- Instance type matches the workload; scaling policy exists.
- A database that becomes a bottleneck should be managed service ( for example RDS) with read replicas.

Cost Optimization
- Instance sizes match the workload; no unused always-on resources.

Operational Excellence
- Metrics and alarms exist for CPU, latency and errors.
