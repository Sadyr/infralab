grafana
=======

Grafana with HTTPS on port 3000 and its administrators.

Requirements
------------

- Enterprise Linux 9, `community.general`.

Role Variables
--------------

| Variable | Default | Meaning |
| --- | --- | --- |
| `grafana_version` | see `defaults/main.yml` | Exact package version, `version-release` |
| `grafana_address` | none, required | IP address in the URL and in the certificate |
| `grafana_certificate_addresses` | `[]` | Further IP addresses for the certificate |
| `grafana_admins` | none, required | `{name, login, password}` of every administrator |

`tasks_from: check.yml` checks these variables without a change and never shows their values;
`tasks_from: repository.yml` only writes the package repository.

Behaviour
---------

- The repository of Grafana Labs is written with `enabled=0`, so a system update never moves Grafana. Roles `loki`
  and `alloy` use the same file.
- The certificate is self-signed and created once.
- Passwords are used only to create the logins. Change one in Grafana, then in the variable.
- Every login is an administrator; there is no anonymous access and no sign-up.
- Another role adds data sources, dashboards and alerts in `/etc/grafana/provisioning`, restarts `grafana-server`
  and includes `tasks_from: wait.yml`: a file that Grafana refuses stops it.

License
-------

GPL-2.0-or-later
