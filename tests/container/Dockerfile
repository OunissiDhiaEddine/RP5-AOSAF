# The audio packages of an Armada image, on the Fedora release Armada builds on.
FROM quay.io/fedora/fedora:45
RUN dnf5 -y install --setopt=install_weak_deps=False alsa-lib alsa-ucm pipewire \
    pipewire-alsa pipewire-pulseaudio pipewire-utils wireplumber systemd systemd-pam \
    dbus-broker procps-ng python3 python3-numpy
RUN useradd -m armada \
    && mkdir -p /etc/pipewire/pipewire.conf.d /var/lib/systemd/linger \
    && touch /var/lib/systemd/linger/armada \
    && systemctl --global enable pipewire.socket pipewire.service wireplumber.service \
    && systemctl mask rtkit-daemon \
    && systemctl set-default multi-user.target
COPY sinks.conf /etc/pipewire/pipewire.conf.d/
COPY boot.sh /boot.sh
CMD ["/boot.sh"]
