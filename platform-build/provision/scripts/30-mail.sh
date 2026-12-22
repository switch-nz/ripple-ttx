#!/usr/bin/env bash
# Postfix + Dovecot with flat-file virtual users (vmailbox / passwd-file).
# Closed world: mail to any domain not hosted here bounces immediately.
set -euo pipefail
: "${RIPPLE_CONFIG_DIR:=/tmp/ripple-config}"
# shellcheck source=SCRIPTDIR/../config/lib/common.sh
source "$RIPPLE_CONFIG_DIR/lib/common.sh"
if ! ripple_on MAIL; then
  echo "==> [30] Mail: left out"
  # The packages start themselves with Ubuntu's settings, so stop them
  ripple_has MAIL || systemctl disable --now postfix dovecot >/dev/null 2>&1 || true
  exit 0
fi
echo "==> [30] Mail stack"

# vmail owner for all virtual mailboxes
getent group vmail  >/dev/null || groupadd -g 5000 vmail
getent passwd vmail >/dev/null || useradd -u 5000 -g vmail -d /var/mail/vhosts -s /usr/sbin/nologin -M vmail
install -d -o vmail -g vmail -m 0770 /var/mail/vhosts

# ---- Postfix
postconf -e "myhostname = mail.${RIPPLE_TLD}"
postconf -e "myorigin = ${MAIL_DOMAIN}"
postconf -e "mydestination = localhost"
postconf -e "inet_interfaces = all"
postconf -e "mynetworks = 127.0.0.0/8 [::1]/128"
postconf -e "relayhost ="
postconf -e "virtual_mailbox_domains = /etc/postfix/vdomains"
postconf -e "virtual_mailbox_base = /var/mail/vhosts"
# texthash: read straight from the text file, no postmap / Berkeley DB needed
postconf -e "virtual_mailbox_maps = texthash:/etc/postfix/vmailbox"
# Exercise personas (soc@, media@ ...) whose replies go to the white cell. Written by the control panel.
[[ -f /etc/postfix/virtual ]] || install -m 0644 /dev/null /etc/postfix/virtual
postconf -e "virtual_alias_maps = texthash:/etc/postfix/virtual"
postconf -e "virtual_minimum_uid = 5000"
postconf -e "virtual_uid_maps = static:5000"
postconf -e "virtual_gid_maps = static:5000"
postconf -e "virtual_transport = virtual"
postconf -e "virtual_mailbox_limit = 0"
postconf -e "message_size_limit = 52428800"
# Offline exercise network: don't queue external mail for days
postconf -e "default_transport = error:external mail is disabled on the exercise network"
postconf -e "smtputf8_enable = no"
# SASL via Dovecot, for mail clients sending on the submission port (587).
# Port 25 stays open to the LAN without auth (Roundcube and injects use it).
postconf -e "smtpd_sasl_type = dovecot"
postconf -e "smtpd_sasl_path = private/auth"
postconf -M "submission/inet=submission inet n - y - - smtpd"
postconf -P "submission/inet/syslog_name=postfix/submission"
postconf -P "submission/inet/smtpd_tls_security_level=none"
postconf -P "submission/inet/smtpd_sasl_auth_enable=yes"
postconf -P "submission/inet/smtpd_client_restrictions=permit_sasl_authenticated,reject"
postconf -P "submission/inet/smtpd_relay_restrictions=permit_sasl_authenticated,reject"

# ---- Dovecot 2.4
# We own the whole config: the packaged conf.d/ (system users, SSL, etc.) is
# not included. Original kept as dovecot.conf.dist.
[[ -f /etc/dovecot/dovecot.conf.dist ]] || cp /etc/dovecot/dovecot.conf /etc/dovecot/dovecot.conf.dist
cat > /etc/dovecot/dovecot.conf <<'EOF'
# RIPPLE — Dovecot 2.4. Closed exercise network: IMAP + POP3, no TLS.
dovecot_config_version = 2.4.0
dovecot_storage_version = 2.4.0

protocols = imap pop3
listen = *
ssl = no
auth_allow_cleartext = yes
auth_mechanisms = plain login
auth_username_format = %{user | lower}

first_valid_uid = 5000
last_valid_uid = 5000

# Maildir at /var/mail/vhosts/<domain>/<user>/ — same path Postfix delivers to
mail_driver = maildir
mail_home = /var/mail/vhosts/%{user | domain}/%{user | username}
mail_path = ~

# Virtual users from a flat file (managed by ripple-mail-sync)
passdb passwd-file {
  passwd_file_path = /etc/dovecot/users
}
userdb passwd-file {
  passwd_file_path = /etc/dovecot/users
  fields {
    uid:default = vmail
    gid:default = vmail
    home:default = /var/mail/vhosts/%{user | domain}/%{user | username}
  }
}

# Postfix authenticates submission-port clients against these same users
service auth {
  unix_listener /var/spool/postfix/private/auth {
    mode = 0660
    user = postfix
    group = postfix
  }
}

namespace inbox {
  inbox = yes
  separator = /
  mailbox Drafts {
    special_use = \Drafts
    auto = subscribe
  }
  mailbox Sent {
    special_use = \Sent
    auto = subscribe
  }
  mailbox Junk {
    special_use = \Junk
    auto = subscribe
  }
  mailbox Trash {
    special_use = \Trash
    auto = subscribe
  }
}
EOF

touch /etc/dovecot/users
chown root:dovecot /etc/dovecot/users
chmod 0640 /etc/dovecot/users

# The platform's mailboxes. "generate" becomes a password of this server's own.
# Addresses already on this server are kept as they are, with any changes made here.
users=/etc/ripple/mail-users.list
[[ -f "$users" ]] || install -m 0600 /dev/null "$users"
while IFS='|' read -r email pass name || [[ -n "$email" ]]; do
  email="$(trim "$email")"
  if [[ -z "$email" || "$email" == \#* ]]; then continue; fi
  if awk -F'|' -v e="$email" '{gsub(/ /, "", $1)} $1 == e {f=1} END {exit !f}' "$users"; then continue; fi
  pass="$(trim "$pass")"
  if [[ "$pass" == generate ]]; then pass="$(new_password)"; fi
  printf '%s|%s|%s\n' "$email" "$pass" "$name" >> "$users"
done < "$RIPPLE_CONFIG_DIR/mail-users.list"
while IFS='|' read -r email pass _; do
  if [[ -n "$email" && "$email" != \#* ]]; then credential "Mailbox $email" "$pass"; fi
done < "$users"

/usr/local/sbin/ripple-mail-sync

systemctl enable postfix dovecot
systemctl restart postfix dovecot
