# Web Research
Date: 2026-05-01 21:10


# SearXNG Self-Hosted Docker Setup & JSON API Guide

---

## Overview

SearXNG is a free, open-source metasearch engine that aggregates results from various search services while protecting user privacy. Users are neither tracked nor profiled.

**Key Features:**
- ~251 search services supported
- 58 translations
- No user tracking or profiling
- Optional Tor support for anonymity
- AGPL-3.0 Licensed

**Sources:**
- [SearXNG Official Documentation](https://docs.searxng.org)
- [SearXNG GitHub Repository](https://github.com/searxng/searxng)
- [Memento searxng-docker](https://github.com/Memento-Teams/Memento/tree/main/searxng-docker)

---

## Docker Installation

### Option 1: Official Docker Image (Recommended for Experts)

**docker-compose.yml**
```yaml
version: '3'
services:
  searxng:
    image: docker.io/searxng/searxng:latest
    container_name: searxng
    volumes:
      - ./searxng:/etc/searxng:ro
    ports:
      - "8080:8080"
    environment:
      - SEARXNG_SECRET=${SEARXNG_SECRET}
    restart: unless-stopped
```

### Option 2: Memento searxng-docker (Beginner-Friendly)

Includes Caddy automatic TLS.

**docker-compose.yml**
```yaml
version: '3'
services:
  caddy:
    image: docker.io/library/caddy:2-alpine
    volumes:
      - ./Caddyfile:/etc/caddy/Caddyfile:ro
      - caddy-data:/data
      - caddy-cache:/cache
    ports:
      - "80:80"
      - "443:443"
    networks:
      - searxng

  searxng:
    image: docker.io/searxng/searxng:latest
    depends_on:
      - valkey
    volumes:
      - ./searxng:/etc/searxng
    environment:
      - BIND_ADDRESS=0.0.0.0:8080
      - SEARXNG_SECRET=${SEARXNG_SECRET}
    ports:
      - "8080:8080"
    networks:
      - searx

  valkey:
    image: docker.io/valkey/valkey:8-alpine
    networks:
      - searx

networks:
  searx:
    driver: bridge

volumes:
  caddy-data:
  caddy-cache:
```

### Essential Commands

```bash
# Run in background
docker compose up -d

# View logs
docker compose logs -f searxng

# Restart
docker compose restart searxng

# Stop
docker compose down

# Update stack
git pull
docker compose pull
docker compose up -d
```

---

## Key Settings Configuration

### Environment Variables

Generate a secret key before starting:

```bash
# Generate secret key (Linux/macOS)
SEARXNG_SECRET=$(openssl rand -hex 32)

# Generate secret key (Windows PowerShell)
$randomBytes = New-Object byte[] 32
( New-Object Security.Cryptography.RNGCryptoServiceProvider ) . GetBytes($randomBytes, 0, 32)
$secretKey = -join($randomBytes | ForEach-Object {"{0:x2}" -f $_} )
```

| Variable | Description | Default | Required |
|----------|-------------|---------|----------|
| `SEARXNG_SECRET` | Unique secret key | - | **Yes** |
| `SEARXNG_BASE_URL` | Public URL of instance | - | No |
| `SEARXNG_VALKEY_URL` | Valkey connection URL | valkey://localhost:6379/0 | No |
| `BIND_ADDRESS` | Container binding | 0.0.0.0:8080 | No |

---

### settings.yml Configuration

```yaml
# Global Settings
use_default_settings: true

general:
  debug: false
  instance_name: "SearXNG"

brand:
  # Brand settings
```

#### Search Configuration
```yaml
search:
  safe_search: 2              # 0=off, 1=moderate, 2=strict
  autocomplete: 'duckduckgo'  # google, dbpedia, duckduckgo, mwmbl, startpage, wikipedia, swisscows, qwant
  formats:                    # Enable API formats!
    - html
    - json
    - csv
    - rss
```

#### Server Configuration
```yaml
server:
  secret_key: "${SEARXNG_SECRET}"
  limiter: true              # Rate limiting
  image_proxy: true          # Enable image proxy for CNAME protection
  # base_url: https://your-domain.com
```

#### Valkey/Redis
```yaml
valkey:
  url: valkey://localhost:6379/0
  # or for Docker: valkey://valkey:6379/0
```

#### Engines Configuration
```yaml
engines:
  # Custom engines example
  - name: fdroid
    disabled: false
    categories: software
  - name: apk mirror
    disabled: false
  - name: mediathekviewweb
    categories: TV
    disabled: false

  # Private engine with API token
  - name: example-api
    url: https://example.com/search
    weight: 1
    disabled: false
    categories: general
    engine: custom
    options:
      api_key: YOUR_TOKEN_HERE
```

---

## JSON API Usage

### Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/` | GET | Redirects to search page |
| `/search` | GET | Search with query parameters |
| `/` | POST | Same as above (form data) |
| `/search` | POST | Same as above (form data) |

### GET Example
```bash
curl 'https://searx.example.org/search?q=python+programming&format=json'
```

### POST Example
```bash
curl -L -X POST \
  -d 'q=python+programming&format=json' \
  'https://searx.example.org/'
```

### Full POST with Engine Selection
```bash
curl -L -X POST \
  -d 'q=search&format=json&engines=bbr&categories=general' \
  'https://searx.example.org/'
```

### API Parameters

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `q` | required | - | Search query |
| `categories` | optional | - | Comma-separated search categories |
| `engines` | optional | - | Comma-separated search engines |
| `language` | optional | from settings | Language code |
| `pageno` | optional | 1 | Page number |
| `time_range` | optional | - | day, month, year |
| `format` | optional | - | json, csv, rss |
| `results_on_new_tab` | optional | 0 | 0=false, 1=true |
| `image_proxy` | optional | from settings | True/False |
| `autocomplete` | optional | from settings | Autocomplete service |
| `safesearch` | optional | from settings | 0/1/2 levels |
| `theme` | optional | simple | Theme name |
| `enabled_plugins` | optional | - | Plugin names |
| `disabled_plugins` | optional | - | Plugin names |
| `enabled_engines` | optional | all | Engine whitelist |
| `disabled_engines` | optional | all | Engine blacklist |

### JSON Response Example
```json
{
  "query": "python",
  "number_of_results": 1234,
  "answers": [
    { "answer": "Python is a..." }
  ],
  "results": [
    {
      "url": "https://example.com/page",
      "title": "Example Result",
      "content": "Content...",
      "annotations": [],
      "engines": ["bing"],
      "publishedDate": "2024-01-15",
      "categories": ["general"]
    }
  ],
  "unresponsive_engines": {}
}
```

---

## Troubleshooting

### Common Issues

1. **Rate Limiting (Captcha)**
   - Answer CAPTCHA from server's IP
   - Check limiter settings in `settings.yml`

2. **Image Proxy Issues**
   - Default CSP allows: `${SEARXNG_HOSTNAME}` and `https://*.tile.openstreetmap.org`
   - To disable, modify Caddyfile: `img-src * data:`

3. **Timeouts with DuckDuckGo/Bing**
   - Extend timeout in engine configuration

4. **Access Logs**
   ```bash
   docker compose logs -f searxng
   docker compose logs -f caddy
   docker compose logs -f valkey
   ```

---

## Security Best Practices

1. **Secret Key**: Always generate a unique secret key; never use `ultrasecretkey`
2. **Base URL**: Set `SEARXNG_BASE_URL` to your domain
3. **Reverse Proxy**: Use SSL/TLS (Caddy auto-generates LETSENCRYPT for Option 2)
4. **Firewall**: Ensure port 80/443 is open only for your domain
5. **Private Instance**: Run locally without direct public exposure when possible
6. **Limiter**: Enable to prevent abuse

### First Run Security Note
- Temporarily remove `cap_drop: - ALL` to allow `uwsgi.ini` creation
- Add it back after first successful run for security
- Copy the service template for systemd: `cp searxng-docker.service.template searxng-docker.service`

---

## References

| Resource | URL |
|----------|-----|
| Official Documentation | https://docs.searxng.org |
| GitHub Repository | https://github.com/searxng/searxng |
| Installation Guide | https://docs.searxng.org/ |
| Administration/Settings | https://docs.searxng.org/admin/settings/ |
| Search API | https://docs.searxng.org/dev/search_api.html |
| Public Instances | https://searx.space |
| Memento searxng-docker | https://github.com/Memento-Teams/Memento/tree/main/searxng-docker |

---

*This guide compiles information from official SearXNG documentation and community resources. The latest configuration may vary by version—always check the official docs for the current version you're using.*