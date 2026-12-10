# MongoDB Replica Set Failover Demo

This minimal FastAPI app demonstrates reads, writes, and primary failover against a three-node MongoDB replica set. The app server connects to `mongo-1`, `mongo-2`, and `mongo-3` (`rs0`) using one shared PyMongo client; the browser uses the app's JSON API.

The web UI has no authentication because it is a demo. Restrict port 8000 to your IP.

## Amazon Linux 2023 setup

```bash
sudo dnf install -y python3.11 python3.11-pip
git clone <your-repository-url> failover-test-database
cd failover-test-database
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
chmod 600 .env
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Set the real password in `.env`; credentials are never hardcoded. The app host must have the same `/etc/hosts` entries for `mongo-1`, `mongo-2`, and `mongo-3` as the database nodes. Its security group must allow TCP 27017 to the database `mongo-sg`; expose TCP 8000 only to your IP.

Install the service:

```bash
sudo cp deploy/mongo-notes.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now mongo-notes
sudo systemctl status mongo-notes
```

The service assumes `/home/ec2-user/failover-test-database` and runs as `ec2-user`; adjust paths if needed.

## Local run

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload
```

On Windows PowerShell, activate with `.venv\Scripts\Activate.ps1`.

## Failover test

1. Open the app and start the write test in the UI.
2. In another terminal, activate the venv and run `python scripts/load_test.py`.
3. On the current primary, run `sudo systemctl stop mongod`.
4. Observe failed writes, the election, the primary-change banner, and recovery.
5. Run `sudo systemctl start mongod` on the stopped node.
6. Stop the CLI with Ctrl+C and record results:

| Test | Election time | Failed writes | Data loss check |
|---|---:|---:|---|
| Primary stop/restart | ___ | ___ | Compare UI/CLI notes with `GET /api/notes` |

`load_test.py` prints every attempt and summarizes total writes, failures, the longest gap between successful writes, and gaps over two seconds with timestamps.

## Troubleshooting

- **Connection refused:** verify `/etc/hosts`, security groups, MongoDB listening addresses, and that all three nodes allow traffic from the app host.
- **Authentication failed:** verify the password, `authSource=appdb`, and that `appuser` has `readWrite` on `appdb`.
- **No primary:** check replica set health and election state on the database nodes; wait for an election, then confirm all three seed hosts resolve from the app host.

The code always uses the full three-host seed list from `MONGO_URI`; it does not assume or connect to a single MongoDB host.
