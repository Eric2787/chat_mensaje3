# Respaldo y Restauración — `chat_distribuido_p1`

Este documento cubre la estrategia de respaldo (*backup*) y recuperación ante desastres (*restore*) para **Oracle Database 19c**, **claves criptográficas**, **archivos `.env`** y **certificados PKI**.

> **Advertencia crítica:** Respaldar Oracle Database 19c **sin** respaldar de forma cifrada las claves de `ENCRYPTION_SERVICE_P1` vuelve ilegibles los mensajes históricos en `CHAT_MESSAGES`. Ambos respaldos deben mantenerse sincronizados y almacenados en bóvedas separadas.

---

## 1. Qué se Debe Respaldar

| Activo | Ubicación | Frecuencia | Método |
|---|---|---|---|
| Base de datos Oracle 19c (PDB) | `vm-oracle-p1` (`192.168.10.20`) | Diario incremental + Semanal completo | Oracle RMAN + exportación lógica `expdp` (Data Pump) |
| Claves maestras AES/HKDF, JWT RS256, HMAC Auditoría | `/etc/chat_distribuido_p1/*.env` y `*.pem` | En cada creación o rotación | Archivo `tar` cifrado con GPG/AES-256 fuera de línea |
| CA Interna y certificados | Nodo PKI (`~/chat-pki/ca/`) | En cada emisión/renovación | Bóveda cifrada offline |
| Configuración de VMs (`systemd`, firewall, Prometheus/Grafana) | `/etc/systemd/system/chat-*`, `/etc/prometheus/`, `/etc/grafana/` | Semanal / tras cambio | Respaldo de configuración o snapshot de VM |

---

## 2. Respaldo de Oracle Database 19c

### 2.1 Respaldo Físico en Caliente con RMAN (Recomendado para Producción)
En `vm-oracle-p1` como usuario `oracle`:

```bash
rman target / <<'EOF'
CONFIGURE RETENTION POLICY TO RECOVERY WINDOW OF 14 DAYS;
CONFIGURE CONTROLFILE AUTOBACKUP ON;
BACKUP AS COMPRESSED BACKUPSET PLUGGABLE DATABASE ORCLPDB1
  PLUS ARCHIVELOG DELETE INPUT;
CROSSCHECK BACKUP;
DELETE NOPROMPT OBSOLETE;
EOF
```

### 2.2 Exportación Lógica con Data Pump (`expdp`)
Útil para migración de PDB o respaldos lógicos portables (cifrando el dump resultante antes de moverlo fuera del servidor):

```bash
expdp system@ORCLPDB1 \
  DIRECTORY=DATA_PUMP_DIR \
  DUMPFILE=chat_distribuido_p1_%U.dmp \
  LOGFILE=chat_distribuido_p1_exp.log \
  SCHEMAS=CHAT_APP \
  PARALLEL=2 \
  COMPRESSION=ALL

# Cifrar el dump fuera de la VM antes de transferirlo al almacenamiento de respaldos
gpg --symmetric --cipher-algo AES256 /opt/oracle/admin/ORCLPDB1/dpdump/chat_distribuido_p1_01.dmp
```

---

## 3. Respaldo Cifrado de Secretos, Claves y `.env`

Nunca copiar archivos `.env` o `.key` en texto plano a repositorios ni carpetas compartidas sin cifrar:

```bash
# En cada VM o desde bastión autorizado:
umask 077
tar -czf - /etc/chat_distribuido_p1 | \
  gpg --symmetric --cipher-algo AES256 -o /root/backups/chat-secrets-$(hostname)-$(date -u +%Y%m%dT%H%M%SZ).tar.gz.gpg
```

Almacenar la frase de paso del respaldo GPG en un gestor de secretos corporativo separado del almacenamiento de backups de Oracle.

---

## 4. Procedimiento de Restauración (Disaster Recovery)

### 4.1 Restauración de Oracle Database 19c (RMAN)
```bash
rman target / <<'EOF'
ALTER PLUGGABLE DATABASE ORCLPDB1 CLOSE IMMEDIATE;
RESTORE PLUGGABLE DATABASE ORCLPDB1;
RECOVER PLUGGABLE DATABASE ORCLPDB1;
ALTER PLUGGABLE DATABASE ORCLPDB1 OPEN;
EOF
```

### 4.2 Restauración de Secretos y Claves en una VM Reconstruida
1. Desplegar el SO base y Python 3.14 según [docs/DEPLOYMENT_LINUX.md](docs/DEPLOYMENT_LINUX.md).
2. Descifrar el respaldo correspondiente:
   ```bash
   gpg -d chat-secrets-vm-encryption-p1-20261206.tar.gz.gpg | sudo tar -xzf - -C /
   ```
3. Reaplicar permisos estrictos (`0600`/`0640`) sobre `/etc/chat_distribuido_p1/`.
4. Levantar los servicios siguiendo el orden estricto de [docs/SERVICE_MANAGEMENT.md](docs/SERVICE_MANAGEMENT.md).

---

## 5. Validación Post-Restauración (Obligatoria)

1. Ejecutar `database/verification/verify_schema.sql` y `verify_constraints.sql`.
2. Verificar `/health/ready` en `DATABASE_SERVICE_P1` y `ENCRYPTION_SERVICE_P1`.
3. Ejecutar verificación de cadena de auditoría (`/internal/v1/audit/verify-chain`).
4. Consultar una conversación histórica conocida desde `HISTORY_SERVICE_P1` para confirmar que las claves restauradas descifran correctamente los registros previos.
