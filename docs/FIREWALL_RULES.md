# Reglas de Firewall — `chat_distribuido_p1`

Todas las máquinas virtuales deben operar con política por defecto **DENY** para tráfico entrante, habilitando únicamente los pares `(IP origen, puerto destino)` autorizados en [docs/NETWORK_TOPOLOGY.md](docs/NETWORK_TOPOLOGY.md).

---

## 1. `firewalld` (Rocky Linux / Fedora / Oracle Linux)

### Ejemplo en `vm-database-p1` (`192.168.10.17:8007`)
Solo acepta mTLS en `8007/tcp` desde los 6 servicios autorizados y monitoreo/Prometheus, más SSH desde el bastión `192.168.10.5`:

```bash
sudo systemctl enable --now firewalld
sudo firewall-cmd --set-default-zone=drop

sudo firewall-cmd --permanent --new-zone=chat-db-zone
sudo firewall-cmd --permanent --zone=chat-db-zone --set-target=DROP

# SSH solo desde bastion administrativo
sudo firewall-cmd --permanent --zone=chat-db-zone --add-rich-rule='rule family="ipv4" source address="192.168.10.5/32" port protocol="tcp" port="22" accept'

# Puerto 8007 solo desde microservicios autorizados, monitoring y prometheus
for SRC_IP in 192.168.10.12 192.168.10.13 192.168.10.14 192.168.10.15 192.168.10.16 192.168.10.18 192.168.10.18 192.168.10.18; do
  sudo firewall-cmd --permanent --zone=chat-db-zone --add-rich-rule="rule family=\"ipv4\" source address=\"${SRC_IP}/32\" port protocol=\"tcp\" port=\"8007\" accept"
done

# Asignar interfaz principal (ejemplo eth0 / ens192)
sudo firewall-cmd --permanent --zone=chat-db-zone --change-interface=eth0
sudo firewall-cmd --reload
sudo firewall-cmd --zone=chat-db-zone --list-all
```

### Ejemplo en `vm-oracle-p1` (`192.168.10.20:1521`)
Únicamente `192.168.10.17` (`DATABASE_SERVICE_P1`) puede alcanzar `1521/tcp`:

```bash
sudo firewall-cmd --permanent --zone=drop --add-rich-rule='rule family="ipv4" source address="192.168.10.5/32" port protocol="tcp" port="22" accept'
sudo firewall-cmd --permanent --zone=drop --add-rich-rule='rule family="ipv4" source address="192.168.10.17/32" port protocol="tcp" port="1521" accept'
sudo firewall-cmd --reload
```

### Ejemplo en `vm-gateway-p1` (`192.168.10.10:8000`)
```bash
sudo firewall-cmd --permanent --zone=drop --add-rich-rule='rule family="ipv4" source address="192.168.10.5/32" port protocol="tcp" port="22" accept'
sudo firewall-cmd --permanent --zone=drop --add-rich-rule='rule family="ipv4" source address="192.168.10.48/28" port protocol="tcp" port="8443" accept'
sudo firewall-cmd --permanent --zone=drop --add-rich-rule='rule family="ipv4" source address="192.168.10.14/32" port protocol="tcp" port="8443" accept'
sudo firewall-cmd --permanent --zone=drop --add-rich-rule='rule family="ipv4" source address="192.168.10.18/32" port protocol="tcp" port="8443" accept'
sudo firewall-cmd --permanent --zone=drop --add-rich-rule='rule family="ipv4" source address="192.168.10.18/32" port protocol="tcp" port="8443" accept'
sudo firewall-cmd --reload
```

---

## 2. `ufw` (Ubuntu / Debian / Linux Mint / Kali Linux)

