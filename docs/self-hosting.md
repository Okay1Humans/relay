# Run your own Relay

You need [Docker](https://docs.docker.com/get-started/get-docker/) with Compose. The first build needs internet. After that it runs without.

1. Copy `.env.example` to `.env` and fill in the password and the invite code.
2. Start it:

```bash
docker compose up -d --build
```

3. Open http://localhost:5300. Other devices on the same Wi-Fi use this computer's address, such as `http://192.168.1.20:5300`.

On a plain `http://` address, phones save answers while the connection is down, but the page cannot be reopened until the connection is back. Full offline use needs `https://`.

To add the drone flights, once:

```bash
docker compose exec app python -m relay.admin flights /app/events.jsonl.gz
```

## Backups

The `backup` service saves the database when it starts and every 24 hours, and keeps the newest 14. Save one now:

```bash
docker compose exec backup python -m relay.backup create
```

Backups sit on the same computer as the database, so copy them somewhere else regularly:

```bash
docker compose cp backup:/backups ./relay-backups
```

They contain nicknames and answers. Store them as carefully as the live data. A person who deletes their data stays in older backups until those are replaced, which takes 14 days with the default settings.

To restore, list the files, stop the app, restore, and start it again:

```bash
docker compose exec backup ls /backups
```
```bash
docker compose stop app
```
```bash
docker compose exec backup python -m relay.backup restore /backups/FILE.dump --yes
```
```bash
docker compose start app
```

A restore happens completely or not at all. It first saves the current data in `/backups/before-restore`. Those copies are also limited to 14, but only another restore removes them, so delete them by hand when you no longer need them.

Without Docker, use `python -m relay.backup create` in `server`. Files go to `server/backups`.

## Request limits

Relay slows down anyone sending too many requests. The numbers are in `server/relay/limits.py`. Answers are never lost: the device keeps them and tries again.

With Docker Desktop, or behind a proxy, all visitors can look like one address and share its limit of 1,200 requests a minute. Behind a proxy, set `FORWARDED_ALLOW_IPS`. With Docker Desktop and a very large group, raise `RELAY_RATE_LIMIT`.

## Before putting it on the internet

- Use `https://`, through a reverse proxy or your hosting provider.
- Practice a restore.
- Tell participants who runs the server and how long you keep their data.
