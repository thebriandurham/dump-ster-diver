# Network Access Guide

## Accessing from Other Machines on Your Network

Since you're SSH'd into a Linux host and want to access the web interface from your local browser, follow these steps:

### 1. Find Your Host Machine's IP Address

On the host machine (where Docker is running):

```bash
# Find your IP address
hostname -I | awk '{print $1}'

# Or use ip command
ip addr show | grep "inet " | grep -v 127.0.0.1
```

Example output: `192.168.1.100`

### 2. Access the Services

Replace `localhost` with the host machine's IP address:

- **Web UI**: `http://192.168.1.100:4455`
- **API**: `http://192.168.1.100:4456`
- **Neo4j**: `http://192.168.1.100:7474`

The services are already configured to listen on `0.0.0.0`, so they'll accept connections from any network interface.

### 3. Firewall Configuration

If you can't connect, check if the firewall is blocking the ports:

```bash
# On Ubuntu/Debian
sudo ufw status
sudo ufw allow 4455/tcp
sudo ufw allow 4456/tcp
sudo ufw allow 7474/tcp

# On RHEL/CentOS
sudo firewall-cmd --permanent --add-port=4455/tcp
sudo firewall-cmd --permanent --add-port=4456/tcp
sudo firewall-cmd --permanent --add-port=7474/tcp
sudo firewall-cmd --reload
```

## Ollama Connectivity from Docker

### The Issue

Docker containers need to reach Ollama running on the host machine. On Linux, `host.docker.internal` doesn't work by default (it's a Docker Desktop feature for Mac/Windows).

### Current Configuration

The `docker-compose.yml` already includes:

```yaml
extra_hosts:
  - "host.docker.internal:host-gateway"
```

This makes `host.docker.internal` work on Linux by mapping it to the host's gateway IP.

### Verification

To verify Docker can reach Ollama:

```bash
# Check Ollama is listening on all interfaces (not just localhost)
ss -tlnp | grep 11434

# If Ollama is only listening on 127.0.0.1, you need to configure it
# to listen on 0.0.0.0

# Test connectivity from inside the backend container
docker exec kg_backend curl http://host.docker.internal:11434/api/tags
```

### Troubleshooting

If the backend can't reach Ollama:

#### Option 1: Configure Ollama to Listen on All Interfaces

Create/edit Ollama service configuration:

```bash
# Create systemd override
sudo mkdir -p /etc/systemd/system/ollama.service.d
sudo nano /etc/systemd/system/ollama.service.d/override.conf
```

Add:

```ini
[Service]
Environment="OLLAMA_HOST=0.0.0.0:11434"
```

Then restart:

```bash
sudo systemctl daemon-reload
sudo systemctl restart ollama
```

#### Option 2: Use Host Network Mode (Less Secure)

Edit `docker-compose.yml`, backend service:

```yaml
backend:
  # ... other config ...
  network_mode: "host"
  environment:
    - OLLAMA_HOST=http://localhost:11434
```

Note: This removes network isolation but guarantees connectivity.

#### Option 3: Use Docker Bridge Network IP

Find the Docker bridge IP:

```bash
docker network inspect bridge | grep Gateway
```

Then update `.env`:

```bash
OLLAMA_HOST=http://172.17.0.1:11434
```

Restart services:

```bash
docker-compose restart backend
```

### Current Setup Should Work

The current configuration with `host.docker.internal:host-gateway` should work on modern Linux with Docker 20.10+. If you have issues, try the troubleshooting steps above.

## Port Configuration

The system uses these ports (configurable in `docker-compose.yml`):

| Service | Internal Port | External Port | Purpose |
|---------|--------------|---------------|---------|
| Frontend | 80 | 4455 | Web UI |
| Backend | 5000 | 4456 | REST API |
| Neo4j HTTP | 7474 | 7474 | Database UI |
| Neo4j Bolt | 7687 | 7687 | Database Protocol |
| Ollama | 11434 | 11434 | LLM API (host) |

To change ports, edit `docker-compose.yml`:

```yaml
ports:
  - "YOUR_PORT:INTERNAL_PORT"
```

And update `frontend/js/app.js`:

```javascript
const API_BASE_URL = 'http://localhost:YOUR_API_PORT';
```

## Security Notes

- **Production**: Add authentication if exposing to untrusted networks
- **Firewall**: Only open ports you need
- **Private Network**: Best used on private/trusted networks
- **VPN**: Consider VPN access for remote access instead of exposing ports

## Testing

Test that services are accessible:

```bash
# From the host machine
curl http://localhost:4455
curl http://localhost:4456/health

# From your local machine (replace with host IP)
curl http://192.168.1.100:4455
curl http://192.168.1.100:4456/health
```

If you can access from the host but not from your local machine, check firewalls.

