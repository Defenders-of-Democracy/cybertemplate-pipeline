#!/usr/bin/env bash
#
# CyberTemplate VPS Bootstrap Script
# 
# Provisions a fresh VPS with all dependencies:
# - Creates cybertemplate user and directories
# - Installs IPFS (Kubo)
# - Installs and configures Caddy
# - Sets up systemd services
# - Configures firewall
#
# Usage: 
#   curl -fsSL https://raw.githubusercontent.com/yourorg/cybertemplate/main/scripts/bootstrap_vps.sh | sudo bash
#   OR
#   sudo bash bootstrap_vps.sh

set -euo pipefail

# Configuration
DEPLOY_USER="cybertemplate"
DEPLOY_GROUP="cybertemplate"
DEPLOY_ROOT="/srv/cybertemplate"
ADMIN_EMAIL="${ADMIN_EMAIL:-admin@example.com}"
DOMAIN="${DOMAIN:-investigation.example.com}"

# Color output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

log_info() {
  echo -e "${GREEN}[INFO]${NC} $1"
}

log_warn() {
  echo -e "${YELLOW}[WARN]${NC} $1"
}

log_error() {
  echo -e "${RED}[ERROR]${NC} $1"
}

check_root() {
  if [[ $EUID -ne 0 ]]; then
    log_error "This script must be run as root"
    exit 1
  fi
}

detect_os() {
  if [[ -f /etc/os-release ]]; then
    . /etc/os-release
    OS=$ID
    VER=$VERSION_ID
    log_info "Detected OS: $OS $VER"
  else
    log_error "Cannot detect OS. /etc/os-release not found."
    exit 1
  fi
}

install_dependencies() {
  log_info "Installing system dependencies..."
  
  case "$OS" in
    ubuntu|debian)
      apt-get update
      apt-get install -y \
        curl \
        wget \
        git \
        python3 \
        python3-pip \
        python3-venv \
        build-essential \
        ufw \
        fail2ban \
        certbot \
        jq \
        tar \
        gzip \
        rsync
      ;;
    centos|rhel|rocky|alma)
      yum install -y epel-release
      yum install -y \
        curl \
        wget \
        git \
        python3 \
        python3-pip \
        gcc \
        make \
        firewalld \
        fail2ban \
        certbot \
        jq \
        tar \
        gzip \
        rsync
      ;;
    *)
      log_error "Unsupported OS: $OS"
      exit 1
      ;;
  esac
  
  log_info "System dependencies installed"
}

create_user() {
  log_info "Creating $DEPLOY_USER user and group..."
  
  if ! getent group "$DEPLOY_GROUP" > /dev/null 2>&1; then
    groupadd "$DEPLOY_GROUP"
    log_info "Created group: $DEPLOY_GROUP"
  fi
  
  if ! id "$DEPLOY_USER" > /dev/null 2>&1; then
    useradd -r -m -d "/home/$DEPLOY_USER" -g "$DEPLOY_GROUP" -s /bin/bash "$DEPLOY_USER"
    log_info "Created user: $DEPLOY_USER"
  else
    log_warn "User $DEPLOY_USER already exists"
  fi
}

create_directories() {
  log_info "Creating deployment directories..."
  
  mkdir -p "$DEPLOY_ROOT"/{releases,published,ipfs-state,logs}
  mkdir -p /etc/cybertemplate
  mkdir -p /var/log/caddy
  
  chown -R "$DEPLOY_USER:$DEPLOY_GROUP" "$DEPLOY_ROOT"
  chown -R "$DEPLOY_USER:$DEPLOY_GROUP" /var/log/caddy
  
  log_info "Directory structure created at $DEPLOY_ROOT"
}

