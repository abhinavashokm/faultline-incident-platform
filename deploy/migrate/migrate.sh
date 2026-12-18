#!/bin/bash
set -e

echo "Running control-plane migrations..."
cd /app/control-plane && PYTHONPATH=. alembic upgrade head

echo "Running processing migrations..."
cd /app/processing && PYTHONPATH=. alembic upgrade head

echo "Running alerting migrations..."
cd /app/alerting && PYTHONPATH=. alembic upgrade head

echo "Running incident migrations..."
cd /app/incident && PYTHONPATH=. alembic upgrade head

echo "Running investigation migrations..."
cd /app/investigation && PYTHONPATH=. alembic upgrade head

echo "All migrations complete."
