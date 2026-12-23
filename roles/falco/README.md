falco
=====

Falco on a host without containers: it watches system calls in the kernel and writes what its rules find
to the journal.

Requirements
------------

- Enterprise Linux 9 or newer, x86_64 or aarch64.

Role Variables
--------------

| Variable | Default | Meaning |
| --- | --- | --- |
| `falco_version` | see `defaults/main.yml` | Exact package version, `version-release` |
| `falco_rule_selection` | `[]` | Falco's own key `rules`: entries `enable` and `disable` with a rule or a tag |
| `falco_memory_max` | `1G` | Limit of the service with its buffers in the kernel, 8 MiB for every two CPUs |
| `falco_cpu_quota` | `100%` | Limit of the service; 100% is one core |

Behaviour
---------

- The repository of the project is written with `enabled=0`, so a system update never moves Falco. The service
  that fetches new rules is masked: rules change with the package only.
- Falco uses its eBPF probe. Nothing is compiled and no kernel module is loaded.
- The role has no rules of its own. The caller adds them as `/etc/falco/rules.d/<name>.yaml` and restarts
  `falco-modern-bpf.service`. Make the file readable by root only: whoever reads the rules knows what they miss.
- Every event is one JSON line of `falco-modern-bpf.service` in the journal; its priority is that of the rule.
  Read them with `journalctl -u falco-modern-bpf -o cat | grep '^{' | jq`.
- When the host makes more system calls than Falco can read, it skips some and writes
  `Falco internal: syscall event drop`, at most once in 30 seconds. An ordinary user can cause that on purpose
  unless `CPUQuota` limits the user.
- A Falco that ends is started again after two seconds. After five starts in a minute the service stays failed.
- No port is opened.
- Falco reports, it does not prevent, and root can stop it: watch the state of the service from outside.

License
-------

GPL-2.0-or-later
