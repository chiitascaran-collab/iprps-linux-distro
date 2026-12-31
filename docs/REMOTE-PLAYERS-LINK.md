# Remote players with IPRPS Link

Players in another city or state open a link in any browser and sit at your IPRPS Table like everyone
else. They install nothing. You change nothing on your router. IPRPS OS itself is not changed: IPRPS Link
is one more app, installed through IPRPS Updates.

(The Tailscale method in `REMOTE-PLAYERS.md` still works. Use it when players are willing to install an
app; use IPRPS Link when they are not.)

## How it works

```
 remote player's browser ──https──▶ YOUR WEBSITE ◀──https── IPRPS Link ──▶ IPRPS Table
   (phone, tablet, laptop)        (one uploaded file)     (on your IPRPS OS computer, port 7777)
```

- **Your website** holds one small file that IPRPS Link makes for you. Players open its address.
- **IPRPS Link** runs on your IPRPS OS computer. It calls *out* to that file (or to a relay), collects what players ask
  for, asks the IPRPS Table on the same computer, and sends the answers back.
- The Table sees each remote player as one more player, with their own address (`127.77.x.y`), join
  code, name, chat, dice, pictures and sound.
- The Session Master console (`/sm/`) is never passed along. It stays on your computer only.
- Only **your computer** can connect a table to your file. (With a relay: only your Infinite Plane account.)

## Your own website (recommended)

You need web hosting with **PHP 7.4 or newer** and **https**. Nearly every paid web host has both. You don't need a
database, an account, a subdomain or any settings on the server.

**WHERE: IPRPS OS**

1. Open **IPRPS Updates**, then **IPRPS apps and optional software**, and install **IPRPS Link** (or `sudo iprps-update install iprps-link`).
2. Open **IPRPS Link** from the IPRPS menu or the Hub. Fill in two fields:
   - **Campaign name:** already filled in from your IPRPS Table. If you change it here, the Table changes too.
   - **Your website's address:** for example `mysite.com`, or `mysite.com/games` if the file goes in a folder.
3. Choose **Make my file**, then **Download my file**. You get one file named after the campaign, for example `fog-on-pier-nine.php`.

**WHERE: your web host (File Manager, or FileZilla)**

4. Upload that file to the folder IPRPS Link names (the main folder is often called `public_html`). Don't rename or edit it.

**WHERE: IPRPS OS**

5. In IPRPS Link, choose **Turn on**. It finds the file and connects. (You can turn it on before uploading: it keeps looking.)
6. Choose **Open the table**, then **Copy invitation**, and send it to your players.

**What players do:** they open the link, type their name and character, and choose **Join the table**. The invitation fills in the
join code. From then on they play as if they were on your Wi-Fi.

**Every session after that:** **Turn on**, **Open the table**. The file and the link stay the same. Turn it off when you finish;
players then see a waiting page that brings them in when you turn it on again.

| Good to know | |
|---|---|
| One file for several campaigns | The file serves whatever campaign is open on your IPRPS Table, so one upload is enough. For a second address, use **Change the campaign or address**: the new file needs its own upload, and IPRPS Link then uses that one |
| Rename the campaign later | Do it in the IPRPS Table. Players see the new name; the link keeps the old file name |
| A new computer, or IPRPS OS reinstalled | Make the file again and upload it over the old one: each file only answers to the computer that made it |
| What's on the website | The file and one hidden folder (`.iprps-link-…`) where requests wait for a moment. To remove everything, delete both |
| How many players | Each remote player keeps one request open, and IPRPS Link keeps two. Basic shared hosting often allows about 20 at once |
| Speed | Under a tenth of a second on hosts that pass answers straight on, about 0.7 seconds on hosts that hold them back. IPRPS Link notices which one yours is |

**If it doesn't connect,** IPRPS Link says why and keeps trying:

