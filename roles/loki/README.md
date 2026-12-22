loki
====

Grafana Loki as a single process with its data in `/var/lib/loki`.

Requirements
------------

- Enterprise Linux 9, `community.general`.
- A firewall: Loki listens on port 3100 of every address and has no login.

Role Variables
--------------

| Variable | Default | Meaning |
| --- | --- | --- |
| `loki_version` | see `defaults/main.yml` | Exact package version, `version-release` |
| `loki_retention` | `720h` | Age at which lines are removed |
| `loki_max_query_series` | `20000` | A query with more series fails; Loki's own default is 500 |

Behaviour
---------

- The repository of Grafana Labs is written with `enabled=0` (by role `grafana`), so a system update never moves Loki.
- The rate limits of Loki, which share one server among many tenants, are raised: here is one tenant, and a flood of
  lines has to get through instead of holding up what comes after it. Bound it at the sender.
- Drilldown > Logs of Grafana takes the label `unit` as the name of the service, or `job` without it.

License
-------

GPL-2.0-or-later
