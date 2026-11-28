"""Gunicorn configuration for Madrid Vertical."""
import multiprocessing
import os

# Workers: usar workers síncronos (DuckDB es CPU-bound y lo que hacemos es serving)
workers = int(os.environ.get("GUNICORN_WORKERS", (multiprocessing.cpu_count() * 2) + 1))
worker_class = "sync"
worker_connections = 1000
timeout = 60
keepalive = 5

# Red
bind = os.environ.get("GUNICORN_BIND", "0.0.0.0:5080")

# Logs
accesslog = "-"
errorlog = "-"
loglevel = os.environ.get("GUNICORN_LOGLEVEL", "info")
access_log_format = '%(h)s %(l)s %(u)s %(t)s "%(r)s" %(s)s %(b)s "%(f)s" "%(a)s" %(L)ss'

# Procesos
proc_name = "madrid-vertical"
preload_app = True  # Arranca app antes de fork para ahorrar memoria en workers

# Límites razonables
max_requests = 1000
max_requests_jitter = 50
