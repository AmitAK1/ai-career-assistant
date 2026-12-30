# Deploy on AWS EC2

One small server runs two containers: the app, and Caddy, which provides HTTPS. Chats are stored on the server's disk.

## 1. Create the server

Sign in to the AWS console. In the region menu at the top right, choose **Asia Pacific (Mumbai) ap-south-1**. Open **EC2**, then **Launch instance**, and fill in the page from top to bottom:

| Section on the page | What to choose |
|---|---|
| **Name and tags** | `career-assistant` |
| **Application and OS Images** | Click the **Ubuntu** tile. In the list below it, choose **Ubuntu Server 24.04 LTS (HVM), SSD Volume Type** |
| **Architecture** | **64-bit (x86)** |
| **Instance type** | **t3.small** |
| **Key pair (login)** | Click **Create new key pair**. Name: `career-key`, type: **ED25519**, format: **.pem**. The file downloads once and cannot be downloaded again |
| **Network settings** | Keep **Create security group**. Tick **Allow SSH traffic from** and change *Anywhere* to **My IP**. Tick **Allow HTTPS traffic from the internet** and **Allow HTTP traffic from the internet** |
| **Configure storage** | Change 8 to **20** GiB, type **gp3** |
| **Advanced details** | Leave as it is |

Before launching, check the **Summary** on the right. It should say Ubuntu 24.04, t3.small, new security group and 20 GiB. Then click **Launch instance**.

Open **Instances** and wait until the state is **Running** and the status checks have passed.

## 2. Give it a fixed address

Without this, the address changes when the server is stopped and started.

1. In the EC2 left menu, open **Network & Security**, then **Elastic IPs**.
2. Click **Allocate Elastic IP address**, keep the defaults, and click **Allocate**.
3. Select the new address, then **Actions**, then **Associate Elastic IP address**.
4. Resource type: **Instance**. Choose `career-assistant` and click **Associate**.
5. Write the address down. It is called `ELASTIC_IP` below.

## 3. Get a free web address

HTTPS needs a name, not only an IP address.

1. Sign in at https://www.duckdns.org.
2. Type a name, such as `my-career-assistant`, and click **add domain**.
3. In the **current ip** box, replace the value with `ELASTIC_IP` and click **update ip**.

The site will be `https://my-career-assistant.duckdns.org`. Keep the DuckDNS token private.

## 4. Connect to the server

On Windows, open PowerShell. Move the key to a private folder and allow only your account to read it:

```powershell
New-Item -ItemType Directory -Force "$HOME\.ssh" | Out-Null
Move-Item "$HOME\Downloads\career-key.pem" "$HOME\.ssh\"
icacls "$HOME\.ssh\career-key.pem" /inheritance:r /grant:r "${env:USERNAME}:R"
ssh -i "$HOME\.ssh\career-key.pem" ubuntu@ELASTIC_IP
```

On Mac or Linux:

```
chmod 400 career-key.pem
ssh -i career-key.pem ubuntu@ELASTIC_IP
```

Type `yes` the first time it asks about the host. You are connected when the prompt starts with `ubuntu@`.

## 5. Install and start the app

Run these on the server, one line at a time:

```
sudo apt-get update
sudo apt-get install -y docker.io docker-buildx docker-compose-v2 git
git clone https://github.com/AmitAK1/ai-career-assistant.git
cd ai-career-assistant
cp .env.example .env
chmod 600 .env
nano .env
```

Fill in `.env`:

| Setting | Value |
|---|---|
| `GEMINI_FDE_TALENT_HUNT_KEY` | the Gemini key |
| `ALUMNX_MCP_URL` | the personal MCP link |
| `ADMIN_USERNAME` | `admin`, or another name |
| `ADMIN_PASSWORD` | a new, strong password |
| `COOKIE_SECURE` | `true` |
| `SITE_ADDRESS` | `my-career-assistant.duckdns.org`, without `https://` |

In `nano`, a right-click usually pastes. Save with **Ctrl+O** and **Enter**, then leave with **Ctrl+X**. Then build and start:

```
sudo docker compose up -d --build
```

The first build takes a few minutes.

## 6. Check that it works

```
sudo docker compose ps
```

`app` should be **healthy** and `web` should be **Up**. Open `https://my-career-assistant.duckdns.org`, create an account and ask a question. The first certificate can take a minute.

| Problem | What to check |
|---|---|
| `ssh` times out | Your internet address may have changed. In the instance's security group, edit the SSH rule and choose **My IP** again |
| `UNPROTECTED PRIVATE KEY FILE` | Run the `icacls` or `chmod` line again |
| `Permission denied (publickey)` | Use the user name `ubuntu` and the right `.pem` file |
| The site does not open | HTTP and HTTPS must be allowed in the security group, and DuckDNS must show `ELASTIC_IP` |
| Certificate error | Run `sudo docker compose logs --tail 50 web` and check `SITE_ADDRESS` |
| The assistant does not answer | Run `sudo docker compose logs --tail 50 app` and check the keys in `.env`. After changing `.env`, run `sudo docker compose up -d` |

## 7. Daily backup
Run `sudo crontab -e` and add:

```
0 21 * * * cd /home/ubuntu/ai-career-assistant && docker compose exec -T app python -m app.backup
```

The newest 7 backups are kept on the server. They do not protect against losing the server itself, so also copy one to your computer from time to time:

```
sudo docker compose cp app:/data/backups ./backups      # on the server
scp -i career-key.pem -r ubuntu@ELASTIC_IP:ai-career-assistant/backups .    # on your computer
```

## Common tasks

```
git pull && sudo docker compose up -d --build           # update to the newest version
sudo docker compose logs --tail 100 app                 # see recent logs
```

Restore a backup:

```
sudo docker compose exec app ls /data/backups
sudo docker compose stop app
sudo docker compose run --rm app python -m app.backup restore /data/backups/FILE_NAME
sudo docker compose start app
```

## Remove everything
Terminate the instance, check that its disk is deleted, and release the Elastic IP. An unused Elastic IP is still charged.

## Give another account admin access

Create the account on the website first. Then run this on the server, with the real username:

```bash
sudo docker compose exec app python -m app.make_admin USERNAME
```
