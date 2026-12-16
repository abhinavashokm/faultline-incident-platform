#!/bin/bash
set -e

echo "Running control-plane migrations..."
cd /app/control-plane && alembic upgrade head

echo "Running processing migrations..."
cd /app/processing && alembic upgrade head

echo "Running alerting migrations..."
cd /app/alerting && alembic upgrade head

echo "Running incident migrations..."
cd /app/incident && alembic upgrade head

echo "Running investigation migrations..."
cd /app/investigation && alembic upgrade head

echo "All migrations complete."
