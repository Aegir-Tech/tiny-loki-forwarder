# Usage

`tiny-loki-forwarder` tails explicitly configured files and pushes new lines to
Grafana Loki.

## Install From Source

```bash
git clone https://github.com/Aegir-Tech/tiny-loki-forwarder.git
cd tiny-loki-forwarder
python -m tiny_loki_forwarder.cli --help
```

For a source checkout without packaging, set `PYTHONPATH`:

```bash
PYTHONPATH=src python -m tiny_loki_forwarder.cli /etc/tiny-loki-forwarder/config.json
```

## Configuration

Use a JSON config file. Every source must define explicit paths or globs.

```json
{
  "loki_push_url": "http://127.0.0.1:3100/loki/api/v1/push",
  "state_path": "/var/lib/tiny-loki-forwarder/state.json",
  "interval_seconds": 5,
  "batch_size": 100,
  "start_at_end": true,
  "sources": [
    {
      "labels": {
        "host": "example-host",
        "service": "example-service",
        "source_type": "service_log"
      },
      "include": ["/var/log/example-service/*.log"]
    }
  ]
}
```

## Operations

The process stores file offsets in `state_path`. It starts at the end of files
by default, so first startup does not backfill historical logs unless
`start_at_end` is set to `false`.

## HTTPS And Client Certificates

HTTPS always verifies the server certificate and hostname. To use a private CA
and mutual TLS, add the following top-level configuration alongside the usual
`sources` and state settings:

```json
{
  "loki_push_url": "https://logs.example.test/loki/api/v1/push",
  "tls": {
    "ca_file": "/etc/tiny-loki-forwarder/tls/ca.pem",
    "crt_file": "/etc/tiny-loki-forwarder/tls/client.pem",
    "key_file": "/etc/tiny-loki-forwarder/tls/client.key"
  }
}
```

`ca_file` is optional and adds the configured trust bundle instead of the
system CA bundle. `crt_file` and `key_file` must be supplied together. Client
certificate PEM files may contain the leaf certificate followed by intermediate
certificates. Keep private keys owner-readable only and outside version control.
Encrypted private keys are not supported for unattended startup.

When `tls` is configured, the URL must use HTTPS. Certificate validation cannot
be disabled, redirects are rejected, and TLS failures never fall back to HTTP.
Without a `tls` block, existing explicit HTTP configurations remain supported;
HTTPS uses the system trust store. The process reloads configured certificate
files on each push, so certificate rotation does not require a process restart.
