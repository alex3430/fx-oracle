# Termux Installation Guide

FX-Oracle runs on any Linux, macOS, or Windows terminal that has Python 3.13.
This guide is written specifically for **Termux on Android**.

## 1. Install Termux

Install Termux from **F-Droid** (recommended). The Play Store build is
often out of date.

Open Termux and grant storage permission (optional, only needed if you
want to keep logs on shared storage):

```
termux-setup-storage
```

## 2. Update the package index

```
pkg update -y
pkg upgrade -y
```

## 3. Install prerequisites

```
pkg install -y git python python-pip clang libffi openssl
```

## 4. Clone / copy the project

```
cd ~
git clone <your-fork-url> fx-oracle
cd fx-oracle
```

## 5. Run the installer

```
bash install.sh
```

This will:
* Verify / upgrade `pip`, `wheel`, and `setuptools`.
* Install every dependency from `requirements.txt` (all pure-Python).
* Create `.env` from `.env.example` if none exists.
* Create the `logs/` directory.

## 6. Add your API keys

Open `.env` and paste any of the API keys you have. Missing keys simply
mean that provider will be shown as OFFLINE in the dashboard — the
ensemble happily runs on whatever succeeds:

```
nano .env
```

## 7. First run

```
bash run.sh EURUSD
# or:
python -m fx_oracle EURUSD
```

Continuous monitoring:

```
python -m fx_oracle EURUSD --loop --interval 300
```

## Troubleshooting

* **`ssl.SSLError: DH_KEY_TOO_SMALL`** — update OpenSSL with
  `pkg upgrade openssl`.
* **`No module named fx_oracle`** — run commands from the project root
  (`cd ~/fx-oracle`) or ensure the working directory is on `PYTHONPATH`.
* **All providers OFFLINE** — verify `.env` values with
  `python -m fx_oracle --list-providers`.
* **Data feed unavailable** — TwelveData rate-limits at ~800 req/day on
  the free plan. FX-Oracle automatically falls back to `exchangerate.host`
  (no key required) but that endpoint only returns daily bars.
