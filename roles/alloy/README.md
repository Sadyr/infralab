alloy
=====

Grafana Alloy, the agent that sends metrics and logs.

Requirements
------------

- Enterprise Linux 9, `community.general`.

Role Variables
--------------

| Variable | Default | Meaning |
| --- | --- | --- |
| `alloy_version` | see `defaults/main.yml` | Exact package version, `version-release` |

Behaviour
---------

- The repository of Grafana Labs is written with `enabled=0` (by role `grafana`), so a system update never moves Alloy.
- The package brings an example `/etc/alloy/config.alloy` that sends nothing. The caller replaces it and restarts
  `alloy`.

License
-------

GPL-2.0-or-later
