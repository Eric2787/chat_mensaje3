"""Frontera arquitectonica: HISTORY_SERVICE_P1 nunca accede directamente a Oracle.

Todas las lecturas historicas se ejecutan mediante DATABASE_SERVICE_P1 por HTTPX mTLS.
"""
