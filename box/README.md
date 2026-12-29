# The box

Relay for a place without internet: one file with the site, the server, PostgreSQL, the challenges and the flights.

Pack it on a computer with internet:

```bash
server/.venv/bin/python box/pack.py
```

Carry `box/out/relay-box-*.tar.gz` over, unpack it, and start it with Python 3.12:

```bash
python3.12 relay-box/start.py
```

Phones on the same Wi-Fi can use it at this computer's address, port 5300. `box/test_offline.sh` does all of this on a Mac with the internet blocked. A box only fits the kind of computer it was packed on. So far that is a Mac with Apple silicon.
