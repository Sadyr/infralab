libvirt_exporter
================

prometheus-libvirt-exporter on a hypervisor: load of every VM as libvirt sees it.

Requirements
------------

- Enterprise Linux 9 with libvirt.

Role Variables
--------------

| Variable | Default | Meaning |
| --- | --- | --- |
| `libvirt_exporter_url`, `libvirt_exporter_sha256` | see `defaults/main.yml` | RPM of a GitHub release and its checksum |

Behaviour
---------

- The release is not signed, so its SHA256 pins it.
- A drop-in makes the exporter listen on 127.0.0.1:9177 and run without root.

License
-------

GPL-2.0-or-later