install_ipfs() {
  log_info "Installing IPFS (Kubo)..."
  
  IPFS_VERSION="v0.28.0"
  ARCH=$(uname -m)
  
  case "$ARCH" in
    x86_64)
      IPFS_ARCH="amd64"
      ;;
    aarch64|arm64)
      IPFS_ARCH="arm64"
      ;;
    *)
      log_error "Unsupported architecture: $ARCH"
      exit 1
      ;;
  esac
  
  IPFS_URL="https://dist.ipfs.tech/kubo/${IPFS_VERSION}/kubo_${IPFS_VERSION}_linux-${IPFS_ARCH}.tar.gz"
  
  cd /tmp
  wget -q "$IPFS_URL" -O ipfs.tar.gz
  tar -xzf ipfs.tar.gz
  cd kubo
  bash install.sh
  cd ..
  rm -rf kubo ipfs.tar.gz
  
  # Initialize IPFS for cybertemplate user
  su - "$DEPLOY_USER" -c "ipfs init --profile=server" || log_warn "IPFS already initialized"
  
  # Create IPFS systemd service
  cat > /etc/systemd/system/ipfs.service <<EOF
[Unit]
Description=IPFS Daemon
After=network-online.target
Wants=network-online.target

[Service]
Type=notify
User=$DEPLOY_USER
Group=$DEPLOY_GROUP
Environment="IPFS_PATH=/home/$DEPLOY_USER/.ipfs"
ExecStart=/usr/local/bin/ipfs daemon --migrate=true --enable-gc
Restart=on-failure
RestartSec=10s
KillSignal=SIGINT
TimeoutStopSec=300

[Install]
WantedBy=multi-user.target
EOF

  systemctl daemon-reload
  systemctl enable ipfs.service
  systemctl start ipfs.service
  
  log_info "IPFS installed and running"
}

install_caddy() {
  log_info "Installing Caddy web server..."
  
  case "$OS" in
    ubuntu|debian)
      # Install Caddy from official repo
      apt-get install -y debian-keyring debian-archive-keyring apt-transport-https
      curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' | gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
      curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' | tee /etc/apt/sources.list.d/caddy-stable.list
      apt-get update
      apt-get install -y caddy
      ;;
    centos|rhel|rocky|alma)
      yum install -y yum-plugin-copr
      yum copr enable @caddy/caddy -y
      yum install -y caddy
      ;;
    *)
      log_error "Cannot install Caddy for OS: $OS"
      exit 1
      ;;
  esac
  
  systemctl enable caddy
  
  log_info "Caddy installed"
}

configure_firewall() {
  log_info "Configuring firewall..."
  
  case "$OS" in
    ubuntu|debian)
      ufw --force enable
      ufw allow 22/tcp    # SSH
      ufw allow 80/tcp    # HTTP
      ufw allow 443/tcp   # HTTPS
      ufw reload
      log_info "UFW firewall configured"
      ;;
    centos|rhel|rocky|alma)
      systemctl start firewalld
      systemctl enable firewalld
      firewall-cmd --permanent --add-service=ssh
      firewall-cmd --permanent --add-service=http
      firewall-cmd --permanent --add-service=https
      firewall-cmd --reload
      log_info "Firewalld configured"
      ;;
  esac
}

install_systemd_services() {
  log_info "Installing systemd services..."
  
  # Web service
  cat > /etc/systemd/system/cybertemplate-web.service <<EOF
[Unit]
Description=CyberTemplate Clearweb Server
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=$DEPLOY_USER
Group=$DEPLOY_GROUP
WorkingDirectory=$DEPLOY_ROOT/current
EnvironmentFile=/etc/cybertemplate/cybertemplate.env
ExecStart=/usr/bin/python3 $DEPLOY_ROOT/current/server.py
Restart=always
RestartSec=3
StandardOutput=append:$DEPLOY_ROOT/logs/web.log
StandardError=append:$DEPLOY_ROOT/logs/web-error.log

[Install]
WantedBy=multi-user.target
EOF

  # API service
  cat > /etc/systemd/system/cybertemplate-api.service <<EOF
[Unit]
Description=CyberTemplate API Server
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=$DEPLOY_USER
Group=$DEPLOY_GROUP
WorkingDirectory=$DEPLOY_ROOT/current
EnvironmentFile=/etc/cybertemplate/cybertemplate.env
ExecStart=/usr/bin/python3 $DEPLOY_ROOT/current/scripts/api_server.py
Restart=always
RestartSec=3
StandardOutput=append:$DEPLOY_ROOT/logs/api.log
StandardError=append:$DEPLOY_ROOT/logs/api-error.log

[Install]
WantedBy=multi-user.target
EOF

  # IPFS mirror service
  cat > /etc/systemd/system/cybertemplate-ipfs-mirror.service <<EOF
[Unit]
Description=CyberTemplate IPFS Mirror Sync
After=network-online.target ipfs.service
Wants=network-online.target

[Service]
Type=oneshot
User=$DEPLOY_USER
Group=$DEPLOY_GROUP
EnvironmentFile=/etc/cybertemplate/cybertemplate.env
ExecStart=/usr/bin/bash $DEPLOY_ROOT/current/scripts/ipfs_mirror.sh
StandardOutput=append:$DEPLOY_ROOT/logs/ipfs-mirror.log
StandardError=append:$DEPLOY_ROOT/logs/ipfs-mirror-error.log
EOF

  # IPFS mirror timer
  cat > /etc/systemd/system/cybertemplate-ipfs-mirror.timer <<EOF
[Unit]
Description=Run CyberTemplate IPFS Mirror every 5 minutes

[Timer]
OnBootSec=2min
OnUnitActiveSec=5min
Unit=cybertemplate-ipfs-mirror.service
Persistent=true

[Install]
WantedBy=timers.target
EOF

  systemctl daemon-reload
  
  log_info "Systemd services installed (not started yet - awaiting first deployment)"
}

