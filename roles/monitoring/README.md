monitoring
==========

Monitoring of one hypervisor: Prometheus, Loki and Grafana in a VM, Grafana Alloy and
prometheus-libvirt-exporter on the hypervisor. The hypervisor pushes; the VM never connects to it.

The role has no default part. Include it with `tasks_from`:

| Entry point | Host | What it does |
| --- | --- | --- |
| `secrets.yml` | any | Refuses missing addresses and secrets. Run it before the first change; it names the variables, never their values. |
| `server.yml` | the monitoring VM | Prometheus (EPEL), Loki, Grafana with data sources, dashboards and alerts, firewall, automatic updates, heartbeat. |
| `node.yml` | the hypervisor | Alloy, the libvirt exporter, the state collector, heartbeat. |

Requirements
------------

- Enterprise Linux 9 on both hosts, `community.general` and `ansible.posix`.
- On the hypervisor: libvirt and the self-service of role `lab_selfservice`, whose state and
  backups the collector reads.

Dashboards
----------

Two files come from grafana.com. Repeat these edits when a file is replaced:

- `node-exporter-full.json`, 1860: the list of hosts is sorted in descending order, so the
  hypervisor opens first and not the monitoring VM.
- `libvirt.json`, revision 5 of 19639, the last one in the old schema: no variable "Job Name" (it
  listed the jobs of the node exporter only), one line per VM instead of a sum over all of them, a
  list "VM" to choose from, "Domain Status" reads `libvirt_domain_info_state` (the exporter has no
  `libvirt_domain_state_code`), memory is the host memory a VM holds
  (`rss`), because the original divided the given memory by itself.

`hypervisor.json` is our own.

Role Variables
--------------

Versions, retention and the scrape interval: `defaults/main.yml`. Without a usable default:

| Variable | Meaning |
| --- | --- |
| `monitoring_node_name` | Name of the hypervisor in metrics, logs and alerts |
| `monitoring_node_address` | Address the hypervisor pushes from; ports 9090 and 3100 of the VM accept only it |
| `monitoring_server_address` | Address of the VM |
| `monitoring_external_address` | Address in the Grafana URL and certificate (port 3000) |
| `monitoring_perccli_path` | perccli on the hypervisor; empty (default) means no RAID metrics |
| `monitoring_grafana_admins` | Two `{login, password}`; used only to create the logins |
| `monitoring_telegram_bot_token`, `monitoring_telegram_chat_id` | Where alerts go |
| `monitoring_healthchecks_node_url`, `monitoring_healthchecks_server_url` | Ping URLs of Healthchecks.io |
| `monitoring_runbook_url` | Optional: page with one heading per alert name; every alert links to its heading |
| `monitoring_timezone` | Time zone of the times in alerts, default `UTC` |

Behaviour
---------

- Grafana, Loki and Alloy have exact versions. Their repository is written with `enabled=0` and used
  only by this role, so a system update never moves them.
- The libvirt exporter comes from its GitHub release and is pinned by SHA256. A drop-in makes it
  listen on 127.0.0.1:9177 and run without root.
- `infralab-monitoring-collect` runs every five minutes as root and writes the state of the RAID
  controller and of the self-service for the textfile collector. When a source fails, the old file
  stays, the unit fails and the alert `NodeSystemdServiceFailed` reports it.
- The certificate of Grafana is self-signed and created once.
- A changed Telegram token or ping URL is applied by the next run. A changed Grafana password is not:
  change it in Grafana, then in the environment of the controller.
- Removal is manual: stop and remove the packages and units `infralab-monitoring-*` on the
  hypervisor, then delete the VM.

License
-------

GPL-2.0-or-later
