"""Frontera arquitectonica: MESSAGE_SERVICE_P1 nunca accede directamente a Oracle.

Toda lectura y escritura sobre Oracle Database 19c se delega obligatoriamente
a DATABASE_SERVICE_P1 a traves de HTTPX con TLS/mTLS y X-Service-Token.
"""
