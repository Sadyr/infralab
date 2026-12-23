prometheus
==========

Prometheus from EPEL on one host.

Requirements
------------

- Enterprise Linux 9.
- A firewall: Prometheus listens on port 9090 of every address and has no login.

Role Variables
--------------

| Variable | Default | Meaning |
| --- | --- | --- |
| `prometheus_scrape_interval` | `30s` | How often the targets are read |
| `prometheus_retention_time`, `prometheus_retention_size` | `90d`, `15GB` | Whichever limit is reached first removes the oldest data |
| `prometheus_remote_write_receiver` | `false` | Accept metrics that are pushed, for example by Grafana Alloy |

Behaviour
---------

- Prometheus reads only itself. Another role adds jobs as `/etc/prometheus/scrape.d/<name>.yml` with the key
  `scrape_configs` and restarts `prometheus`.
- With `prometheus_remote_write_receiver` it also takes samples up to 8 hours old. Grafana Alloy keeps them that
  long while Prometheus is away and delivers them afterwards.
- EPEL carries one version, so a system update may move Prometheus.

License
-------

GPL-2.0-or-later
