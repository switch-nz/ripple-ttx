// RIPPLE TTX platform — VirtualBox OVA build
// Usage (from this folder):  packer init . && packer build .
// Override defaults in ripple.auto.pkrvars.hcl (see ripple.pkrvars.hcl.example).

packer {
  required_plugins {
    virtualbox = {
      version = "1.1.6"
      source  = "github.com/hashicorp/virtualbox"
    }
  }
}

// ---------------------------------------------------------------- variables

variable "vm_name" {
  type    = string
  default = "ripple-ttx"
}

// Ubuntu Server LTS — the same base as the ISO and Pi images.
// When a newer point release ships, change this and images/defaults.env (older point
// releases are eventually removed from releases.ubuntu.com).
variable "iso_url" {
  type    = string
  default = "https://releases.ubuntu.com/26.04.1/ubuntu-26.04.1-live-server-amd64.iso"
}

variable "iso_checksum" {
  type    = string
  default = "" // empty: UBUNTU_AMD64_ISO_SHA256 in images/defaults.env
}

variable "cpus" {
  type    = number
  default = 2
}

// The Ubuntu live installer wants ~4 GB; the finished VM runs fine on 2 GB.
variable "memory" {
  type    = number
  default = 4096
}

variable "disk_size" {
  type    = number
  default = 20480 // MB
}

variable "headless" {
  type    = bool
  default = true
}

variable "ssh_username" {
  type    = string
  default = "ripple"
}

variable "ssh_password" {
  type      = string
  default   = "ripple"
  sensitive = true
}

// SHA-512 crypt of ssh_password, used by the Ubuntu autoinstall.
// Change both together:  openssl passwd -6 'your-password'
variable "ssh_password_hash" {
  type      = string
  default   = "$6$ripplebuild$k4ZpRht3W1xPAorLrkXUKx/WPWy4i.OQ6TNFVKaOTDv2PQMSvvBvoij5l/pmiNeXlvmnpveoZaySwdYkpUnYb."
  sensitive = true
}

variable "ripple_domain" {
  type    = string
  default = "ripple.rpl"
}

variable "ripple_tld" {
  type    = string
  default = "rpl"
}

variable "mail_domain" {
  type    = string
  default = "ripple.rpl"
}

variable "wp_admin_user" {
  type    = string
  default = "facilitator"
}

variable "wp_admin_password" {
  type      = string
  default   = "" // empty: generated during the build
  sensitive = true
}

variable "wp_admin_email" {
  type    = string
  default = "facilitator@ripple.rpl"
}

variable "ripple_version" {
  type    = string
  default = "dev"
}

// ---------------------------------------------------------------- source

source "virtualbox-iso" "ripple" {
  vm_name       = var.vm_name
  guest_os_type = "Ubuntu_64"
  iso_url       = var.iso_url
  iso_checksum  = var.iso_checksum != "" ? var.iso_checksum : "sha256:${local.defaults["UBUNTU_AMD64_ISO_SHA256"]}"

  cpus                 = var.cpus
  memory               = var.memory
  disk_size            = var.disk_size
  hard_drive_interface = "sata"
  headless             = var.headless

  // Ubuntu autoinstall served over Packer's HTTP server (cloud-init NoCloud)
  http_content = {
    "/user-data" = templatefile("${path.root}/http/user-data.pkrtpl", {
      username      = var.ssh_username
      password_hash = var.ssh_password_hash
    })
    "/meta-data" = ""
  }

  // GRUB console: boot the installer kernel with autoinstall pointed at us
  boot_wait = "5s"
  boot_command = [
    "c<wait3>",
    "linux /casper/vmlinuz autoinstall 'ds=nocloud;s=http://{{ .HTTPIP }}:{{ .HTTPPort }}/' ---<enter><wait3>",
    "initrd /casper/initrd<enter><wait3>",
    "boot<enter>"
  ]

  ssh_username = var.ssh_username
  ssh_password = var.ssh_password
  ssh_timeout  = "60m"
  // The live installer runs its own sshd (different user) until it reboots
  // into the installed system; keep retrying through that.
  ssh_handshake_attempts = 300

  shutdown_command = "echo '${var.ssh_password}' | sudo -S shutdown -P now"

  // Offline target: no Guest Additions (avoids pulling a compiler toolchain).
  guest_additions_mode = "disable"

  vboxmanage = [
    ["modifyvm", "{{ .Name }}", "--graphicscontroller", "vmsvga"],
    ["modifyvm", "{{ .Name }}", "--vram", "16"],
  ]

  format           = "ova"
  output_directory = "output-${var.vm_name}"
}

// ---------------------------------------------------------------- build

locals {
  prov      = "${path.root}/../provision"
  sudo_exec = "echo '${var.ssh_password}' | {{ .Vars }} sudo -S -E bash '{{ .Path }}'"

  // One source of truth for versions and settings: images/defaults.env.
  // (Values there must not contain '#'.)
  defaults = {
    for kv in regexall("(?m)^([A-Z][A-Z0-9_]*)=([^#\n]*)", file("${path.root}/../images/defaults.env")) :
    kv[0] => trimspace(kv[1])
  }
  // Settings that only matter to the image builder are not passed in
  build_only = ["RIPPLE_USER", "RIPPLE_PASSWORD", "UBUNTU_VERSION", "UBUNTU_CODENAME",
                "UBUNTU_AMD64_BASE", "UBUNTU_PORTS_BASE", "UBUNTU_AMD64_ISO_SHA256", "UBUNTU_ARM64_ISO_SHA256",
                "UBUNTU_PI_IMAGE_SHA256", "BUILDER_IMAGE", "BINFMT_IMAGE"]

  // Packer variables (passwords, names) override defaults.env — later entries win
  env = concat(
    [for k, v in local.defaults : "${k}=${v}" if !contains(local.build_only, k)],
    [
      "RIPPLE_TLD=${var.ripple_tld}",
      "RIPPLE_DOMAIN=${var.ripple_domain}",
      "MAIL_DOMAIN=${var.mail_domain}",
      "WP_ADMIN_USER=${var.wp_admin_user}",
      "WP_ADMIN_PASSWORD=${var.wp_admin_password}",
      "WP_ADMIN_EMAIL=${var.wp_admin_email}",
      "RIPPLE_VERSION=${var.ripple_version}",
      "DEBIAN_FRONTEND=noninteractive",
    ]
  )
}

build {
  sources = ["source.virtualbox-iso.ripple"]

  provisioner "shell" {
    inline = ["mkdir -p /tmp/ripple-config /tmp/ripple-files"]
  }

  provisioner "file" {
    source      = "${local.prov}/config/"
    destination = "/tmp/ripple-config"
  }

  provisioner "file" {
    source      = "${local.prov}/files/"
    destination = "/tmp/ripple-files"
  }

  provisioner "shell" {
    execute_command  = local.sudo_exec
    environment_vars = local.env
    expect_disconnect = false
    // Every numbered step in provision/scripts, in order (same as the images)
    scripts = [for f in sort(fileset("${local.prov}/scripts", "[0-9][0-9]-*.sh")) : "${local.prov}/scripts/${f}"]
  }

  post-processor "checksum" {
    checksum_types = ["sha256"]
    output         = "output-${var.vm_name}/${var.vm_name}.{{ .ChecksumType }}"
  }
}
