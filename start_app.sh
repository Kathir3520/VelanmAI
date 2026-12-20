#!/bin/zsh
# Starts VelanmAI: stops any old copy, checks Ollama (Gemma), starts the backend and the frontend.
# Run:  zsh ~/farm-assistant/start_app.sh
cd ~/farm-assistant || exit 1

echo "Stopping any old copy..."
lsof -ti :8000 | xargs kill 2>/dev/null
lsof -ti :5173 | xargs kill 2>/dev/null
sleep 2

if ! curl -s -o /dev/null localhost:11434/api/tags; then
  echo "Starting Ollama (Gemma)..."
  nohup ollama serve > /tmp/ollama.log 2>&1 < /dev/null &
  sleep 5
fi

echo "Starting backend..."
nohup .venv/bin/uvicorn backend.app.main:app --host 0.0.0.0 --port 8000 --reload --reload-dir backend > /tmp/farm_backend.log 2>&1 < /dev/null &

echo "Starting frontend..."
cd frontend
nohup npm run dev -- --host > /tmp/farm_frontend.log 2>&1 < /dev/null &
cd ..

echo "Waiting for the app to load (up to 2 minutes)..."
for i in {1..60}; do
  if curl -s -o /dev/null localhost:8000/docs && curl -s -o /dev/null localhost:5173; then
    IP=$(ipconfig getifaddr en0)
    echo ""
    echo "VelanmAI is running."
    echo "  On this Mac:   http://localhost:5173"
    echo "  On your phone: http://$IP:5173   (same Wi-Fi)"
    echo "  To stop:       lsof -ti :8000 | xargs kill; lsof -ti :5173 | xargs kill"
    exit 0
  fi
  sleep 2
done
echo "Something did not start. Look at /tmp/farm_backend.log and /tmp/farm_frontend.log"
