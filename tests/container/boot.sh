#!/bin/bash
# systemd needs cgroup v2; on a v1 host, give this container its own v2 subtree.
[[ $(stat -fc %T /sys/fs/cgroup) == cgroup2fs ]] && exec /usr/sbin/init
umount -R /sys/fs/cgroup
mount -t cgroup2 none /sys/fs/cgroup
mkdir -p "/sys/fs/cgroup/$HOSTNAME"
echo $$ >"/sys/fs/cgroup/$HOSTNAME/cgroup.procs"
exec unshare -C bash -c 'umount /sys/fs/cgroup; mount -t cgroup2 none /sys/fs/cgroup; exec /usr/sbin/init'