configure_caddy() {
  log_info "Configuring Caddy reverse proxy..."
  
  cat > /etc/caddy/Caddyfile <<EOF
{
  email $ADMIN_EMAIL
}

$DOMAIN {
  encode zstd gzip

  @api path /api*
  reverse_proxy @api 127.0.0.1:8765

  reverse_proxy 127.0.0.1:5000

  header {
    Strict-Transport-Security "max-age=31536000; includeSubDomains; preload"
    X-Content-Type-Options "nosniff"
    X-Frame-Options "DENY"
    Referrer-Policy "strict-origin-when-cross-origin"
  }

  log {
    output file /var/log/caddy/cybertemplate-access.log
    format console
  }
}
EOF

  chown root:root /etc/caddy/Caddyfile
  chmod 644 /etc/caddy/Caddyfile
  
  # Test config but don't start yet
  caddy validate --config /etc/caddy/Caddyfile
  
  log_info "Caddy configured (not started - awaiting first deployment)"
}

create_env_template() {
  log_info "Creating environment template..."
  
  cat > /etc/cybertemplate/cybertemplate.env.example <<EOF
# App ports
PORT=5000
API_PORT=8765

# Auth controls for server.py
GITHUB_CLIENT_ID=
GITHUB_CLIENT_SECRET=
SESSION_SECRET=$(openssl rand -hex 32)
SITE_LOCKED=false
PREVIEW_TOKEN=$(openssl rand -hex 16)
ADMIN_GITHUB_LOGINS=
PREVIEW_GITHUB_LOGINS=

# Publish and mirror locations
SOURCE_DIR=$DEPLOY_ROOT/current
DEPLOY_ROOT=$DEPLOY_ROOT
CURRENT_LINK=$DEPLOY_ROOT/current
STATE_DIR=$DEPLOY_ROOT/ipfs-state
RELEASES_DIR=$DEPLOY_ROOT/releases
PUBLISH_LOG_DIR=$DEPLOY_ROOT/published

# IPFS configuration
IPFS_GATEWAY=https://ipfs.io/ipfs
PIN_REMOTE_ENDPOINT=
PIN_REMOTE_TOKEN=
UNPIN_PREVIOUS=false
KEEP_RELEASES=10
EOF

  # Create actual env file if it doesn't exist
  if [[ ! -f /etc/cybertemplate/cybertemplate.env ]]; then
    cp /etc/cybertemplate/cybertemplate.env.example /etc/cybertemplate/cybertemplate.env
    log_info "Created /etc/cybertemplate/cybertemplate.env - PLEASE EDIT WITH YOUR VALUES"
  else
    log_warn "Environment file already exists at /etc/cybertemplate/cybertemplate.env"
  fi
  
  chmod 600 /etc/cybertemplate/cybertemplate.env*
  chown $DEPLOY_USER:$DEPLOY_GROUP /etc/cybertemplate/cybertemplate.env*
}