| What you see | What to do |
|---|---|
| "Your website answered, but … isn't there yet" | Upload the file, or move it to the folder in the address shown |
| "… has no working security certificate (https)" | Turn on the free SSL certificate (often Let's Encrypt) in your web host's control panel |
| "Your website sent the file back instead of running it" | The host has no PHP. Website builders such as Wix and Squarespace don't; use ordinary web hosting |
| "Your web host checks for a real browser before every page" | Some free hosts and "under attack" settings do this. Turn it off for this file, or use another host |
| "Your web host blocked the file" | Set the file's permissions to 644, or ask the host to allow it |
| "… was made by another IPRPS Link setup" | Download the file here again and upload it over the old one |
| "… doesn't let the file save anything" | Set the folder's permissions to 755 |

**Safety:** the file holds only a fingerprint of IPRPS Link's key, so reading it doesn't let anyone in. Only your computer can connect a
table to it. It passes on the Table's own cookie and none of your website's. The Session Master console is refused twice: by the file and by IPRPS Link.

## Or: a relay

The rest of this guide is for a **relay**: a shared service for many Session Masters, or a Node.js server of your own.
In IPRPS Link choose **Use a relay service instead**.

### Pick a relay

| | **A. Node.js relay** (`relay/node`) | **B. PHP relay** (`relay/php`) |
|---|---|---|
| Runs on | a server where you can run a service (a small VPS or AWS instance) | ordinary web hosting (PHP 7.4+, no database) |
| Speed | chat and dice arrive at once | a fraction of a second later; about half a second on hosts that hold responses back |
| Setup | Node.js + HTTPS (Caddy or nginx) | upload one folder |
| Best address | `https://play.example.com` | `https://play.example.com` or `https://example.com/play` |

Both speak the same language to IPRPS Link, so you can switch later by changing one address.

**No relay of your own?** Use a shared **relay service** (section C) if one is offered to you, for example the
official one at `https://play.infiniteplane.space`. You only type its address into IPRPS Link.

> **Use a subdomain if you can** (`play.example.com`, not `example.com/play`). Game pages then cannot
> touch anything else on your site, such as a signed-in session.

### One time: the sign-in hand-off page

**WHERE: your Infinite Plane site (file manager or FTP)**

Upload `relay/auth/link.html` into the shared `/auth/` folder, beside `auth-client.js`:

```
/auth/link.html
```

IPRPS Link sends you to this page to sign in. It hands your session back only to a page on your own
computer (`http://localhost:.../auth/callback`) and to nothing else.

### A. Node.js relay on a server

**WHERE: RELAY SERVER (as root)**

```
mkdir -p /opt/iprps-link-relay
cp relay.js relay.env.sample /opt/iprps-link-relay/
cd /opt/iprps-link-relay && cp relay.env.sample relay.env
nano relay.env          # set PUBLIC_URL=https://play.example.com and OWNERS=<your Infinite Plane username>
cp iprps-link-relay.service /etc/systemd/system/
systemctl daemon-reload && systemctl enable --now iprps-link-relay
```

Point the name `play.example.com` at the server, then put HTTPS in front. With Caddy
(`Caddyfile.sample`) the certificate is automatic:

```
play.example.com {
	reverse_proxy 127.0.0.1:8787 {
		flush_interval -1
	}
}
```

For nginx see `nginx.sample.conf` (`proxy_buffering off` matters). Check it:

```
curl https://play.example.com/_link/health        # {"ok":true,"relay":"node",...}
```

### B. PHP relay on web hosting

**WHERE: your web host (file manager or FTP)**

1. Make a folder for it, for example `play` (or a subdomain `play.example.com` that points to a folder).
2. Upload `relay/php/index.php` and `relay/php/.htaccess` into it.
3. Copy `config.sample.php` to `config.php` and put your Infinite Plane username in `'owners' => ['yourname']`.
   (Without an owners list, the first Infinite Plane account to connect becomes the owner: anyone with an account
   who finds the address before you do could take it.)
4. Open `https://example.com/play/_link/health` in a browser. You should see `{"ok":true,"relay":"php",...}`.

The relay makes its own `data` folder and locks it. If the health page says it cannot write, make the
folder writable. On the Infinite Plane site itself the relay finds `/auth/` and checks accounts directly.

### C. A relay service for many Session Masters (PHP relay 1.1)

**WHERE: your web host, and your main site (file manager or FTP)**

One relay can serve every Session Master who uses IPRPS Link, including ones you don't know. Each Session Master
gets a separate table and their own players' address, made from their username, for example
`https://play.infiniteplane.space/marisol/`. Nobody has to set anything up but you.

1. Make a subdomain for the relay (for example `play.example.com`) with HTTPS, pointing to an empty folder.
2. Upload `relay/php/index.php` and `.htaccess`, and a `config.php` made from `config.sample.php`:
   ```php
   'access' => 'open',                        // or 'approval' to approve each new Session Master
   'admins' => ['yourname'],                  // your Infinite Plane username: who may use the dashboard
   'contact' => 'support@example.com',        // shown to refused Session Masters and on the front page
   'max_online_tables' => 8,                  // shared hosting: a few requests stay open per table
   ```
3. Upload the folder `relay/admin` to your **main** site, the one with the shared `/auth/` folder, as `/play-admin/`.
   Put the relay's address in its `config.js`:
   ```js
   window.IPRPS_RELAY = 'https://play.example.com';
   ```
4. Open `https://example.com/play-admin/` and sign in with your Infinite Plane account: that's the **relay dashboard**.

**Why the dashboard is on the main site:** with open sign-up, pages under the relay's address come from strangers'
computers (their Tables). A page there must never sit beside your admin page.

**What Session Masters do:** in IPRPS Link, type the relay's address (`https://play.example.com`), sign in and
**Turn on**. The first time, the relay adds them (or, with `approval`, puts them on the waiting list) and gives them
their address. IPRPS Link shows it as the players' link.

#### The relay dashboard

| Tab | What you do there |
|---|---|
| **Overview** | Tables online now, Session Masters by status, hours and data played this month, who can connect. Approve or block anyone waiting |
| **Session Masters** | Search and filter. Open one to change their **status**, **plan**, **players' address**, their own **limits** and a private **note**; **Disconnect now**; **Delete** |
| **Pre-set accounts** | Give an account a plan, status or address **before** its IPRPS Link first connects (a playtester on Monthly, an account kept out) |
| **Settings** | Who can connect (open, with approval, owners only), tables at once, own addresses on or off, the contact, and the **plans** |
| **Activity** | Sign-ups, connections, refusals (why), the relay being full, and every admin change, with times |

| Status | What happens |
|---|---|
| Active | They connect |
| Waiting for approval | IPRPS Link shows *your account is waiting for the relay's owner to approve it* and keeps trying; approve them and it connects |
| Suspended | Disconnected now; IPRPS Link shows *Remote play on this relay is paused for your account* |
| Blocked | Disconnected now; IPRPS Link shows *This Infinite Plane account can't use this relay*. Use this, not **Delete**, to keep someone out: with open sign-up a deleted Session Master is added again when they reconnect |

**Plans:** Free, Monthly and Pay as you go to start, each with **hours a month**, **GB a month** and the **largest
upload** (0 = no limit). A Session Master's own limits win over their plan's. Limits are checked when IPRPS Link
connects, so a session that is already running is never cut off. The relay counts connected time (while IPRPS Link is
on) and the data passed through it, per month (UTC). Payments aren't connected yet: you set each Session Master's plan
in the dashboard.

**Safety:** the relay keeps each Session Master's username, email, name, status, plan, address, note and monthly
usage in its `data` folder (closed to the web). It never keeps sign-ins or anything from the games. Admins are only in
`config.php`; the dashboard can't add one. The relay asks search engines not to index it.

### On your IPRPS OS computer, with a relay

**WHERE: IPRPS OS**

1. Open **IPRPS Updates**, then **IPRPS apps and optional software**, and install **IPRPS Link** (or `sudo iprps-update install iprps-link`).
2. Open **IPRPS Link** from the IPRPS menu or the Hub.
3. Choose **Use a relay service instead**, then **Sign in with Infinite Plane.** Your browser opens the sign-in page; choose **Allow**.
4. Type your **relay address** and **Save**. It must start with `https://`: IPRPS Link shows the relay your
   Infinite Plane sign-in so the relay knows the table is yours. **Use only a relay you or your co-Session Master run.**
5. **Turn on.** If you left the owners list empty, your account now owns the relay (`data/owner.json` on the relay
   shows your username; check it once).
6. Copy the link (or show the QR code) and send it to your remote players.
7. Open the table in **IPRPS Table** and give players the join code, as always.

The link is the same every session. Turn remote play off when the session ends; players then see a
waiting page.

## What remote players can and cannot do

They can do everything a player on your Wi-Fi can: join with the code, chat (also privately), roll IPRPS
dice, send pictures and audio, fill in and send a character sheet, and see and hear what you push to
their screen. They cannot open the Session Master console, and they cannot reach anything else on your
computer or network: IPRPS Link only ever talks to the Table's port.

## Safety

- Everything between players, relay and your computer travels over HTTPS. Use an `https://` relay address.
- The join code still guards the table. The relay also slows down guessing (12 tries per 5 minutes per visitor).
- Your Infinite Plane sign-in is kept in `/var/lib/iprps-link/config.json`, readable only by the
  `iprps-link` service account. The relay never stores it; it checks it and hands back a one-session key.
- To let a co-Session Master use your relay, list both accounts: `OWNERS=name1,name2` (Node) or
  `'owners' => ['name1', 'name2']` (PHP).
- To give the relay to another account, delete `data/owner.json` on the relay.

## If something is not working (relay)

| What you see | What to do |
|---|---|
| "No IPRPS Link relay answered" | Open `<relay address>/_link/health` in a browser. Fix the relay first. |
| "This relay belongs to another Session Master" | Another account connected first. Delete `data/owner.json` on the relay, or set the owners list. |
| "Your Infinite Plane sign-in has ended" | Sign in again in IPRPS Link. |
| Players see "The Session Master's table isn't connected" | Remote play is off, or your computer is offline. |
| Players see "No table is open yet" | Open the table in the IPRPS Table console. |
| Chat arrives late on the PHP relay | Normal on hosts that hold responses back. Move to the Node.js relay for instant chat. |
| Long videos stall on the PHP relay | Your host stops long requests. Use the Node.js relay for video. |
| Service state | `systemctl status iprps-link` and `journalctl -u iprps-link -e` |
| "Your account is waiting for the relay's owner to approve it" | The relay service approves new Session Masters by hand. Wait, or ask its contact |
| "Remote play on this relay is paused for your account" | The relay service suspended your account. Ask its contact |
| "The relay is full right now" | Too many tables are connected at once. IPRPS Link tries again by itself |
| "You have used this month's … of remote play on your plan" | Your plan's monthly hours or data are used up. It resets on the 1st, or ask about another plan |
| Relay dashboard: "Your account is not an admin of this relay" | Add your username to `admins` in the relay's `config.php` |
| Relay dashboard: "This page may not manage the relay" | Add the dashboard's site (for example `https://example.com`) to `dashboard_origins` in `config.php` |

## For the maintainer: publishing the update

The **IPRPS Release Desk** does this for you: **Update IPRPS OS files or a recipe → `iprps-link`** (it goes to
`iprps-apps`). By hand:

**WHERE: BUILDER (in the build image)**

```
cd /build/src/iprps-os/packages/iprps-link
makepkg -f --nodeps --noconfirm
```

**WHERE: DEBIAN ROOT**

```
/root/iprps-repo.sh add iprps-apps /mnt/iprps/build/repo/iprps-link-*-any.pkg.tar.zst
/root/iprps-repo.sh check && /root/iprps-repo.sh stage
```

Upload with FileZilla, then `/root/iprps-repo.sh online` (guide 12.12, 17.1). IPRPS Link is optional: it appears in
**IPRPS Updates → IPRPS apps and optional software** on every edition. The Hub tile is named in `apps/hub/app-names.json` (`link`).

## Tests

```
node tests/iprps-link/site.js php          # your own website: also apache, nginx, nginx-hold (a host that holds responses back)
python3 tests/iprps-link/site_browser_test.py    # ... in Chrome over https, as root: two fields, download, upload, join, sheet, Leave
node tests/iprps-link/e2e.js node          # real Table + Link + Node relay
node tests/iprps-link/e2e.js php           # ... + PHP relay (needs php)
node tests/iprps-link/e2e.js php burst     # ... as on a host that holds responses back
node tests/iprps-link/service.js           # relay service: open sign-up, approval, addresses, plans, dashboard API
python3 tests/iprps-link/browser_test.py node   # Chrome: sign in, turn on, join, chat, roll
```