### Ejemplo en `vm-encryption-p1` (`192.168.10.16:8006`)
```bash
sudo ufw default deny incoming
sudo ufw default allow outgoing

# SSH restringido al bastion
sudo ufw allow from 192.168.10.5 to any port 22 proto tcp

# Puerto 8006 solo desde MESSAGE, HISTORY, MONITORING y PROMETHEUS
sudo ufw allow from 192.168.10.14 to any port 8006 proto tcp
sudo ufw allow from 192.168.10.15 to any port 8006 proto tcp
sudo ufw allow from 192.168.10.18 to any port 8006 proto tcp
sudo ufw allow from 192.168.10.18 to any port 8006 proto tcp

sudo ufw --force enable
sudo ufw status numbered
```

### Ejemplo en `vm-auth-p1` (`192.168.10.11:8001`)
```bash
sudo ufw default deny incoming
sudo ufw default allow outgoing
sudo ufw allow from 192.168.10.5 to any port 22 proto tcp
sudo ufw allow from 192.168.10.11 to any port 8001 proto tcp
sudo ufw allow from 192.168.10.18 to any port 8001 proto tcp
sudo ufw allow from 192.168.10.18 to any port 8001 proto tcp
sudo ufw --force enable
```

---

## 3. `nftables` (Arch Linux / CachyOS / Debian moderno)

Crear `/etc/nftables.conf` (ejemplo para `vm-audit-p1` en `192.168.10.15:8005`):

```nft
#!/usr/sbin/nft -f
flush ruleset

table inet chat_filter {
    set audit_clients {
        type ipv4_addr
        elements = {
            192.168.10.11,
            192.168.10.12,
            192.168.10.13,
            192.168.10.14,
            192.168.10.15,
            192.168.10.18,
            192.168.10.18,
            192.168.10.18
        }
    }

    chain input {
        type filter hook input priority 0; policy drop;

        iif "lo" accept
        ct state established,related accept
        ct state invalid drop

        ip saddr 192.168.10.5 tcp dport 22 accept
        ip saddr @audit_clients tcp dport 8005 accept

        icmp type echo-request limit rate 5/second accept
        log prefix "nftables-drop-audit: " flags all counter drop
    }

    chain forward {
        type filter hook forward priority 0; policy drop;
    }

    chain output {
        type filter hook output priority 0; policy accept;
    }
}
```

Aplicar y persistir:
```bash
sudo systemctl enable --now nftables
sudo nft -f /etc/nftables.conf
sudo nft list ruleset
```

---

## 4. Windows Defender Firewall (Windows 11)

Para estaciones `GUI_CLIENT_P1` o nodos Windows ejecutando servicios en laboratorio/despliegue Windows:

### En estación `GUI_CLIENT_P1` (permitir salida TLS a `192.168.10.10:8000` y bloquear conexiones entrantes no solicitadas)
Ejecutar en PowerShell como Administrador:

```powershell
# Asegurar perfil privado/dominio con bloqueo entrante por defecto
Set-NetFirewallProfile -Profile Domain,Private,Public -DefaultInboundAction Block -DefaultOutboundAction Allow

# Regla explícita de salida autorizada hacia GATEWAY_SERVICE_P1
New-NetFirewallRule `
  -DisplayName "ChatDistribuidoP1 - Outbound Gateway TLS" `
  -Direction Outbound `
  -Protocol TCP `
  -RemoteAddress 192.168.10.11 `
  -RemotePort 8443 `
  -Action Allow `
  -Profile Domain,Private
```

### En un nodo Windows ejecutando un servicio interno (ejemplo `8001` en pruebas Windows)
```powershell
New-NetFirewallRule `
  -DisplayName "ChatDistribuidoP1 - Inbound Auth mTLS" `
  -Direction Inbound `
  -Protocol TCP `
  -LocalPort 8001 `
  -RemoteAddress 192.168.10.11,192.168.10.18,192.168.10.18 `
  -Action Allow `
  -Profile Domain,Private
```

---

## 5. Verificación de Aislamiento

Desde `vm-gateway-p1` verificar que **no** puede conectarse ni a `DATABASE_SERVICE_P1` ni a `Oracle 19c`:
```bash
nc -zv -w 3 192.168.10.17 8007   # Debe fallar (timeout / refused)
nc -zv -w 3 192.168.10.20 1521   # Debe fallar (timeout / refused)
```
