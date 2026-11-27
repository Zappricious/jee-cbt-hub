#!/usr/bin/env bash
set -euo pipefail

echo "Installing Python dependencies..."
pip install --upgrade pip
pip install -r requirements.txt

echo "Building React frontend..."
cd frontend
npm ci
npm run build
cd ..

echo "Build complete."
