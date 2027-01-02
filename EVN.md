# NVT Home V52 — Điện EVN

Collector adapted from [EVN INFO 1.4.4](https://github.com/tongtbgl/cskh_evn_info) (commit `770f1cd4367d28e4804462cd9df009844a0df8ed`, MIT). See EVN-LICENSE.txt.

## Install
In NVT Update Center choose NVT Home Server V52, Kiểm tra, then Cập nhật TX3 + Worker. The existing release installer backs up and patches NVT source, enables `nvt-evn.service`, and restarts existing NVT services. The installer adds a narrow NVT Admin service override permitting writes to the dedicated EVN data directory, including when Admin uses Python isolated mode. No new incoming port, external service, HA, or telemetry. EVN uses outbound HTTPS only. Rollback stops and removes the collector, retaining the private data directory. If reinstalling, prior EVN settings and history are reused; disconnect before rollback if you want to remove saved credentials.

## Configure
Open NVT Admin → Gateway & Solar → Điện EVN · CSKH. Enter EVN CSKH username and password, pick the specific customer code if more than one is associated, and save. If unsure of the code, first save with the code blank, then use Trạng thái to see available codes. For a shared display, input existing Dashboard usernames (comma separated) permitted to view EVN data, including bills and outstanding debt. Admin can view by default. Refresh status after the first fetch. Default collection period: three hours. It is read-only and does not pay bills.

The account password and refresh token are stored locally in root-only files under `/var/lib/nvt-evn` (not uploaded to GitHub). No password is returned to the browser. Use the existing authenticated HTTPS admin portal for configuration. If EVN demands CAPTCHA or registration, resolve it on the official portal first; integration does not bypass it.

## Dashboard
In edit mode, choose **+ Widget → Điện EVN** and save the layout. No existing widgets or layouts are moved automatically. Detail is also accessible from Năng lượng → Điện EVN. The display reports the most recent completed day from EVN, month-to-date sum of known days, recent bill and debt, meter index, billing period, 31 daily values, 12 invoice periods, and future outages if supplied by EVN. It does not replace the live MQ Solar / BMS metrics. Unknown data is shown as unavailable; stale data carries date/status.

The new request uses existing authenticated `/lan/solar?evn52=1` without changing the Worker route list. Existing account checks and EVN allowlist protect the response; no customer codes, names, or login credentials are included.

## Diagnostics
`systemctl status nvt-evn.service` shows collector status. Use Admin → Điện EVN → Trạng thái for safe sync errors, or Đồng bộ ngay to queue a request. EVN synchronization runs asynchronously; it does not block dashboard/control traffic. Firmware and BMS settings are unchanged.

Offline tests validate source patches, Python/JS syntax, mock install/rollback, widget and detail rendering logic using DOM fixtures, and permissions with a temporary SQLite database. Actual EVN authentication and TX3 hardware must be checked after installation (no real account credentials are used in tests).