configure_fail2ban() {
  log_info "Configuring fail2ban for SSH protection..."
  
  cat > /etc/fail2ban/jail.local <<EOF
[DEFAULT]
bantime = 1h
findtime = 10m
maxretry = 5

[sshd]
enabled = true
port = ssh
logpath = /var/log/auth.log
backend = systemd
EOF

  systemctl enable fail2ban
  systemctl restart fail2ban
  
  log_info "Fail2ban configured"
}

configure_sudoers() {
  log_info "Configuring sudoers for deployment user..."
  
  cat > /etc/sudoers.d/cybertemplate <<EOF
# Allow cybertemplate user to restart services without password
$DEPLOY_USER ALL=(ALL) NOPASSWD: /bin/systemctl restart cybertemplate-web.service
$DEPLOY_USER ALL=(ALL) NOPASSWD: /bin/systemctl restart cybertemplate-api.service
$DEPLOY_USER ALL=(ALL) NOPASSWD: /bin/systemctl start cybertemplate-ipfs-mirror.service
$DEPLOY_USER ALL=(ALL) NOPASSWD: /bin/systemctl reload caddy
$DEPLOY_USER ALL=(ALL) NOPASSWD: /bin/journalctl -u cybertemplate-*
EOF

  chmod 440 /etc/sudoers.d/cybertemplate
  
  log_info "Sudoers configured"
}

setup_ssh_key() {
  log_info "Setting up SSH access for deployment..."
  
  DEPLOY_HOME="/home/$DEPLOY_USER"
  mkdir -p "$DEPLOY_HOME/.ssh"
  
  if [[ -n "${SSH_PUBLIC_KEY:-}" ]]; then
    echo "$SSH_PUBLIC_KEY" >> "$DEPLOY_HOME/.ssh/authorized_keys"
    log_info "Added provided SSH public key"
  else
    log_warn "No SSH_PUBLIC_KEY environment variable set. You'll need to add your public key manually to:"
    log_warn "  $DEPLOY_HOME/.ssh/authorized_keys"
  fi
  
  chmod 700 "$DEPLOY_HOME/.ssh"
  chmod 600 "$DEPLOY_HOME/.ssh/authorized_keys" 2>/dev/null || true
  chown -R "$DEPLOY_USER:$DEPLOY_GROUP" "$DEPLOY_HOME/.ssh"
}

print_summary() {
  log_info "========================================="
  log_info "VPS Bootstrap Complete!"
  log_info "========================================="
  echo ""
  log_info "Next steps:"
  echo "  1. Edit /etc/cybertemplate/cybertemplate.env with your configuration"
  echo "  2. Add your SSH public key to /home/$DEPLOY_USER/.ssh/authorized_keys"
  echo "  3. Configure GitHub secrets:"
  echo "     - VPS_HOST: Your VPS domain or IP"
  echo "     - VPS_SSH_KEY: Private key for $DEPLOY_USER user"
  echo "  4. Update Caddyfile domain: $DOMAIN"
  echo "  5. Push to main branch to trigger deployment"
  echo ""
  log_info "Services installed (not yet started):"
  echo "  - cybertemplate-web.service"
  echo "  - cybertemplate-api.service"
  echo "  - cybertemplate-ipfs-mirror.service"
  echo "  - cybertemplate-ipfs-mirror.timer"
  echo "  - ipfs.service (running)"
  echo "  - caddy.service"
  echo ""
  log_info "Directories:"
  echo "  - Deploy root: $DEPLOY_ROOT"
  echo "  - Releases: $DEPLOY_ROOT/releases"
  echo "  - Current (symlink): $DEPLOY_ROOT/current"
  echo "  - IPFS state: $DEPLOY_ROOT/ipfs-state"
  echo "  - Logs: $DEPLOY_ROOT/logs"
  echo ""
  log_info "Firewall ports opened: 22 (SSH), 80 (HTTP), 443 (HTTPS)"
  echo ""
}

main() {
  log_info "Starting CyberTemplate VPS bootstrap..."
  
  check_root
  detect_os
  install_dependencies
  create_user
  create_directories
  install_ipfs
  install_caddy
  configure_firewall
  install_systemd_services
  configure_caddy
  create_env_template
  configure_fail2ban
  configure_sudoers
  setup_ssh_key
  
  print_summary
}

main "$@"
