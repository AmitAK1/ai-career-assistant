# Deploy on AWS EC2

One small server runs two containers: the app, and Caddy, which provides HTTPS. Chats are stored on the server's disk.

## 1. Create the server
In the EC2 console, choose the Mumbai region (`ap-south-1`) and launch an instance:

- **Image:** Ubuntu Server 24.04 LTS, 64-bit (x86)
- **Type:** t3.small
- **Key pair:** create one, download the `.pem` file and keep it private
- **Firewall:** allow SSH from **My IP** only; allow HTTP and HTTPS from anywhere
- **Storage:** 20 GB gp3

Then open **Elastic IPs**, allocate one and associate it with the instance, so the address never changes.

## 2. Get a free web address
Sign in at https://www.duckdns.org, create a name, and set its IP to the Elastic IP.

## 3. Install and start
Connect from your computer:

```
ssh -i path/to/key.pem ubuntu@ELASTIC_IP
```

On the server:

```
sudo apt-get update && sudo apt-get install -y docker.io docker-buildx docker-compose-v2 git
git clone https://github.com/AmitAK1/ai-career-assistant.git
cd ai-career-assistant
cp .env.example .env && chmod 600 .env
nano .env                          # fill in every value; keep COOKIE_SECURE=true
sudo docker compose up -d --build
```

`SITE_ADDRESS` is the DuckDNS name without `https://`. Open `https://YOUR_NAME.duckdns.org`. The first certificate can take a minute.

## 4. Daily backup
Run `sudo crontab -e` and add:

```
0 21 * * * cd /home/ubuntu/ai-career-assistant && docker compose exec -T app python -m app.backup
```

The newest 7 backups are kept on the server. They do not protect against losing the server itself, so also copy one to your computer from time to time:

```
sudo docker compose cp app:/data/backups ./backups      # on the server
scp -i path/to/key.pem -r ubuntu@ELASTIC_IP:ai-career-assistant/backups .    # on your computer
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
